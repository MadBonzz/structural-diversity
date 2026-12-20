"""Supplemental English blog collection. Run: uv run --no-project --with beautifulsoup4 python collection/blog_en.py
Rights are unknown unless explicitly verified; private analysis only, no redistribution permission inferred.
Sampling fixed before acquisition: up to 40 eligible posts, evenly spaced through chronological inventory.
"""
import json,re,hashlib,time,urllib.request,urllib.parse,urllib.error,datetime,sys
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent/'blogs'/'english'; ROOT.mkdir(parents=True,exist_ok=True)
RAW=ROOT/'raw'; RAW.mkdir(exist_ok=True)
CUTOFF='2022-11-30'; TODAY=datetime.datetime.now(datetime.timezone.utc).isoformat()
SOURCES=[
('Paul Graham','https://www.paulgraham.com/articles.html','https://www.paulgraham.com/',r'/[^/]+\.html$','pg'),
('Lilian Weng','https://lilianweng.github.io/archives/','https://lilianweng.github.io/',r'/posts/\d{4}-','html'),
('Neel Nanda','https://www.neelnanda.io/','https://www.neelnanda.io/about',r'/blog/','html'),
('Paras Chopra','https://invertedpassion.com/','https://invertedpassion.com/about/',r'.*','wp'),
('Julia Evans','https://jvns.ca/','https://jvns.ca/',r'/blog/\d{4}/\d{2}/\d{2}/','html'),
('Bret Devereaux','https://acoup.blog/','https://acoup.blog/about-the-pedant/',r'/\d{4}/\d{2}/\d{2}/','wp'),
('John D. Cook','https://www.johndcook.com/blog/','https://www.johndcook.com/blog/about/',r'/blog/\d{4}/\d{2}/\d{2}/','html'),
('Bruce Schneier','https://www.schneier.com/blog/archives/','https://www.schneier.com/about/',r'/blog/archives/\d{4}/\d{2}/.*\.html$','html'),
('Troy Hunt','https://www.troyhunt.com/','https://www.troyhunt.com/about/',r'/[^/]+/$','html'),
('Seth Godin','https://seths.blog/','https://seths.blog/about/',r'/\d{4}/\d{2}/','wp')]
STOP=set(); LAST={}
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def fetch(url):
    key=sha(url.encode()); dest=RAW/(key+'.response')
    if dest.exists():return dest.read_bytes()
    host=urllib.parse.urlsplit(url).netloc
    if host in STOP:raise RuntimeError('Host paused after429')
    time.sleep(max(0,0.5-(time.monotonic()-LAST.get(host,0))))
    req=urllib.request.Request(url,headers={'User-Agent':'IndependentCorpusResearch/1.0 (public-source provenance; cached respectful collection)'})
    try:
        with urllib.request.urlopen(req,timeout=25) as r:
            data=r.read(); meta={'url':url,'final_url':r.url,'status':r.status,'headers':dict(r.headers),'retrieved_on':TODAY,'sha256':sha(data)}
    except urllib.error.HTTPError as e:
        if e.code==429:STOP.add(host)
        raise
    finally:LAST[host]=time.monotonic()
    dest.write_bytes(data);dump(RAW/(key+'.metadata.json'),meta);return data
def plain(node):
    for br in list(node.find_all('br')): br.replace_with('\n')
    for block in list(node.find_all(['p','div','section','h1','h2','h3','h4','h5','h6','li','blockquote','pre','table','tr'])):
        block.insert_before('\n'); block.insert_after('\n')
    text=node.get_text('',strip=False)
    text='\n'.join(line.rstrip() for line in text.splitlines())
    return re.sub(r'\n(?:[ \t]*\n){2,}','\n\n',text).strip()
def date_norm(v):
    if not v:return None
    v=str(v).strip()
    m=re.search(r'(\d{4})[-/](\d{2})[-/](\d{2})',v)
    if m:return '-'.join(m.groups())
    for fmt in ['%B %d, %Y','%B %Y','%b %d, %Y','%m/%d/%y']:
        try:
            d=datetime.datetime.strptime(v,fmt)
            return d.strftime('%Y-%m' if fmt=='%B %Y' else '%Y-%m-%d')
        except ValueError:pass
    return None
