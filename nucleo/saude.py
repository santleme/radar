"""Confere cada fonte ao vivo e diz ao agente o que quebrou, onde consertar e quando o conserto está certo."""
import shutil, subprocess, urllib.error
from concurrent.futures import ThreadPoolExecutor

from . import coleta, leitores
from .base import DADOS, RAIZ

DIAG = DADOS / "diagnostico"


def exigir(ok, motivo):
    if not ok:
        raise leitores.Mudou(motivo)


def conferir(url, views):
    """O yt-dlp lê por outro caminho. Se os dois concordam, o leitor está certo, e não só devolvendo algo."""
    reais = coleta.de_ytdlp(coleta.ytdlp("--no-playlist", "--skip-download", "-j", url)[0])["views"]
    exigir(reais and abs(views / reais - 1) < 0.1, f"li {views} views em {url}, mas o yt-dlp diz {reais}")


def yt_busca():
    vs = leitores.busca_youtube("futebol", coleta.SO_SHORTS[0])
    exigir(len(vs) >= 10 and any(v["idade_dias"] is not None for v in vs), f"só {len(vs)} vídeos, ou nenhum com idade")
    v = max(vs, key=lambda v: v["views"])
    conferir(f"https://www.youtube.com/shorts/{v['id']}", v["views"])


def yt_canal():
    exigir(len(leitores.canal_youtube("https://www.youtube.com/@CazeTV")) >= 10, "o canal veio quase vazio")


def yt_dono():
    exigir(leitores.dono_youtube(leitores.canal_youtube("https://www.youtube.com/@CazeTV")[0]["id"])[0].endswith("CazeTV"), "o dono do vídeo veio errado")


def tt_tag():
    vs, total = leitores.pagina_tiktok("tag/futebol")
    exigir(len(vs) >= 5 and total, f"{len(vs)} vídeos e total {total}")
    v = max(vs, key=lambda v: v["views"])
    conferir(v["url"], v["views"])


def tt_perfil():
    vs = coleta.ytdlp("--flat-playlist", "--playlist-end", "5", "-j", "https://www.tiktok.com/@cazetv")
    exigir(len(vs) == 5 and all(v.get("repost_count") is not None for v in vs), "vieram poucos vídeos, ou sem envios")


def trends():
    exigir(len(coleta.momento()) >= 3, "poucos assuntos")


def reserva_youtube():
    exigir(coleta.ytdlp("--flat-playlist", "--playlist-end", "3", "-j", "https://www.youtube.com/@CazeTV/shorts"), "sem vídeos")


def reserva_tiktok():
    exigir(len(leitores.pagina_tiktok("@cazetv")[0]) >= 5, "o perfil veio quase vazio")


# fonte: (teste, página para guardar, onde consertar)
YT, TT = "https://www.youtube.com/", "https://www.tiktok.com/embed/"
FONTES = {
    "youtube busca": (yt_busca, YT + "results?search_query=futebol&hl=pt&gl=BR&sp=EgIQCQ%3D%3D", "nucleo/leitores.py: ler_youtube, ler_cartao; filtro em coleta.py: SO_SHORTS"),
    "youtube canal": (yt_canal, YT + "@CazeTV/shorts?hl=pt&gl=BR", "nucleo/leitores.py: ler_youtube, ler_cartao"),
    "youtube dono": (yt_dono, None, "nucleo/leitores.py: dono_youtube"),
    "tiktok hashtag": (tt_tag, TT + "tag/futebol", "nucleo/leitores.py: ler_tiktok"),
    "tiktok perfil (yt-dlp)": (tt_perfil, None, "./radar saude --atualizar"),
    "google trends": (trends, "https://trends.google.com/trending/rss?geo=BR", "nucleo/coleta.py: momento"),
    "reserva youtube (yt-dlp)": (reserva_youtube, None, "./radar saude --atualizar"),
    "reserva tiktok": (reserva_tiktok, TT + "@cazetv", "nucleo/leitores.py: ler_tiktok"),
}


def examinar(nome):
    teste, url, onde = FONTES[nome]
    guardada = DIAG / f"{nome.replace(' ', '-')}.html"
    try:
        teste()
        guardada.unlink(missing_ok=True)
        return {"fonte": nome, "estado": "ok"}
    except (urllib.error.URLError, TimeoutError) as e:
        codigo = getattr(e, "code", None)
        estado = "bloqueado" if leitores.bloqueio(e) else "quebrado" if codigo else "sem rede"
        r = {"fonte": nome, "estado": estado, "motivo": str(e)}
    except Exception as e:  # um leitor quebrado pode falhar de qualquer jeito, e todos interessam aqui
        r = {"fonte": nome, "estado": "bloqueado" if leitores.bloqueio(e) else "quebrado", "motivo": f"{type(e).__name__}: {e}"[:300]}
    if r["estado"] == "quebrado":
        r["consertar_em"] = onde
        if url:
            try:
                html = leitores.abrir(url)
                DIAG.mkdir(parents=True, exist_ok=True)
                guardada.write_text(html)
                r["pagina"] = str(guardada.relative_to(RAIZ))
            except OSError as e:
                r["pagina"] = f"não abriu: {e}"
    return r


def exame():
    with ThreadPoolExecutor(8) as ex:
        return list(ex.map(examinar, FONTES))


def atualizar():
    """Traz o yt-dlp novo e desfaz se alguma fonte que funcionava parar."""
    antes = {r["fonte"] for r in exame() if r["estado"] == "ok"}
    trava, copia = RAIZ / "uv.lock", DADOS / "uv.lock.antes"
    shutil.copy(trava, copia)

    def uv(*args):
        subprocess.run(["uv", *args, "--project", str(RAIZ)], check=True, capture_output=True, timeout=300)

    try:
        uv("lock", "--upgrade-package", "yt-dlp")
        uv("sync", "--inexact")
    except subprocess.SubprocessError:  # uma troca pela metade deixaria o Radar sem abrir
        shutil.copy(copia, trava)
        raise
    depois = exame()
    piorou = sorted(antes - {r["fonte"] for r in depois if r["estado"] == "ok"})
    if piorou:
        shutil.copy(copia, trava)
        uv("sync", "--inexact")
    return {"mudou": copia.read_bytes() != trava.read_bytes(), "desfeito_porque_piorou": piorou, "fontes": exame() if piorou else depois}
