"""Do vídeo viral ao nosso vídeo pronto. Tudo local e grátis; a interpretação é do agente (skills/radar)."""
import argparse, json, shutil, statistics, subprocess, sys, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from nucleo import agora, coleta, desmonte, estudio, nota, placar, saude
from nucleo.base import DADOS, HOOKS, RAIZ, config, gravar, hypit, ler

CAMPOS = ("n", "id", "url", "autor", "titulo", "views", "lift", "confianca", "base", "amostra", "ritmo", "idade_dias",
          "duracao", "views_por_seguidor", "shares_por_mil", "saves_por_mil", "som", "nichos")


def videos(nicho=None, dias=None):
    """Concorrência medida, sem os nossos próprios posts."""
    return [v for v in nota.carregar(coleta.banco(), nicho)
            if v["nichos"] != placar.NOSSO and (dias is None or v["idade"] <= dias)]


def cmd_momento(a):
    return agora.momento(a.pais)[:a.n]


def cmd_explorar(a):
    redes = [a.rede] if a.rede else list(agora.REDES)
    r = agora.explorar(a.termos, a.dias, a.n, a.min_views, a.pais, redes, a.ordem)
    gravar(DADOS / "ultimo_top.json", [v for rede in redes for v in r[rede]["videos"]] + r["classicos_tiktok"])
    return r, not any(r[rede]["lidos"] for rede in redes)


def cmd_scan(a):
    r = coleta.coletar(a.nicho, a.limite, a.canais)
    return r, bool(r["erros"]) and not r["videos_por_nicho"]


def cmd_seguir(a):
    """Só entra em nichos.json o perfil que respondeu com views."""
    cfg, saida = config(), []
    lista = cfg.setdefault(a.nicho, {"buscas": [], "perfis": []}).setdefault("perfis", [])

    def um(link):
        try:
            alvo = coleta.endereco(link)
            vs = [v for v in coleta.perfil(alvo, 20) if v["views"] is not None]
            if not vs:
                raise RuntimeError("nenhum vídeo com views")
            mediana = int(statistics.median(v["views"] for v in vs))
            if mediana < a.min_mediana:
                raise RuntimeError(f"mediana de {mediana} views, abaixo de {a.min_mediana}; não ensina o nicho")
            return {"perfil": alvo, "videos": len(vs), "mediana_views": mediana}, vs
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            return {"perfil": link, "erro": str(e)[-200:]}, []

    with ThreadPoolExecutor(4) as ex:
        for r, vs in ex.map(um, a.links):
            if vs:
                coleta.salvar(coleta.banco(), a.nicho, vs)
                r["novo"] = r["perfil"].lower() not in [p.lower() for p in lista]
                if r["novo"]:
                    lista.append(r["perfil"])
            saida.append(r)
    if any(r.get("novo") for r in saida):
        gravar(RAIZ / "nichos.json", cfg)
    return saida, all("erro" in r for r in saida)


def cmd_top(a):
    vs = [v for v in videos(a.nicho, a.dias) if v["lift"] and v["views"] >= a.min_views and (v["ritmo"] or not a.subindo)]
    ordem = {"alta": 0, "media": 0, "baixa": 1}  # amostra pequena nunca passa na frente
    chave = (lambda v: -(v["ritmo"] or 0)) if a.subindo else (lambda v: (ordem[v["confianca"]], -v["lift"]))
    por_autor, saida = {}, []
    for v in sorted(vs, key=chave):  # no máximo 2 por autor, para mostrar formatos e não um canal só
        if por_autor.get(v["autor"], 0) < 2 and len(saida) < a.n:
            por_autor[v["autor"]] = por_autor.get(v["autor"], 0) + 1
            v = {**v, "n": len(saida) + 1, "idade_dias": round(v["idade"], 1)}
            saida.append({c: v[c] for c in CAMPOS})
    gravar(DADOS / "ultimo_top.json", saida)
    return saida


def cmd_nichos(a):
    linhas = []
    for nicho in config():
        vs = videos(nicho, a.dias)
        if not vs:
            continue
        fora = [v for v in vs if v["lift"] and v["lift"] >= 2 and v["confianca"] != "baixa"]
        linhas.append({"nicho": nicho, "videos": len(vs), "autores": len({v["autor"] for v in vs}),
                       "mediana_views": int(statistics.median(v["views"] for v in vs)),
                       "mediana_top10": int(statistics.median(sorted((v["views"] for v in vs), reverse=True)[:10])),
                       "fora_da_curva": len(fora), "autores_fora_da_curva": len({v["autor"] for v in fora})})
    return sorted(linhas, key=lambda l: -l["mediana_top10"])


