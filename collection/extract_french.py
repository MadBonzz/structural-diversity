from common import *
from lxml import html
import json,re,unicodedata,collections
def norm(t):return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',t).encode('ascii','ignore').decode().lower())
def numbered(t):
 s=t.strip().strip('.—- ')
 return bool(re.fullmatch(r'\d+',s) or (s and re.fullmatch(r'M{0,4}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})',s)))
# Each tuple specifies the work-title heading level, first body title, and non-work group headings.
rules={
13834:('h4','',[]),18262:('h2','',[]),11597:('h2','',[]),11714:('h2','LA BÉCASSE',[]),12011:('h3','MONSIEUR PARENT',[]),14790:('h2','LE CRIME AU PÈRE BONIFACE',[]),
19249:('h2','HAMLET',[]),19344:('h2','M. ALEXANDRE DUMAS FILS',[]),19345:('h2','',[]),20143:('h2','',[]),11770:('h3','INSTALLATION',[]),50154:('h4','LA DERNIÈRE CLASSE',[]),
16709:('h2',"L'Invitation au Sommeil",[]),73832:('h2','',[]),48781:('h2','',[]),54387:('h2','',[]),62874:('h2','',[]),63285:('h2','',[]),
63147:('h2','',[]),63881:('h3','JAUNE',[]),53599:('h2','',[]),55111:('h3','',[]),12080:('h2','',[]),12331:('h2','',[]),
12332:('h2',"BÉJAREC LE FAISEUR D'ENFANTS",['CONTES FACÉTIEUX','CONTES FÉERIQUES ET RUSTIQUES','CONTES TRAGIQUES']),15626:('h3',"L'IMPRUDENCE",[]),
18537:('h2','Le souper des funérailles',[]),21966:('h2','un réveillon',[]),12566:('h1|h2','TOUT DE BON COEUR',[]),37836:('h2','KREYSSLER',[]),12120:('h2','',[]),12399:('h2','',[]),11905:('h3','LA FÊTE DU MAÎTRE',[]),
51632:('h2','AVATAR',[]),63244:('h2','',[]),7462:('h2','SIMPLICE',[]),8416:('h1|h2','UN BAIN',[]),18367:('h2','LA BELLE AUX CHEVEUX',[]),18368:('h2','LA CHATTE BLANCHE',[]),
31746:('h2','LE CARDINAL',[]),35054:('h2',"L'ABBÉ",[]),65266:('h2','GERSON',[]),44255:('h2',"LE CHASSEUR D'IMAGES",[]),
49761:('h4',"LE ROI AU MASQUE D'OR",[]),49712:('h4','EMPÉDOCLE',[]),49943:('h4','FRANÇOIS VILLON',[]),55259:('h4','LA FLÛTE',[]),
19186:('h2','',[]),21215:('h2','',[]),25378:('h2','',[]),27379:('h2','',[]),28286:('h2','',[]),23508:('h2','',[]),29918:('h2|h3','STENDHAL',[]),
72702:('h2','',[]),17915:('h2','',[]),73384:('h2','',[]),76252:('h2','JUPE COURTE',[]),52919:('h2','INCONSCIENTE',["CHAMBRE D'OCTOBRE"]),79471:('h2','',[]),66681:('h2','',[]),
36900:('h3','LA NUIT DE PRINTEMPS',[]),51725:('h2',"L'HOMME DE POURPRE",[]),15732:('h2','LES PREMIERS JOURS DE MER',[]),
17353:('h2','Le coup de Mer',[]),72618:('h3','LA MORT DE CARMENTRAN',[]),63303:('h2','LE CRIME DES RICHES',[]),
30226:('h2','LA TÊTE BRANLANTE',[]),
63726:('h3','CRIMES DE MONTMARTRE',[]),
}
nonwork=['theprojectgutenberg','thefullprojectgutenberg','preface','avantpropos','aumemeauteur','dumemeauteur','table','matieres','tome','premierepartie','deuxiemepartie','troisiemepartie','quatriemepartie','sommaire','livre','notes','bibliographie','paris','calmann','eugene','librairie','illustrations','imprimerie','aulecteur','collection','advertissement','avertissement','errata']
fiction_authors={'Guy de Maupassant','Alphonse Daudet','François Coppée','Paul Arène','Auguste de Villiers de l’Isle-Adam','Claude Farrère','Armand Silvestre','Émile Bergerat','Zulma Carraud','Théophile Gautier','Émile Zola','Marie-Catherine d’Aulnoy','Catulle Mendès','Octave Mirbeau','Édouard Laboulaye','Eugène Muller'}
def run(book):
 i=book['id'];rule=rules.get(i)
 if not rule or book.get('error'):return []
 d=html.fromstring((ROOT/'source'/f'fr-pg-{i}.html').read_bytes())
 for e in d.xpath('//script|//style|//*[contains(concat(" ",normalize-space(@class)," ")," pagenum ")]|//*[starts-with(@id,"pg-header")]|//*[starts-with(@id,"pg-footer")]|//*[contains(concat(" ",normalize-space(@class)," ")," footnote ")]|//div[@class="footnotes"]'):
  if e.getparent() is not None:e.drop_tree()
 for e in d.xpath('//br'):e.tail=' \uE000 '+(e.tail or '')
 for e in d.xpath('//a[starts-with(@href,"#Footnote") or starts-with(@href,"#FNanchor") or starts-with(@href,"#footnote") or starts-with(@href,"#fn")]'):
  if e.getparent() is not None:e.drop_tree()
 if i==13834:
  for e in d.xpath('//h4'):
   if e.text_content().strip().startswith('CHAPITRE'):e.tag='h5'
 if i==18262:
  for e in d.xpath('//h2'):
   if re.match(r'^[IVX]+\s',e.text_content().strip()):e.tag='h3'
 if i in [19345,20143]:
  for e in d.xpath('//h2'):
   if norm(e.text_content()) in ['histoiredeladamealeventailblanc','histoiredelacourtisanevasavadattaetdumarchandoupagoupta','histoiredesdeuxamantsdauvergne']:e.tag='h3'
 if i==52919:
  for e in d.xpath('//h2'):
   if norm(e.text_content())=='chambredoctobre':e.tag='h3' # second section of Chambres d’octobre belongs to the same piece
 if i==30226:
  group=None
  for e in d.xpath('//h2|//h3'):
   t=norm(e.text_content())
   if e.tag=='h2':
    group=t
    if group in ['homuncules','coquecigrues']:e.tag='h1'
   elif group in ['homuncules','coquecigrues']:e.tag='h2'
 if i==17353:
  # Roman labels number independently titled maritime pieces, not novel chapters.
  for e in d.xpath('//h2'):
   if re.fullmatch(r'[IVXLCMD]+\.',e.text_content().strip()):
    nxt=e.getnext()
    if nxt is not None and nxt.tag=='h3':
     e.clear();e.text=' '.join(nxt.text_content().split());nxt.drop_tree()
 nodes=list(d.iter());pos={e:j for j,e in enumerate(nodes)}
 hs=[e for e in nodes if e.tag in ['h1','h2','h3','h4','h5']]
 tags,start,deny=rule;valid=[];started=not bool(start);stop=len(nodes)
 for e in hs:
  t=' '.join(e.text_content().replace('\uE000',' ').split());nt=norm(t)
  if not started:
   if e.tag in tags.split('|') and norm(start) in nt:started=True
   else:continue
  if nt.startswith(('table','thefullproject','notedutranscripteur')) or nt in ['notes','fin']:stop=pos[e];break
  if i==35054 and nt=='levieuxparis':stop=pos[e];break
  if i==63726 and nt=='uneaventure':stop=pos[e];break
  if e.tag not in tags.split('|'):continue
  if not nt or len(t)>180 or numbered(t):continue
  if any(nt.startswith(v) for v in nonwork):continue
  if nt in [norm(book.get('Title','')),norm(book['author_name'])] or nt in map(norm,deny):continue
  if nt in ['contes','couleurs','chosesanciennes','conteshumoristiques','contesfantastiques','contesanciens','contesnouveaux','conte','silhouetteslitteraires','notesdevoyage','causeriesdramatiques','lafantaisieetlhistoire','contesdecaliban','contesrapides','conteetnouvelles']:continue
  if i==72618 and (nt.startswith('ilavieillemaison') or nt.startswith('iconseilsau')):stop=pos[e];break # omit connected travel chapters
  if i==63881 and nt=='pourpre':continue # one-act play
  if 'monologue' in nt or nt in ['fragmentderoman','notebibliographique','levieuxetlejeune','enguissedepreface']:continue
  valid.append(e)
 # Rejected headings still delimit complete works; do not attach their bodies to neighbours.
 selected_positions={pos[e] for e in valid};levels=tags.split('|')
 boundaries=sorted(set([pos[e] for e in hs if e.tag in levels and pos[e]>=min(selected_positions or [stop])] + [stop]))
 out=[]
 for e in valid:
  a=pos[e];b=next((v for v in boundaries if v>a),stop)
  # Roman numbered internal sections must remain inside the whole work.
  while b<stop:
   nxt=nodes[b];nt=' '.join(nxt.text_content().split())
   if numbered(nt):b=next((v for v in boundaries if v>b),stop)
   else:break
  parts=[]
  for z in nodes[a+1:b]:
   if z.tag not in ['p','h2','h3','h4','h5','pre']:continue
   if any(x.tag in ['p','pre'] for x in z.iterancestors()):continue
   if any('footnote' in x.get('class','') for x in [z,*z.iterancestors()]):continue
   t=' '.join(z.text_content().split()).replace('\uE000','\n').strip()
   if t and norm(t)!=norm(e.text_content()):parts.append(t)
  text='\n\n'.join(parts);title=' '.join(e.text_content().replace('\uE000',' ').split())
  title=re.sub(r'^\d+\s*','',title);title=re.sub(r'\s*\(p\.\s*\d+\)\s*','',title).strip(' .')
  title=re.sub(r'\[\d+\]','',title).strip()
  if len(text)<500 or len(re.findall(r'\S+',text))>15000:continue
  deaths=re.findall(r'(?:18|19)\d{2}-(18\d{2}|19\d{2}|20\d{2})',book.get('Authors',''))
  death=int(deaths[0]) if deaths else '' # first catalogue creator is the author; later creators can be illustrators
  issued=book.get('Issued','');status='pre2022_digital_release' if issued and issued<'2022-01-01' else 'historical_author_death_bound' if death and death<2022 else 'needs_date_evidence'
  out.append(dict(language='French',language_code='fr',register='historical original French prose',author=book['author_name'],title=title,text=text,publication_date='',collection_publication_year='',digital_release_date=issued,author_death_year=death,date_evidence_type='pre-2022 source digital release' if status=='pre2022_digital_release' else 'historical author lifespan bound; exact original publication date unverified',date_evidence=book.get('Authors','')+'; Gutenberg catalogue digital release '+issued+'; '+book['url'],pre2022_status=status,url=book['html_url']+('#'+e.get('id') if e.get('id') else ''),domain='gutenberg.org',source_collection=book['Title'],attribution_evidence_url=book['url'],genre='short story or literary sketch' if book['author_name'] in fiction_authors else 'independent prose story, sketch or essay',rights='Source marked public domain in the USA; local jurisdiction and Gutenberg reuse terms apply',rights_url=book['url'],boundary_status='complete named work at explicitly selected heading level; internal numbered sections retained',eligibility_status='candidate_independent_prose',text_processing_notes='Paragraphs and internal headings retained; explicit line breaks retained; page numbers, notes, and Gutenberg boilerplate removed',source_dom_start=a,source_dom_end=b,source_heading_id=e.get('id',''),source_html_sha256=hashlib.sha256((ROOT/'source'/f'fr-pg-{i}.html').read_bytes()).hexdigest()))
 # Standalone title-page year blocks establish an edition date, not first publication.
 years={z.text_content().strip().rstrip('.') for z in nodes[:min(selected_positions or [0])] if z.tag in ['p','h1','h2','h3','h4'] and re.fullmatch(r'(?:18|19)\d{2}\.?',z.text_content().strip())}
 if len(years)==1:
  year=next(iter(years))
  for r in out:r['collection_publication_year']=year;r['date_evidence']+='; standalone printed-edition year block '+year
 return out
if __name__=='__main__':
 books=[]
 for name in ['french_books.json','french_books_extra.json','french_books_rescue.json','french_books_supplement.json']:
  p=ROOT/'data'/name
  if p.exists():books+=json.loads(p.read_text())
 rows=[]
 for b in books:
  if b['id']==29918:continue # heterogeneous heading levels mix whole portraits with subsections; six other volumes suffice
  got=run(b);rows+=got;print(b['author_name'],b['id'],len(got),flush=True)
 seen={};dups=[]
 for r in rows:
  k=(r['author'],norm(r['title']))
  if k in seen:dups.append({'author':r['author'],'title':r['title'],'duplicate_url':r['url'],'kept_url':seen[k]['url']});continue
  seen[k]=r
 rows=list(seen.values())
 (ROOT/'data/french_pg_fulltexts.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
 (ROOT/'data/french_pg_duplicates.json').write_text(json.dumps(dups,ensure_ascii=False,indent=2))
 print('AUTHOR TOTALS',dict(collections.Counter(r['author'] for r in rows)),flush=True)
