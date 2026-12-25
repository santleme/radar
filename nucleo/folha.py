"""Mostra muitas aberturas de uma vez e mede o que o agente viu nelas, sem lhe contar antes quem venceu."""
import json, random, subprocess, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import desmonte, estudio, leitores, memoria
from .base import DADOS, DIA, EXPERIMENTOS, FALHAS, batizar, gravar, gravar_bytes, ler

PENDENTES, CAPAS = DADOS / "folhas", DADOS / "capas"
COLUNAS, LINHAS, LARG, ALT = 6, 3, 300, 533


def baixar_capa(id, capa, url):
    """A capa costuma trazer o texto da abertura, então dá para ler o hook sem baixar o vídeo."""
    destino = CAPAS / f"{id.replace(':', '_')}.jpg"
    if destino.exists():
        return destino
    rede, _, codigo = id.partition(":")
    if rede == "youtube":
        fontes = [lambda n=n: f"https://i.ytimg.com/vi/{codigo}/{n}.jpg" for n in ("oar2", "oardefault", "hqdefault")]
    else:  # o endereço da capa do TikTok vence; o oembed dá um novo
        fontes = [lambda: capa, lambda: json.loads(leitores.abrir("https://www.tiktok.com/oembed?url=" + urllib.parse.quote(url, safe="")))["thumbnail_url"]]
    for fonte in fontes:
        try:
            gravar_bytes(destino, leitores.bytes_de(fonte()))
            return destino
        except (*FALHAS, AttributeError):  # AttributeError: capa nula
            continue
    return None


def montar(capas, destino):
    """capas = [(numero, arquivo)]. Uma imagem por página, número embaixo de cada quadro."""
    entradas, filtros = [], []
    for i, (n, arquivo) in enumerate(capas):
        entradas += ["-i", str(arquivo)]
        filtros.append(f"[{i}:v]scale={LARG}:{ALT}:force_original_aspect_ratio=decrease,pad={LARG}:{ALT + 34}:(ow-iw)/2:({ALT}-ih)/2:black,setsar=1,format=rgb24,"
                       f"drawtext=text='{n}':x=(w-tw)/2:y={ALT + 4}:fontsize=28:fontcolor=yellow[c{i}]")
    if len(capas) > 1:
        lugar = "|".join(f"{(i % COLUNAS) * LARG}_{(i // COLUNAS) * (ALT + 34)}" for i in range(len(capas)))
        filtros.append("".join(f"[c{i}]" for i in range(len(capas))) + f"xstack=inputs={len(capas)}:layout={lugar}:fill=black[s]")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", ";".join(filtros), "-map", "[s]" if len(capas) > 1 else "[c0]",
                        "-frames:v", "1", "-q:v", "3", str(destino)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(f"ffmpeg: {r.stderr.strip()[-300:]}")


def assistir(ids, urls):
    """O vídeo inteiro no lugar da capa: quadros e falas. Comentários e replay ficam de fora porque entregariam o resultado."""
    def um(id):
        try:
            _, mp4, dur, partes, _ = desmonte.preparar(urls[id], id)
            return id, (mp4, {"duracao": round(dur, 1), "falas": " / ".join(p["text"] for p in partes)[:900]})
        except FALHAS:
            return id, None

    with ThreadPoolExecutor(3) as ex:  # a transcrição já usa vários núcleos
        return {i: r for i, r in ex.map(um, ids) if r}