def extract(data,url,kind):
    s=BeautifulSoup(data,'html.parser')
    title=(s.select_one('article.post h2.entry') or s.find('h1') or s.find('title'))
    title=title.get_text(' ',strip=True) if title else ''
    canonical=s.find('link',rel='canonical')
    published=None;evidence=None
    for a in s.find_all('meta'):
        if a.get('property') in ['article:published_time','og:published_time'] or a.get('name') in ['date','pubdate','DC.date.issued']:
            published=date_norm(a.get('content'));evidence={'kind':'published_meta','value':a.get('content')};break
    if not published:
        for script in s.find_all('script',type='application/ld+json'):
            try:
                val=json.loads(script.string or script.get_text())
                for item in (val if isinstance(val,list) else [val]):
                    for ob in ([item]+item.get('@graph',[]) if isinstance(item,dict) else []):
                        if ob.get('datePublished'):
                            published=date_norm(ob['datePublished']);evidence={'kind':'JSON-LD datePublished','value':ob['datePublished']};break
            except (ValueError,TypeError):pass
    if not published:
        t=s.find('time')
        if t:
            published=date_norm(t.get('datetime') or t.get_text(' ',strip=True));evidence={'kind':'time element','value':str(t)}
    if not published:
        m=re.search(r'/(\d{4})[/-](\d{2})[/-](\d{2})(?:[/-]|$)',url)
        if m:published='-'.join(m.groups());evidence={'kind':'dated original-site URL','value':url}
    if kind=='pg':
        node=max(s.find_all('font'),key=lambda x:len(x.get_text()),default=None)
        if node:
            m=re.search(r'\b('+'|'.join(['January','February','March','April','May','June','July','August','September','October','November','December'])+r') (\d{4})\b',node.get_text(' ',strip=True)[:500])
            if m:published=date_norm(m.group(0));evidence={'kind':'visible month-year dateline','value':m.group(0),'precision':'month'}
    else:
        node=None
        for sel in ['.post-content','.entry-content','.blog-item-content','.sqs-html-content','article.post .article','.post-body','.gh-content','article .content','article:not(.comment)']:
            cand=s.select(sel)
            if cand:node=max(cand,key=lambda x:len(x.get_text()));break
    if node is None:return title,published,evidence,'',s
    for x in node.select('script,style,nav,form,footer,.comments,#comments,.sharedaddy,.jp-relatedposts,.post-tags,.post-footer,.toc,.copy-code,.entry-tags,.posted,.schneier-share,h2.entry,.comment-list,article.comment'):
        x.decompose()
    for x in node.find_all('img'):
        if x.get('alt'):x.replace_with('[Image: '+x['alt']+']')
        else:x.decompose()
    text=plain(node)
    text=re.sub(r'\n{3,}','\n\n',text)
    return title,published,evidence,text,s
def sample(rows,n=40):
    rows=sorted(rows,key=lambda r:(r['publication_date'],r['url']))
    return rows if len(rows)<=n else [rows[round(i*(len(rows)-1)/(n-1))] for i in range(n)]
def record(author,url,title,text,date,evidence,attrib,raw,kind,author_evidence):
    return dict(author=author,language='English',language_code='en',title=title,text=text,url=url,publication_date=date,
      date_evidence=evidence,attribution_evidence_url=attrib,attribution_evidence=author_evidence,genre='personal professional blog',
      rights='unknown; private analysis only; redistribution permission not established',rights_url=None,
      source_html_sha256=sha(raw),text_sha256=sha(text.encode()),retrieved_on=TODAY,manual_review_status='pending manual review',
      eligibility_status='automatically screened pre-cutoff original-site post; not proof of no AI',source_format=kind,body_version_warning='Current source response; early original publication date does not certify this body was unchanged before cutoff',
      extraction_limitations='Images represented by alt text; HTML code/math kept as plain source text where possible; visual equations and diagrams need review.')
