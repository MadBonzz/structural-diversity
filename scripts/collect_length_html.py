"""HTML/feed acquisition from original personal sites, with cached provenance."""
import sys,json,re,hashlib,concurrent.futures,urllib.parse
from pathlib import Path
from bs4 import BeautifulSoup
import build_length_corpus as b
import collect_length_blogs as wp
def sources():
 cs=[c for c in wp.configs() if c['kind']=='html']
 for f in (b.ROOT/'collection/blogs/chinese').glob('*/manifest.json'):
  m=json.loads(f.read_text(encoding='utf8'))
  if m.get('accepted_count',0)>=30 and 'blogspot' not in m.get('archive_url',''):
   cs.append(dict(author=m['author'],language='Chinese',site=m['archive_url'],about=m['archive_url'],aliases=[m['author']],kind='html',old_folder=str(f.parent)))
 cs += [
 dict(author='Noah Smith',language='English',site='https://noahpinionblog.blogspot.com/',about='https://noahpinionblog.blogspot.com/',aliases=['Noah Smith','Noah'],kind='blogger'),
 dict(author='徐宥',language='Chinese',site='https://blog.youxu.info/',about='https://blog.youxu.info/about/',aliases=['徐宥','youxu'],kind='html'),
 dict(author='陈硕',language='Chinese',site='https://www.chenshuo.com/',about='https://www.chenshuo.com/',aliases=['陈硕','Shuo Chen'],kind='html'),
 dict(author='王建硕',language='Chinese',site='http://www.wangjianshuo.com/',about='http://www.wangjianshuo.com/',aliases=['王建硕','Jianshuo Wang'],kind='html'),
 dict(author='霍炬',language='Chinese',site='https://blog.devep.net/virushuo/',about='https://blog.devep.net/virushuo/',aliases=['霍炬','virushuo'],kind='html'),
 ]
 return [c for c in cs if c['kind']!='skip']
def get(url,c):
 for folder in [Path(c.get('old_folder','__none__'))/'raw',b.ROOT/'collection/blogs/english/raw']:
  for suffix in ['.html','.response']:
   p=folder/(b.sha(url)+suffix)
   if p.exists():return p.read_bytes(),{'cached_path':str(p)}
 return b.fetch(url)
def date(s,u):
 d,ev=b.en.extract(b'<html></html>',u,'html')[1:3]
 for e in s.select('meta[property="article:published_time"],meta[name="date"],meta[name="pubdate"],meta[itemprop="datePublished"],time'):
  v=e.get('content') or e.get('datetime') or e.get_text(' ',strip=True)
  dd=b.en.date_norm(v)
  if dd:return dd,{'kind':'original page publication metadata','value':v}
 for script in s.find_all('script',type='application/ld+json'):
  try:
   val=json.loads(script.string or script.get_text());obs=val if isinstance(val,list) else [val]
   for ob in obs:
    for x in [ob]+ob.get('@graph',[]):
     if x.get('datePublished'):
      dd=b.en.date_norm(x['datePublished'])
      if dd:return dd,{'kind':'JSON-LD datePublished','value':x['datePublished']}
  except Exception:pass
 for pattern in [r'/(20\d{2})[/-](\d{2})[/-](\d{2})(?:[/.~-]|$)',r'/(20\d{2})/(\d{2})/']:
  m=re.search(pattern,u)
  if m:return '-'.join(m.groups()),{'kind':'original dated URL','value':u}
 if curname=='拾月':
  m=re.search(r'/(\d{2})(\d{2})(\d{2})\d{2}\.html',u)
  if m:return '20'+'-'.join(m.groups()),{'kind':'original YYMMDDxx filename convention','value':u}
 if 'ploum.net' in u:
  m=re.search(r'par\s+Ploum\s+le\s+(\d{4}-\d{2}-\d{2})',s.get_text(' ',strip=True),re.I)
  if m:return m[1],{'kind':'visible author and publication dateline','value':m.group()}
 return d,ev
