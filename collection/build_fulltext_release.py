from common import *
import csv,json,re,collections,unicodedata,statistics,math
OUT=ROOT/'output'
def load(name):return json.loads((ROOT/'data'/name).read_text())
def norm(s):return re.sub(r'[^\w]','',unicodedata.normalize('NFKC',s).casefold())
def write(name,rows,fields=None):
 if not fields:fields=list(dict.fromkeys(k for r in rows for k in r))
 with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
fr=load('french_pg_fulltexts.json')+load('french_wiki_fulltexts.json')+load('french_critics_fulltexts.json')
valid_dates={'pre2022_source_digital_release','historical_original_and_pre2022_digital_release','pre2022_digital_release','historical_1917_1924_collection','historical_work_source_checked','page_version_predates_2022','pre2022_nonstub_page_revision','historical_author_death_bound','pre2022_blog_publication_and_version'}
allrows=load('base_en_zh_release.json')+fr
merged={};duplicates=[]
for r in allrows:
 if not r.get('text') or r.get('pre2022_status') not in valid_dates:continue
 r=r.copy();r['text']='\n\n'.join(s.strip() for s in r['text'].split('\n\n') if s.strip())
 if r['language']=='French':
  # Several Lemaître editions finish each article with this navigation marker;
  # it also prevents a later differently-levelled portrait from being appended.
  r['text']=re.split(r'[\[(]Retour à la Table des Matières[\])]',r['text'],maxsplit=1,flags=re.I)[0]
  r['text']=re.sub(r'\[\d+\]','',r['text'])
  blocks=[s.strip() for s in r['text'].split('\n\n') if s.strip()]
  if blocks and len(blocks[-1])<80 and re.search(r'DOUMIC|B[BR]UNETI[EÈ]RE',blocks[-1]):blocks.pop()
  r['text']='\n\n'.join(blocks)
  r['text_processing_notes']+='; numbered note calls, return-to-contents labels and isolated critic bylines removed'
 k=(r['language'],norm(r['author']),norm(r['title']))
 if k in merged:
  duplicates.append({'language':r['language'],'author':r['author'],'title':r['title'],'kept_url':merged[k]['url'],'duplicate_url':r['url'],'reason':'normalized author/title duplicate'});continue
 merged[k]=r
allrows=list(merged.values());seen={};unique=[]
for r in allrows:
 contentkey=(r['language'],norm(re.sub(r'\[\d+\]','',r['text'])))
 if contentkey in seen:
  duplicates.append({'language':r['language'],'author':r['author'],'title':r['title'],'kept_url':seen[contentkey]['url'],'duplicate_url':r['url'],'reason':'normalized complete body duplicate'});continue
 seen[contentkey]=r;unique.append(r)
allrows=unique
stops=set('avec dans pour cette sont plus elle elles nous vous leur leurs comme mais tout tous toute toutes bien aussi même être avoir faire dire alors entre dont sans chez ses ces aux des les une est qui que pas par son sur été était ont lui ils il sa un et de du le la ne en se ce ou au on y a quand très deux trois fait c’est n’est d’un d’une'.split())
frrows=[r for r in allrows if r['language']=='French'];df=collections.Counter();terms={}
for i,r in enumerate(frrows):
 c=collections.Counter(t for t in re.findall(r'[a-zàâçéèêëîïôùûüÿœ]{4,}',r['text'].casefold()) if t not in stops);terms[i]=c;df.update(c.keys())
for i,r in enumerate(frrows):
 c=terms[i];top=sorted(c,key=lambda t:c[t]*math.log((len(frrows)+1)/(df[t]+1)),reverse=True)[:8]
 r['topic_keywords']='; '.join(top);r['topic_keywords_method']='French token frequency times inverse document frequency; keyword hints, not semantic annotations'
 r['topic']='literary criticism' if r['author'] in ['Anatole France','Jules Lemaître','Ferdinand Brunetière','René Doumic'] else 'historical biography' if r['author']=='Bathild Bouniol' else 'maritime life' if r['author']=='Édouard Corbière' else 'nature and animals' if r['author']=='Jules Renard' and 'naturelles' in r['source_collection'].casefold() else 'childhood and moral instruction' if r['author']=='Zulma Carraud' else 'fiction and literary sketches'
 r['topic_method']='coarse source-collection or genre domain; individual semantic topics not annotated'
 r['genre']='historical biographical portrait' if r['author']=='Bathild Bouniol' else 'literary criticism essay' if r['author'] in ['Anatole France','Jules Lemaître','Ferdinand Brunetière','René Doumic'] else 'independent nature prose vignette' if r['author']=='Jules Renard' and 'naturelles' in r['source_collection'].casefold() else 'children’s moral short story' if r['author']=='Zulma Carraud' else r['genre']
 r['manual_review_status']='work-level heading rules and selected boundary samples reviewed; full item-level scholarly review pending'
 r['structural_format_note']='Analyse source editions separately; short prose vignettes, criticism, biography and stories are distinct strata'
 if r['domain']=='fr.wikisource.org' and r['author'] not in ['Ferdinand Brunetière','René Doumic']:
  dest=ROOT/'source'/('fr-wiki-'+hashlib.sha256(r['url'].encode()).hexdigest()[:16]+'.html')
  if not dest.exists():dest.write_bytes(fetch(r['url']))