def run_author(spec):
    author,archive,attrib,pattern,kind=spec; slug=re.sub('[^a-z0-9]+','_',author.lower()); out=ROOT/slug;out.mkdir(exist_ok=True)
    inventory=[];eligible=[];errors=[]; excluded=[]; seen=set()
    try:fetch(attrib)
    except Exception as e:errors.append({'url':attrib,'error':str(e)})
    if kind=='wp':
        base=urllib.parse.urlsplit(archive);api=base.scheme+'://'+base.netloc+('/blog' if author=='John D. Cook' else '')+'/wp-json/wp/v2/posts'
        for page in range(1,101):
            endpoint=api+'?per_page=100&page='+str(page)+'&before=2022-11-30T00:00:00&orderby=date&order=asc'
            try:raw=fetch(endpoint); posts=json.loads(raw)
            except Exception as e:errors.append({'url':endpoint,'error':str(e)});break
            if not posts:break
            for p in posts:
                if not isinstance(p,dict) or 'content' not in p:continue
                url=p['link']; title=BeautifulSoup(p['title']['rendered'],'html.parser').get_text(' ',strip=True)
                date=p['date'][:10]; text=plain(BeautifulSoup(p['content']['rendered'],'html.parser'))
                item={'url':url,'title':title,'publication_date':date,'wp_author_id':p.get('author'),'endpoint':endpoint};inventory.append(item)
                reason=screen(title,text,date)
                if author=='Bruce Schneier':
                    byline=re.search(r'(?m)^\s*By ([A-Z][^\n]{2,70})$',text)
                    if byline and 'Bruce Schneier' not in byline.group(1): reason='Republished text with external byline: '+byline.group(1)
                if author=='Paras Chopra' and title=='Black Tuesday (11 September)': reason='Manual spot check: poem, outside professional prose stratum'
                if reason:excluded.append(dict(item,reason=reason));continue
                # WP author identity must be resolved; guest author mismatch excluded.
                uid=p.get('author'); au=api.rsplit('/posts',1)[0]+'/users/'+str(uid)
                try: user=json.loads(fetch(au)); name=user.get('name','')
                except Exception as e:errors.append({'url':au,'error':str(e)});name=''
                surname=author.split()[-1].lower()
                if surname not in name.lower() and not (author=='Paras Chopra' and name.lower()=='paras') and not(author=='Seth Godin' and name.lower()=='seth'):
                    excluded.append(dict(item,reason='Unresolved or different WordPress author: '+name));continue
                eligible.append(record(author,url,title,text,date,{'kind':'WordPress original-site API date','value':p['date'],'endpoint':endpoint},au,raw,'WordPress JSON',{'name':name,'author_id':uid}))
    else:
        links=set(); pages=[archive]
        if (out/'discovered_links.json').exists():
            try: links.update(json.loads((out/'discovered_links.json').read_text(encoding='utf8')))
            except ValueError: pass
        if (out/'inventory.json').exists():
            try: links.update(r['url'] for r in json.loads((out/'inventory.json').read_text(encoding='utf8')))
            except (ValueError,KeyError): pass
        # Archive pagination and sitemaps are inventory aids, not evidence of authorship.
        for u in [urllib.parse.urljoin(archive,'/sitemap.xml'),urllib.parse.urljoin(archive,'/sitemap-posts.xml')]:
            try:
                raw=fetch(u); sx=BeautifulSoup(raw,'xml') if False else BeautifulSoup(raw,'html.parser')
                for loc in sx.find_all('loc'):
                    v=loc.get_text(strip=True)
                    if v.endswith('.xml'):
                        try:
                            child=BeautifulSoup(fetch(v),'html.parser')
                            links.update(x.get_text(strip=True) for x in child.find_all('loc') if not x.get_text(strip=True).endswith('.xml'))
                        except Exception as e:errors.append({'url':v,'error':str(e)})
                    else:links.add(v)
            except Exception as e:errors.append({'url':u,'error':str(e)})
        for page in pages:
            try:
                ss=BeautifulSoup(fetch(page),'html.parser')
                for a in ss.find_all('a',href=True):
                    v=urllib.parse.urljoin(page,a['href']).split('#')[0].split('?')[0]
                    if urllib.parse.urlsplit(v).netloc==urllib.parse.urlsplit(archive).netloc:links.add(v)
            except Exception as e:errors.append({'url':page,'error':str(e)})
        candidate_links=sorted(u for u in links if re.search(pattern,u) and u!=archive and not re.search(r'/(202[3-9]|20[3-9]\\d)[/-]',u))
        dump(out/'discovered_links.json',candidate_links)
        if len(candidate_links)>400:
            candidate_links=[candidate_links[round(i*(len(candidate_links)-1)/399)] for i in range(400)]
        for url in candidate_links:
            if not re.search(pattern,url) or url==archive:continue
            if any(x in url for x in ['/tag/','/tags/','/category/','/categories/','/page/','/author/']):continue
            if re.search(r'/(202[3-9]|20[3-9]\d)[/-]',url):continue
            try:
                raw=fetch(url);title,date,evidence,text,ss=extract(raw,url,kind)
                item={'url':url,'title':title,'publication_date':date};inventory.append(item)
                reason=screen(title,text,date)
                if author=='Bruce Schneier':
                    byline=re.search(r'(?m)^\s*By ([A-Z][^\n]{2,70})$',text)
                    if byline and 'Bruce Schneier' not in byline.group(1): reason='Republished text with external byline: '+byline.group(1)
                if reason:excluded.append(dict(item,reason=reason));continue
                meta=ss.find('meta',attrs={'name':'author'}); authorname=meta.get('content') if meta else None
                visible=ss.get_text(' ',strip=True)[:3000]
                if authorname and author.split()[-1].lower() not in authorname.lower() and not(author=='John D. Cook' and authorname=='John'):
                    excluded.append(dict(item,reason='Different metadata author: '+authorname));continue
                if re.search(r'\b(guest post|co-authored|coauthored|translated by)\b',title+' '+text[:1000],re.I):
                    excluded.append(dict(item,reason='Guest/coauthored/translated cue'));continue
                eligible.append(record(author,url,title,text,date,evidence,attrib,raw,'HTML',{'meta_author':authorname,'site_attribution_url':attrib,'identity_basis':'Meta author John is site owner John D. Cook per official about page' if author=='John D. Cook' and authorname=='John' else 'Original personal site plus metadata where available'}))
            except Exception as e:errors.append({'url':url,'error':str(e)})
    unique=[]; hashes=set()
    for row in eligible:
        if row['text_sha256'] in hashes:
            excluded.append({'url':row['url'],'title':row['title'],'reason':'Exact extracted-text duplicate'}); continue
        hashes.add(row['text_sha256']); unique.append(row)
    eligible=unique
    chosen=sample(eligible)
    dump(out/'inventory.json',inventory);dump(out/'exclusions.json',excluded);dump(out/'errors.json',errors)
    with (out/'texts.jsonl').open('w',encoding='utf8') as f:
        for r in chosen:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    summary={'author':author,'archive':archive,'attribution_url':attrib,'discovered_posts':len(inventory),'eligible_before_sampling':len(eligible),'collected':len(chosen),'exclusions':len(excluded),'errors':len(errors),'meets_30':len(chosen)>=30}
    dump(out/'summary.json',summary);print(json.dumps(summary),flush=True);return chosen,summary
