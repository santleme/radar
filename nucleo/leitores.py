"""Lê vídeos de páginas públicas pelo formato dos dados, sem depender de onde eles estão na página.

Se um site trocar o nome de um bloco ou mudar a ordem, isto continua lendo. Se trocar o formato dos dados,
`./radar saude` acusa e guarda a página em dados/diagnostico/; o conserto é aqui.
"""
import http.client, json, re, time, urllib.parse, urllib.request

NAVEGADOR = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Safari/537.36",
             "Accept-Language": "pt-BR"}
UNIDADES = {"minuto": 1 / 1440, "hora": 1 / 24, "dia": 1, "semana": 7, "mês": 30, "mes": 30, "ano": 365, "segundo": 1 / 86400}
ESCALA = {"mil": 1e3, "milhão": 1e6, "milhões": 1e6, "bilhão": 1e9, "bilhões": 1e9}


class Mudou(RuntimeError):
    """A página abriu, mas não tem mais os dados que sabemos ler."""


def bloqueio(e):
    """O site pediu para parar? O yt-dlp só conta isso no texto do erro."""
    return getattr(e, "code", None) in (403, 429) or bool(re.search(r"\bbot\b|HTTP Error (403|429)", str(e)))


def bytes_de(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=NAVEGADOR), timeout=20) as r:
            return r.read()
    except http.client.HTTPException as e:  # resposta cortada no meio também é falha de rede
        raise ConnectionError(f"{type(e).__name__}: {e}") from e


def abrir(url):
    return bytes_de(url).decode("utf-8", "replace")


def objetos(html):
    """Todos os objetos JSON embutidos nos <script> da página, em ordem."""
    leitor, achou = json.JSONDecoder(), False
    for corpo in re.findall(r"<script[^>]*>(.*?)</script>", html, re.S):
        inicio = re.match(r"\s*(?:(?:var|let|const)\s+)?(?:[\w.$\[\]\"']+\s*=\s*)?(?=[{\[])", corpo)
        if not inicio:
            continue
        try:
            pilha = [leitor.raw_decode(corpo, inicio.end())[0]]
        except ValueError:
            continue
        while pilha:
            o = pilha.pop()
            if isinstance(o, dict):
                achou = True
                yield o
                pilha.extend(reversed(list(o.values())))
            elif isinstance(o, list):
                pilha.extend(reversed(o))
    if not achou:
        raise Mudou("a página não traz mais dados em JSON, ou pediu verificação")


def campo(o, padrao, tipo=(str, int)):
    return next((v for k, v in o.items() if re.fullmatch(padrao, k, re.I) and isinstance(v, tipo) and v != ""), None)


# ---------- YouTube ----------
def ler_cartao(texto):
    """'Título, 5,9 milhões de visualizações, há 2 dias - ver o Shorts' vira título, views e idade em dias."""
    m = re.search(r"^(.*), ([\d.,]+)(?:\s(mil|milhão|milhões|bilhão|bilhões))?(?: de)? visualizaç(?:ão|ões)(?:, há (\d+) (\w+))?", texto, re.S)
    if not m:
        return None
    titulo, numero, escala, qtd, unidade = m.groups()
    views = int(float(numero.replace(".", "").replace(",", ".")) * ESCALA.get(escala, 1))
    base = next((d for u, d in UNIDADES.items() if (unidade or "").startswith(u)), None)
    return {"titulo": titulo.strip(), "views": views, "idade_dias": int(qtd) * base if base else None}


def ler_youtube(html):
    """Qualquer objeto com um texto 'título, N visualizações' e um videoId dentro dele é um cartão de Shorts."""
    achados = {}
    for o in objetos(html):
        lido = next((c for c in (ler_cartao(v) for v in o.values() if isinstance(v, str) and "visualizaç" in v) if c), None)
        id = lido and re.search(r'"videoId": "([\w-]{11})"', json.dumps(o))
        if id:
            achados.setdefault(id[1], {"id": id[1], **lido})
    return list(achados.values())


def pagina_youtube(url):
    return ler_youtube(abrir(url))


def busca_youtube(termo, filtro, pais="BR"):
    return pagina_youtube("https://www.youtube.com/results?" + urllib.parse.urlencode(
        {"search_query": termo, "hl": "pt", "gl": pais, "sp": filtro}))


def canal_youtube(url, pais="BR"):
    return pagina_youtube(f"{url}/shorts?hl=pt&gl={pais}")


def dono_youtube(id):
    d = json.loads(abrir("https://www.youtube.com/oembed?" + urllib.parse.urlencode(
        {"url": f"https://www.youtube.com/watch?v={id}", "format": "json"})))
    return d["author_url"], d["title"]


# ---------- TikTok ----------
def ler_tiktok(html):
    """Um vídeo é um objeto com ID de 17 a 20 dígitos, contagem de plays e autor. Devolve também o total da hashtag.

    Os 32 bits altos do ID são a data de publicação.
    """
    achados, total = {}, 0
    for o in objetos(html):
        id, plays = str(campo(o, r"(video|item|aweme)?_?id") or ""), campo(o, r"(play|view)_?count")
        if plays is None:
            plays = next((campo(s, r"(play|view)_?count") for k, s in o.items() if re.search("stat", k, re.I) and isinstance(s, dict)), None)
        if re.fullmatch(r"\d{17,20}", id) and plays:
            autor = campo(o, r"(author)?_?unique_?id") or next(
                (campo(a, r"unique_?id") for k, a in o.items() if re.search("author", k, re.I) and isinstance(a, dict)), None)
            if autor:
                achados.setdefault(id, {"id": id, "rede": "tiktok", "titulo": campo(o, "desc|description|title|caption") or "", "views": int(plays),
                                        "capa": campo(o, r"(origin_?)?cover(_?url)?", str),
                                        "canal": autor, "idade_dias": (time.time() - (int(id) >> 32)) / 86400,
                                        "url": f"https://www.tiktok.com/@{autor}/video/{id}"})
        elif plays and campo(o, r"video_?count"):
            total = max(total, int(plays))
    return list(achados.values()), total


def pagina_tiktok(alvo):
    """alvo = 'tag/receita' ou '@perfil'."""
    return ler_tiktok(abrir("https://www.tiktok.com/embed/" + urllib.parse.quote(alvo, safe="@/")))
