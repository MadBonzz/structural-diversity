"""Targeted source-boundary and attribution repairs discovered in spot checks."""
import json,re,types,collections
from bs4 import BeautifulSoup
import build_length_corpus as b
FRENCH={}
def load_french_repairs(groups):
 # Reuse established work boundaries, restoring embedded verse blocks omitted by old extraction.
 path=b.ROOT/'collection/extract_french.py';code=path.read_text(encoding='utf8')
 code=code.replace("if z.tag not in ['p','h2','h3','h4','h5','pre']:continue","if z.tag not in ['p','h2','h3','h4','h5','pre'] and not(z.tag=='div' and any(c in z.get('class','').split() for c in ['poem','poetry'])):continue")
 code=code.replace("if any(x.tag in ['p','pre'] for x in z.iterancestors()):continue","if any(x.tag in ['p','pre'] or any(c in x.get('class','').split() for c in ['poem','poetry']) for x in z.iterancestors()):continue")
 module=types.ModuleType('v2_french_repair');module.__file__=str(path);exec(compile(code,str(path),'exec'),module.__dict__)
 needed=set()
 for (lang,author),rows in groups.items():
  if lang=='French':
   for r in rows:
    m=re.search(r'gutenberg.org/ebooks/(\d+)',r.get('url',''))
    if m:needed.add(int(m[1]))
 books={}
 for name in ['french_books.json','french_books_extra.json','french_books_rescue.json','french_books_supplement.json']:
  p=b.ROOT/'collection/data'/name
  if p.exists():
   for book in json.loads(p.read_text(encoding='utf8')):
    if book['id'] in needed:books[book['id']]=book
 for book in books.values():
  for r in module.run(book):FRENCH[(r['author'],module.norm(r['title']))]=r
 return module.norm
def repair(r,norm):
 a=r['author'];t=r['text'];reason=None;changes=[]
 if a=='Derek Sivers' and re.search(r'/book/|/htl\d|/20\d\d-\d\d-',r['url']):return r,[],'book notes, book chapter or interview transcript; not standalone author essay'
 if a=='Ploum (Lionel Dricot)' and re.search(r'printeurs[- ]?\d',r['url']+' '+r['title'],re.I):return r,[],'serial novel instalment'
 if r.get('cohort')=='blog_extension':
  guest=re.compile(r'interview|entretien avec|rencontre avec|vos exp[ée]riences|jardiniers.lecteurs|poser quelques questions|article (?:est )?(?:r[ée]dig[ée]|[ée]crit|propos[ée]) par|guest post|guest contribution',re.I)
  if guest.search(r['title']+' '+t[:900]):return r,[],'interview or guest-contribution cue; excluded conservatively'
 if r['language']=='French' and 'gutenberg.org' in r.get('url',''):
  corrected=FRENCH.get((a,norm(r['title'])))
  if corrected and corrected['text']!=t:t=corrected['text'];changes.append('restore embedded verse within existing complete work boundary')
 if a=='Julia Evans':
  # Original extractor included the article heading and dateline in the body.
  pieces=t.split('\n\n')
  if r['title']=='Julia Evans' and pieces:
   r['title']=pieces.pop(0).strip()
   if pieces and re.fullmatch(r'[A-Z][a-z]+ \d{1,2}, \d{4}',pieces[0].strip()):pieces.pop(0)
   t='\n\n'.join(pieces);changes.append('use article title; exclude heading and publication dateline from body')
 if a=='Paras Chopra':
  t=re.split(r'\n\s*Join \d+[km]? followers\s*\n',t,flags=re.I)[0].rstrip()
 if a=='John D. Cook':t=re.split(r'\n\s*Related posts\s*\n',t)[0].rstrip()
 if a=='Astrid (Histoires de tongs)':t=re.sub(r'(?:\s*Épinglez cet article sur Pinterest !)+\s*$','',t).rstrip()
 if a=='Marie Chioca':
  t=re.sub(r'\s*Cliquer ici pour retrouver les \d+ anciens commentaires.*$','',t,flags=re.S).rstrip()
  t=re.sub(r'\s*Enregistrer\s*$','',t).rstrip()
 if r['language']=='French' and r.get('cohort')!='blog_extension':
  t=re.sub(r'\n\n[IVXLC]{1,8}\s*$','',t).rstrip()
 if t!=r['text']:
  if not changes:changes.append('remove identified non-article footer or trailing boundary marker')
  r['text']=t
 return r,changes,reason