# curname is not used in parallel; skyue already qualifies in old corpus.
curname=''
def html(c):
 rr=[];errors=[];excluded=[];site=c['site'];host=urllib.parse.urlsplit(site).netloc.removeprefix('www.')
 try:
  about,am=get(c['about'],c)
 except Exception as e:errors.append({'url':c['about'],'error':str(e)})
 links=set()
 if c.get('old_folder'):
  p=Path(c['old_folder'])/'inventory.json'
  if p.exists():
   for r in json.loads(p.read_text(encoding='utf8')):
    if not r.get('date') or r['date']<b.CUTOFF:links.add(r['url'])
 discovery=[site]
 path=urllib.parse.urlsplit(site).path
 if path in ['','/']:
  discovery += [urllib.parse.urljoin(site,x) for x in ['archives/','archive/','sitemap.xml','sitemap-posts.xml']]
 if c['author']=='Derek Sivers':discovery.append('https://sive.rs/blog')
 if c['author']=='Eli Bendersky':discovery.append('https://eli.thegreenplace.net/archives/all')
 if c['author']=='阮一峰':discovery += ['https://www.ruanyifeng.com/blog/'+x+'/' for x in ['opinions','essays','startup']]
 if c['author']=='Ploum (Lionel Dricot)':discovery.append('https://ploum.net/index_fr.html')
 if c['author']=='Stéphane Bortzmeyer':discovery += ['https://www.bortzmeyer.org/'+str(y)+'_index.html' for y in [2018,2019,2020,2021,2022]]
 for url in discovery:
  try:
   raw,meta=get(url,c);s=BeautifulSoup(raw,'html.parser')
   if s.find('loc'):
    locs=[x.get_text(strip=True) for x in s.find_all('loc')]
    for child in [u for u in locs if u.endswith('.xml')][:5]:
     try:
      cd,cm=get(child,c);cs=BeautifulSoup(cd,'html.parser');links.update(x.get_text(strip=True) for x in cs.find_all('loc') if not x.get_text(strip=True).endswith('.xml'))
     except Exception as e:errors.append({'url':child,'error':str(e)})
    links.update(u for u in locs if not u.endswith('.xml'))
   for a in s.find_all('a',href=True):
    u=urllib.parse.urljoin(url,a['href']).split('#')[0]
    if urllib.parse.urlsplit(u).netloc.removeprefix('www.')==host:links.add(u)
  except Exception as e:errors.append({'url':url,'error':str(e)})
 links={u for u in links if urllib.parse.urlsplit(u).netloc.removeprefix('www.')==host and u.rstrip('/')!=site.rstrip('/') and
        not re.search(r'/(?:tags?|categor(?:y|ies)|page|author|archives?|about|feed|search|wp-json|wp-content)(?:/|\.|$)|\?|\.xml$|\.(?:jpg|png|pdf|zip|css|js)$',u,re.I) and
        not re.search(r'/(?:202[3-9]|20[3-9]\d)[/-]',u)}
 if c['author']=='Derek Sivers':links={u for u in links if '/book/' not in u and not re.search(r'/htl\d|/20\d\d-\d\d-',u)}
 # Metadata-only deterministic URL hash order, independent of writing quality.
 links=sorted(links,key=lambda u:b.sha('length_v2_source_order|'+u))[:1000 if c['author']=='Derek Sivers' else 300]
 for i,u in enumerate(links):
  try:
   raw,meta=get(u,c);s=BeautifulSoup(raw,'html.parser');d,ev=date(s,u)
   if not d or d>=b.CUTOFF:continue
   title=s.select_one('meta[property="og:title"]')
   title=title.get('content') if title else ((s.find('h1') or s.find('title')).get_text(' ',strip=True) if (s.find('h1') or s.find('title')) else u)
   body=None
   for sel in ['.asset-content','.entry-content','.post-content','.blog-item-content','.post-body','.article-content','.article','.gh-content','.post .content','article','.inner']:
    matches=s.select(sel)
    if matches:body=max(matches,key=lambda e:len(e.get_text()));break
   if body is None:continue
   for x in body.select('script,style,nav,footer,.comments,#comments,.post-meta,.post-footer,.entry-meta,.entry-title,.article-header,.asset-footer,.sharedaddy,.jp-relatedposts,.post-tags,.author-meta,.signature'):x.decompose()
   text=b.en.plain(body)
   ma=s.find('meta',attrs={'name':'author'});name=ma.get('content','') if ma else ''
   if name and not any(wp.norm(a) in wp.norm(name) for a in c['aliases']):excluded.append({'url':u,'reason':'different_metadata_author','name':name});continue
   r=b.record(c['author'],c['language'],title,text,u,d,ev,c['about'],raw,{'metadata_author':name,'source_cache':meta})
   if b.accept(r):rr.append(r)
   if len(rr)>=60:break
   if i%25==0:b.save(c['author'],rr,dict(method='original HTML articles',source=c,errors=errors,excluded=excluded))
  except Exception as e:errors.append({'url':u,'error':str(e)})
 rows=b.save(c['author'],rr,dict(method='original HTML articles',source=c,discovered=len(links),errors=errors,excluded=excluded))
 return dict(author=c['author'],eligible=len(rows),discovered=len(links),errors=len(errors))
def blogger(c):
 rr=[];errors=[]
 try:
  for start in [1,501,1001]:
   u=c['site'].rstrip('/')+'/feeds/posts/default?alt=json&max-results=500&start-index='+str(start)
   raw,m=b.fetch(u);data=json.loads(raw);feed=data.get('feed',{})
   for e in feed.get('entry',[]):
    url=next((x['href'] for x in e.get('link',[]) if x.get('rel')=='alternate'),None)
    html=e.get('content',{}).get('$t','');names=[x.get('name',{}).get('$t','') for x in e.get('author',[])]
    if not url or not html or not names or not all(any(wp.norm(a) in wp.norm(n) for a in c['aliases']) for n in names):continue
    body=b.fr.body(html);r=b.record(c['author'],c['language'],e['title']['$t'],body,url,e['published']['$t'][:10],{'kind':'official full Blogger feed original publication','value':e['published']['$t']},c['about'],raw,{'feed_author_names':names})
    if b.accept(r):rr.append(r)
   if len(rr)>=60 or len(feed.get('entry',[]))<500:break
 except Exception as e:errors.append({'error':str(e)})
 rows=b.save(c['author'],rr,dict(method='official Blogger full-content feed',source=c,errors=errors))
 return dict(author=c['author'],eligible=len(rows))
def main():
 cs=sources()
 if len(sys.argv)>1:cs=[c for c in cs if c['language'] in sys.argv[1:] or c['author'] in sys.argv[1:]]
 coverage=json.loads((b.OUT/'candidate_coverage.json').read_text(encoding='utf8')) if (b.OUT/'candidate_coverage.json').exists() else []
 ready={r['author'] for r in coverage if r['ready']}
 cs=[c for c in cs if c['author'] not in ready]
 b.dump(b.SOURCES/'html_candidates.json',sources())
 def run(c):return blogger(c) if c['kind']=='blogger' else html(c)
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
  for r in ex.map(run,cs):print(json.dumps(r,ensure_ascii=True),flush=True)
 b.inventory()
if __name__=='__main__':main()
