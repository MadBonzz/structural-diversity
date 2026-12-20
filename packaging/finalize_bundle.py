from pathlib import Path
import csv,io,json,zipfile,hashlib,collections,sys
csv.field_size_limit(20_000_000)
base=Path(__file__).resolve().parent
incoming=Path(sys.argv[1]) if len(sys.argv)>1 else base/'final-package-input/human_breadth_dataset.zip'
destination=base/'final-deliverable/human_breadth_dataset.zip';destination.parent.mkdir(exist_ok=True)
root='human_breadth_dataset/'
manifest=[];paths=set()
with zipfile.ZipFile(incoming) as original:
 stats=json.loads(original.read('coverage_stats.json'))
 data=original.read('human_texts.csv').decode('utf-8-sig')
 reader=csv.DictReader(io.StringIO(data));fields=reader.fieldnames;rows=list(reader)
 assert {r['language'] for r in rows}=={'English','Chinese','French'}
 assert all(r['text'].strip() for r in rows)
 counts=collections.Counter(r['language'] for r in rows)
 sources=zipfile.ZipFile(io.BytesIO(original.read('collection_sources_and_scripts.zip')))
 with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as out:
  def put(relative,b):
   name=root+relative
   assert name not in paths;paths.add(name);out.writestr(name,b)
   manifest.append({'path':relative,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
  for language in ['English','Chinese','French']:
   rr=[r for r in rows if r['language']==language]
   buf=io.StringIO(newline='');w=csv.DictWriter(buf,fieldnames=fields);w.writeheader();w.writerows(rr)
   b=buf.getvalue().encode('utf-8-sig')
   assert list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))==rr
   put('texts/'+language.lower()+'_texts.csv',b)
  for n in original.namelist():
   if n=='collection_sources_and_scripts.zip':continue
   b=original.read(n)
   if n in ['programmer_repositories.csv','programmer_coverage.csv']:put('github/'+n,b)
   put('collection/output/'+n,b)
  for n in sources.namelist():
   assert not n.startswith('/') and '..' not in Path(n).parts
   assert 'hindi' not in n.casefold()
   b=sources.read(n)
   if n.startswith('data/programmer'):put('github/provenance/'+Path(n).name,b)
   put('collection/'+n,b)
  put('docs/source_audit.md',original.read('source_audit.md'))
  readme=f'''# Human breadth project — final combined package

All English, Chinese, French and GitHub data collected for this project are in this single archive. Sources and scripts are already extracted into folders; there is no second ZIP to unpack.

## Start with these files

- `texts/english_texts.csv`: {counts['English']:,} complete texts from 20 authors.
- `texts/chinese_texts.csv`: {counts['Chinese']:,} complete texts from 20 authors.
- `texts/french_texts.csv`: {counts['French']:,} complete texts from 20 authors.
- `collection/output/human_texts.csv`: combined table, {len(rows):,} complete texts from 60 authors.
- `collection/output/author_coverage.csv`: author counts, register, length statistics and source URLs.
- `collection/output/additional_full_texts.csv`: collected complete texts from lower-count backup authors, excluded from the main cohort.
- `github/programmer_repositories.csv`: 706 repository records across 29 public accounts, with commit evidence and source links.
- `github/programmer_coverage.csv`: account-level repository counts and screening results.
- `github/provenance/`: collected profile, repository, contribution and historical-commit JSON records.
- `docs/source_audit.md`: attribution/date evidence, acquisition choices, rights and remaining research review.
- `collection/output/corpus_overview.xlsx`: compact author/programmer overview.

Every main text row contains its actual body in `text`; metadata-only candidates are not counted in the main cohort. Original dates remain blank when unknown, with the available historical evidence recorded separately. The French collection has 19 authors with at least 40 works, and one with 34.

## Source files and reproducibility

`collection/source/` holds all historical source HTML/text files from the delivered acquisition package. `collection/data/` holds all original acquisition/provenance checkpoints, including actual extracted bodies and pinned original-source references. `collection/` also contains the collection, extraction, build and validation scripts; its original working-directory layout is preserved. Input tables needed by the scripts are in `collection/output/`. Some output tables duplicate the starting CSVs for compatibility and reproducibility.

The GitHub component contains the collected repository/commit/contribution data and links to code trees and snapshots. It does not contain full repository clones or certified working feature milestones. No project code was executed during collection. The priority-candidate screen is not proof of solo authorship.

Chinese combines five modern authors with fifteen classical prose authors; evaluate those registers separately. French includes fiction, criticism, biography and nature vignettes; select a genre/register stratum before the experiment. Review the individual chosen works for independence and transcription quality. Collection is complete for the stated numerical target; this is not a fully manually certified benchmark.

## Reading and integrity

CSV files use UTF-8 with a BOM and quoted multiline text. Use a CSV parser, not newline counts. With Python, set `csv.field_size_limit(20_000_000)` and open with `encoding="utf-8-sig"`.

`checksums.json` gives each packaged file's byte length and SHA-256 hash. `validation.json` records counts and checks. This package contains English, Chinese, French and GitHub material; Hindi is excluded.
'''
  put('README.md',readme.encode())
  put('packaging/finalize_bundle.py',Path(__file__).read_bytes())
  validation={'main_text_rows':len(rows),'counts_by_language':dict(counts),'authors_by_language':{l:len({r['author'] for r in rows if r['language']==l}) for l in counts},'main_text_cells_nonempty':True,'per_language_csv_round_trip_matches_combined':True,'all_prior_archive_files_preserved':True,'all_prior_source_package_files_preserved':True,'github_repository_records':706,'github_accounts':29,'full_repository_clones_included':False,'nested_archives':0}
  put('validation.json',json.dumps(validation,ensure_ascii=False,indent=2).encode())
  out.writestr(root+'checksums.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
 sources.close()
# Validate every member against its input bytes, and confirm a single extracted root.
with zipfile.ZipFile(destination) as z:
 assert z.testzip() is None
 assert all(n.startswith(root) and not n.endswith('.zip') for n in z.namelist())
 for m in json.loads(z.read(root+'checksums.json')):
  b=z.read(root+m['path']);assert len(b)==m['bytes'] and hashlib.sha256(b).hexdigest()==m['sha256']
print(json.dumps({'file':str(destination),'bytes':destination.stat().st_size,'packaged_files':len(manifest)+1,'validation':'passed','counts':dict(counts)},indent=2),flush=True)
