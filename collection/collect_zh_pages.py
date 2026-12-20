from common import *
from lxml import html
import json,re,sys
suffix=('_'+sys.argv[1]) if len(sys.argv)>1 else ''
output_path=ROOT/'data'/('chinese_wiki_fulltexts'+suffix+'.json')
audit_path=ROOT/'data'/('chinese_wiki_fetch_audit'+suffix+'.json')
rs=json.loads((ROOT/'data/chinese_candidates.json').read_text())
out=json.loads(output_path.read_text()) if output_path.exists() else []
logs=json.loads(audit_path.read_text()) if audit_path.exists() else []
done={r['url'] for r in out}
# Historical authors whose original prose can be checked work by work.
for author in ([sys.argv[1]] if len(sys.argv)>1 else ['韓愈','柳宗元','王安石','李大釗','梁啟超','陳獨秀','胡適','朱自清']):
    candidates=[r for r in rs if r['author']==author and r['source_collection'] not in ['集','合集','詩','詞','賦','經','子','史'] and '四十自述' not in urllib.parse.unquote(r['url']) and not r['title'].startswith('附錄')]
    accepted=sum(r['author']==author for r in out)
    for r in candidates[:65]:
        if accepted>=40:break
        if r['url'] in done:continue
        try:
            d=html.fromstring(fetch(r['url']));body=d.xpath('//*[@id="mw-content-text"]')[0]
            raw=body.text_content();rawhtml=html.tostring(body,encoding='unicode')
            # Reject US-copyright notices. A generic CC footer does not license a protected original.
            us_pd=bool(re.search(r'(美国|美國|全世界).{0,180}(公有领域|公有領域)|(?:公有领域|公有領域).{0,180}(美国|美國)',raw,re.S))
            old=author in ['韓愈','柳宗元','王安石']
            rejected=any(x in rawhtml for x in ['Not-PD-US','not-pd-us','PD-PRC-exempt'])
            if (not us_pd and not old) or rejected:
                logs.append({'url':r['url'],'status':'licence_not_established'});continue
            for el in list(body.xpath('.//style|.//script|.//table|.//*[contains(@class,"ws-noexport") or contains(@class,"noprint") or contains(@class,"pagenum") or contains(@class,"license") or contains(@class,"navbox") or @id="headerContainer"]')):
                if el.getparent() is not None:el.getparent().remove(el)
            blocks=body.xpath('.//p');text='\n\n'.join(' '.join(p.text_content().split()) for p in blocks if p.text_content().strip())
            if len(text)<150 or len(text)>65000:
                logs.append({'url':r['url'],'status':'length_or_collection_review'});continue
            # Multi-work anthologies or variant-edition disambiguation pages are not independent records.
            if len(body.xpath('.//li/a'))>15:
                logs.append({'url':r['url'],'status':'index_or_collection_review'});continue
            rr=r.copy();rr.update(text=text,genre='essay or independent prose; manual genre screen pending',rights='Historical original/public-domain US notice; Wikisource transcription CC BY-SA',rights_url=r['url'],date_evidence_type='author catalogue and work-page historical attribution',date_evidence=raw[:350],pre2022_status='historical_work_source_checked',boundary_status='individual attributed prose page; manual independence screen pending',eligibility_status='provisional_individual_prose',text_availability='full_text',character_count=len(text),paragraph_count=len(blocks),text_sha256=hashlib.sha256(text.encode()).hexdigest())
            out.append(rr);accepted+=1;print(author,accepted,r['title'],flush=True)
        except Exception as e:logs.append({'url':r['url'],'status':'fetch_failed','error':str(e)})
        output_path.write_text(json.dumps(out,ensure_ascii=False,indent=2));audit_path.write_text(json.dumps(logs,ensure_ascii=False,indent=2))
        time.sleep(1)
