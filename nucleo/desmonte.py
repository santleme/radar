"""Baixa um vídeo e prepara o que o agente precisa ver e ler."""
import json, os, subprocess
from concurrent.futures import ThreadPoolExecutor

from .base import RAIZ, REFS, gravar, hypit
from .coleta import YTDLP, ytdlp


def transcrever(mp4, destino, idioma):
    """Whisper local em CPU, gravado no formato que o hypit lê."""
    import numpy as np
    from faster_whisper import WhisperModel
    # O ffmpeg decodifica porque o leitor embutido do faster-whisper quebra com versões novas do PyAV.
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True, timeout=120).stdout
    modelo = WhisperModel(os.environ.get("RADAR_WHISPER", "small"), device="cpu", compute_type="int8")
    segs, info = modelo.transcribe(np.frombuffer(pcm, np.float32), language=idioma, word_timestamps=True, vad_filter=True)
    partes = [{"text": s.text.strip(), "start_seconds": round(s.start, 3), "end_seconds": round(s.end, 3),
               "words": [{"text": w.word.strip(), "start_seconds": round(w.start, 3), "end_seconds": round(max(w.end, w.start), 3)}
                         for w in s.words or []]} for s in segs]
    destino.write_text(json.dumps({"format": "hypit.transcript@1", "source": mp4.name, "language": info.language,
                                   "audio_seconds": round(info.duration, 3), "passages": partes}, ensure_ascii=False, indent=2))


def agrupar(tempos, folga=0.4):
    """Flash e animação geram dezenas de marcas seguidas; fica só a primeira de cada sequência."""
    saida, ultimo = [], -folga
    for t in tempos:
        if t - ultimo >= folga:
            saida.append(t)
        ultimo = t
    return saida


def desmontar(url, nota, idioma):
    meta = ytdlp("--no-playlist", "--skip-download", "-j", url)[0]
    pasta = REFS / f"{meta['extractor_key'].lower()}_{meta['id']}"
    pasta.mkdir(parents=True, exist_ok=True)
    mp4, fala, avisos = pasta / "source.mp4", pasta / "transcript.json", []
    if not mp4.exists():
        r = subprocess.run([*YTDLP, "--no-playlist", "-f", "bv*+ba/b", "-S", "res:1080,vcodec:h264",
                            "--merge-output-format", "mp4", "--remux-video", "mp4", "-o", str(pasta / "source.%(ext)s"), url],
                           capture_output=True, text=True, timeout=600)
        if not mp4.exists():
            raise RuntimeError(r.stderr.strip()[-300:] or "download sem arquivo")
    info = json.loads(hypit("media", "probe", mp4, "--json"))
    dur = float(info["duration"])
    if not fala.exists() and info.get("hasAudio"):
        try:
            transcrever(mp4, fala, idioma)
        except Exception as e:  # sem fala ainda dá para analisar a imagem
            avisos.append(f"transcrição falhou: {e}")
    extra = ["--transcript", fala] if fala.exists() else []

    def grade(nome, ate, passo):
        (pasta / nome).unlink(missing_ok=True)
        hypit("media", "tile", mp4, "--start", 0, "--end", ate, "--every", passo, "--columns", 6, *extra, "--to", pasta / nome)

    with ThreadPoolExecutor(3) as ex:
        grades = [ex.submit(grade, "hook.jpg", min(3, dur), 0.5), ex.submit(grade, "video.jpg", dur, max(1, round(dur / 16, 1)))]
        cortes = json.loads(ex.submit(hypit, "media", "boundaries", mp4, "--json").result())["candidates"]
        for g in grades:
            g.result()
    partes = json.loads(fala.read_text())["passages"] if fala.exists() else []
    ficha = {"url": url, "autor": meta.get("uploader"), "titulo": meta.get("title"), "duracao": dur,
             "views": meta.get("view_count"), "nota": nota, "mudancas_visuais": agrupar([c["at"] for c in cortes]),
             "fala_3s": " ".join(w["text"] for p in partes for w in p["words"] if w["start_seconds"] < 3),
             "fala": " ".join(p["text"] for p in partes), "avisos": avisos}
    gravar(pasta / "ficha.json", ficha)
    rel = pasta.relative_to(RAIZ)
    return {"pasta": str(rel), "ver": [f"{rel}/hook.jpg", f"{rel}/video.jpg"],
            "analise_existe": (pasta / "ANALISE.md").exists(), **ficha}
