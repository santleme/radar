import json,random,math
from collections import defaultdict
D=json.load(open('dados/estudos/cruz_final.json'))
def ordem(g,ys=None):
    o=[]
    for k,l in g.items():
        y=ys[k] if ys else [p['y'] for p in l]
        r=[1. if (d:=(l[i]['views']-l[j]['views'])*(y[i]-y[j]))>0 else 0. if d<0 else .5 for i in range(len(l)) for j in range(i)]
        if r:o.append(sum(r)/len(r))
    return sum(o)/len(o)
def corr(ps):
    n=len(ps);mx=sum(p['views'] for p in ps)/n;my=sum(p['y'] for p in ps)/n
    return sum((p['views']-mx)*(p['y']-my) for p in ps)/math.sqrt(sum((p['views']-mx)**2 for p in ps)*sum((p['y']-my)**2 for p in ps))
random.seed(2)
for nome in('velho','novo'):
    g=defaultdict(list)
    for p in D[nome]:g[p['c']].append(p)
    real=ordem(g);N=[]
    for _ in range(500):
        ys={k:random.sample([p['y'] for p in l],len(l)) for k,l in g.items()};N.append(ordem(g,ys))
    N.sort();ks=list(g);R=sorted(corr([p for k in random.choices(ks,k=len(ks)) for p in g[k]]) for _ in range(1000));r=corr(D[nome])
    teto=lambda r:.5+math.asin(math.sqrt(max(r,0)))/math.pi
    print(nome,'real %.3f | embaralhado 500x: media %.3f, 95%% entre %.3f e %.3f, maior %.3f'%(real,sum(N)/500,N[12],N[487],N[-1]),'| correlacao %.2f [%.2f %.2f] | teto do acerto em pares %.2f [%.2f %.2f]'%(r,R[25],R[974],teto(r),teto(R[25]),teto(R[974])))
    maduros=[p for p in D[nome] if p['dias']>7];print('   so com mais de 7 dias: pares',len(maduros),'corr %.2f'%corr(maduros))
