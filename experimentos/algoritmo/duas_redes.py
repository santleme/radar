import json,re,unicodedata,random,sqlite3,math
from collections import defaultdict
T='dados/estudos/'
def norm(t):
    t=re.sub(r'#\S+','',t or '').lower(); t=''.join(c for c in unicodedata.normalize('NFD',t) if not unicodedata.combining(c)); return ' '.join(re.findall(r'[a-z0-9]+',t))
def loc(seq,i,k=6):
    viz=[seq[j] for j in range(max(0,i-k),min(len(seq),i+k+1)) if j!=i]
    return (sum(seq[i]>x for x in viz)+.5*sum(seq[i]==x for x in viz))/len(viz) if len(viz)>=5 else None
def unicos(ts):
    c=defaultdict(list)
    for i,t in enumerate(ts):
        n=norm(t)
        if len(n)>=12:c[n[:40]].append(i)
    return {k:v[0] for k,v in c.items() if len(v)==1}
def pares(TT,YT):
    out=[]
    for a,vs in TT.items():
        if a not in YT: continue
        tk=sorted((v for v in vs if v['views'] and v['publicado']),key=lambda v:-v['publicado']); ys=YT[a]
        s={'views':[v['views'] for v in tk]}
        for c in('likes','comentarios','shares','saves'): s[c]=[((v[c] or 0)+.5)/(v['views']+50) for v in tk]
        yv=[y[1] for y in ys]; A,B=unicos([v['titulo'] for v in tk]),unicos([y[0] for y in ys])
        for k in A.keys()&B.keys():
            l={c:loc(x,A[k]) for c,x in s.items()}; y=loc(yv,B[k])
            if y is not None and l['views'] is not None: out.append({'c':a,'y':y,'dias':(tk[A[k]]['lido']-tk[A[k]]['publicado'])/86400,**l})
    return out
J=json.load(open(T+'novos_dois.json')); novo=pares(J['tt'],{n:[(v['titulo'],v['views']) for v in vs] for n,vs in J['yt'].items()})
db=sqlite3.connect('file:dados/radar.db?mode=ro',uri=True); yt=defaultdict(list)
for a,t,o,vw in db.execute("select lower(v.autor),v.titulo,v.ordem,(select views from metrica m where m.video=v.id order by em desc limit 1) from video v where plataforma='youtube' and autor is not null and ordem is not null order by ordem"):
    if vw is not None: yt[a].append((t,vw))
velho=pares({k:v for k,v in json.load(open(T+'tt0.json')).items() if isinstance(v,list)},yt)
def topo(ps,c):
    s=[p['y']>=.8 for p in ps if p[c]>=.8]; n=[p['y']>=.8 for p in ps if p[c]<.8]; return sum(s)/max(1,len(s)),len(s),sum(n)/max(1,len(n)),len(n)
def medir(nome,ps,c):
    g=defaultdict(list)
    for p in ps:g[p['c']].append(p)
    def ordem(l):
        r=[1. if (d:=(p[c]-q[c])*(p['y']-q['y']))>0 else 0. if d<0 else .5 for i,p in enumerate(l) for q in l[:i]]; return sum(r)/len(r) if r else None
    o=[x for l in g.values() if (x:=ordem(l)) is not None]; random.seed(1); B=sorted(sum(random.choices(o,k=len(o)))/len(o) for _ in range(2000))
    ks=list(g);R=[]
    for _ in range(2000):
        q=[p for k in random.choices(ks,k=len(ks)) for p in g[k]];a,_n,b,_m=topo(q,c)
        if _n and b:R.append(a/b)
    R.sort();a,n,b,m=topo(ps,c)
    print(f"{nome:22}{c:12} pares {len(ps):4} canais {len(ks):3} ordem {sum(o)/len(o):.3f} [{B[50]:.3f} {B[1949]:.3f}]  topo->topo {a:.2f} (n={n}) x {b:.2f} (n={m}) razao {a/b:.1f} [{R[len(R)//40]:.1f} {R[-len(R)//40]:.1f}]")
medir('PRIMEIRA',velho,'views'); medir('REPETICAO (novos)',novo,'views')
random.seed(5);g=defaultdict(list)
for p in novo:g[p['c']].append(p)
emb=[]
for l in g.values():
    y=[p['y'] for p in l];random.shuffle(y);emb+=[{**p,'y':v} for p,v in zip(l,y)]
medir('nulo (novos)',emb,'views')
for c in('likes','comentarios','shares','saves'):
    medir('PRIMEIRA',velho,c);medir('REPETICAO (novos)',novo,c)
meio=[p for p in novo+velho if .3<=p['views']<=.7]
print('--- so videos medianos em views no TikTok: a taxa ainda diz algo do YouTube?')
for c in('likes','comentarios','shares','saves'): medir('views medianas',meio,c)
json.dump({'velho':velho,'novo':novo},open(T+'cruz_final.json','w'))
