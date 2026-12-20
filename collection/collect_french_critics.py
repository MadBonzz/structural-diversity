from common import *
from lxml import html
from wiki_clean import prose
import json,re,concurrent.futures,unicodedata
def norm(t):return ''.join(c for c in unicodedata.normalize('NFKD',t).casefold() if c.isalpha())
def one(j):
 a,t,u,context,au=j
 try:
  raw=fetch(u);d=html.fromstring(raw);body=d.xpath('//*[@id="mw-content-text"]')[0]
  headers=body.xpath('.//*[@id="headerContainer" or @id="header" or contains(@class,"ws-header") or contains(@class,"headertemplate")]')
  header=' '.join(e.text_content() for e in headers)
  # Attribution must be in the work's source header, not a mention in its prose.
  if norm(a) not in norm(header):raise ValueError('source header does not attribute work to requested author')
  if 'Revue des Deux Mondes' not in header:raise ValueError('not an independently published periodical article')
  years=re.findall(r'\b(?:18|19)\d{2}\b',header)
  if not years:raise ValueError('no printed article date in source header')
  year=years[-1]
  for e in body.xpath('.//*[contains(@class,"reference") or contains(@class,"references") or contains(@class,"printfooter")]'):
   if e.getparent() is not None:e.drop_tree()
  text,_=prose(body)
  if len(text)<500 or len(re.findall(r'\S+',text))>15000:raise ValueError('outside length bounds')
  r=dict(language='French',language_code='fr',register='historical French periodical criticism',author=a,title=t,text=text,publication_date='',collection_publication_year=year,date_evidence_type='dated historical periodical source header',date_evidence=' '.join(header.split()),pre2022_status='historical_work_source_checked',url=u,domain='fr.wikisource.org',source_collection='Revue des Deux Mondes',attribution_evidence_url=u,author_inventory_url=au,genre='independent literary or theatre review essay',rights='Historical original public domain; Wikisource transcription under site license',rights_url='https://fr.wikisource.org/wiki/Wikisource:Copyright',boundary_status='whole named periodical article; internal sections retained',eligibility_status='candidate_independent_periodical_article',text_processing_notes='Source header attribution and historical year checked; paragraph boundaries retained; site headers, navigation, footnote marks and notes removed',source_html_sha256=hashlib.sha256(raw).hexdigest())
  dest=ROOT/'source'/('fr-wiki-'+hashlib.sha256(u.encode()).hexdigest()[:16]+'.html');dest.write_bytes(raw)
  return r
 except Exception as e:return {'author':a,'title':t,'url':u,'error':str(e)}
if __name__=='__main__':
 rows=json.loads((ROOT/'data/french_critics_inventory.json').read_text());jobs=[]
 for r in rows:
  if r['author'] not in ['Ferdinand Brunetière','René Doumic']:continue
  started=False;n=0
  for e in r['links']:
   if e['text']==('Un manuel allemand de géographie' if r['author']=='Ferdinand Brunetière' else 'Sarah Bernhardt'):started=True
   href=urllib.parse.unquote(e['href'])
   if not started or ':' in href.removeprefix('/wiki/') or e['text']=='Revue des Deux Mondes' or '/' in href.removeprefix('/wiki/') or '#' in href:continue
   if n>=55:break
   jobs.append((r['author'],e['text'],'https://fr.wikisource.org'+e['href'],e['context'],r['url']));n+=1
 jobs=list({j[2]:j for j in jobs}.values());out=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for r in ex.map(one,jobs):
   out.append(r);print(r['author'],r['title'],r.get('error',len(r.get('text',''))),flush=True)
   (ROOT/'data/french_critics_acquisition.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 (ROOT/'data/french_critics_fulltexts.json').write_text(json.dumps([r for r in out if not r.get('error')],ensure_ascii=False,indent=2))
