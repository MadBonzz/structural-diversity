import json,re,hashlib,time,urllib.request,urllib.parse,datetime
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).parent/'blogs'/'chinese'
SITES=[('拾月','https://www.skyue.com/archives.html','Simplified'),('Fatesinger','https://fatesinger.com/archive','Simplified'),('叶小明','https://vimin.cc/archives.html','Simplified'),('李迟','https://lisanch.github.io/archives/','Simplified'),('道貌岸然','https://blog.liuf.net/archives/','Simplified'),('Yukun Wu','https://www.yukunwu.com/','Simplified'),('罗磊','https://luolei.org/','Simplified'),('Huli','https://life.huli.tw/','Traditional'),('王傳','https://wangchuan0123.blogspot.com/','Traditional'),('hangmiao','https://hangmiao.blogspot.com/','Simplified')]
SITES += [('蘇益賢','https://headshrinkerspocket.blogspot.com/','Traditional'),('Jesse','https://psychmemorandum.blogspot.com/','Traditional'),('吳國裕','https://kuoyuwo-life.blogspot.com/','Traditional'),('顏志龍','https://dragon1943.blogspot.com/','Traditional'),('陳姝蓉','https://sjc63.blogspot.com/','Traditional')]
POLICY={'cutoff':'2022-11-30','maximum_posts':40,'sampling':'sort inventory by discovered date then URL, choose 40 evenly spaced ranks; fill exclusions from remaining chronological ranks','exclusions':'unknown/post-cutoff date, fewer than 250 body characters, explicit translation/repost/announcement titles','rights':'unknown; private research analysis only','historical_limitation':'current-page publication claims, not archived proof of body existence or non-AI','review':'provisional; manual completeness and authorship review pending'}
def fetch(u,p):
 f=p/'raw'/(hashlib.sha256(u.encode()).hexdigest()+'.html');f.parent.mkdir(exist_ok=True)
 if f.exists():return f.read_bytes()
 time.sleep(.4)
 with urllib.request.urlopen(urllib.request.Request(urllib.parse.quote(u,safe=':/?=&%+#'),headers={'User-Agent':'HumanBreadthResearch/1.0'}),timeout=10) as r:d=r.read()
 f.write_bytes(d);return d
def date(s,u):
 for e in s.select('meta[property="article:published_time"],meta[name="date"],meta[itemprop="datePublished"],time'):
  v=e.get('content') or e.get('datetime') or e.get_text(' ',strip=True);m=re.search(r'(20\d{2})[-/年.](\d{1,2})[-/月.](\d{1,2})',v)
  if m:return '-'.join([m[1],m[2].zfill(2),m[3].zfill(2)]),'current site publication metadata/time: '+v
 m=re.search(r'/(20\d{2})/(\d{1,2})/(\d{1,2})',u)
 if m:return '-'.join([m[1],m[2].zfill(2),m[3].zfill(2)]),'current original URL date'
 return None,None
