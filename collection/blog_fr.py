"""French blog collection: public WordPress archives, strict original-date cutoff.
Run: uv run --no-project --with beautifulsoup4 python collection/blog_fr.py
Archive eligibility is provisional until individual authorship/language review.
"""
import concurrent.futures, datetime, hashlib, json, re, time, urllib.request, urllib.error, urllib.parse
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent/'blogs'/'french'
CUTOFF='2022-11-30'
MAX_POSTS=40
MIN_POSTS=30
ANNOUNCE=re.compile(r'^(?:concours|gagnez|gagnants|bonne année|joyeux noël|des news|pause|newsletter|revue de liens|agenda|stage de|j.organise)',re.I)
GUEST=re.compile(r'(?:article invité|billet invité|guest post|traduit par|traduction de|coécrit|co-écrit)',re.I)
STOPPED_HOSTS=set()
NOW=datetime.datetime.now(datetime.timezone.utc).isoformat()
def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
def digest(data): return hashlib.sha256(data).hexdigest()
def get(url,folder):
    key=digest(url.encode()); dest=folder/'raw'/key
    dest.parent.mkdir(parents=True,exist_ok=True)
    meta=dest.with_suffix('.json')
    if dest.exists() and meta.exists(): return dest.read_bytes(),json.loads(meta.read_text(encoding='utf8'))
    host=urllib.parse.urlsplit(url).netloc
    if host in STOPPED_HOSTS:raise RuntimeError('Host paused following HTTP429')
    time.sleep(0.7)
    req=urllib.request.Request(url,headers={'User-Agent':'IndependentCorpusResearch/1.0 (public-source provenance; noncommercial private analysis)'})
    try: response=urllib.request.urlopen(req,timeout=60)
    except urllib.error.HTTPError as e:
        if e.code==429:STOPPED_HOSTS.add(host)
        raise
    with response as r:
        data=r.read(); m={'requested_url':url,'resolved_url':r.url,'status':r.status,'retrieved_on':datetime.datetime.now(datetime.timezone.utc).isoformat(),'headers':dict(r.headers),'sha256':digest(data)}
    dest.write_bytes(data);dump(meta,m)
    return data,m
def body(html):
    html=re.sub(r'\[/?(?:et_pb_\w+|vc_\w+|fusion_\w+|caption|gallery|audio|video)(?:[^\]]*)\]','',html)
    soup=BeautifulSoup(html,'html.parser')
    for item in soup(['script','style','noscript','iframe']):
        if item.name=='script' and 'math/tex' in item.get('type',''): item.replace_with(' '+item.get_text()+' ')
        else: item.decompose()
    for p in soup.find_all(['p','div','li','h1','h2','h3','h4','blockquote','pre','tr','br']): p.append('\n')
    text=soup.get_text('',strip=False)
    return re.sub(r'\n[ \t]*\n(?:[ \t]*\n)+','\n\n',text).strip()