def abrir(pergunta, sql, inteiro=False):
    """A consulta devolve id e, se for comparação, grupo. O grupo fica escondido até as notas chegarem."""
    linhas = memoria.consultar(sql)
    if not linhas or "id" not in linhas[0]:
        raise RuntimeError("a consulta precisa devolver a coluna id, com ao menos um vídeo")
    db = memoria.banco()
    dados = {l[0]: l[1:] for l in db.execute("select id, capa, url, autor, titulo from video")}
    unicos = {l["id"]: l.get("grupo") for l in linhas if l["id"] in dados}
    if inteiro:
        vistas = assistir(unicos, {i: dados[i][1] for i in unicos})
    else:
        with ThreadPoolExecutor(8) as ex:
            vistas = dict(zip(unicos, ex.map(lambda i: baixar_capa(i, *dados[i][:2]), unicos)))
    ordem = [i for i in unicos if vistas.get(i)]
    if not ordem:
        raise RuntimeError("nenhum vídeo pôde ser aberto; rode saude")
    cega = any(unicos.values())
    if cega:
        random.shuffle(ordem)
    nome = batizar(PENDENTES, pergunta)
    PENDENTES.mkdir(parents=True, exist_ok=True)
    numerados = list(enumerate(ordem, 1))
    imagens = []
    if inteiro:
        imagens = [Path(i) for i in estudio.olhar([vistas[i][0] for i in ordem], quadros=8)["ver"]]
    for p in range(0, 0 if inteiro else len(numerados), COLUNAS * LINHAS):
        imagens.append(PENDENTES / f"{nome}-{p // (COLUNAS * LINHAS) + 1}.jpg")
        montar([(n, vistas[i]) for n, i in numerados[p:p + COLUNAS * LINHAS]], imagens[-1])
    fatos = {i: {"id": i, "rede": i.partition(":")[0], "canal": dados[i][2], "url": dados[i][1], "titulo": dados[i][3],
                 **dict.fromkeys(("views", "vezes", "canal_n", "idade_dias", "ordem"))} for i in ordem}  # o Instagram não mostra números
    fatos.update((v["id"], v) for v in memoria.tabela_videos(db))
    vistos = {l[0] for l in db.execute("select video from mostrado where em>?", (time.time() - DIA,))}
    gravar(PENDENTES / f"{nome}.json", {"pergunta": pergunta, "sql": sql, "em": time.strftime("%Y-%m-%d %H:%M"), "inteiro": inteiro, "videos": [
        {"n": n, "grupo": unicos[i], "ja_visto": i in vistos, **{c: fatos[i][c] for c in ("id", "rede", "canal", "url", "titulo", "views", "vezes", "canal_n", "idade_dias", "ordem")}}
        for n, i in numerados]})
    visivel = ["titulo"] if cega else ["titulo", "id", "canal", "views", "vezes"]
    return {"folha": nome, "cega": cega, "ver": list(map(str, imagens)), "nao_abriram": len(unicos) - len(ordem),
            "ja_vistos_nao_contam_na_pontaria": sum(i in vistos for i in ordem),
            "depois": f"""radar anotar {nome} '{{"1": {{"campo que você inventar": true{', "palpite": "' + '|'.join(sorted({g for g in unicos.values() if g})) + '"' if cega else ''}}}, ...}}' --modelo <o seu>""",
            "videos": [{"n": n, **{c: fatos[i][c] for c in visivel}, **(vistas[i][1] if inteiro else {})} for n, i in numerados]}


def pontuar(videos):
    """Acertos do campo 'palpite' (o grupo previsto) contra o que o acaso acertaria com os mesmos palpites.

    Vídeo cujos números já tinham aparecido em sql ou dissect no último dia não conta."""
    com = [v for v in videos if v.get("grupo") and "palpite" in v.get("notas", {}) and not v.get("ja_visto")]
    if not com:
        return None
    grupos, palpites = [v["grupo"] for v in com], [v["notas"]["palpite"] for v in com]
    acaso = sum(grupos.count(g) * palpites.count(g) for g in set(grupos)) / len(com)
    return {"acertos": sum(g == p for g, p in zip(grupos, palpites)), "de": len(com), "acaso": round(acaso, 1)}


def anotar(nome, notas=None, conclusao=None, modelo=None):
    """notas = {"1": {"campo": valor}}. Os campos são do agente. A primeira nota revela os grupos."""
    pronta, pendente = EXPERIMENTOS / f"{nome}.json", PENDENTES / f"{nome}.json"
    folha = ler(pronta, None) or ler(pendente, None)
    if not folha:
        raise RuntimeError(f"não conheço a folha {nome!r}")
    revelada = pronta.exists()
    if not notas and not revelada:
        raise RuntimeError("anote a folha antes: sem notas ela não pode ser revelada nem concluída")
    if notas:
        numeros = {str(v["n"]) for v in folha["videos"]}
        if set(notas) - numeros:
            raise RuntimeError(f"números que não estão na folha: {sorted(set(notas) - numeros)}")
        cega = any(v["grupo"] for v in folha["videos"])
        faltam = numeros - set(notas)
        if cega and not revelada and faltam:
            raise RuntimeError(f"anote todos antes de revelar; faltam {sorted(map(int, faltam))}")
        for v in folha["videos"]:
            novas = notas.get(str(v["n"]), {})
            v["notas"] = {**v.get("notas", {}), **novas}
            if cega and revelada and "palpite" in novas:
                raise RuntimeError("palpite depois de revelar não conta; abra outra folha")
            if cega and revelada and novas:  # visto depois do resultado: vale como pista, não como teste
                folha["campos_apos_revelar"] = sorted(set(folha.get("campos_apos_revelar", [])) | set(novas))
        if not revelada:
            folha.update(modelo=modelo, pontaria=pontuar(folha["videos"]))
    if conclusao:
        folha["conclusao"] = conclusao
    gravar(pronta, folha)
    pendente.unlink(missing_ok=True)
    return {"folha": nome, "pontaria": folha.get("pontaria"), "campos_apos_revelar": folha.get("campos_apos_revelar", []), "conclusao": folha.get("conclusao"),
            "videos": [{c: v[c] for c in ("n", "grupo", "id", "canal", "views", "vezes", "canal_n")} for v in folha["videos"]]}