def cmd_padroes(a):
    return nota.padroes(videos(a.nicho, a.dias))


def cmd_sons(a):
    return nota.sons(videos(a.nicho, a.dias))[:a.n]


def resolver(alvo):
    if alvo.isdigit() and len(alvo) < 4:
        for v in ler(DADOS / "ultimo_top.json", []):
            if v["n"] == int(alvo):
                return v["url"], v
        sys.exit(f"não há item {alvo} no último top")
    if alvo.startswith("http"):
        return alvo, None
    linha = coleta.banco().execute("select url from video where id=?", (alvo,)).fetchone()
    return (linha[0], None) if linha else sys.exit(f"não conheço {alvo!r}; passe o número do top, o id ou o link")


def cmd_dissect(a):
    def um(alvo):
        url, do_top = alvo
        try:
            return desmonte.desmontar(url, do_top, a.idioma)
        except (RuntimeError, subprocess.SubprocessError, IndexError) as e:
            return {"url": url, "erro": str(e)}

    alvos = [resolver(x) for x in a.alvos]
    with ThreadPoolExecutor(2) as ex:  # dois por vez: transcrição e quadros já usam vários núcleos
        saida = list(ex.map(um, alvos))
    return saida, all("erro" in s for s in saida)


def cmd_ver(a):
    pasta = DADOS / "ver"
    pasta.mkdir(parents=True, exist_ok=True)

    def um(nome):
        try:
            video = Path(nome).resolve()
            info, imagem = estudio.sonda(video), pasta / f"{video.parent.name}-{video.stem}.jpg"
            imagem.unlink(missing_ok=True)
            hypit("media", "tile", video, "--start", 0, "--end", info["dur"], "--every", max(0.5, round(info["dur"] / 12, 2)), "--columns", 6, "--to", imagem)
            return {"video": nome, "duracao": round(info["dur"], 2), "tamanho": f"{info['l']}x{info['a']}", "tem_audio": info["audio"], "ver": str(imagem)}
        except RuntimeError as e:
            return {"video": nome, "erro": str(e)[-200:]}

    with ThreadPoolExecutor(4) as ex:
        saida = list(ex.map(um, a.videos))
    return saida, all("erro" in s for s in saida)


def cmd_instalar(a):
    """Deixa o comando e a skill visíveis em qualquer pasta. Só cria atalhos e nunca substitui arquivo de outra origem."""
    casa, saida = Path.home(), []
    atalhos = {casa / ".local/bin/radar": RAIZ / "radar", casa / ".claude/skills/radar": RAIZ / "skills/radar",
               casa / ".agents/skills/radar": RAIZ / "skills/radar"}
    for atalho, alvo in atalhos.items():
        if atalho.is_symlink() and atalho.resolve() == alvo.resolve():
            estado = "já estava"
        elif atalho.exists() or atalho.is_symlink():
            estado = "ocupado por outra coisa; não mexi"
        else:
            atalho.parent.mkdir(parents=True, exist_ok=True)
            atalho.symlink_to(alvo)
            estado = "criado"
        saida.append({"atalho": str(atalho), "estado": estado})
    return saida, any("ocupado" in s["estado"] for s in saida)


def cmd_criar(a):
    saida = estudio.criar(a.producao, a.plano)
    return saida, any("erro" in v for v in saida.values())


def cmd_postei(a):
    return placar.registrar(a.alvo, a.url, a.views)


def cmd_placar(a):
    return placar.medir()


def cmd_saude(a):
    r = saude.atualizar() if a.atualizar else {"fontes": saude.exame()}
    return r, any(f["estado"] != "ok" for f in r["fontes"])


def cmd_check(a):
    r = {"ffmpeg": bool(shutil.which("ffmpeg")), "node": bool(shutil.which("node")),
         "hypit": (RAIZ / "node_modules/.bin/hypit").exists()}
    return {"raiz": str(RAIZ), **r, "chave_scrapecreators (opcional)": coleta.tem_chave(), "nichos": list(config()),
            "hooks": sorted(h.stem for h in HOOKS.glob("*.md"))}, not all(r.values())


