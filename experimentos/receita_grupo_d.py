"""Quarto grupo (D). Escrito antes de ler D. A ideia nasceu ao olhar A, B e C: dentro de canal de comida, o vídeo que é receita (legenda sem hashtags
fala de comida e não é propaganda) vai melhor que o resto, e propaganda vai pior. Confirma se a faixa inteira ficar do mesmo lado em D."""
import sys; sys.path.insert(0, "experimentos")
from receita_confirma import *
L4 = {'receita de torta', 'bolo de chocolate', 'receita fit', 'comida brasileira', 'pudim', 'salgados', 'receita de pão', 'confeitaria', 'receitas de família', 'arroz', 'strogonoff', 'dona de casa', 'panela de pressão'}
usados = {c for g in "ABC" for c in tudo[g]}
D4 = {}
for (rede, c), vs in canais.items():
    if rede != "tiktok" or c in usados or not prim[rede, c] & L4 or prim[rede, c] & (set(L1) | set(L2) | L3): continue
    if sum(bool(re.search(COMIDA, v[1])) for v in vs) < len(vs) / 2: continue
    vs = [v for v in vs if v[5] and v[0] not in busca and v[4] and v[4] >= 7]
    if len(vs) >= 8: D4[c] = vs
G["D"] = D4; print("D:", len(D4), "canais", sum(map(len, D4.values())), "vídeos")
print("é receita", testa("D", receita)); print("propaganda", testa("D", lambda v: P(v[1])))
print("60s+", testa("D", lambda v: (v[6] or 0) >= 60)); print("lista", testa("D", lambda v: I(sem(v[1])))); print("doce", testa("D", lambda v: D(sem(v[1]))))
G["D"] = {c: [v for v in vs if receita(v)] for c, vs in D4.items()}
print("só entre receitas: 60s+", testa("D", lambda v: (v[6] or 0) >= 60)); print("  lista", testa("D", lambda v: I(sem(v[1])))); print("  doce", testa("D", lambda v: D(sem(v[1]))))
z = [v[5] / st.median(w[5] for j, w in enumerate(vs) if j != i) for g in (*"ABC",) for vs in tudo[g].values() for i, v in enumerate(vs) if receita(v)]
print("A+B+C, receitas: passa de 2x", round(st.mean(x > 2 for x in z), 3), "de 5x", round(st.mean(x > 5 for x in z), 3), len(z))
