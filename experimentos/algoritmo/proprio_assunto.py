# Fica fora de provas/ porque o exame deu outro número (0,50 a 0,51): serve para ver como a montagem do teste muda o resultado.
# previsão honesta: para o vídeo i, só o passado do PRÓPRIO criador. nota = desempenho médio dos passados, pesado pela semelhança de assunto, menos o desempenho médio recente.
src=open('experimentos/algoritmo/estouro_e_assunto.py').read().split("def roda(")[0];exec(src)
def prevs(vs,parecido=True,emb=False):
    v=[math.log(x[1]+1) for x in vs];s=sims([x[0] for x in vs]);out=[];perf=[None]*len(v)
    for i in range(10,len(v)):perf[i]=v[i]-st.median(v[i-10:i])
    for i in range(20,len(v)):
        js=range(10,i);w=[s(i,j) for j in js]
        if emb: w=random.sample(w,len(w))
        W=sum(w)
        if W<.2:continue
        out.append((perf[i],sum(a*perf[j] for a,j in zip(w,js))/(W+.3)))
    return out
def ac(D,rede,**k):
    random.seed(4);o=[];gan=[]
    for key,vs in D.items():
        if key[0]!=rede or len(vs)<28:continue
        l=prevs(vs,**k);r=[1. if (d:=(a[0]-b[0])*(a[1]-b[1]))>0 else 0. if d<0 else .5 for i,a in enumerate(l) for b in l[:i]]
        if len(r)>=10:
            o.append(st.mean(r));q=sorted(l,key=lambda p:p[1]);t=max(1,len(q)//3);gan.append(st.mean(p[0] for p in q[-t:])-st.mean(p[0] for p in q[:t]))
    f=lambda o:(random.seed(1),sorted(st.mean(random.choices(o,k=len(o))) for _ in range(1500)))[1];b=f(o);g=f(gan)
    return f"acerto {st.mean(o):.3f} [{b[37]:.3f} {b[1462]:.3f}] | terço de cima/terço de baixo x{math.exp(st.mean(gan)):.2f} [{math.exp(g[37]):.2f} {math.exp(g[1462]):.2f}] n={len(o)}"
for r in('tt','yt'):
    for g,D in(('A',A),('B novos',B)):
        print(r,g,ac(D,r));print('   nulo (semelhanca embaralhada)',ac(D,r,emb=True))
