# H1: depois de um estouro (>=5x a mediana dos 10 anteriores), os 10 seguintes sobem? placebo: posição sem estouro no mesmo canal
# H2: nos 10 seguintes, os que repetem o ASSUNTO do estouro (palavras raras do título) vão melhor que os outros?  placebo: assunto de um vídeo comum
import json,re,unicodedata,random,math,sqlite3,statistics as st
from collections import defaultdict,Counter
T='dados/estudos/'
def pal(t):
    t=''.join(c for c in unicodedata.normalize('NFD',(t or '').lower()) if not unicodedata.combining(c)); return {w for w in re.findall(r'[a-z0-9]{4,}',t)}
def sims(ts):
    P=[pal(t) for t in ts];n=len(P);df=Counter(w for p in P for w in p);idf={w:math.log(n/df[w]) for w in df}
    def s(i,j):
        a=sum(idf[w]**2 for w in P[i]);b=sum(idf[w]**2 for w in P[j]);return sum(idf[w]**2 for w in P[i]&P[j])/math.sqrt(a*b) if a and b else 0
    return s
def tt(f):
    return {('tt',a):[(v['titulo'],v['views']) for v in sorted((v for v in vs if v['views'] and v['publicado'] and v['lido']-v['publicado']>4*86400),key=lambda v:v['publicado'])] for a,vs in f.items() if isinstance(vs,list)}
db=sqlite3.connect('file:dados/radar.db?mode=ro',uri=True);y=defaultdict(list)
for a,t,o,vw in db.execute("select autor,titulo,ordem,(select views from metrica m where m.video=v.id order by em desc limit 1) from video v where plataforma='youtube' and autor is not null and ordem is not null order by ordem desc"):
    if vw and o>=3:y[('yt',a)].append((t,vw))
J=json.load(open(T+'novos_dois.json'))
A={**tt(json.load(open(T+'tt0.json'))),**y};B={**tt(J['tt']),**{('yt',a):[(v['titulo'],v['views']) for v in vs[3:]][::-1] for a,vs in J['yt'].items()}}
def roda(nome,D,rede):
    R=[];H1=[];P1=[];H2=[];P2=[]
    for k,vs in D.items():
        if k[0]!=rede or len(vs)<25: continue
        v=[x[1] for x in vs];s=sims([x[0] for x in vs])
        def depois(i): return math.log((st.median(v[i+1:i+11])+1)/(st.median(v[i-10:i])+1))
        def assunto(i):
            j=range(i+1,min(len(v),i+11)); q=sorted(j,key=lambda j:-s(i,j)); p=[x for x in q if s(i,x)>0.05]; n=[x for x in q if s(i,x)<=0.05]
            return (st.mean(math.log(v[x]+1) for x in p)-st.mean(math.log(v[x]+1) for x in n)) if p and n else None
        ks=[i for i in range(10,len(v)-10)]; hit=[i for i in ks if v[i]>=5*st.median(v[i-10:i])]; com=[i for i in ks if v[i]<2*st.median(v[i-10:i]) and v[i]>.5*st.median(v[i-10:i])]
        if hit: H1.append((k,st.mean(map(depois,hit))));  a=[x for i in hit if (x:=assunto(i)) is not None]; a and H2.append((k,st.mean(a)))
        if com: P1.append((k,st.mean(map(depois,com)))); a=[x for i in com if (x:=assunto(i)) is not None]; a and P2.append((k,st.mean(a)))
    def f(n,l):
        x=[a[1] for a in l]
        if len(x)<5: print('  ',n,'poucos canais',len(x));return
        random.seed(1);b=sorted(st.mean(random.choices(x,k=len(x))) for _ in range(3000));print(f"   {n:44} x{math.exp(st.mean(x)):.2f} [{math.exp(b[75]):.2f} {math.exp(b[2924]):.2f}] canais {len(x)}")
    print(nome,rede);f('H1 depois do estouro / antes',H1);f('   placebo: depois de video comum',P1);f('H2 mesmo assunto / outro assunto',H2);f('   placebo: assunto de video comum',P2)
for r in('tt','yt'):
    for n,D in(('A',A),('B (novos)',B)):roda(n,D,r)
# duração no TikTok, dentro do criador
def dur(f):
    o=[]
    for vs in f.values():
        if not isinstance(vs,list):continue
        l=[(math.log(v['duracao']),v['views']) for v in vs if v['views'] and v['duracao'] and v['publicado'] and v['lido']-v['publicado']>4*86400]
        r=[1. if (a[0]-b[0])*(a[1]-b[1])>0 else 0. for i,a in enumerate(l) for b in l[:i] if a[0]!=b[0] and a[1]!=b[1]]
        if len(r)>50:o.append(st.mean(r))
    random.seed(1);b=sorted(st.mean(random.choices(o,k=len(o))) for _ in range(2000));return '%.3f [%.3f %.3f] criadores %d'%(st.mean(o),b[50],b[1949],len(o))
print('mais longo vence no TikTok: A',dur(json.load(open(T+'tt0.json'))),'| B',dur(J['tt']))
