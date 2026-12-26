"""Baixa um vídeo e prepara o que o agente precisa ver e ler."""
import importlib.util, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from functools import cache

from .base import RAIZ, REFS, fim_dos_quadros, gravar, hypit, travado
from . import memoria
from .coleta import YTDLP, detalhe


def instalar_voz():
    with travado("voz"):
        if importlib.util.find_spec("faster_whisper"):
            return
        print("instalando a transcrição, só na primeira vez", file=sys.stderr, flush=True)
        r = subprocess.run(["uv", "sync", "--inexact", "--extra", "voz", "--project", str(RAIZ)], capture_output=True, text=True, timeout=900)
        if r.returncode:
            raise RuntimeError(f"instalação da transcrição: {r.stderr.strip()[-500:]}")
        importlib.invalidate_caches()


@cache
def ouvido():
    instalar_voz()
    from faster_whisper import WhisperModel
    return WhisperModel(os.environ.get("RADAR_WHISPER", "small"), device="cpu", compute_type="int8", num_workers=3)


def transcrever(mp4, destino, idioma):
    """Whisper local em CPU, gravado no formato que o hypit lê."""
    modelo = ouvido()
    import numpy as np  # vem junto com a transcrição
    # O ffmpeg decodifica porque o leitor embutido do faster-whisper quebra com versões novas do PyAV.
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True, timeout=120).stdout
    segs, info = modelo.transcribe(np.frombuffer(pcm, np.float32), language=idioma, word_timestamps=True, vad_filter=True)
    partes = [{"text": s.text.strip(), "start_seconds": round(s.start, 3), "end_seconds": round(s.end, 3),
               "words": [{"text": w.word.strip(), "start_seconds": round(w.start, 3), "end_seconds": round(max(w.end, w.start), 3)}
                         for w in s.words or []]} for s in segs]
    gravar(destino, {"format": "hypit.transcript@1", "source": mp4.name, "language": info.language,
                                   "audio_seconds": round(info.duration, 3), "passages": partes})


def agrupar(tempos, folga=0.4):
    """Flash e animação geram dezenas de marcas seguidas; fica só a primeira de cada sequência."""
    saida, ultimo = [], -folga
    for t in tempos:
        if t - ultimo >= folga:
            saida.append(t)
        ultimo = t
    return saida


def preparar(url, id, idioma=None):
    """Baixa e transcreve uma vez só. Devolve a pasta, o vídeo, a duração, as falas e os avisos."""
    pasta = REFS / id.replace(":", "_", 1)
    pasta.mkdir(parents=True, exist_ok=True)
    mp4, fala, avisos = pasta / "source.mp4", pasta / "transcript.json", []
    if not mp4.exists():
        r = subprocess.run([*YTDLP, "--no-playlist", "-f", "bv*+ba/b", "-S", "res:1080,vcodec:h264",
                            "--merge-output-format", "mp4", "--remux-video", "mp4", "-o", str(pasta / "source.%(ext)s"), url],
                           capture_output=True, text=True, timeout=600)
        if not mp4.exists():
            raise RuntimeError(r.stderr.strip()[-300:] or "download sem arquivo")
    info = json.loads(hypit("media", "probe", mp4, "--json"))
    if not fala.exists() and info.get("hasAudio"):
        try:
            transcrever(mp4, fala, idioma)
        except Exception as e:  # sem fala ainda dá para analisar a imagem
            avisos.append(f"transcrição falhou: {e}")
    partes = json.loads(fala.read_text())["passages"] if fala.exists() else []
    return pasta, mp4, float(info["duration"]), partes, avisos


def desmontar(url, idioma):
    v = detalhe(url)
    memoria.salvar(memoria.banco(), [v])
    pasta, mp4, dur, partes, avisos = preparar(url, v["id"], idioma)
    extra = ["--transcript", pasta / "transcript.json"] if partes else []
    (pasta / "video.jpg").unlink(missing_ok=True)
    with ThreadPoolExecutor(2) as ex:
        grade = ex.submit(hypit, "media", "tile", mp4, "--start", 0, "--end", fim_dos_quadros(dur), "--every", max(1, round(dur / 16, 1)), "--columns", 6, *extra, "--to", pasta / "video.jpg")
        cortes = json.loads(hypit("media", "boundaries", mp4, "--json"))["candidates"]
        grade.result()
    ficha = {"url": v["url"], "autor": v["autor"], "titulo": v["titulo"], "duracao": dur, "views": v["views"], "mudancas_visuais": agrupar([c["at"] for c in cortes]),
             "falas": [[p["start_seconds"], p["text"]] for p in partes], "avisos": avisos}
    gravar(pasta / "ficha.json", ficha)
    rel = pasta.relative_to(RAIZ)
    return {"id": v["id"], "ver": f"{rel}/video.jpg", "mp4": f"{rel}/source.mp4", **ficha, "comentarios": v["comentario"], "replay": v["replay"]}