def compacto(o, nivel=0):
    """JSON válido com um item por linha: legível e com bem menos tokens que o recuado."""
    curto = json.dumps(o, ensure_ascii=False)
    if not isinstance(o, (dict, list)) or not o or len(curto) < 160 or nivel == 3 or (nivel and isinstance(o, dict) and not any(isinstance(v, (dict, list)) for v in o.values())):
        return curto
    partes = [f"{json.dumps(k, ensure_ascii=False)}: {compacto(v, nivel + 1)}" for k, v in o.items()] if isinstance(o, dict) else [compacto(v, nivel + 1) for v in o]
    a, b = "{}" if isinstance(o, dict) else "[]"
    return a + "\n" + ",\n".join(partes) + "\n" + b


def main():
    p = argparse.ArgumentParser(prog="radar", description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)

    def comando(nome, ajuda, nicho=False, dias=None):
        c = s.add_parser(nome, help=ajuda)
        if nicho:
            c.add_argument("--nicho", choices=list(config()))
        if dias:
            c.add_argument("--dias", type=int, default=dias)
        return c

    c = comando("momento", "buscas em alta agora no Google, com manchetes"); c.add_argument("-n", type=int, default=20)
    c.add_argument("--pais", default="BR")
    c = comando("explorar", "virais recentes de qualquer tema no TikTok e no YouTube, sem cadastro", dias=7); c.add_argument("termos", nargs="+")
    c.add_argument("--rede", choices=list(agora.REDES))
    c.add_argument("--ordem", choices=["estouro", "views"], default="estouro", help="acima do normal do canal, ou mais vistos")
    c.add_argument("-n", type=int, default=10); c.add_argument("--min-views", type=int, default=10000)
    c.add_argument("--pais", default="BR")
    c = comando("scan", "coleta métricas dos nichos", nicho=True)
    c.add_argument("--limite", type=int, default=20, help="vídeos por busca ou perfil")
    c.add_argument("--canais", type=int, default=3, help="canais novos, vindos da busca, a medir por nicho e rede")
    c = comando("seguir", "testa perfis e os adiciona a um nicho")
    c.add_argument("nicho"); c.add_argument("links", nargs="+", help="link de perfil ou vídeo, ou tiktok:nome")
    c.add_argument("--min-mediana", type=int, default=5000, help="recusa perfis com menos views que isso")
    c = comando("top", "vídeos mais acima do normal do próprio canal", nicho=True, dias=30)
    c.add_argument("-n", type=int, default=10); c.add_argument("--min-views", type=int, default=10000)
    c.add_argument("--subindo", action="store_true", help="ordena por aceleração desde a medição anterior")
    comando("nichos", "compara os nichos", dias=30)
    comando("padroes", "traços que vencem dentro de vários canais", nicho=True, dias=365)
    c = comando("sons", "sons com nome mais usados (TikTok)", nicho=True, dias=60); c.add_argument("-n", type=int, default=10)
    c = comando("dissect", "baixa, transcreve e monta os quadros"); c.add_argument("alvos", nargs="+")
    c.add_argument("--idioma", help="ex.: pt; padrão: detectar")
    c = comando("ver", "folha de quadros de vídeos nossos"); c.add_argument("videos", nargs="+")
    comando("instalar", "atalhos do comando e da skill para usar em qualquer pasta")
    c = comando("criar", "renderiza producoes/<nome>/roteiro.json"); c.add_argument("producao")
    c.add_argument("--plano", action="store_true", help="só confere o roteiro, sem renderizar")
    c = comando("postei", "registra o link de um post nosso"); c.add_argument("alvo", help="producao/versao"); c.add_argument("url")
    c.add_argument("--views", type=int, help="para redes que escondem as views, como o Instagram")
    comando("placar", "mede nossos posts e compara os hooks")
    c = comando("saude", "testa cada fonte ao vivo e diz onde consertar")
    c.add_argument("--atualizar", action="store_true", help="atualiza o yt-dlp e desfaz se piorar")
    comando("check", "confere o ambiente")
    a = p.parse_args()
    try:
        r = globals()[f"cmd_{a.cmd}"](a)
    except (RuntimeError, KeyError, json.JSONDecodeError, urllib.error.URLError) as e:
        sys.exit(f"erro: {e}")
    dado, falhou = r if isinstance(r, tuple) else (r, False)
    print(compacto(dado))
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
