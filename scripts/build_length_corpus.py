"""Build v2 length-constrained corpus from preserved sources; no model calls."""
from __future__ import annotations
import csv,json,re,hashlib,datetime,collections,sys,time,urllib.request,urllib.error,urllib.parse,threading,concurrent.futures
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'corpus_v2'; SOURCES=OUT/'sources'; RAW=SOURCES/'raw'; RECORDS=SOURCES/'records'
for d in [OUT,SOURCES,RAW,RECORDS]:d.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(ROOT/'collection'))
import blog_en as en
import blog_fr as fr
csv.field_size_limit(20000000)
WORD=re.compile(r"\b[\w]+(?:['\u2019-][\w]+)*\b")
CUTOFF='2022-11-30'
BAD=re.compile(r'guest post|co.authored|coauthor|translated by|article invit|billet invit|traduit par|co.\u00e9crit|\u8f6c\u8f7d|\u8f49\u8f09|\u7ffb\u8bd1|\u7ffb\u8b6f|^\[\u8bd1\]|^\u8bd1\u6587',re.I)
ANNOUNCE=re.compile(r'^(?:announcing|announcement|open thread|links?[: ]|link roundup|friday squid|weekly links|newsletter|podcast|concours|gagnez|gagnants|bonne ann\u00e9e|joyeux no\u00ebl|des news|revue de liens|agenda|stage de|\u53cb\u60c5\u94fe\u63a5|\u53cb\u93c8|\u535a\u5ba2\u642c\u5bb6|\u7f51\u7ad9\u516c\u544a|\u79d1\u6280\u7231\u597d\u8005\u5468\u520a)',re.I)
LOCKS=collections.defaultdict(threading.Lock);LAST={};STOPPED=set()
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else x.encode('utf8')).hexdigest()
def slug(author):return sha(author)[:16]
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def readcsv(path):
 with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def units(text,lang):return sum('\u3400'<=c<='\u9fff' for c in text) if lang=='Chinese' else len(WORD.findall(text))
def canonical_url(url):return url.split('#')[0].rstrip('/')
def eligible(r):
 n=units(r['text'],r['language'])
 return 500<=n<=3500
def fetch(url):
 url=urllib.parse.quote(url,safe=':/?=&%+#,')
 key=sha(url);path=RAW/(key+'.response');meta=RAW/(key+'.json')
 if path.exists() and meta.exists():return path.read_bytes(),json.loads(meta.read_text(encoding='utf8'))
 host=urllib.parse.urlsplit(url).netloc
 if host in STOPPED:raise RuntimeError('Host stopped after access/rate-limit response')
 with LOCKS[host]:
  time.sleep(max(0,0.55-(time.monotonic()-LAST.get(host,0))))
  for attempt in range(3):
   try:
    req=urllib.request.Request(url,headers={'User-Agent':'HumanBreadthResearch/2.0 (public text research; cached collection)','Accept':'*/*'})
    with urllib.request.urlopen(req,timeout=18) as r:
     data=r.read();m=dict(requested_url=url,final_url=r.url,status=r.status,retrieved_on=datetime.datetime.now(datetime.timezone.utc).isoformat(),sha256=sha(data))
    path.write_bytes(data);dump(meta,m);return data,m
   except urllib.error.HTTPError as e:
    if e.code in [401,403,429]:STOPPED.add(host);raise
    if e.code not in [500,502,503,504] or attempt==2:raise
   except (TimeoutError,OSError):
    if attempt==2:raise
   finally:LAST[host]=time.monotonic()
   time.sleep(2**attempt)
 raise RuntimeError('Fetch exhausted')
