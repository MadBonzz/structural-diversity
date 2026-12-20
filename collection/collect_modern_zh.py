from common import *
from lxml import html
import json,re,concurrent.futures
rs=json.loads((ROOT/'data/chinese_candidates.json').read_text())
out=[];logs=[]
def collect(r):
    try:
        d=html.fromstring(fetch(r['url']));body=d.xpath('//*[@id="mw-content-text"]')[0]
        raw=body.text_content();markup=html.tostring(body,encoding='unicode')
        pd=bool(re.search(r'(美国|美國|全世界).{0,180}(公有领域|公有領域)|(?:公有领域|公有領域).{0,180}(美国|美國)',raw,re.S))
        if not pd or 'Not-PD-US' in markup:return None,{'url':r['url'],'status':'US_public_domain_not_established'}
        licence=' '.join(el.text_content() for el in body.xpath('.//*[contains(@class,"licenseContainer")]'))
        for el in list(body.xpath('.//style|.//script|.//table|.//*[contains(@class,"ws-noexport") or contains(@class,"noprint") or contains(@class,"pagenum") or contains(@class,"license") or contains(@class,"navbox") or @id="headerContainer"]')):
            if el.getparent() is not None:el.getparent().remove(el)
        blocks=body.xpath('.//p');text='\n\n'.join(' '.join(p.text_content().split()) for p in blocks if p.text_content().strip())
        if len(text)<150 or len(text)>65000 or len(body.xpath('.//li/a'))>15:return None,{'url':r['url'],'status':'length_or_collection_review'}
        r=r.copy();r.update(text=text,text_availability='full_text',genre='independent prose candidate',rights='Source states original is public domain in USA; Wikisource transcription CC BY-SA',rights_url=r['url'],rights_evidence=licence[-900:],date_evidence_type='historical author catalogue and individual work page',date_evidence=re.sub(r'\s+',' ',raw)[:450],pre2022_status='historical_work_source_checked',boundary_status='individual prose page; independence and byline manual review pending',eligibility_status='provisional_individual_prose',character_count=len(text),paragraph_count=len(blocks),text_sha256=hashlib.sha256(text.encode()).hexdigest())
        return r,{'url':r['url'],'status':'full_text_collected'}
    except Exception as e:return None,{'url':r['url'],'status':'fetch_failed','error':str(e)}
for author in ['李大釗','梁啟超','陳獨秀','胡適']:
    selected=[r for r in rs if r['author']==author and r['source_collection'] not in ['集','合集','詩','詞','賦','經','子','史','日記'] and '四十自述' not in urllib.parse.unquote(r['url']) and not r['title'].startswith('附錄')][:75]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        for r,log in ex.map(collect,selected):
            logs.append(log)
            if r:out.append(r)
            (ROOT/'data/chinese_wiki_fulltexts_modern.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));(ROOT/'data/chinese_modern_audit.json').write_text(json.dumps(logs,ensure_ascii=False,indent=2))
            if len(logs)%10==0:print('checked',len(logs),'collected',len(out),flush=True)
    print(author,sum(r['author']==author for r in out),flush=True)