def screen(title,text,date):
    if not date:return 'Unknown original publication date'
    if date>=CUTOFF:return 'On/after cutoff'
    if len(date)==7 and date>=CUTOFF[:7]: return 'Month-only date overlaps cutoff; cannot certify strictly earlier'
    if len(text.split())<150:return 'Short or flagrantly incomplete extraction (<150 whitespace tokens)'
    if re.search(r'^(announcing|announcement|weekly update|friday squid|friday links|link roundup|fireside friday|podcast|interlude)',title,re.I):return 'Announcement/link roundup/interlude excluded by preannounced policy'
    if re.search(r'\b(guest post|co-authored|coauthored|translated by)\b',title+' '+text[:1000],re.I):return 'Guest/coauthored/translated cue'
    return None
if __name__=='__main__':
    allrows=[]; summaries=[]
    for spec in SOURCES:
        if len(sys.argv)>1 and sys.argv[1].lower() not in spec[0].lower():continue
        rows,summary=run_author(spec);allrows.extend(rows);summaries.append(summary)
    # Never overwrite combined files for a single-author checkpoint.
    if len(sys.argv)==1:
        with (ROOT/'texts.jsonl').open('w',encoding='utf8') as f:
            for row in allrows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        dump(ROOT/'summary.json',{'retrieved_on':TODAY,'sampling':'max40 chronological evenly spaced eligible inventory; no quality/popularity preference','cutoff_exclusive':CUTOFF,'authors':summaries,'total':len(allrows),'manual_certification':False})