def record(author,lang,title,text,url,date,evidence,attribution,raw,extra=None):
 text=text.strip()
 r=dict(work_id='v2_'+sha(lang+'|'+author+'|'+canonical_url(url))[:20],language=lang,language_code={'English':'en','French':'fr','Chinese':'zh'}[lang],
  author=author,title=title,text=text,url=url,publication_date=date,date_evidence=evidence,
  attribution_evidence_url=attribution,genre='personal blog',cohort='blog_extension',register='modern '+lang,
  rights='unknown; private analysis only; no redistribution permission established',boundary_status='complete original-site article container or full-content official feed/API',
  text_sha256=sha(text),source_html_sha256=sha(raw),retrieved_on=datetime.datetime.now(datetime.timezone.utc).isoformat(),
  eligibility_status='length/date/source screened; manual review pending',manual_review_status='not manually certified',
  body_version_warning='Current source; original publication date does not certify absence of later revisions or AI assistance')
 if extra:r.update(extra)
 return r
def accept(r):
 d=r.get('publication_date','')
 if not d or d>=CUTOFF or (len(d)==7 and d>='2022-11'):return False
 if not eligible(r) or BAD.search(r['title']+(' '+r['text'][:800] if r['language']!='Chinese' else '')) or ANNOUNCE.search(r['title']):return False
 if r['language']=='Chinese' and re.search(r'(?m)^\s*(?:\u672c\u6587|\u672c\u7bc7)?(?:\u8f6c\u8f7d\u81ea|\u8f49\u8f09\u81ea|\u8f6c\u81ea|\u8b6f\u81ea|\u8bd1\u81ea)[:\uff1a ]',r['text'][:400]):return False
 if r['language']=='Chinese':
  visible=sum(c.isalnum() for c in r['text'])
  if units(r['text'],'Chinese')/max(1,visible)<0.5:return False
 return True
def save(author,rows,info=None):
 p=RECORDS/(slug(author)+'.jsonl')
 old=[json.loads(l) for l in p.read_text(encoding='utf8').split('\n') if l] if p.exists() else []
 seen={canonical_url(r['url']) for r in old}; hashes={r['text_sha256'] for r in old}
 for r in rows:
  if not accept(r):continue
  u=canonical_url(r['url'])
  if u not in seen and r['text_sha256'] not in hashes:old.append(r);seen.add(u);hashes.add(r['text_sha256'])
 tmp=p.with_suffix('.tmp');tmp.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in old),encoding='utf8');tmp.replace(p)
 if info:dump(RECORDS/(slug(author)+'.status.json'),dict(author=author,eligible=len(old),**info))
 print(json.dumps(dict(author=author,eligible=len(old)),ensure_ascii=True),flush=True)
 return old
def cached_english():
 specs=en.SOURCES
 metas=list((ROOT/'collection/blogs/english/raw').glob('*.metadata.json'))
 selected=[json.loads(l) for l in (ROOT/'collection/blogs/english/texts.jsonl').read_text(encoding='utf8').split('\n') if l]
 byhost={urllib.parse.urlsplit(s[1]).netloc:s for s in specs}
 groups=collections.defaultdict(list)
 for path in metas:
  m=json.loads(path.read_text(encoding='utf8'));u=m['url'];host=urllib.parse.urlsplit(u).netloc
  if host not in byhost:continue
  a,archive,attrib,pattern,kind=byhost[host]
  raw=path.with_name(path.name.replace('.metadata.json','.response')).read_bytes()
  try:
   if '/wp-json/' in u:
    data=json.loads(raw)
    posts=data if isinstance(data,list) else []
    for p in posts:
     if not isinstance(p,dict) or not p.get('content',{}).get('rendered'):continue
     uid=p.get('author');allow={r.get('attribution_evidence',{}).get('author_id') for r in selected if r['author']==a and isinstance(r.get('attribution_evidence'),dict)}
     if uid not in allow:continue
     body=en.plain(BeautifulSoup(p['content']['rendered'],'html.parser'));title=BeautifulSoup(p['title']['rendered'],'html.parser').get_text(' ',strip=True)
     groups[a].append(record(a,'English',title,body,p['link'],p['date'][:10],{'kind':'cached official WordPress original date','endpoint':u},attrib,raw,{'archive_author_id':uid,'source_cache_path':str(path.relative_to(ROOT))}))
   elif re.search(pattern,u) and not any(x in u for x in ['/tag/','/category/','/page/','/author/']):
    title,date,ev,body,s=en.extract(raw,u,kind)
    if en.screen(title,body,date):continue
    ma=s.find('meta',attrs={'name':'author'});name=ma.get('content','') if ma else ''
    if name and a.split()[-1].lower() not in name.lower() and not(a=='John D. Cook' and name=='John'):continue
    byline=re.search(r'(?m)^\s*By ([A-Z][^\n]{2,70})$',body)
    if a=='Bruce Schneier' and byline and 'Bruce Schneier' not in byline.group(1):continue
    groups[a].append(record(a,'English',title,body,u,date,ev,attrib,raw,{'source_cache_path':str(path.relative_to(ROOT)),'metadata_author':name}))
  except Exception:continue
 for a,rr in groups.items():save(a,rr,dict(method='offline cached English source extraction'))
