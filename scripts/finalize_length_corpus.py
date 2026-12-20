"""Freeze exactly 30 texts x 30 authors x three languages, without model calls."""
import csv,json,re,collections,statistics,datetime,zipfile
import build_length_corpus as b
SEED='human-breadth-length-v2-20261012'
def writecsv(path,rows,fields=None):
 fields=fields or list(rows[0])
 with path.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
 source=b.OUT/'screened_candidates.jsonl'
 rows=[json.loads(x) for x in source.read_text(encoding='utf8').split('\n') if x]
 groups=collections.defaultdict(list)
 for r in rows:groups[(r['language'],r['author'])].append(r)
 chosen=[];authors=[];ledger=[]
 for key,candidates in sorted(groups.items()):
  if len(candidates)<30:continue
  ordered=sorted(candidates,key=lambda r:(b.units(r['text'],r['language']),r['work_id']))
  picked=[]
  for j in range(3):
   pool=ordered[len(ordered)*j//3:len(ordered)*(j+1)//3]
   rank=lambda r:b.sha(SEED+'|'+r['language']+'|'+r['author']+'|'+r['work_id'])
   selected=sorted(pool,key=rank)[:10];picked.extend(selected)
   ids={r['work_id'] for r in selected}
   for r in pool:ledger.append(dict(work_id=r['work_id'],language=key[0],author=key[1],length_count=r['length_count'],length_tertile=j+1,selection_hash=rank(r),selected=r['work_id'] in ids))
  assert len(picked)==30
  for r in picked:r['dataset_version']='length_v2_20261012';chosen.append(r)
  lengths=[r['length_count'] for r in picked];q=statistics.quantiles(lengths,n=4,method='inclusive')
  authors.append(dict(language=key[0],author=key[1],eligible_count=len(candidates),selected_count=30,cohort='blog' if picked[0].get('cohort')=='blog_extension' else 'historical literary prose',genres='; '.join(sorted({r.get('genre') or 'unspecified' for r in picked})),length_unit=picked[0]['length_unit'],minimum=min(lengths),q1=q[0],median=statistics.median(lengths),q3=q[2],maximum=max(lengths)))
 assert collections.Counter(a['language'] for a in authors)=={'Chinese':30,'English':30,'French':30}
 assert len(chosen)==2700
 assert len({r['work_id'] for r in chosen})==2700
 assert len({b.sha(re.sub(r'\s+',' ',r['text']).strip()) for r in chosen})==2700
 assert all(500<=b.units(r['text'],r['language'])<=3500 for r in chosen)
 assert all(r.get('publication_date','') and r['publication_date']<b.CUTOFF for r in chosen if r.get('cohort')=='blog_extension')
 fields=['work_id','language','language_code','author','title','text','length_count','length_unit','genre','cohort','register','url','publication_date','text_sha256','dataset_version','provenance_json']
 table=[]
 for r in sorted(chosen,key=lambda r:(r['language'],r['author'],r['work_id'])):
  entry={k:r.get(k,'') for k in fields if k!='provenance_json'}
  entry['provenance_json']=json.dumps({k:v for k,v in r.items() if k not in fields},ensure_ascii=False,sort_keys=True)
  table.append(entry)
 writecsv(b.OUT/'human_texts.csv',table,fields)
 for lang in ['English','French','Chinese']:writecsv(b.OUT/(lang.lower()+'_texts.csv'),[r for r in table if r['language']==lang],fields)
 writecsv(b.OUT/'author_coverage.csv',authors);writecsv(b.OUT/'selection_ledger.csv',ledger)
 old=b.readcsv(b.ROOT/'analysis_run/corpus/expanded_human_texts.csv')
 oldauthors={(r['language'],r['author']) for r in old};newauthors={(a['language'],a['author']) for a in authors}
 b.dump(b.OUT/'author_changes.json',{'retained_authors':sorted(oldauthors&newauthors),'excluded_previous_authors':sorted(oldauthors-newauthors),'added_authors':sorted(newauthors-oldauthors)})
 counts={lang:{'authors':30,'texts':900,'blog_authors':sum(a['language']==lang and a['cohort']=='blog' for a in authors),'historical_literary_authors':sum(a['language']==lang and a['cohort']!='blog' for a in authors),'minimum':min(r['length_count'] for r in table if r['language']==lang),'maximum':max(r['length_count'] for r in table if r['language']==lang)} for lang in ['English','French','Chinese']}
 dup_titles=[]
 for key in groups:
  selected=[r for r in chosen if (r['language'],r['author'])==key];cc=collections.Counter(re.sub(r'\W+','',r['title']).casefold() for r in selected)
  for t,n in cc.items():
   if n>1:dup_titles.append(dict(language=key[0],author=key[1],normalized_title=t,count=n))
 validation=dict(passed=True,total_texts=2700,total_authors=90,language_counts=counts,checks=['exactly 30 authors per language','exactly 30 texts per author','inclusive length limits on complete extracted bodies','unique work IDs','globally unique whitespace-normalized bodies','blog publication dates strictly before 2022-11-30','per-text SHA256 recomputed'],duplicate_titles_for_review=dup_titles,manual_review='Automated checks and targeted source/extraction review only; not all 2700 texts manually certified.',model_generation='stopped; no models called to build this corpus')
 b.dump(b.OUT/'validation.json',validation)
 archive=b.ROOT/'archives/corpus_before_length_filter_20261012T163107Z.zip'
 manifest=dict(dataset_version='length_v2_20261012',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),canonical_table='corpus_v2/human_texts.csv',counts=counts,seed=SEED,selection='All 90 authors with at least 30 eligible screened candidates. For each author: sort by measured length then work ID; divide into three disjoint rank tertiles; take the ten smallest SHA256(seed|language|author|work_id) values per tertile. No AI output or quality score used.',limits={'English':'500–3500 regex words inclusive','French':'500–3500 regex words inclusive','Chinese':'500–3500 Han characters inclusive (U+3400–U+9FFF); punctuation, whitespace and Latin strings excluded'},word_regex=b.WORD.pattern,screened_candidate_snapshot_sha256=b.sha(source.read_bytes()),legacy_archive=str(archive.relative_to(b.ROOT)),legacy_archive_sha256=b.sha(archive.read_bytes()),generation_state='paused; legacy manifests must not be treated as v2 selections',sampling_caveat='Purposive availability/length-selected authors. Tertile sampling spreads lengths within authors; it does not make languages token-equivalent or balance genres.')
 b.dump(b.OUT/'manifest.json',manifest)
 brief=['# Length-constrained corpus v2','','This is the active human-text corpus for the next study iteration: **2,700 texts, 90 authors, 30 texts per author**. English and French use 500–3,500 words; Chinese uses 500–3,500 Han characters. Limits are inclusive. No text was shortened or combined to meet them.','','| Language | Authors | Texts | Bloggers | Historical literary authors |','|---|---:|---:|---:|---:|']
 for lang,c in counts.items():brief.append(f"| {lang} | 30 | 900 | {c['blog_authors']} | {c['historical_literary_authors']} |")
 brief+=['','The literary portion includes stories, sketches, essays, criticism and classical prose. It is not exclusively fiction. Genre proportions differ by language; the user did not request an equal blog/story split. Chinese mixes modern and classical registers. This corpus broadens authorship but is not a representative sample of a general population.','','## Files','','- [human_texts.csv](human_texts.csv): canonical full text and source metadata. Language-specific CSVs are non-additive views of these same rows.','- [author_coverage.csv](author_coverage.csv): all authors, available/selected counts, genres and length quartiles.','- [selection_ledger.csv](selection_ledger.csv): selection decision for every eligible candidate belonging to a selected author.','- [author_changes.json](author_changes.json): retained, replaced and newly added authors relative to the previous 90.','- [manifest.json](manifest.json), [validation.json](validation.json), [checksums.json](checksums.json): frozen selection recipe and validation.','- [quality_audit.json](quality_audit.json): automatic language-screen exclusions. [screened_coverage.json](screened_coverage.json) includes authors below 30.','- sources/: cached original responses, URL/date/byline evidence, and collection status retained locally.','','## Counting and selection','','English/French words use the regex in manifest.json: Unicode letter/digit runs, with internal straight/curly apostrophes and hyphens retained. Numerals count under this operational convention. Chinese length counts Han code points U+3400–U+9FFF; it does not count punctuation, spaces or Latin text and does not segment words. These units are not equivalent across languages, nor are they model-token lengths.','','Each author contributes ten texts from each of three within-author length rank groups, selected with a fixed SHA256 seed. The complete bodies determine eligibility; there is no truncation, stitching, or selection using mirror performance. All qualifying authors in the screened pool are included. Candidate acquisition was bounded by available original archives, source-specific ordering, and stop targets; it was not an exhaustive or random crawl.','','## Provenance and quality','','Existing literary texts retain source boundaries and rights metadata. New blog texts come from original article containers or full-content official feeds/APIs. Publication dates must precede 30 November 2022. An early publication date does not establish that today’s body is unchanged or unaided by AI. Source URLs, content hashes, attribution evidence, and extraction warnings are preserved in the provenance_json column.','','Language detection and targeted extraction checks were performed. Book-note excerpts, interview/guest cues and identified serial instalments were excluded conservatively. Embedded verse was restored inside the established French work boundaries, and identified footer boilerplate was removed before length checks. The Bortzmeyer adapter includes complete body blocks, and French-labelled English Coulmont posts were excluded. These are screening checks, not manual certification of every text, author attribution, or genre. Some site-level bylines and historical independent-prose classifications retain explicit review flags. Review those before drawing research conclusions. Copyrighted blog material remains for local research; redistribution permission has not been established.','','## Preservation and generation','','The old corpus and source/provenance files are preserved in [the legacy ZIP](../archives/corpus_before_length_filter_20261012T163107Z.zip) (7,326 files; CRC-verified; per-file manifest inside). Originals remain in place. The archive SHA256 is recorded in manifest.json.','','Brief, mirror and rubric runs remain **stopped**. Previous 450-text selections and outputs belong to the earlier corpus and have not been overwritten or silently carried into v2. A future generation run needs its own v2 selection and hashes.','','## Reproduction','','Collection adapters are in scripts/: build_length_corpus.py, collect_length_blogs.py, collect_length_html.py, collect_length_wiki.py, collect_length_special.py, collect_length_final_zh.py. Responses are cached.','','From the project root, reconstruct screening using uv run --no-project --with beautifulsoup4 --with langid --with lxml python scripts/audit_length_corpus.py, then selection using uv run --no-project --with beautifulsoup4 python scripts/finalize_length_corpus.py.','','The candidate snapshot hash records the exact input to selection; adding new source records requires a new version rather than silently treating the result as the frozen corpus.','']
 (b.OUT/'README.md').write_text('\n'.join(brief),encoding='utf8')
 names=['human_texts.csv','english_texts.csv','french_texts.csv','chinese_texts.csv','author_coverage.csv','selection_ledger.csv','author_changes.json','manifest.json','validation.json','quality_audit.json','screened_coverage.json','README.md']
 b.dump(b.OUT/'checksums.json',{name:b.sha((b.OUT/name).read_bytes()) for name in names})
 with zipfile.ZipFile(b.OUT/'corpus_v2_release.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for name in names+['checksums.json']:z.write(b.OUT/name,'corpus_v2/'+name)
 with zipfile.ZipFile(b.OUT/'corpus_v2_release.zip') as z:assert z.testzip() is None
 b.dump(b.OUT/'status.json',dict(stage='validated',total_texts=2700,total_authors=90,ready_authors={lang:30 for lang in counts},generation='stopped'))
 review=[]
 for a in authors:
  r=sorted([r for r in chosen if r['language']==a['language'] and r['author']==a['author']],key=lambda x:x['work_id'])[0]
  review.append(dict(author=r['author'],language=r['language'],title=r['title'],url=r['url'],start=r['text'][:250],end=r['text'][-250:]))
 b.dump(b.OUT/'spot_check_samples.json',review)
 print(json.dumps({'counts':counts,'duplicate_titles':dup_titles,'release_zip_bytes':(b.OUT/'corpus_v2_release.zip').stat().st_size},ensure_ascii=True),flush=True)
if __name__=='__main__':main()