def sample(items):
    items=sorted(items,key=lambda x:(x['date'],x['link']))
    if len(items)<=MAX_POSTS:return items
    return [items[(i*(len(items)-1))//(MAX_POSTS-1)] for i in range(MAX_POSTS)]
def collect_eolas(c):
    folder=ROOT/c['id'];folder.mkdir(exist_ok=True)
    rows=[];exclusions=[]
    try:
        archive_url=c['site']+'multitoc/cat';data,am=get(archive_url,folder)
        soup=BeautifulSoup(data,'html.parser'); found={}
        for a in soup.find_all('a',href=True):
            u=a['href'];m=re.search(r'/post/(\d{4})/(\d{2})/(\d{2})/',u)
            if m:
                date='-'.join(m.groups());found[u]={'url':u,'link':u,'title':a.get_text(' ',strip=True),'date':date,'archive_url':archive_url,'archive_sha256':am['sha256']}
        inventory=list(found.values());dump(folder/'inventory.json',inventory)
        eligible=[x for x in inventory if x['date']<CUTOFF and not ANNOUNCE.search(x['title'])]
        selected=sample(eligible);dump(folder/'sampling.json',{'policy':'date-and-URL sorted equal-rank <=40 sample with endpoints; no text-quality ranking or replacement','eligible_archive_count':len(eligible),'selected':selected})
        for x in selected:
            try:
                data,meta=get(x['url'],folder);p=BeautifulSoup(data,'html.parser');info=p.select_one('.post-info')
                byline=info.get_text(' ',strip=True) if info else ''
                if not re.search(r'^Par\s+Eolas\s',byline):exclusions.append(dict(x,exclusion_reason='non_Eolas_or_missing_explicit_byline',byline=byline));continue
                parts=p.select('.post-excerpt, .post-content');text='\n\n'.join(body(str(part)) for part in parts)
                if len(re.findall(r'\S+',text))<100 or GUEST.search(text[:1500]):exclusions.append(dict(x,exclusion_reason='short_or_guest_translation_marker'));continue
                rows.append({'author':c['author'],'language':'French','language_code':'fr','title':x['title'],'text':text,'url':x['url'],'publication_date':x['date'],'date_evidence':{'kind':'canonical URL date plus visible post metadata','byline_and_date':byline,'source_url':x['url'],'caveat':'original publication date; later edits not ruled out; not proof of no AI'},'attribution_evidence_url':c['attribution_evidence_url'],'post_byline':byline,'genre':'blog; legal explanation; courtroom narrative','rights':c['rights'],'rights_url':None,'source_html_sha256':meta['sha256'],'text_sha256':digest(text.encode()),'retrieved_on':meta['retrieved_on'],'manual_review_status':'pending independent language/originality/completeness review; explicit Eolas byline checked','eligibility_status':'provisional_pre_cutoff_fulltext'})
                (folder/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
            except Exception as e:exclusions.append(dict(x,exclusion_reason='fetch_or_extraction_error',error=repr(e)))
        report={'author':c['author'],'status':'provisional_collection_complete' if len(rows)>=30 else 'replacement_required_under_30','inventory_count':len(inventory),'sample_count':len(selected),'fulltext_count':len(rows),'exclusion_count':len(exclusions)}
    except Exception as e:report={'author':c['author'],'status':'access_or_inventory_blocked','error':repr(e),'fulltext_count':len(rows)}
    dump(folder/'report.json',report);dump(folder/'exclusions.json',exclusions);print(json.dumps(report,ensure_ascii=False),flush=True);return report

def collect(c):
    if c['id']=='maitre_eolas':return collect_eolas(c)
    folder=ROOT/c['id'];folder.mkdir(exist_ok=True)
    inventory=[]; exclusions=[]; rows=[];report={'author':c['author'],'started_on':NOW,'status':'started'}
    dump(folder/'report.json',report)
    try:
        try: get(c['attribution_evidence_url'],folder)
        except Exception as e: report['attribution_page_fetch_error']=repr(e)
        for page in range(1,201):
            url=c['site'].rstrip('/')+'/wp-json/wp/v2/posts?per_page=100&before=2022-11-30T00%3A00%3A00&orderby=date&order=asc&_embed=author&_fields=id,date,modified,link,title,author,_links,_embedded&page='+str(page)
            try:data,meta=get(url,folder)
            except urllib.error.HTTPError as e:
                if e.code==400 and page>1:
                    error_body=e.read().decode('utf8',errors='replace')
                    if 'rest_post_invalid_page_number' in error_body:break
                    raise RuntimeError('Unexpected archive HTTP400: '+error_body) from e
                raise
            posts=json.loads(data)
            if not isinstance(posts,list):raise ValueError('Archive endpoint did not return a post list')
            for p in posts:
                authors=p.get('_embedded',{}).get('author',[])
                author_names=[a.get('name','') for a in authors]
                entry={'id':p['id'],'url':p['link'],'title':body(p.get('title',{}).get('rendered','')),'date':p.get('date',''),'modified':p.get('modified',''),'author_id':p.get('author'),'archive_author_names':author_names,'archive_url':url,'archive_sha256':meta['sha256']}
                inventory.append(entry)
                dump(folder/'inventory.json',inventory)
            if len(posts)<100:break
        else:raise ValueError('Archive exceeds 200-page bound; inventory incomplete, collection halted')
        eligible=[]
        for x in inventory:
            reason=None
            if not x['date'] or x['date'][:10]>=CUTOFF:reason='missing_or_post_cutoff_publication_date'
            elif ANNOUNCE.search(x['title']):reason='announcement_or_link_roundup_title'
            elif len(x['archive_author_names'])>1:reason='multiple_archive_authors'
            elif c.get('allowed_archive_author_ids') and x['author_id'] not in c['allowed_archive_author_ids']:reason='different_archive_author_guest_post'
            elif c.get('allowed_archive_author_names') and x['archive_author_names'] and any(n not in c['allowed_archive_author_names'] for n in x['archive_author_names']):reason='different_archive_author_guest_post'
            if reason:exclusions.append(dict(x,exclusion_reason=reason))
            else:eligible.append(x)
        selected=sample([dict(x,date=x['date'],link=x['url']) for x in eligible]);dump(folder/'sampling.json',{'policy':'Sort by original publication date then canonical URL; if more than 40 select integer-floor equally spaced ranks including endpoints. No text-quality ranking or sample replacement.','eligible_archive_count':len(eligible),'selected':selected})
        for x in selected:
            try:
                data,meta=get(x['url'],folder)
                # API content contains the article only, excluding reader comments/navigation.
                api_url=c['site'].rstrip('/')+'/wp-json/wp/v2/posts/'+str(x['id'])+'?_fields=id,date,modified,content'
                payload,api_meta=get(api_url,folder);p=json.loads(payload)
                html=p.get('content',{}).get('rendered','');text=body(html)
                reason=None
                if p.get('date','')[:10]>=CUTOFF:reason='post_cutoff_original_date'
                elif len(re.findall(r'\S+',text))<100:reason='body_less_than_100_whitespace_tokens_or_incomplete'
                elif GUEST.search(text[:1500]):reason='guest_translation_or_coauthor_marker'
                elif p.get('content',{}).get('protected'):reason='protected_content'
                if reason:exclusions.append(dict(x,exclusion_reason=reason));continue
                rows.append({'author':c['author'],'language':'French','language_code':'fr','title':x['title'],'text':text,'url':x['url'],'publication_date':p.get('date','')[:10],'date_evidence':{'kind':'WordPress original date field','value':p.get('date'),'modified':p.get('modified'),'source_url':api_url,'caveat':'Current page may have later edits; original date is not proof of no AI use'},'attribution_evidence_url':c['attribution_evidence_url'],'archive_author_names':x['archive_author_names'],'archive_author_id':x['author_id'],'genre':'blog; '+c['occupation_topics'],'rights':c['rights'],'rights_url':c['rights_url'],'source_html_sha256':meta['sha256'],'source_api_sha256':api_meta['sha256'],'extracted_content_html_sha256':digest(html.encode()),'text_sha256':digest(text.encode()),'retrieved_on':meta['retrieved_on'],'manual_review_status':'pending individual language, authorship, originality, and completeness review','eligibility_status':'provisional_pre_cutoff_fulltext; not yet manually certified'})
                (folder/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
            except Exception as e:
                exclusions.append(dict(x,exclusion_reason='fetch_or_extraction_error',error=repr(e)))
        report.update(status='provisional_collection_complete' if len(rows)>=MIN_POSTS else 'replacement_required_under_30',inventory_count=len(inventory),archive_eligible_count=len(eligible),sample_count=len(selected),fulltext_count=len(rows),exclusion_count=len(exclusions))
    except Exception as e:report.update(status='access_or_inventory_blocked',error=repr(e),inventory_count=len(inventory),fulltext_count=len(rows))
    dump(folder/'exclusions.json',exclusions);dump(folder/'report.json',report)
    print(json.dumps(report,ensure_ascii=False),flush=True)
    return report
def finalize():
    candidates=json.loads((ROOT/'candidates.json').read_text(encoding='utf8'));allrows=[];reports=[]
    for c in candidates:
        folder=ROOT/c['id'];path=folder/'texts.jsonl'
        if not folder.exists():continue
        report=json.loads((folder/'report.json').read_text(encoding='utf8')) if (folder/'report.json').exists() else {'author':c['author']}
        rows=[json.loads(line) for line in path.read_text(encoding='utf8').splitlines() if line] if path.exists() else []
        api_verified=0
        for r in rows:
            names=r.get('archive_author_names',[]);allowed=c.get('allowed_archive_author_names')
            if names and allowed and all(n in allowed for n in names):
                api_verified+=1
                if not r.get('post_byline_texts'):r['attribution_check']='WordPress archive author name matches observed official author account; canonical HTML byline absent'
        report['per_post_api_author_verified_count']=api_verified
        if path.exists():path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
        dump(folder/'report.json',report)
        if len(sys.argv)>2 and c['id'] not in sys.argv[2:]:
            reports.append(report)
            if len(rows)>=MIN_POSTS:allrows.extend(rows)
            continue
        vetted=[];removed=json.loads((folder/'attribution_exclusions.json').read_text(encoding='utf8')) if (folder/'attribution_exclusions.json').exists() else []
        for r in rows:
            if re.search(r'^(?:amis visiteurs.*bienvenue|voilà.*c.est parti|bienvenue sur|des news)',r['title'],re.I):
                removed.append({'url':r['url'],'reason':'site_welcome_or_announcement'});continue
            raw=folder/'raw'/digest(r['url'].encode())
            if not raw.exists():raise ValueError('Missing canonical raw HTML '+r['url'])
            assert digest(raw.read_bytes())==r['source_html_sha256']
            assert digest(r['text'].encode())==r['text_sha256']
            assert r['publication_date']<CUTOFF
            cleaned=re.sub(r'\[/?(?:et_pb_\w+|vc_\w+|fusion_\w+|caption|gallery|audio|video)(?:[^\]]*)\]','',r['text']).strip()
            if cleaned!=r['text']:
                r['text']=cleaned;r['text_sha256']=digest(cleaned.encode());r['layout_shortcodes_removed']=True
            if len(re.findall(r'\S+',r['text']))<100:
                removed.append({'url':r['url'],'reason':'fewer_than_100_tokens_after_layout_shortcode_cleanup'});continue
            soup=BeautifulSoup(raw.read_bytes(),'html.parser')
            bylines=[x.get_text(' ',strip=True) for x in soup.select('a[rel=author],.entry-author,.meta-author,.vcard.author')]
            bylines=list(dict.fromkeys(x for x in bylines if x))
            if c['id']=='maitre_eolas':bylines=[r.get('post_byline','')]
            aliases=c.get('allowed_html_author_aliases',[])
            names=r.get('archive_author_names',[])
            allowed=c.get('allowed_archive_author_names')
            if (allowed and any(n and n not in allowed for n in names)) or (c.get('allowed_archive_author_ids') and r.get('archive_author_id') not in c['allowed_archive_author_ids']):
                removed.append({'url':r['url'],'reason':'guest_archive_author','bylines':names});continue
            if bylines and aliases and not any(any(alias in b.lower() for alias in aliases) for b in bylines):
                removed.append({'url':r['url'],'reason':'unexpected_canonical_html_byline','bylines':bylines});continue
            r['author_id']=c['id']
            r['post_byline_texts']=bylines
            r['attribution_check']='canonical HTML byline matches public name/pseudonym' if bylines else ('WordPress archive author name matches observed official author account; canonical HTML byline absent' if names and allowed and all(n in allowed for n in names) else 'site about page attribution only; per-post byline remains unverified')
            r['manual_review_status']='automated date and raw/text checksum checks passed; canonical attribution evidence recorded; independent originality, language and complete extraction review pending'
            r['eligibility_status']='provisional_pre_cutoff_fulltext'
            vetted.append(r)
        if path.exists():path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in vetted),encoding='utf8')
        if rows:report.update(post_attribution_exclusion_count=len(removed),fulltext_count=len(vetted),status='provisional_collection_complete' if len(vetted)>=MIN_POSTS else 'replacement_required_under_30',canonical_byline_verified_count=sum(bool(r['post_byline_texts']) for r in vetted))
        c['collection_status']=report.get('status');c['acquired_fulltext_count']=len(vetted);c['canonical_byline_verified_count']=sum(bool(r['post_byline_texts']) for r in vetted)
        dump(folder/'attribution_exclusions.json',removed);dump(folder/'report.json',report);reports.append(report)
        if len(vetted)>=MIN_POSTS:allrows.extend(vetted)
    dump(ROOT/'candidates.json',candidates)
    (ROOT/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in allrows),encoding='utf8')
    dump(ROOT/'collection_report.json',{'cutoff_exclusive':CUTOFF,'max_posts_per_author':MAX_POSTS,'minimum_posts_per_author':MIN_POSTS,'fulltext_count':len(allrows),'qualifying_author_count':len(set(r['author'] for r in allrows)),'reports':reports,'manual_certification':'pending independent review; original date does not rule out later edits/AI','rights':'unknown; private analysis only; not licensed for fulltext redistribution'})
    print(json.dumps({'qualifying_authors':len(set(r['author'] for r in allrows)),'texts':len(allrows)},ensure_ascii=False))

if __name__=='__main__':
    import sys
    if '--finalize' in sys.argv:
        finalize();raise SystemExit(0)
    import sys
    candidates=json.loads((ROOT/'candidates.json').read_text(encoding='utf8'))
    if len(sys.argv)>1: candidates=[c for c in candidates if c['id'] in sys.argv[1:]]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:reports=list(pool.map(collect,candidates))
    candidates=json.loads((ROOT/'candidates.json').read_text(encoding='utf8'))
    reports=[json.loads((ROOT/c['id']/'report.json').read_text(encoding='utf8')) for c in candidates if (ROOT/c['id']/'report.json').exists()]
    dump(ROOT/'collection_report.json',{'cutoff_exclusive':CUTOFF,'max_posts_per_author':MAX_POSTS,'minimum_posts_per_author':MIN_POSTS,'reports':reports,'manual_certification':'pending; sites may contain edited, translated or guest work; inspect byline per post','cohort_policy':'Only authors with >=30 pre-cutoff fulltexts can enter expanded cohort; replace insufficient authors; no later posts permitted.'})
    (ROOT/'texts.jsonl').write_text(''.join((ROOT/c['id']/'texts.jsonl').read_text(encoding='utf8') for c in candidates if (ROOT/c['id']/'texts.jsonl').exists()),encoding='utf8')