def run(a,archive,reg):
 p=ROOT/hashlib.sha256(a.encode()).hexdigest()[:12];p.mkdir(parents=True,exist_ok=True)
 report=dict(author=a,archive_url=archive,register=reg,occupation='unverified',errors=[],exclusions=[],policy=POLICY);items={};rows=[]
 def save():
  report.update(discovered_count=len(items),accepted_count=len(rows),meets_30=len(rows)>=30)
  (p/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
  (p/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
 try:
  s=BeautifulSoup(fetch(archive,p),'html.parser')
  if 'blogspot.com' in archive:
   feed=archive+'feeds/posts/default?alt=json&max-results=500';data=json.loads(fetch(feed,p))
   for e in data.get('feed',{}).get('entry',[]):
    u=next((x['href'] for x in e['link'] if x['rel']=='alternate'),None)
    if u:items[u]=dict(title=e['title']['$t'],date=e['published']['$t'][:10],body=e.get('content',{}).get('$t',''),feed=feed)
  else:
   pages=[(archive,s)]
   if urllib.parse.urlsplit(archive).path in ['','/']:
    for suffix in ['archives/','sitemap.xml']:
     u=urllib.parse.urljoin(archive,suffix)
     try:pages.append((u,BeautifulSoup(fetch(u,p),'html.parser')))
     except Exception as e:report['errors'].append(dict(url=u,error=str(e)))
   for page,s in pages:
    for e in s.find_all(['a','loc']):
     u=urllib.parse.urljoin(page,e.get('href') or e.get_text(strip=True));t=e.get_text(' ',strip=True)
     if urllib.parse.urlsplit(u).netloc!=urllib.parse.urlsplit(archive).netloc or not t or u.rstrip('/')==archive.rstrip('/'):continue
     if re.search(r'/(tag|category|page|archives?|about|links|feed)(/|\.|$)|#|\?',u):continue
     d,_=date(BeautifulSoup('','html.parser'),u);m=re.search(r'/(\d{2})(\d{2})(\d{2})\d{2}\.html',u)
     if m:d='20'+m[1]+'-'+m[2]+'-'+m[3]
     if not d:
      year=e.find_previous(['h2','h3','h4'])
      ym=re.search(r'20\d{2}',year.get_text() if year else '')
      if ym:d=ym[0]+'-01-01'
     items.setdefault(u,dict(title=t,date=d))
  (p/'inventory.json').write_text(json.dumps([dict(url=u,**{k:v for k,v in c.items() if k!='body'}) for u,c in items.items()],ensure_ascii=False,indent=2),encoding='utf8')
  elig=sorted([u for u,c in items.items() if not c['date'] or c['date']<POLICY['cutoff']],key=lambda u:(items[u]['date'] or u,u));n=len(elig)
  ranks=sorted(set(round(i*(n-1)/39) for i in range(min(n,40)))) if n else []
  for count,i in enumerate(ranks+[i for i in range(n) if i not in ranks]):
   if len(rows)>=40:break
   u=elig[i];c=items[u]
   try:
    raw=fetch(u,p);s=BeautifulSoup(raw,'html.parser');d,ev=date(s,u)
    if 'body' in c:b=BeautifulSoup(c['body'],'html.parser');d=c['date'];ev='current official Blogger feed published field';t=c['title']
    else:b=next((s.select_one(q) for q in ['.colonel','.post-content','.entry-content','.article-content','.post-body','.post .content','article'] if s.select_one(q)),None);t=(s.select_one('meta[property="og:title"]').get('content') if s.select_one('meta[property="og:title"]') else c['title'])
    if not d or d>=POLICY['cutoff']:report['exclusions'].append(dict(url=u,reason='unknown/post-cutoff date'));continue
    if b is None:report['exclusions'].append(dict(url=u,reason='no article container'));continue
    for e in b.select('script,style,nav,footer,.comments,#comments,.post-meta,.post-footer,.markerPro--addon,.supplementalPostContent'):e.decompose()
    text=b.get_text('\n',strip=True)
    if len(text)<250 or re.search(r'转载|轉載|翻译|翻譯|^\[译\]|^译文|友情链接|友鏈|博客搬家|网站公告|客座|清单|清單|^a/s/l|再次开通博客',t):report['exclusions'].append(dict(url=u,title=t,reason='short/nonoriginal/announcement'));continue
    rows.append(dict(author=a,language='Chinese',language_code='zh',register=reg,title=t,text=text,url=u,publication_date=d,date_evidence=ev,attribution_evidence_url=archive,genre='personal blog; mixed topics',rights='unknown; private analysis only; no redistribution permission established',rights_url=None,source_html_sha256=hashlib.sha256(raw).hexdigest(),text_sha256=hashlib.sha256(text.encode()).hexdigest(),retrieved_on=datetime.datetime.now(datetime.timezone.utc).isoformat(),manual_review_status='pending completeness, single authorship and originality',eligibility_status='provisional current-site date before cutoff'))
   except Exception as e:report['errors'].append(dict(url=u,error=str(e)))
   save()
   if count%20==0:print(a,len(rows),'of',n,flush=True)
 except Exception as e:report['errors'].append(dict(url=archive,error=str(e)))
 save();print(a,len(rows),flush=True);return report
if __name__=='__main__':
 ROOT.mkdir(parents=True,exist_ok=True);(ROOT/'policy.json').write_text(json.dumps(POLICY,ensure_ascii=False,indent=2),encoding='utf8');reports=[]
 for args in SITES:
  reports.append(run(*args));(ROOT/'manifest.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf8')
