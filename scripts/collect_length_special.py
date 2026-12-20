"""Source-specific full article extraction with explicit attribution evidence."""
import json,re,urllib.parse,concurrent.futures
from bs4 import BeautifulSoup
import build_length_corpus as b
def eolas():
 a='Maître Eolas';folder=b.ROOT/'collection/blogs/french/maitre_eolas'
 inv=json.loads((folder/'inventory.json').read_text(encoding='utf8'));rr=[];errors=[]
 for x in sorted(inv,key=lambda x:b.sha('v2_eolas|'+x['url']))[:300]:
  u=x['url'];d=x.get('date','')[:10]
  if not d or d>=b.CUTOFF:continue
  try:
   old=folder/'raw'/b.sha(u)
   raw=old.read_bytes() if old.exists() else b.fetch(u)[0]
   s=BeautifulSoup(raw,'html.parser');info=s.select_one('.post-info');byline=info.get_text(' ',strip=True) if info else ''
   if not re.search(r'^Par\s+Eolas\s',byline):continue
   parts=s.select('.post-excerpt,.post-content');text='\n\n'.join(b.fr.body(str(x)) for x in parts)
   title=(s.select_one('.post-title') or s.find('h1'));title=title.get_text(' ',strip=True) if title else x.get('title',u)
   r=b.record(a,'French',title,text,u,d,{'kind':'dated original URL and visible publication byline','byline':byline},'https://www.maitre-eolas.fr/pages/quelquesmots',raw,{'canonical_byline':byline})
   if b.accept(r):rr.append(r)
   if len(rr)%10==0 and rr:b.save(a,rr,dict(method='original Dotclear complete excerpt plus content',errors=errors))
   if len(rr)>=50:break
  except Exception as e:errors.append({'url':u,'error':str(e)})
 return len(b.save(a,rr,dict(method='original Dotclear complete excerpt plus content',errors=errors)))
MONTHS={m:i+1 for i,m in enumerate(['janvier','février','mars','avril','mai','juin','juillet','août','septembre','octobre','novembre','décembre'])}
def bortzmeyer():
 a='Stéphane Bortzmeyer';rr=[];errors=[];urls=set()
 for y in [2018,2019,2020,2021,2022]:
  u=f'https://www.bortzmeyer.org/{y}_index.html'
  try:
   raw,meta=b.fetch(u);s=BeautifulSoup(raw,'html.parser')
   for link in s.find_all('a',href=True):
    if "article seul" in link.get_text(' ',strip=True).lower():urls.add(urllib.parse.urljoin(u,link['href']))
  except Exception as e:errors.append({'url':u,'error':str(e)})
 for u in sorted(urls,key=lambda u:b.sha('v2_bortz|'+u))[:240]:
  try:
   raw,meta=b.fetch(u);s=BeautifulSoup(raw,'html.parser');txt=s.get_text(' ',strip=True)
   match=re.search(r'Première rédaction de cet article le\s+(\d{1,2})\s+(\w+)\s+(\d{4})',txt,re.I)
   if not match or match[2].lower() not in MONTHS:continue
   d=f'{int(match[3]):04}-{MONTHS[match[2].lower()]:02}-{int(match[1]):02}'
   node=s.select_one('#middle-column .inside')
   if not node:continue
   # Each .para block belongs to the complete independent article.
   parts=[p for p in node.select('.para') if not p.find_parent(class_='para')]
   text='\n\n'.join(b.en.plain(p) for p in parts)
   title=s.find('h1');title=title.get_text(' ',strip=True) if title else s.title.get_text(' ',strip=True)
   r=b.record(a,'French',title,text,u,d,{'kind':'visible original drafting date','value':match.group()},'https://www.bortzmeyer.org/',raw,{'attribution_basis':'Official personal blog identifies itself as articles written by its owner; RFC authors, when listed, refer to the discussed specification, not the French commentary.'})
   if b.accept(r):rr.append(r)
   if len(rr)%10==0 and rr:b.save(a,rr,dict(method='complete original blog commentary, .para blocks',discovered=len(urls),errors=errors))
   if len(rr)>=60:break
  except Exception as e:errors.append({'url':u,'error':str(e)})
 return len(b.save(a,rr,dict(method='complete original blog commentary, .para blocks',discovered=len(urls),errors=errors)))
