"""Audit candidate extraction and language before immutable selection."""
import json,re,collections
from bs4 import BeautifulSoup
import langid
import build_length_corpus as b
import length_corpus_repairs as repairs
def prepare():
 groups=b.inventory();out={};audit=[];language_counts=collections.Counter()
 norm=repairs.load_french_repairs(groups)
 langid.set_languages(['en','fr','zh','de','es','it','ja','ko','pt','ru'])
 for key,rows in groups.items():
  cleaned=[]
  for original in rows:
   r,changes,reason=repairs.repair(dict(original),norm)
   if reason:
    audit.append(dict(work_id=r['work_id'],author=r['author'],reason=reason));continue
   if 'Bortzmeyer' in r['author']:
    raw,m=b.fetch(r['url']);s=BeautifulSoup(raw,'html.parser');n=s.select_one('#middle-column .inside');parts=[];active=False
    if n.find('h2'):r['title']=n.find('h2').get_text(' ',strip=True)
    for ch in n.children:
     if getattr(ch,'name',None)=='hr':
      if active:break
      active=True;continue
     if active and getattr(ch,'name',None):
      if any(x in ch.get('class',[]) for x in ['verysmall','get-rfc']):break
      parts.append(b.en.plain(ch))
    text='\n\n'.join(x for x in parts if x).strip()
    if text!=r['text']:
     r['text']=text;changes.append('complete article body between metadata and footer, including non-paragraph blocks')
   if not b.eligible(r):
    audit.append(dict(work_id=r['work_id'],author=r['author'],reason='outside range after extraction correction'));continue
   if r.get('cohort')=='blog_extension':
    # Library language screen supports original-source evidence; not a manual certification.
    prediction,score=langid.classify(r['text'][:15000])
    language_counts[(r['language'],prediction)]+=1
    r['automatic_language']=prediction
    if prediction != {'English':'en','French':'fr','Chinese':'zh'}[r['language']]:
     audit.append(dict(work_id=r['work_id'],author=r['author'],reason='language screen mismatch',prediction=prediction));continue
    if not r.get('publication_date') or r['publication_date']>=b.CUTOFF:
     audit.append(dict(work_id=r['work_id'],author=r['author'],reason='blog publication cutoff not established'));continue
   r['text_sha256']=b.sha(r['text']);r['length_count']=b.units(r['text'],r['language']);r['length_unit']='Han characters' if r['language']=='Chinese' else 'words'
   if changes:r['v2_extraction_corrections']=changes
   cleaned.append(r)
  if cleaned:out[key]=cleaned
 b.dump(b.OUT/'quality_audit.json',{'rejections':audit,'language_counts':{str(k):v for k,v in language_counts.items()},'note':'Automated screening with source-adapter checks; not full manual certification.'})
 b.dump(b.OUT/'screened_coverage.json',[{'language':k[0],'author':k[1],'eligible':len(v)} for k,v in sorted(out.items())])
 (b.OUT/'screened_candidates.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for k,v in sorted(out.items()) for r in v),encoding='utf8')
 print(json.dumps({'ready':dict(collections.Counter(k[0] for k,v in out.items() if len(v)>=30)),'rejected':len(audit),'under30':[(k,len(v)) for k,v in out.items() if len(v)<30]},ensure_ascii=True),flush=True)
 return out
if __name__=='__main__':prepare()
