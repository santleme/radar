"""Transforma um roteiro em vídeos prontos: ffmpeg corta as cenas, o hypit desenha o texto. Tudo local.

O formato do roteiro está em skills/radar/SKILL.md.
"""
import hashlib, json, re, subprocess, unicodedata
from concurrent.futures import ThreadPoolExecutor
from xml.sax.saxutils import escape

from .base import DADOS, PRODUCOES, RAIZ, gravar, hypit, ler

L, A, FPS = 1080, 1920, 30
MOTOR = 4  # aumente quando o desenho mudar, para refazer os vídeos já prontos
# Áreas livres dos botões do TikTok, Reels e Shorts: (topo, base) em pixels.
AREAS = {"titulo": (170, 560), "texto": (1130, 1480)}
LARGURA_TEXTO = 860


class Erro(RuntimeError):
    pass


# ---------- texto ----------
def largura(linha):
    """Largura aproximada em 'letras'; emoji ocupa duas."""
    return sum(0 if unicodedata.combining(c) or c in "\u200d\ufe0f" else 2 if ord(c) > 0x2600 else 1 for c in linha)


def quebrar(texto, alvo=20):
    """Linhas equilibradas. '\\n' no texto força a quebra."""
    if "\n" in texto:
        return [l.strip() for l in texto.split("\n") if l.strip()]
    palavras = texto.split()
    n = max(1, -(-largura(texto) // alvo))
    while True:
        limite = max(largura(texto) / n, max(map(largura, palavras)))
        linhas, atual = [], ""
        for p in palavras:
            junto = f"{atual} {p}".strip()
            if atual and largura(junto) > limite * 1.15:
                linhas.append(atual)
                atual = p
            else:
                atual = junto
        linhas.append(atual)
        if max(map(largura, linhas)) <= alvo + 4 or n >= len(palavras):
            return linhas
        n += 1


def tamanho(linhas, altura):
    por_largura = LARGURA_TEXTO / (0.6 * max(map(largura, linhas)))
    por_altura = altura / (1.4 * len(linhas)) - 2
    return int(min(88, por_largura, por_altura))


# ---------- conferência ----------
def sonda(arquivo):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                        "-of", "json", str(arquivo)], capture_output=True, text=True)
    if r.returncode:
        raise Erro(f"não consegui ler {arquivo}: {r.stderr.strip()[-200:]}")
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    return {"dur": float(d["format"].get("duration", 0)), "l": v.get("width"), "a": v.get("height"),
            "audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def planejar(pasta, versao):
    """Valida o roteiro e devolve cenas em quadros e textos posicionados."""
    cenas, textos, inicio = [], [], 0
    if not versao.get("cenas"):
        raise Erro("a versão não tem cenas")
    for i, c in enumerate(versao["cenas"], 1):
        arq = (pasta / c["video"]).resolve()
        if not arq.exists():
            raise Erro(f"cena {i}: {c['video']} não existe")
        info = sonda(arq)
        de, ate = c.get("de", 0), c.get("ate", info["dur"])
        if not 0 <= de < ate <= info["dur"] + 0.05:
            raise Erro(f"cena {i}: trecho {de} a {ate} fora do vídeo, que tem {info['dur']:.2f} s")
        q = min(round((ate - de) * FPS), int((info["dur"] - de) * FPS))
        cenas.append({**c, "arq": arq, "de": de, "quadros": q, "inicio": inicio, "audio": info["audio"], "tamanho": f"{info['l']}x{info['a']}"})
        if c.get("texto"):
            textos.append({"area": "texto", "texto": c["texto"], "inicio": inicio, "quadros": q})
        inicio += q
    total = inicio
    if versao.get("titulo") and versao.get("topo"):
        raise Erro("use titulo ou topo, não os dois: ocupam o mesmo lugar")
    if versao.get("titulo"):
        fim = min(total, round(versao.get("titulo_ate", total / FPS) * FPS))
        textos.insert(0, {"area": "titulo", "texto": versao["titulo"], "inicio": 0, "quadros": fim})
    for t in textos:
        topo, base = AREAS[t["area"]]
        t["linhas"] = quebrar(t["texto"], 26 if t["area"] == "titulo" else 20)
        t["tamanho"] = tamanho(t["linhas"], base - topo)
        if t["tamanho"] < 48:
            raise Erro(f"texto longo demais para ler no celular: {t['texto']!r}")
    return {"cenas": cenas, "textos": textos, "total": total}


def fatos(plano):
    """O que a pessoa vai ver, em números, para o agente julgar."""
    return {"duracao": round(plano["total"] / FPS, 2), "cenas": [{"entra": round(c["inicio"] / FPS, 2), "video": c["arq"].name, "tamanho_original": c["tamanho"], "tem_audio": c["audio"]} for c in plano["cenas"]],
            "textos": [{"linhas": t["linhas"], "entra": round(t["inicio"] / FPS, 2), "segundos": round(t["quadros"] / FPS, 2),
                        "letras_por_segundo": round(largura(t["texto"]) / (t["quadros"] / FPS), 1)} for t in plano["textos"]]}


# ---------- montagem ----------
def cortar(plano, pasta, versao, saida):
    """Junta as cenas em um arquivo 1080x1920, com silêncio onde não há áudio."""
    entradas, filtros, pares = [], [], ""
    for i, c in enumerate(plano["cenas"]):
        seg = c["quadros"] / FPS
        entradas += ["-ss", str(c["de"]), "-t", f"{seg + 0.2:.3f}", "-i", str(c["arq"])]
        cor = ",hue=s=0,eq=contrast=1.12" if c.get("pb") else ""
        filtros.append(f"[{i}:v]fps={FPS},scale={L}:{A}:force_original_aspect_ratio=increase:flags=lanczos,crop={L}:{A},"
                       f"unsharp=5:5:0.5{cor},setsar=1,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={c['quadros']},"
                       f"setpts=PTS-STARTPTS,format=yuv420p[v{i}]")
        fonte = f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad" if c["audio"] else "anullsrc=r=48000:cl=stereo"
        filtros.append(f"{fonte},atrim=0:{seg:.5f},asetpts=PTS-STARTPTS[a{i}]")
        pares += f"[v{i}][a{i}]"
    n, seg = len(plano["cenas"]), plano["total"] / FPS
    filtros.append(f"{pares}concat=n={n}:v=1:a=1[v][a]")
    audio = "[a]"
    if versao.get("som"):
        som = (pasta / versao["som"]).resolve()
        if not som.exists():
            raise Erro(f"som {versao['som']} não existe")
        entradas += ["-stream_loop", "-1", "-i", str(som)]
        filtros.append(f"[a][{n}:a]amix=inputs=2:duration=first:normalize=0,afade=t=out:st={max(0, seg - 0.4):.3f}:d=0.4[m]")
        audio = "[m]"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", ";".join(filtros), "-map", "[v]", "-map", audio,
                        "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", "-t", f"{seg:.5f}", str(saida)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise Erro(f"ffmpeg: {r.stderr.strip()[-400:]}")


def documento(plano, topo=None):
    """Escreve o SVML. Uma linha por parágrafo: a quebra automática do hypit 0.3.8 corta palavras."""
    janelas, clipes, movimentos, estilos, fluxos, trilhas, folha = [], [], [], [], [], [], []
    for i, c in enumerate(plano["cenas"]):
        janelas.append(f'<time:Window id="c{i}" from="start+{c["inicio"]}f" for="{c["quadros"]}f"/>')
        move = ""
        if c.get("zoom"):
            movimentos.append(f'<visual:Motion id="zoom{i}"><visual:Pose at="start" scale="1"/><visual:Pose at="end" scale="1.12"/></visual:Motion>')
            move = f" motion={{zoom{i}}}"
        clipes.append(f'<visual:Clip id="cena{i}" media={{corpo.media}} during={{tempo.c{i}}} frame={{tela}} z="10" fit="cover"{move}>'
                      f'<visual:Map target-at="start" source-at="{c["inicio"]}f" rate="1"/></visual:Clip>')
    if topo:
        arq, info = topo
        alt = min(520, round(LARGURA_TEXTO * info["a"] / info["l"]))
        clipes.append(f'<visual:Clip id="prova" image={{prova-img}} extent={{prova-ext}} during={{tempo.window}} frame={{prova-area}} z="20" fit="contain"/>')
        extras = (f'<media:Image id="prova-img" src="./{arq}"/><space:Extent id="prova-ext" width="{info["l"]}" height="{info["a"]}"/>'
                  f'<space:Frame id="prova-area" within={{canvas.bounds}} left="8%" top="{170 / A:.4%}" right="92%" bottom="{(170 + alt) / A:.4%}"/>')
    else:
        extras = ""
    for i, t in enumerate(plano["textos"]):
        topo_px, base_px = AREAS[t["area"]]
        janelas.append(f'<time:Window id="t{i}" from="start+{t["inicio"]}f" for="{t["quadros"]}f"/>')
        titulo = t["area"] == "titulo"
        caixa, letra = ("#FFFFFF", "#111111") if titulo else ("#111111", "#FFFFFF")
        folha.append(f'  text.t{i} {{ size: {t["tamanho"]}; weight: 800; line-height: 1.4; }}')
        estilos.append(f'<space:Frame id="area{i}" within={{canvas.bounds}} left="5%" top="{topo_px / A:.4%}" right="95%" bottom="{base_px / A:.4%}"/>'
                       f'<typo:Style id="estilo{i}" recipe={{look.text.t{i}}} font={{fonte}}>'
                       f'<typo:Box target="line" continuity="joined" color="{caixa}" padding="2 28 2 28" radius="20"/><typo:Fill color="{letra}"/></typo:Style>')
        # O que está no quadro 0 já nasce pronto; o resto entra com um salto curto.
        move = "" if t["inicio"] == 0 else " motion={salto}"
        ps = "".join(f'<typo:P><typo:Span id="t{i}l{j}">{escape(l)}</typo:Span></typo:P>' for j, l in enumerate(t["linhas"]))
        fluxos.append(f'<typo:Flow id="texto{i}" timeline={{tempo.timeline}} within={{area{i}}} z="30" align="center" '
                      f'block-align="{"start" if titulo else "center"}" wrap="none" style={{estilo{i}}} during={{tempo.t{i}}}{move}>{ps}</typo:Flow>')
        trilhas.append(f"<film:Track source={{texto{i}.visual}}/>")
    nl = "\n  "
    svml = f'''<?svml using="@hypit/markup@1"?>
<svml>
  <import as="audio" from="@hypit/audio-track@1"/>
  <import as="visual" from="@hypit/visual-track@1"/>
  <import as="mediaop" from="@hypit/media-operations@1"/>
  <import as="media" from="@hypit/media@1"/>
  <import as="time" from="@hypit/timeline-author@1"/>
  <import as="space" from="@hypit/spatial@1"/>
  <import as="fonts" from="@hypit/fontsource@1"/>
  <import as="typo" from="@hypit/text-fine@1"/>
  <import as="film" from="@hypit/film@1"/>
  <import as="html" from="@hypit/html-video@1"/>
  <import as="look" source="./look.svs"/>
  <media:Video id="arquivo" src="./corpo.mp4"/>
  <space:Canvas id="canvas" width="{L}" height="{A}"/>
  <time:Clock id="clock" frame-rate="{FPS}"/>
  <space:Frame id="tela" within={{canvas.bounds}} left="0%" top="0%" right="100%" bottom="100%"/>
  {extras}
  <mediaop:Normalize id="corpo" source={{arquivo}} clock={{clock}} video="primary-moving" audio="default" span-authority="video"/>
  <time:Timeline id="tempo" clock={{clock}} end="{plano["total"]}f">
    {nl.join(janelas)}
  </time:Timeline>
  <fonts:Face id="fonte" package="@fontsource-variable/inter" weight="800" style="normal"/>
  <typo:Motion id="salto"><typo:ItemKeyframe at="0" scale="0.86" opacity="0"/><typo:ItemKeyframe at="4" scale="1.04" opacity="1"/><typo:ItemKeyframe at="7" scale="1"/></typo:Motion>
  {nl.join(movimentos)}
  <audio:Track id="som" timeline={{tempo.timeline}}><audio:Clip id="audio" source={{corpo.media}} during={{tempo.window}}/></audio:Track>
  <visual:Track id="imagem" timeline={{tempo.timeline}}>
  {nl.join(clipes)}
  </visual:Track>
  {nl.join(estilos)}
  {nl.join(fluxos)}
  <film:Film id="main" canvas={{canvas.canvas}} timeline={{tempo.timeline}} appearance={{look.film.main}}>
    <film:Track source={{imagem.visual}}/><film:Track source={{som.audio}}/>{"".join(trilhas)}
  </film:Film>
  <html:Video id="final" composition={{main.composition}} timeline={{tempo.timeline}}/>
</svml>
'''
    svs = '<?svml using="@hypit/recipe@1"?>\n<sheet version="1">\n' + "\n".join(folha) + '\n  film.main { background: #000000; }\n</sheet>\n'
    return svml, svs


# Só este perfil é usado, e ele não tem nenhum serviço de fora.
PERFIL = ("--runtime", RAIZ / "hypit.runtime.json")
RUN = '''<?svml using="@hypit/markup/run@1"?>
<svrun version="1"><author source="./video.svml"/><target output="final.video"/></svrun>
'''


def digital(pasta, versao, plano):
    """Muda quando o roteiro, um arquivo usado ou o desenho muda."""
    arqs = [c["arq"] for c in plano["cenas"]] + [(pasta / versao[k]).resolve() for k in ("topo", "som", "svml", "svs") if versao.get(k)]
    marca = [MOTOR, versao, [(str(a), a.stat().st_size, a.stat().st_mtime_ns) for a in arqs if a.exists()]]
    return hashlib.sha256(json.dumps(marca, sort_keys=True).encode()).hexdigest()[:16]


def escrever(pasta, nome, versao, plano):
    """Grava o documento que o hypit desenha: o nosso padrão, ou o que o agente escreveu."""
    trab, topo = pasta / ".trabalho" / nome, None
    trab.mkdir(parents=True, exist_ok=True)
    if versao.get("topo"):
        origem = (pasta / versao["topo"]).resolve()
        if not origem.exists():
            raise Erro(f"topo {versao['topo']} não existe")
        copia = trab / f"prova{origem.suffix.lower()}"
        copia.write_bytes(origem.read_bytes())
        topo = (copia.name, sonda(copia))
    svml, svs = documento(plano, topo)
    for campo, arquivo, padrao in (("svml", "video.svml", svml), ("svs", "look.svs", svs)):
        proprio = versao.get(campo) and pasta / versao[campo]
        if proprio and not proprio.exists():
            raise Erro(f"{campo} {versao[campo]} não existe")
        (trab / arquivo).write_text(proprio.read_text() if proprio else padrao)
    (trab / "video.svrun").write_text(RUN)
    return trab


def renderizar(pasta, nome, versao, anterior):
    plano = planejar(pasta, versao)
    marca, final = digital(pasta, versao, plano), pasta / f"{nome}.mp4"
    if anterior.get("marca") == marca and final.exists():
        return {**anterior, "refeito": False}
    trab = escrever(pasta, nome, versao, plano)
    cortar(plano, pasta, versao, trab / "corpo.mp4")
    run = trab / "video.svrun"
    plan = hypit("plan", run, *PERFIL)
    pedidos = [re.search(rf"^\s*{r}\s+(\d+)", plan, re.M) for r in ("Requests", "Local requests")]
    if not all(pedidos) or pedidos[0][1] != pedidos[1][1]:
        raise Erro("o hypit pediu um serviço externo; nada foi enviado")
    build = re.search(r"bld_\w+", hypit("build", run, "--title", f"{pasta.name}-{nome}", "--follow", *PERFIL, timeout=900))
    if not build:
        raise Erro("o hypit não devolveu o número do render")
    novo = trab / "final.mp4"
    novo.unlink(missing_ok=True)
    hypit("get", build[0], "--output", "final.video", "--to", novo)
    feito = sonda(novo)
    if (feito["l"], feito["a"]) != (L, A) or abs(feito["dur"] - plano["total"] / FPS) > 0.1:
        raise Erro(f"o arquivo saiu {feito['l']}x{feito['a']} com {feito['dur']:.2f} s, diferente do roteiro")
    folha = pasta / f"{nome}.jpg"
    folha.unlink(missing_ok=True)
    hypit("media", "tile", novo, "--start", 0, "--end", feito["dur"], "--every", max(0.5, round(feito["dur"] / 12, 2)), "--columns", 6, "--to", folha)
    novo.replace(final)
    return {"marca": marca, "arquivo": str(final.relative_to(RAIZ)), "quadros": str(folha.relative_to(RAIZ)),
            **fatos(plano), "refeito": True}


def olhar(videos, por_pagina=6, quadros=6):
    """Uma linha por vídeo, várias linhas por imagem: dá para conhecer uma pasta inteira de uma vez."""
    saida, tiras, destino = [], [], DADOS / "ver"
    destino.mkdir(parents=True, exist_ok=True)

    def tira(item):
        n, nome = item
        try:
            info, arq = sonda(nome), destino / f"tira-{n}.png"
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(nome), "-vf",
                                f"fps={quadros / max(info['dur'], 0.1):.5f},scale=230:408:force_original_aspect_ratio=decrease,pad=230:408:(ow-iw)/2:(oh-ih)/2,"
                                f"tpad=stop_mode=clone:stop=-1,trim=end_frame={quadros},tile={quadros}x1,drawtext=text='{n}':x=8:y=8:fontsize=40:fontcolor=yellow:box=1:boxcolor=black",
                                "-frames:v", "1", str(arq)], capture_output=True, text=True, timeout=60)
            if r.returncode:
                raise Erro(r.stderr.strip()[-200:])
            return {"n": n, "video": str(nome), "duracao": round(info["dur"], 2), "tamanho": f"{info['l']}x{info['a']}", "tem_audio": info["audio"]}, arq
        except (Erro, subprocess.SubprocessError) as e:
            return {"n": n, "video": str(nome), "erro": str(e)}, None

    with ThreadPoolExecutor(4) as ex:
        for fato, arq in ex.map(tira, enumerate(videos, 1)):
            saida.append(fato)
            tiras += [arq] if arq else []
    imagens = []
    for p in range(0, len(tiras), por_pagina):
        parte, imagem = tiras[p:p + por_pagina], destino / f"{hashlib.sha256(str(videos).encode()).hexdigest()[:8]}-{p // por_pagina + 1}.jpg"
        entradas = [x for t in parte for x in ("-i", str(t))]
        junta = ["-filter_complex", f"vstack=inputs={len(parte)}"] if len(parte) > 1 else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, *junta, "-frames:v", "1", "-q:v", "3", str(imagem)], check=True, timeout=60)
        imagens.append(str(imagem))
    for t in tiras:
        t.unlink()
    return {"ver": imagens, "videos": saida}


