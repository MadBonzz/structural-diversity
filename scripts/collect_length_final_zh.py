"""Two original Chinese personal archives; no generation."""
import json,re,sys,concurrent.futures,urllib.parse
from bs4 import BeautifulSoup
import build_length_corpus as b
def hung():
 a='洪士灝';site='https://hungsh-ntucsie.blogspot.com/';rr=[]
 for start in [1,151,301]:
  raw,m=b.fetch(site+'feeds/posts/default?alt=json&max-results=150&start-index='+str(start));f=json.loads(raw)['feed']
  assert any(x['name']['$t']==a for x in f['author'])
  for e in f.get('entry',[]):
   if not all(x['name']['$t']==a for x in e.get('author',[])):continue
   u=next((x['href'] for x in e.get('link',[]) if x.get('rel')=='alternate'),None)
   if not u or not e.get('content'):continue
   body=b.en.plain(BeautifulSoup(e['content']['$t'],'html.parser'))
   r=b.record(a,'Chinese',e['title']['$t'],body,u,e['published']['$t'][:10],{'kind':'original full Blogger feed published timestamp','value':e['published']['$t']},site,raw,{'feed_author_names':[a]})
   if b.accept(r):rr.append(r)
  b.save(a,rr,{'method':'original full Blogger feed, exact named author'})
  if len(rr)>=60:break
def tsai():
 a='蔡依橙';site='https://i-chentsai.innovarad.tw';archive=site+'/2013/01/best.html';raw,m=b.fetch(archive);s=BeautifulSoup(raw,'html.parser')
 links={urllib.parse.urljoin(site,x['href']) for x in s.select('.entry-content a[href]') if re.search(r'/20\d\d/\d\d/',x['href'])}
 rr=[];errors=[]
 for u in sorted(links,key=lambda u:b.sha('v2-tsai|'+u))[:250]:
  try:
   raw,m=b.fetch(u);s=BeautifulSoup(raw,'html.parser');node=s.select_one('.entry-content');h=s.select_one('.entry-title')
   if not node or not h:continue
   text=b.en.plain(node);title=h.get_text(' ',strip=True)
   # Require explicit personal byline, excluding quoted guest submissions.
   if not re.search(r'作者\s*[:：]\s*蔡依橙',text[:500]):continue
   if re.search(r'來函|来函|轉載|转载|投稿|讀者來信|读者来信',title):continue
   date=s.select_one('meta[property="article:published_time"]');d=date.get('content','')[:10] if date else ''
   if not d:
    dt=s.select_one('.entry-date');v=dt.get_text(' ',strip=True) if dt else ''
    mat=re.search(r'(\d{4})\s*/\s*(\d{1,2})\s*/\s*(\d{1,2})',v)
    if mat:d=f'{int(mat[1]):04}-{int(mat[2]):02}-{int(mat[3]):02}'
   r=b.record(a,'Chinese',title,text,u,d,{'kind':'visible original publication date','value':d},archive,raw,{'attribution_basis':'explicit 作者：蔡依橙 at article opening'})
   if b.accept(r):rr.append(r)
   if len(rr) and len(rr)%10==0:b.save(a,rr,{'method':'original complete WordPress article, explicit byline','discovered':len(links),'errors':errors})
   if len(rr)>=60:break
  except Exception as e:errors.append({'url':u,'error':str(e)})
 b.save(a,rr,{'method':'original complete WordPress article, explicit byline','discovered':len(links),'errors':errors})
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
  for f in [ex.submit(hung),ex.submit(tsai)]:
   try:f.result()
   except Exception as e:print(str(e),flush=True)
 b.inventory()
