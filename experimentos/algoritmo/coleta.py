# foto t0/t1: perfis do TikTok pelo yt-dlp, com curtidas, comentários, envios e salvamentos. Grava fora do projeto.
import sys,time,json,os
sys.path.insert(0,'.')
from concurrent.futures import ThreadPoolExecutor
from nucleo import coleta, memoria
saida=sys.argv[1]; nomes=json.load(open(sys.argv[2])) if len(sys.argv)>2 else None
if not nomes:
    db=memoria.banco()
    yt=[r[0].lower() for r in db.execute("select autor from video where plataforma='youtube' and autor is not null group by autor having count(*)>15")]
    tt=[r[0].lower() for r in db.execute("select distinct autor from video where plataforma='tiktok' and autor is not null")]
    nomes=list(dict.fromkeys(tt+yt))
def ha(n):
    try: return n,[{k:v for k,v in {**coleta.de_ytdlp(d),'autor':n,'lido':time.time()}.items() if k!='capa'} for d in coleta.ytdlp("--flat-playlist","--playlist-end","60","-j",f"https://www.tiktok.com/@{n}",timeout=60)]
    except Exception as e: return n,str(e)[:90]
t=time.time()
with ThreadPoolExecutor(8) as ex: r=dict(ex.map(ha,nomes))
json.dump(r,open(saida,'w'))
ok={n:v for n,v in r.items() if isinstance(v,list) and v}
import collections
print(len(nomes),'nomes',len(ok),'perfis',sum(map(len,ok.values())),'videos',round(time.time()-t),'s'); print(collections.Counter(v.split(': ',2)[-1][:50] if isinstance(v,str) else 'ok' for v in r.values()).most_common(5))
agora=time.time(); print('novos <72h',sum(agora-x['publicado']<72*3600 for v in ok.values() for x in v if x['publicado']))
