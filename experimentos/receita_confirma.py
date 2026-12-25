"""Terceiro grupo (C), lido depois de ver A e B. Escrito antes de olhar C.
Só dois traços passaram perto em A e B: lista de ingredientes na legenda, e doce. Aqui eles repetem em C.
Controle: só vídeos que são receita (a legenda, sem hashtags, fala de comida) e sem propaganda; senão a lista só separaria receita de vlog e anúncio.
Confirma se a faixa inteira ficar acima de 0,50 em C, com o controle."""
import sys; sys.path.insert(0, "experimentos")
from receita_o_que_separa import *
L3 = {'receitas caseiras', 'almoço rápido', 'culinária', 'receita de bolo', 'doces fáceis', 'receitas saudáveis', 'massa caseira', 'receita de família', 'comida caseira', 'café da manhã receita'}
velhos = {c for g in "AB" for c in G[g]}
G["C"] = {}
for (rede, c), vs in canais.items():
    if rede != "tiktok" or c in velhos or not prim[rede, c] & L3 or prim[rede, c] & (set(L1) | set(L2)): continue
    if sum(bool(re.search(COMIDA, v[1])) for v in vs) < len(vs) / 2: continue
    vs = [v for v in vs if v[5] and v[0] not in busca and v[4] and v[4] >= 7]
    if len(vs) >= 8: G["C"][c] = vs
tudo = {g: dict(G[g]) for g in "ABC"}
D, P, I = F["doce (contra o resto)"], F["propaganda"], F["lista de ingredientes na legenda"]
so = lambda cond: {g: {c: [v for v in vs if cond(v)] for c, vs in tudo[g].items()} for g in tudo}
receita = lambda v: bool(re.search(COMIDA, sem(v[1]))) and not P(v[1])
bases = {"todos": lambda v: True, "só receita, sem propaganda": receita, "idem, legenda >150": lambda v: receita(v) and len(v[1]) > 150, "idem, só não doce": lambda v: receita(v) and not D(sem(v[1])), "idem, só doce": lambda v: receita(v) and D(sem(v[1]))}
print({g: (len(x), sum(map(len, x.values()))) for g, x in tudo.items()})
for nome, cond in bases.items():
    for g, x in so(cond).items(): G[g] = x
    G["A+B+C"] = {(g, c): v for g in "ABC" for c, v in G[g].items()}
    for tr, f in (("lista", I), ("doce", D), ("duração 60s+", None)):
        h = (lambda v: (v[6] or 0) >= 60) if f is None else (lambda v, f=f: f(sem(v[1])))
        print(f"{nome} / {tr}".ljust(44), *(testa(g, h) for g in ("A", "B", "C", "A+B+C")), sep=" | ")
