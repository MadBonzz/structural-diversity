from common import *
from lxml import html
import json,re,hashlib
books={512:('Nathaniel Hawthorne','Mosses from an Old Manse','1846'),13707:('Nathaniel Hawthorne','Twice-Told Tales','1842'),12336:('Jack London','Brown Wolf and Other Jack London Stories',''),1429:('Katherine Mansfield','The Garden Party and Other Stories','1922'),44385:('Katherine Mansfield','Bliss and Other Stories','1920'),1472:('Katherine Mansfield','In a German Pension','1911'),1858:('Rudyard Kipling','Plain Tales from the Hills','1888')}
rows=[]
for i,(author,book,year) in books.items():
    url=f'https://www.gutenberg.org/cache/epub/{i}/pg{i}-images.html'
    doc=html.fromstring(fetch(url));raw=doc.text_content()
    release=re.search(r'Release date:\s*([^\n]+)',raw);release=release.group(1).strip() if release else ''
    title=None;blocks=[];types=[]
    def flush():
        if not title or len('\n\n'.join(blocks))<200:return
        if title.lower().startswith(('by ','contents','introduction','preface','twice-told','legends of','i. howe','ii. edward','iii. lady','iv. old esther')):return
        text='\n\n'.join(blocks)
        rows.append(dict(work_id=hashlib.sha256((author+'|'+title.lower()).encode()).hexdigest()[:20],author=author,title=title,text=text,language='English',language_code='en',register='modern English',publication_date='',collection_publication_year=year,date_evidence=release,date_evidence_type='Project Gutenberg digital release; original collection year separately recorded',pre2022_status='historical_original_and_pre2022_digital_release',url=f'https://www.gutenberg.org/ebooks/{i}',domain='gutenberg.org',source_collection=book,attribution_evidence_url=f'https://www.gutenberg.org/ebooks/{i}',genre='short story or independent literary sketch',topic='fiction; topic annotation pending',topic_method='source genre only',rights='Public domain in the USA; Project Gutenberg reuse terms retained in source bundle',rights_url=f'https://www.gutenberg.org/ebooks/{i}',boundary_status='whole named story or sketch in collection; inner subheadings retained',eligibility_status='candidate_independent_story',text_sha256=hashlib.sha256(text.encode()).hexdigest(),character_count=len(text),paragraph_count=len(blocks),block_types=';'.join(types)))
    for el in doc.xpath('//body//*[self::h2 or self::h3 or self::p or self::pre or self::blockquote]'):
        if any(a.tag in ('p','pre','blockquote') for a in el.iterancestors()):continue
        if any(a.get('id','').startswith('pg-header') or a.get('id','').startswith('pg-footer') for a in [el,*el.iterancestors()]):continue
        t=' '.join(el.text_content().split())
        if 'END OF THE PROJECT GUTENBERG' in t or 'FULL PROJECT GUTENBERG' in t:break
        if el.tag=='h2':flush();title=t;blocks=[];types=[]
        elif title and t:blocks.append(t);types.append(el.tag)
    flush();print(author,book,len(rows),flush=True)
(ROOT/'data/english_pg.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
