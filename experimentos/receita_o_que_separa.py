"""Receita fácil: que traço da legenda acompanha mais views, comparando vídeos do MESMO canal e da mesma época?
Escrito antes de olhar as views do grupo B.
Canal entra se ao menos metade das legendas fala de comida. Saem os vídeos trazidos pela busca (vieram por serem grandes) e os com menos de 7 dias.
Pares: TikTok até 60 dias de distância; YouTube até 10 lugares na ordem do canal. Cada canal pesa igual; faixa por sorteio de canais.
A = canais de TikTok das buscas 'receita fácil' + 1º lote; B = só do 2º lote; Y = YouTube já guardado (extra).
Passa só o traço com a faixa inteira do mesmo lado de 0,50 em A e de novo em B."""
import math, random, re, statistics as st, sys, unicodedata
from collections import defaultdict
sys.path.insert(0, "."); from nucleo import memoria
db = memoria.aberta()
L1 = ('receita fácil', 'receita simples', 'receita rápida', 'sobremesa fácil', 'airfryer receita', 'jantar rápido')
n = lambda t: ''.join(c for c in unicodedata.normalize('NFD', (t or '').lower()) if not unicodedata.combining(c))
COMIDA = r"receit|bolo|torta|frango|carne|queijo|pao\b|paes|salada|arroz|macarr|massa|doce|sobremesa|brigadeiro|chocolate|leite|ovo|farinha|batata|molho|recheio|pudim|mousse|sorvete|lanche|almoco|jantar|cozinha|ingrediente|airfryer|air fryer|marmita|petisco|farofa|biscoito|pizza|sopa|feij|linguica|bacon|camarao|peixe|morango|limao|panetone|comida|food"
T = {
 "doce (contra o resto)": r"\bbolos?\b|doce|sobremesa|brigadeiro|chocolate|pudim|mousse|sorvete|bombom|biscoito|cookie|brownie|nutella|leite condensado|morango|panetone|pave|gelatina|geladinho|caramelo|ninho",
 "carne/frango": r"frango|carne|bife|costela|linguica|bacon|calabresa|porco|picanha|salsicha|lombo|pernil",
 "massa/pão/salgado": r"\bpao\b|\bpaes\b|macarr|lasanha|pizza|pastel|salgad|esfiha|coxinha|torta salgada",
 "promete fácil/rápido": r"\bfacil|\bfaceis|rapid|simples|pratic|minut|preguic",
 "número de ingredientes": r"\b(\d+|um|dois|tres|quatro|poucos) ingredientes?|sem (forno|ovo|leite|farinha|gluten|acucar|fogo)",
 "preço/barato": r"r\$|barat|econom|reais|rende",
 "airfryer": r"air ?fryer",
 "natal/festa": r"natal|ceia|ano novo|reveillon",
 "lista de ingredientes na legenda": r"ingredientes ?(base|creme|:|;|\n)|\d+ ?(g|ml|xicaras?|colher)",
 "pede salvar/enviar/comentar": r"\bsalva|\bmanda|marca (o|a|quem|alguem)|\bcomenta|compartilh|\benvia",
 "aviso de erro/jeito certo": r"\bpare\b|\berr(o|ar|ado|ada)\b|jeito certo|nunca mais|segredo|truque",
 "pergunta": r"\?",
 "propaganda": r"publi|parceria|cupom|#ad\b|codigo|mercado livre|shopee|tiktok ?shop|jogo de panelas",
}
F = {k: (lambda t, p=re.compile(p): bool(p.search(t))) for k, p in T.items()}
F["legenda longa (>150)"] = lambda t: len(t) > 150
sem = lambda t: re.sub(r"#\S+", " ", t)
q = lambda s: [tuple(r) for r in db.execute(s)]
prim = defaultdict(set)
for rede, c, t in q("select v.rede, v.canal, termo from achados join videos v on id=video"): prim[rede, c].add(t)
busca = {r[0] for r in q("select distinct video from achados")}
L2 = ('bolo caseiro', 'receita de frango', 'lanche da tarde', 'marmita', 'pão caseiro', 'receita barata', 'sobremesa de travessa')
canais = defaultdict(list)
for id, rede, c, t, dia, ordem, idade, views, dur in q("select id, rede, canal, titulo, julianday(publicado), ordem, idade_dias, views, duracao from videos"):
    canais[rede, c].append((id, n(t), dia, ordem, idade, views, dur))
G = {"A": {}, "B": {}, "Y": {}}
for (rede, c), vs in canais.items():
    ts = prim[rede, c]
    g = "Y" if rede == "youtube" and 'receita fácil' in ts else "A" if rede == "tiktok" and ts & set(L1) else "B" if rede == "tiktok" and ts & set(L2) else None
    if g is None and rede == "tiktok" and 'receita fácil' in prim["youtube", c]: g = "A"
    if g is None or sum(bool(re.search(COMIDA, v[1])) for v in vs) < len(vs) / 2: continue
    vs = [v for v in vs if v[5] and v[0] not in busca and (v[3] >= 3 if rede == "youtube" else v[4] and v[4] >= 7)]
    if len(vs) >= 8: G[g][c] = vs
perto = lambda a, b, g: abs(a[3] - b[3]) <= 10 if g == "Y" else abs(a[2] - b[2]) <= 60
def testa(g, f):
    ac, raz = [], []
    for vs in G[g].values():
        com = [v for v in vs if f(v)]; s = [v for v in vs if not f(v)]
        d = [math.log(a[5] / b[5]) for a in com for b in s if perto(a, b, g)]
        if len(com) >= 2 and len(s) >= 2 and len(d) >= 4:
            ac.append(st.mean((x > 0) + .5 * (x == 0) for x in d)); raz.append(st.median(d))
    if len(ac) < 8: return f"{'poucos canais ('+str(len(ac))+')':>34}"
    r = random.Random(0); m = sorted(st.mean(r.choices(ac, k=len(ac))) for _ in range(4000))
    return f"{st.mean(ac):.3f} ({m[100]:.3f} a {m[3899]:.3f}) x{math.exp(st.median(raz)):.2f} n={len(ac):<3}"
if __name__ == "__main__":
    for g in G: print(g, "canais", len(G[g]), "videos", sum(map(len, G[g].values())), "mediana de vídeos/canal", st.median(map(len, G[g].values())))
    for k, f in F.items():
        h = (lambda v, f=f: f(v[1])) if "natal" in k or "longa" in k or "propaganda" in k else (lambda v, f=f: f(sem(v[1])))
        print(f"{k:34}", *(testa(g, h) for g in G), sep=" | ")
    for a, b in ((0, 30), (30, 60), (60, 90)):
        print(f"duração {a}-{b}s".ljust(34), *(testa(g, lambda v: v[6] and a <= v[6] < b) for g in "AB"), sep=" | ")
    # quão raro é passar do normal, por canal, sem os vídeos trazidos pela busca
    for g in G:
        z = []
        for vs in G[g].values():
            for i, v in enumerate(vs): z.append(v[5] / st.median(w[5] for j, w in enumerate(vs) if j != i))
        print(g, "passa de 2x", round(st.mean(x > 2 for x in z), 3), "5x", round(st.mean(x > 5 for x in z), 3), "10x", round(st.mean(x > 10 for x in z), 3), "n", len(z))
