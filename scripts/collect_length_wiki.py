"""Extend existing historically attributed Wikisource prose candidates, without excerpting."""
import sys,json,re,concurrent.futures,urllib.parse
from pathlib import Path
from bs4 import BeautifulSoup
import build_length_corpus as b
def collect(author):
 candidates=json.loads((b.ROOT/'collection/data/chinese_candidates.json').read_text(encoding='utf8'))
 candidates=[r for r in candidates if r['author']==author and r.get('source_collection') not in ['集','合集','詩','詞','賦','經','子','史','日記'] and '四十自述' not in urllib.parse.unquote(r['url']) and not r['title'].startswith('附錄')]
 dest=b.RECORDS/(b.slug(author)+'.jsonl')
 rows=[json.loads(l) for l in dest.read_text(encoding='utf8').split('\n') if l] if dest.exists() else []
 known={r['url'] for r in rows};errors=[]
 for r in sorted(candidates,key=lambda r:b.sha('v2_wiki_order|'+r['url']))[:240]:
  if len(rows)>=45:break
  if r['url'] in known:continue
  try:
   raw,meta=b.fetch(r['url']);s=BeautifulSoup(raw,'html.parser');node=s.select_one('#mw-content-text')
   if not node:continue
   source_text=node.get_text(' ',strip=True);markup=str(node)
   if 'Not-PD-US' in markup or 'not-pd-us' in markup:continue
   pd=bool(re.search(r'(美国|美國|全世界).{0,180}(公有领域|公有領域)|(?:公有领域|公有領域).{0,180}(美国|美國)',source_text,re.S))
   if author not in ['韓愈','柳宗元','王安石','蘇軾'] and not pd:continue
   licence=' '.join(x.get_text(' ',strip=True) for x in node.select('.licenseContainer'))
   if len(node.select('li a'))>15:continue
   for e in node.select('style,script,table,.ws-noexport,.noprint,.pagenum,.licenseContainer,.license,.navbox,#headerContainer,.references,.reference,.printfooter'):e.decompose()
   paras=[p for p in node.find_all('p') if p.get_text(strip=True)]
   text='\n\n'.join(' '.join(p.get_text().split()) for p in paras)
   if not 500<=b.units(text,'Chinese')<=3500:continue
   rr=r.copy();rr.update(text=text,text_sha256=b.sha(text),work_id=r.get('work_id') or 'v2_'+b.sha(author+'|'+r['url'])[:20],
    language='Chinese',language_code='zh',cohort='historical_extension',genre='independent literary prose',
    date_evidence_type='historical author catalogue and individual work page',date_evidence=source_text[:600],
    pre2022_status='historical_work_source_checked',rights='Historical original/public-domain US notice; Wikisource transcription under site terms',
    rights_url=r['url'],rights_evidence=licence,source_html_sha256=b.sha(raw),source_cache=meta,
    boundary_status='individual attributed work page; no excerpting or concatenation',manual_review_status='automated checks and source attribution; manual review pending')
   rows.append(rr);known.add(r['url'])
   temp=dest.with_suffix('.tmp');temp.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf8');temp.replace(dest)
   if len(rows)%10==0:print(json.dumps({'author':author,'eligible_new':len(rows)},ensure_ascii=True),flush=True)
  except Exception as e:
   errors.append({'url':r['url'],'error':str(e)})
   if 'Host stopped' in str(e):break
 b.dump(b.RECORDS/(b.slug(author)+'.status.json'),dict(author=author,eligible=len(rows),method='historical Wikisource independent prose',candidate_count=len(candidates),errors=errors))
 return dict(author=author,eligible_new=len(rows),candidates=len(candidates),errors=len(errors))
if __name__=='__main__':
 names=sys.argv[1:] or ['胡適','陳獨秀','韓愈','柳宗元','王安石','朱自清']
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
  for result in ex.map(collect,names):print(json.dumps(result,ensure_ascii=True),flush=True)
 b.inventory()
