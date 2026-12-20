from common import *
import csv,json,collections,hashlib,zipfile,io,re
csv.field_size_limit(20_000_000);OUT=ROOT/'output'
def read(n):return list(csv.DictReader((OUT/n).open(encoding='utf-8-sig',newline='')))
rows=read('human_texts.csv');cov=read('author_coverage.csv');stats=json.loads((OUT/'coverage_stats.json').read_text())
assert all(r.get('text','').strip() and r['text_availability']=='full_text' for r in rows)
assert {r['language'] for r in rows}=={'English','French','Chinese'}
assert len(rows)==len({r['work_id'] for r in rows})
assert len(rows)==len({r['text_sha256'] for r in rows})
valid={'pre2022_source_digital_release','historical_original_and_pre2022_digital_release','pre2022_digital_release','historical_1917_1924_collection','historical_work_source_checked','page_version_predates_2022','pre2022_nonstub_page_revision','historical_author_death_bound','pre2022_blog_publication_and_version'}
for r in rows:
 t=r['text'];assert int(r['character_count'])==len(t)
 assert int(r['paragraph_count'])==len(t.split('\n\n'))
 assert r['text_sha256']==hashlib.sha256(t.encode()).hexdigest()
 assert r['pre2022_status'] in valid and r['date_evidence'] and r['attribution_evidence_url']
 if r['publication_date']:assert r['publication_date']<'2022-01-01'
 if r['language']=='French':
  assert len(t)>=500 and len(re.findall(r'\S+',t))<=15000
  assert not any(v in t for v in ['\uE000','THE FULL PROJECT GUTENBERG','mw-parser-output','Retour à la Table des Matières'])
  if r['pre2022_status']=='historical_author_death_bound':assert int(r['author_death_year'])<2022
  if r['collection_publication_year']:assert int(r['collection_publication_year'])<2022
counts=collections.Counter((r['language'],r['author']) for r in rows)
assert min(counts.values())>=30
for lang in ['English','French','Chinese']:
 assert sum(k[0]==lang for k in counts)>=20
 assert stats[lang]['full_text_works']==sum(r['language']==lang for r in rows)
for r in cov:
 assert int(r['full_text_works'])==counts[(r['language'],r['author'])]
 assert int(r['metadata_only_works'])==0
fr=read('french_texts.csv');assert fr==[r for r in rows if r['language']=='French']
for name in ['dated_records.csv','full_texts.csv']:assert read(name)==rows
assert len(read('programmer_repositories.csv'))==706
archive=OUT/'human_breadth_dataset.zip'
if archive.exists() and (OUT/'file_manifest.json').exists():
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  assert not any('hindi' in n.lower() or 'metadata_only' in n for n in z.namelist())
  for item in json.loads((OUT/'file_manifest.json').read_text()):
   b=z.read(item['file']);assert len(b)==item['bytes'] and hashlib.sha256(b).hexdigest()==item['sha256']
  with zipfile.ZipFile(io.BytesIO(z.read('collection_sources_and_scripts.zip'))) as source:
   assert source.testzip() is None
   assert not any('hindi' in n.lower() for n in source.namelist())
print(json.dumps({'validation':'passed','main_full_texts':len(rows),'authors':len(counts),'French_full_texts':len(fr),'French_authors':sum(k[0]=='French' for k in counts),'French_authors_with_40':sum(k[0]=='French' and n>=40 for k,n in counts.items()),'metadata_only_main_rows':0},indent=2),flush=True)
