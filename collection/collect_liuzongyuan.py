from common import *
from wiki_clean import prose
from lxml import html
import json,re,concurrent.futures

rs=json.loads((ROOT/'data/chinese_candidates.json').read_text())
rs=[r for r in rs if r['author']=='柳宗元' and r['source_collection']=='文' and r['title'].endswith(('記','說','論','傳'))]
# Spread a bounded retrieval across genre endings, rather than taking the first ordered section.
selected=[]
for ending in ['記','說','論','傳']:
    selected += [r for r in rs if r['title'].endswith(ending)][:20]
def one(r):
    try:
        body=html.fromstring(fetch(r['url'])).xpath('//*[@id="mw-content-text"]')[0]
        raw=body.text_content();t,n=prose(body)
        if len(t)<150 or len(t)>65000:return None
        return {**r,'text':t,'genre':'classical independent prose; manual genre screen pending','rights':'Historical original public domain; Wikisource transcription CC BY-SA','rights_url':r['url'],'date_evidence_type':'historical author attribution (773-819), individual work-page check','date_evidence':raw[:350],'pre2022_status':'historical_work_source_checked','boundary_status':'individual essay page; manual independence review pending','eligibility_status':'provisional_individual_prose','text_availability':'full_text','character_count':len(t),'paragraph_count':n,'text_sha256':hashlib.sha256(t.encode()).hexdigest(),'text_processing_notes':'Content paragraphs and tables preserved; navigation and licence blocks removed'}
    except Exception as e:
        print('fetch failed',r['title'],type(e).__name__,flush=True);return None
out=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
    for r in ex.map(one,selected):
        if r:out.append(r)
        (ROOT/'data/chinese_wiki_fulltexts_柳宗元.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print('Liu Zongyuan prose',len(out),flush=True)