def colombi():
 a='Denis Colombi';site='https://uneheuredepeine.blogspot.com/';rr=[];errors=[]
 raw,m=b.fetch(site);s=BeautifulSoup(raw,'html.parser')
 assert 'Denis Colombi' in s.get_text(' ',strip=True),'Owner attribution missing'
 for start in [1,151,301]:
  u=site+'feeds/posts/default?alt=json&max-results=150&start-index='+str(start)
  try:
   raw,m=b.fetch(u);feed=json.loads(raw).get('feed',{})
   for e in feed.get('entry',[]):
    url=next((x['href'] for x in e.get('link',[]) if x.get('rel')=='alternate'),None)
    html=e.get('content',{}).get('$t','');title=e['title']['$t']
    if not url or not html:continue
    text=b.fr.body(html)
    if re.search(r'invit[ée]|texte (?:de|par)|rédigé par|écrit par|signé par|nous proposent|je leur laisse',title+' '+text[:1000],re.I):continue
    r=b.record(a,'French',title,text,url,e['published']['$t'][:10],{'kind':'official full-content Blogger original publication','value':e['published']['$t']},site,raw,
     {'attribution_basis':'Original blog profile explicitly names Denis Colombi. Current feed account label is Unknown; guest-introduction cues excluded; independent byline review remains pending.','feed_author_names':[x.get('name',{}).get('$t') for x in e.get('author',[])]})
    if b.accept(r):rr.append(r)
   if len(rr)>=60 or len(feed.get('entry',[]))<150:break
  except Exception as e:errors.append({'url':u,'error':str(e)});break
 return len(b.save(a,rr,dict(method='official full Blogger feed with named site profile; Unknown feed account label disclosed',errors=errors)))
def coulmont():
 a='Baptiste Coulmont';rr=[];errors=[];about='https://coulmont.com/contact/'
 raw,m=b.fetch(about);s=BeautifulSoup(raw,'html.parser');assert 'Baptiste Coulmont' in s.get_text(' ',strip=True)
 for page in range(1,8):
  u='https://coulmont.com/wp-json/wp/v2/posts?per_page=100&before=2022-11-30T00%3A00%3A00&orderby=date&order=desc&_embed=author&page='+str(page)
  try:
   raw,m=b.fetch(u);posts=json.loads(raw)
   for p in posts:
    if p.get('author')!=1 or not p.get('content',{}).get('rendered'):continue
    title=b.fr.body(p['title']['rendered']);text=b.fr.body(p['content']['rendered'])
    if re.search(r'invit[ée]|texte (?:de|par)|rédigé par|écrit par',title+' '+text[:600],re.I):continue
    if any('in english' in str(x).lower() for x in p.get('_embedded',{}).get('wp:term',[])):continue
    r=b.record(a,'French',title,text,p['link'],p['date'][:10],{'kind':'original WordPress publication','value':p['date'],'modified':p.get('modified'),'endpoint':u},about,raw,
      {'attribution_basis':'Official contact page attributes this personal blog to Baptiste Coulmont. API author account 1; public API does not resolve a named byline.','archive_author_id':1})
    if b.accept(r):rr.append(r)
   if len(rr)>=60 or len(posts)<100:break
  except Exception as e:errors.append({'url':u,'error':str(e)});break
 return len(b.save(a,rr,dict(method='original personal blog full-content API; site-level attribution disclosed',errors=errors)))
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for result in ex.map(lambda f:f(),[eolas,bortzmeyer,colombi,coulmont]):print('Special source eligible:',result,flush=True)
 b.inventory()