for r in allrows:
 r['work_id']=hashlib.sha256('|'.join((r['language'],norm(r['author']),norm(r['title']))).encode()).hexdigest()[:20]
 r['text_availability']='full_text';r['character_count']=len(r['text']);r['paragraph_count']=len(r['text'].split('\n\n'));r['text_sha256']=hashlib.sha256(r['text'].encode()).hexdigest();r['retrieved_on']='2026-10-11'
 if r['language']=='French':r['word_count']=len(re.findall(r'\S+',r['text']))
 r['length_screen']='very_short' if len(r['text'])<500 else 'long_work_review' if len(r['text'])>60000 else 'ordinary_range'
counts=collections.Counter((r['language'],r['author']) for r in allrows)
qualified={k for k,n in counts.items() if n>=30}
main=[r for r in allrows if (r['language'],r['author']) in qualified]
extra=[r for r in allrows if (r['language'],r['author']) not in qualified]
for r in main:r['author_has_30_full_texts']=True;r['author_has_30_dated_records']=True
main.sort(key=lambda r:(r['language'],r['author'],r['title']));extra.sort(key=lambda r:(r['language'],r['author'],r['title']))
preferred=['work_id','language','language_code','register','author','title','text','publication_date','collection_publication_year','digital_release_date','date_evidence_type','date_evidence','pre2022_status','url','domain','source_collection','attribution_evidence_url','genre','topic','topic_method','topic_keywords','topic_keywords_method','rights','rights_url','text_availability','boundary_status','eligibility_status','manual_review_status','author_has_30_full_texts','author_has_30_dated_records','character_count','paragraph_count','length_screen','text_sha256','text_processing_notes','source_revision','source_start_line','source_end_line','retrieved_on']
fields=preferred+sorted(set(k for r in allrows for k in r)-set(preferred))
for name in ['human_texts.csv','full_texts.csv','dated_records.csv']:write(name,main,fields)
write('french_texts.csv',[r for r in main if r['language']=='French'],fields)
write('additional_full_texts.csv',extra,fields)
write('duplicate_audit.csv',duplicates,['language','author','title','kept_url','duplicate_url','reason'])
coverage=[]
for lang,a in sorted(qualified):
 rr=[r for r in main if r['language']==lang and r['author']==a];n=len(rr);lengths=[len(r['text']) for r in rr]
 coverage.append(dict(language=lang,author=a,register='; '.join(sorted(set(r.get('register','') for r in rr))),unique_candidate_works=n,full_text_works=n,with_pre2022_evidence=n,metadata_only_works=0,has_30_full_texts=n>=30,has_40_full_texts=n>=40,has_30_dated_records=n>=30,source_urls='; '.join(sorted(set(r['attribution_evidence_url'] for r in rr)))[:3000],readiness='Full text and pre-2022 evidence present; item-level research review pending',full_texts_at_least_500_characters=sum(v>=500 for v in lengths),full_texts_at_least_1500_characters=sum(v>=1500 for v in lengths),median_full_text_characters=statistics.median(lengths)))
write('author_coverage.csv',coverage);write('french_author_coverage.csv',[r for r in coverage if r['language']=='French'])
pc=list(csv.DictReader((OUT/'programmer_coverage.csv').open(encoding='utf-8-sig')))
for r in pc:
 for k in ['candidate_repositories','pre2022_history_verified','dominant_nonbot_at_least_80_percent','priority_candidates','working_feature_milestones_verified']:r[k]=int(r[k])
(OUT/'coverage_for_workbook.json').write_text(json.dumps({'authors':coverage,'programmers':pc},ensure_ascii=False,indent=2))
stats={lang:{'full_text_works':sum(r['language']==lang for r in main),'authors_with_30_full_texts':sum(r['language']==lang for r in coverage),'authors_with_40_full_texts':sum(r['language']==lang and r['has_40_full_texts'] for r in coverage),'metadata_only_works':0} for lang in ['English','French','Chinese']}
stats['programming']={'accounts':len(pc),'repositories':sum(r['candidate_repositories'] for r in pc),'pre2022_history_verified':sum(r['pre2022_history_verified'] for r in pc),'priority_candidates':sum(r['priority_candidates'] for r in pc),'working_feature_milestones_verified':0}
(OUT/'coverage_stats.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2));print(json.dumps(stats,ensure_ascii=False,indent=2),flush=True)
