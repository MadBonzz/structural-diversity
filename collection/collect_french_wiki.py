from common import *
from lxml import html
from wiki_clean import prose
import json,concurrent.futures,re
def one(j):
 author,title,u,col,year=j
 try:
  raw=fetch(u);d=html.fromstring(raw)
  container=d.xpath('//*[@id="mw-content-text"]')[0]
  for e in container.xpath('.//*[@id="catlinks"]|.//*[contains(@class,"reference") or contains(@class,"references") or contains(@class,"printfooter")]'):
   if e.getparent() is not None:e.drop_tree()
  text,_=prose(container)
  if len(text)<500:return {'author':author,'title':title,'error':'under 500 characters','url':u}
  return dict(language='French',language_code='fr',register='historical original French prose',author=author,title=title,text=text,publication_date='',collection_publication_year=year,digital_release_date='',date_evidence_type='historical printed collection in source header',date_evidence=f'{col}; printed edition {year}; '+u,pre2022_status='historical_work_source_checked',url=u,domain='fr.wikisource.org',source_collection=col,attribution_evidence_url=u,genre='short story or independent prose sketch',rights='Historical original public domain; Wikisource transcription under site license',rights_url='https://fr.wikisource.org/wiki/Wikisource:Copyright',boundary_status='whole independently titled work transcluded from scanned historical collection',eligibility_status='candidate_independent_prose',text_processing_notes='Wikisource content paragraphs preserved; site navigation, headers, footnotes and page numbers removed',source_html_sha256=hashlib.sha256(raw).hexdigest())
 except Exception as e:return {'author':author,'title':title,'url':u,'error':str(e)}
if __name__=='__main__':
 inventory=json.loads((ROOT/'data/french_wiki_rescue.json').read_text());jobs=[]
 for r in inventory:
  if r.get('error') or r['title']=='Le Capitaine Burle':continue
  year={'Histoires désobligeantes':'1894','Sueur de Sang':'1914','Contes en prose':'1892','Naïs Micoulin':'1884'}.get(r['title'])
  if not year:continue
  for a in r['links']:
   href=urllib.parse.unquote(a['href']);t=a['text']
   if '/' not in href.removeprefix('/wiki/') or any(x in t.casefold() for x in ['texte sur','préface','dédicace','avis de','nouvel avis']):continue
   if ':' in href.removeprefix('/wiki/'):continue
   jobs.append((r['author'],t,'https://fr.wikisource.org'+a['href'],r['title'],year))
 unique=list({j[2]:j for j in jobs}.values());out=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for r in ex.map(one,unique):
   out.append(r);print(r['author'],r['title'],r.get('error',len(r.get('text',''))),flush=True)
   (ROOT/'data/french_wiki_acquisition.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 (ROOT/'data/french_wiki_fulltexts.json').write_text(json.dumps([r for r in out if not r.get('error')],ensure_ascii=False,indent=2))
