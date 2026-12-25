# REGRA ESCRITA ANTES DE VER: alvo = crescimento em views entre as duas fotos (log((v1+100)/(v0+100))), pares do MESMO criador, vídeos com 2 a 72 h e >=100 views na 1a foto.
# Base a vencer: idade (mais novo cresce mais) e velocidade média (views/hora). Uma reação só vale se acrescentar à base em validação por criador.
import json,math,random,sys
from collections import defaultdict
import numpy as np
T='dados/estudos/'
def carrega(fs0,f1):
    a={v['id']:v for f in fs0 for l in json.load(open(T+f)).values() if isinstance(l,list) for v in l}
    b={v['id']:v for l in json.load(open(T+f1)).values() if isinstance(l,list) for v in l}
    out=[]
    for i,v in a.items():
        w=b.get(i)
        if not w or not v['views'] or not w['views'] or not v['publicado']: continue
        h=(v['lido']-v['publicado'])/3600
        if not 2<=h<=72 or v['views']<100: continue
        dt=(w['lido']-v['lido'])/3600; g=math.log((w['views']+100)/(v['views']+100)); V=v['views']+50
        out.append({'id':i,'c':v['autor'],'g':g,'h':h,'dt':dt,'v':v['views'],'dv':w['views']-v['views'],'novo':-math.log(h),'vel':math.log(v['views']/h),**{k:math.log(((v[k] or 0)+.5)/V) for k in('likes','comentarios','shares','saves')}})
    return out
def acerto(X,nota):
    g=defaultdict(list)
    for x,n in zip(X,nota): g[x['c']].append((x['g'],n))
    o=[]
    for l in g.values():
        r=[1. if (d:=(a[0]-b[0])*(a[1]-b[1]))>0 else .5 if a[1]==b[1] else 0. for i,a in enumerate(l) for b in l[:i] if abs(a[0]-b[0])>1e-9]
        if r:o.append((sum(r)/len(r),len(r)))
    m=[x[0] for x in o]; random.seed(1);B=sorted(sum(random.choices(m,k=len(m)))/len(m) for _ in range(2000)); return sum(m)/len(m),B[50],B[1949],len(m),sum(x[1] for x in o)
def cv(X,cols,seed=0):
    cs=sorted({x['c'] for x in X});random.Random(seed).shuffle(cs);p={c:i%5 for i,c in enumerate(cs)};nota=[0]*len(X)
    M=np.array([[x[c] for c in cols] for x in X]);y=np.array([x['g'] for x in X]);k=np.array([p[x['c']] for x in X]);C=np.array([x['c'] for x in X])
    def centra(A,C):
        A=A.astype(float).copy()
        for c in set(C):A[C==c]-=A[C==c].mean(0)
        return A
    for f in range(5):
        a=k!=f;Mt,yt=centra(M[a],C[a]),centra(y[a],C[a]);w=np.linalg.solve(Mt.T@Mt+1.0*np.eye(len(cols)),Mt.T@yt)
        for i in np.where(~a)[0]:nota[i]=float(M[i]@w)
    return nota
if __name__=='__main__':
    X=carrega(sys.argv[1].split(','),sys.argv[2])
    print(len(X),'videos',len({x['c'] for x in X}),'criadores; horas entre fotos %.2f; cresceram %d; mediana de crescimento %.2f%%'%(np.median([x['dt'] for x in X]),sum(x['dv']>0 for x in X),100*(math.exp(np.median([x['g'] for x in X]))-1)))
    f=lambda n,s:print(f"{n:34} {s[0]:.3f} [{s[1]:.3f} {s[2]:.3f}] canais {s[3]} pares {s[4]}")
    for c in('novo','vel','likes','comentarios','shares','saves'): f('so '+c,acerto(X,[x[c] for x in X]))
    f('base: idade+velocidade',acerto(X,cv(X,['novo','vel']))); f('base + 4 reacoes',acerto(X,cv(X,['novo','vel','likes','comentarios','shares','saves'])))
    json.dump(X,open(T+'cresce_'+sys.argv[2],'w'))
