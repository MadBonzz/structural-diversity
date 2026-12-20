import urllib.request, urllib.parse, urllib.error, hashlib, threading, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
for directory in ['cache','data','source','output']:(ROOT/directory).mkdir(exist_ok=True)
lock=threading.Lock(); stopped=set()
def fetch(url):
    url=urllib.parse.quote(url,safe=':/?=&%+#')
    host=urllib.parse.urlsplit(url).netloc
    dest=ROOT/'cache'/hashlib.sha256(url.encode()).hexdigest()
    if dest.exists(): return dest.read_bytes()
    if host in stopped: raise RuntimeError('Host paused following rate limit')
    req=urllib.request.Request(url,headers={'User-Agent':'IndependentCorpusResearch/1.0 (public-source provenance collection)'})
    try:
        with urllib.request.urlopen(req,timeout=18) as r: data=r.read()
    except urllib.error.HTTPError as e:
        if e.code==429: stopped.add(host)
        raise
    dest.write_bytes(data)
    return data
