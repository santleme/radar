"""Mostra muitas aberturas de uma vez e mede o que o agente viu nelas, sem lhe contar antes quem venceu."""
import json, random, re, subprocess, time, urllib.parse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import leitores, memoria
from .base import DADOS, DIA, EXPERIMENTOS, gravar, ler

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
            dados = leitores.bytes_de(fonte())
            CAPAS.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(dados)
            return destino
        except (OSError, ValueError, KeyError, AttributeError):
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


def abrir(pergunta, sql):
    """A consulta devolve id e, se for comparação, grupo. O grupo fica escondido até as notas chegarem."""
    linhas = memoria.consultar(sql)
    if not linhas or "id" not in linhas[0]:
        raise RuntimeError("a consulta precisa devolver a coluna id, com ao menos um vídeo")
    db = memoria.banco()
    dados = {l[0]: l[1:] for l in db.execute("select id, capa, url, autor, titulo from video")}
    unicos = {l["id"]: l.get("grupo") for l in linhas if l["id"] in dados}
    with ThreadPoolExecutor(8) as ex:
        capas = dict(zip(unicos, ex.map(lambda i: baixar_capa(i, *dados[i][:2]), unicos)))
    ordem = [i for i in unicos if capas[i]]
    if not ordem:
        raise RuntimeError("nenhuma capa pôde ser baixada; rode saude")
    cega = any(unicos.values())
    if cega:
        random.shuffle(ordem)
    nome = time.strftime("%m%d-%H%M%S-") + re.sub(r"\W+", "-", pergunta.lower())[:40].strip("-")
    PENDENTES.mkdir(parents=True, exist_ok=True)
    numerados = list(enumerate(ordem, 1))
    imagens = []
    for p in range(0, len(numerados), COLUNAS * LINHAS):
        imagens.append(PENDENTES / f"{nome}-{p // (COLUNAS * LINHAS) + 1}.jpg")
        montar([(n, capas[i]) for n, i in numerados[p:p + COLUNAS * LINHAS]], imagens[-1])
    fatos = {v["id"]: v for v in memoria.tabela_videos(db)}
    vistos = {l[0] for l in db.execute("select video from mostrado where em>?", (time.time() - DIA,))}
    gravar(PENDENTES / f"{nome}.json", {"pergunta": pergunta, "sql": sql, "em": time.strftime("%Y-%m-%d %H:%M"), "videos": [
        {"n": n, "grupo": unicos[i], "ja_visto": i in vistos, **{c: fatos[i][c] for c in ("id", "rede", "canal", "url", "titulo", "views", "vezes", "canal_n", "idade_dias", "ordem")}}
        for n, i in numerados]})
    visivel = ["titulo"] if cega else ["titulo", "id", "canal", "views", "vezes"]
    return {"folha": nome, "cega": cega, "ver": list(map(str, imagens)), "sem_capa": len(unicos) - len(ordem),
            "ja_vistos_nao_contam_na_pontaria": sum(i in vistos for i in ordem),
            "depois": f"""radar anotar {nome} '{{"1": {{"campo que você inventar": true{', "palpite": "' + '|'.join(sorted({g for g in unicos.values() if g})) + '"' if cega else ''}}}, ...}}' --modelo <o seu>""",
            "videos": [{"n": n, **{c: fatos[i][c] for c in visivel}} for n, i in numerados]}


def contrastar(videos):
    """Conta cada valor anotado por grupo, e em quantos canais ele pende para cada lado. Só contagem."""
    grupos = sorted({v["grupo"] for v in videos if v.get("grupo")})
    total = {g: sum(v["grupo"] == g for v in videos) for g in grupos}
    valores = defaultdict(list)
    for v in videos:
        for campo, valor in v.get("notas", {}).items():
            valores[(campo, json.dumps(valor, ensure_ascii=False))].append(v)
    saida = []
    for (campo, valor), com in valores.items():
        if len(com) < 2:
            continue
        linha = {"campo": campo, "valor": json.loads(valor), **{g: f"{sum(v['grupo'] == g for v in com)}/{total[g]}" for g in grupos}}
        if len(grupos) == 2:
            a, b = grupos
            lados = {a: 0, b: 0, "igual": 0}
            marcados = {v["n"] for v in com}
            for canal in {(v["rede"], v["canal"]) for v in videos}:
                do_canal = [v for v in videos if (v["rede"], v["canal"]) == canal and campo in v.get("notas", {})]
                parte = {g: [v["n"] in marcados for v in do_canal if v["grupo"] == g] for g in grupos}
                if parte[a] and parte[b]:
                    x, y = (sum(parte[g]) / len(parte[g]) for g in (a, b))
                    lados[a if x > y else b if y > x else "igual"] += 1
            linha["canais_que_pendem_para"] = lados
        saida.append(linha)
    return {"grupos": total, "comparacoes_feitas": len(saida), "contraste": sorted(saida, key=lambda l: (l["campo"], str(l["valor"])))}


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
    return {"folha": nome, "pontaria": folha.get("pontaria"), **contrastar(folha["videos"]), "campos_apos_revelar": folha.get("campos_apos_revelar", []), "conclusao": folha.get("conclusao"),
            "videos": [{c: v[c] for c in ("n", "grupo", "id", "canal", "views", "vezes", "canal_n")} for v in folha["videos"]]}