def cached_chinese():
 for folder in (ROOT/'collection/blogs/chinese').iterdir():
  if not folder.is_dir() or not(folder/'manifest.json').exists():continue
  m=json.loads((folder/'manifest.json').read_text(encoding='utf8'));a=m.get('author')
  if not a:continue
  rr=[]
  for path in (folder/'raw').glob('*.html'):
   raw=path.read_bytes()
   try:data=json.loads(raw)
   except Exception:continue
   feed=data.get('feed',{});owners={x.get('name',{}).get('$t') for x in feed.get('author',[])}
   for entry in feed.get('entry',[]):
    u=next((x['href'] for x in entry.get('link',[]) if x.get('rel')=='alternate'),None)
    html=entry.get('content',{}).get('$t');names={x.get('name',{}).get('$t') for x in entry.get('author',[])}
    if not u or not html or (names and owners and not names<=owners):continue
    s=BeautifulSoup(html,'html.parser')
    for x in s.select('script,style,nav,footer,.comments'):x.decompose()
    body=s.get_text('\n',strip=True)
    rr.append(record(a,'Chinese',entry['title']['$t'],body,u,entry['published']['$t'][:10],{'kind':'cached original Blogger full-content feed','publication':entry['published']['$t']},m.get('archive_url',u),raw,{'source_cache_path':str(path.relative_to(ROOT)),'feed_author_names':list(names)}))
  save(a,rr,dict(method='offline full-content Blogger feed'))
def inventory():
 rows=readcsv(ROOT/'analysis_run/corpus/expanded_human_texts.csv')+readcsv(ROOT/'collection/output/additional_full_texts.csv')
 for path in RECORDS.glob('*.jsonl'):rows += [json.loads(l) for l in path.read_text(encoding='utf8').split('\n') if l]
 groups=collections.defaultdict(list); seen=set();rejected=collections.Counter()
 for r in rows:
  if not eligible(r):rejected['outside_length']+=1;continue
  key=(r['language'],r['author'],canonical_url(r.get('url','')) if r.get('cohort')=='blog_extension' else r.get('work_id',sha(r['text'])))
  norm=sha(re.sub(r'\s+',' ',r['text']).strip())
  if key in seen or norm in seen:rejected['duplicate']+=1;continue
  seen.update([key,norm]);groups[(r['language'],r['author'])].append(r)
 status=[dict(language=k[0],author=k[1],eligible=len(v),ready=len(v)>=30,cohort=v[0].get('cohort') or 'historical_backup') for k,v in sorted(groups.items())]
 dump(OUT/'candidate_coverage.json',status)
 dump(OUT/'status.json',dict(required_authors_per_language=30,texts_per_author=30,limits={'English':'500-3500 words','French':'500-3500 words','Chinese':'500-3500 Han characters'},ready_authors=dict(collections.Counter(x['language'] for x in status if x['ready'])),rejections=dict(rejected),stage='collecting'))
 print(json.dumps({'ready':dict(collections.Counter(x['language'] for x in status if x['ready'])),'eligible_texts':sum(len(v) for v in groups.values())},ensure_ascii=True),flush=True)
 return groups
if __name__=='__main__':
 cmd=sys.argv[1] if len(sys.argv)>1 else 'inventory'
 if cmd=='cached_en':cached_english()
 if cmd=='cached_zh':cached_chinese()
 inventory()