def ampliar(video, de, ate, cada):
    """Os quadros de um trecho, com o tempo marcado em cada um."""
    info, imagem = sonda(video), DADOS / "ver" / f"{video.parent.name}-{video.stem}-{de}-{ate}.jpg"
    ate = min(ate or info["dur"], info["dur"])
    imagem.parent.mkdir(parents=True, exist_ok=True)
    imagem.unlink(missing_ok=True)
    hypit("media", "tile", video, "--start", de, "--end", ate, "--every", cada or max(0.1, round((ate - de) / 18, 2)), "--columns", 6, "--to", imagem)
    return {"ver": [str(imagem)], "duracao": round(info["dur"], 2)}


def criar(nome, so_plano=False):
    pasta = PRODUCOES / nome
    if not (pasta / "roteiro.json").exists():
        raise Erro(f"falta {pasta.relative_to(RAIZ)}/roteiro.json")
    roteiro = json.loads((pasta / "roteiro.json").read_text())
    feitos = ler(pasta / "saida.json", {})

    def uma(item):
        letra, versao = item
        try:
            if so_plano:
                p = planejar(pasta, versao)
                return letra, {**fatos(p), "documento": str((escrever(pasta, letra, versao, p) / "video.svml").relative_to(RAIZ))}
            return letra, renderizar(pasta, letra, versao, feitos.get(letra, {}))
        except (RuntimeError, subprocess.SubprocessError, KeyError) as e:
            return letra, {"erro": str(e) or repr(e)}

    with ThreadPoolExecutor(3) as ex:
        saida = dict(ex.map(uma, roteiro["versoes"].items()))
    if not so_plano:
        gravar(pasta / "saida.json", {k: {c: x for c, x in v.items() if c != "refeito"} for k, v in saida.items() if "erro" not in v})
    return saida
