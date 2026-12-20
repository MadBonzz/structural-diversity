#!/usr/bin/env python3
"""Reclassify cached full diffs, export auditable tables, and update the corpus ZIP."""
import csv, pathlib, json, os, io, zipfile, collections, concurrent.futures, hashlib, gzip, sys
import audit_histories as a
ROOT=a.ROOT
OUT=ROOT/'deliverables';OUT.mkdir(exist_ok=True)
rows=list(csv.DictReader((ROOT/'input_repositories.csv').open(encoding='utf-8-sig')))
def encode(x):
 if x is None:return ''
 if isinstance(x,(list,dict)):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
 return x
def writecsv(path, records, fields):
 with path.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
  for r in records:w.writerow({k:encode(r.get(k)) for k in fields})
def main():
 os.environ['FORCE_RECLASSIFY']='1';summaries=[]
 if '--reuse-screened' in sys.argv:
  summaries=[json.loads((ROOT/'repositories'/(r['repo'].replace('/','__')+'.json')).read_text())['summary'] for r in rows]
 else:
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
   for s in ex.map(a.audit,rows):
    summaries.append(s)
    if len(summaries)%50==0:print('final_reclassification',len(summaries),flush=True)
 failed=[s for s in summaries if s['audit_status']=='failed']
 if failed:raise RuntimeError('Unresolved repositories: '+json.dumps(failed))
 allcommits=[];milestones=[];repo_output=[];coverage=collections.defaultdict(list)
 for row,s in zip(rows,summaries):
  safe=row['repo'].replace('/','__');d=json.loads((ROOT/'repositories'/f'{safe}.json').read_text())
  ci=json.loads((ROOT/'ci_runs'/f'{safe}.json').read_text())
  ci_total=ci.get('response',{}).get('total_count')
  assert ci_total is not None, 'Actions query did not return total_count'
  integrated_group={}
  for m in d['milestones']:
   m.update(account=row['account'],repo=row['repo'],feature_commit_url=row['repository_url']+'/commit/'+m['feature_sha'],version_basis='inferred_feature_then_repair_sequence; not_test_certified',repair_commit_count=len(m['repair_commit_shas']),interval_commit_count=len(m['included_commit_shas']),feature_subject=m['feature_message'].splitlines()[0] if m['feature_message'].splitlines() else '(empty commit message)')
   for sha in m['included_commit_shas']:integrated_group[sha]=m['candidate_version']
   milestones.append(m)
  for c in d['commits']:
   suffix='.gitlog.xz' if (ROOT/'raw_diffs'/(safe+'.gitlog.xz')).exists() else '.gitlog.gz'
   c.update(account=row['account'],repo=row['repo'],subject=c['message'].splitlines()[0] if c['message'].splitlines() else '',changed_file_count=len(c['files']),source_file_count=len(c['source_files']),candidate_version=integrated_group.get(c['sha']),diff_evidence_file='raw_diffs/'+safe+suffix)
   allcommits.append(c)
  r=dict(row);r.update(s);r['inferred_version_count']=s['candidate_versions'];r['pre2022_actions_run_count_available']=ci_total
  r['working_version_count']='';r['working_version_count_status']='unknown; no build/behavioral tests run'
  r['milestone_status']=f"full-diff screen complete; {s['candidate_versions']} inferred feature/repair milestones; working status untested"
  repo_output.append(r);coverage[row['account']].append(r)
 fields=['account','repo','repository_url','inferred_version_count','working_version_count','working_version_count_status','audit_status','commits_examined','nonmerge_commits_examined','mainline_commits_examined','feature_candidates_all_refs','bug_fix_commits','mixed_commits','ambiguous_source_commits','diff_coverage_verified','pre2022_actions_run_count_available','default_head_at_audit','history_scope','classification_counts','screening_recommendation','dominant_nonbot_git_author','dominant_nonbot_fraction','primary_source_language','milestone_status']
 writecsv(OUT/'repository_versions.csv',repo_output,fields)
 writecsv(OUT/'programmer_repositories.csv',repo_output,list(dict.fromkeys(list(rows[0])+fields)))
 commitfields=['account','repo','sha','parents','author_date','committer_date','git_author','on_default_first_parent','classification','subject','message','classification_basis','classification_method','semantic_review_status','candidate_version','changed_file_count','source_file_count','files','file_stats','file_categories','added_source_code_lines','removed_source_code_lines','source_code_changed','added_symbols','source_evidence_excerpt','integrated_commit_shas','integrated_classifications','commit_url','diff_evidence_file']
 writecsv(OUT/'commit_classifications.csv',allcommits,commitfields)
 milestonefields=['account','repo','candidate_version','feature_sha','feature_subject','feature_message','feature_classification','selected_snapshot_sha','selected_snapshot_date','repair_commit_count','interval_commit_count','repair_commit_shas','included_commit_shas','boundary_sha','boundary_classification','validation_status','bug_free_verified','working_version_number','version_basis','feature_commit_url','snapshot_url']
 writecsv(OUT/'feature_milestones.csv',milestones,milestonefields)
 accountrows=[dict(account=k,repositories=len(v),inferred_versions=sum(x['inferred_version_count'] for x in v),repositories_with_2plus_inferred_versions=sum(x['inferred_version_count']>=2 for x in v),working_version_count='',working_count_status='unknown',repository_urls=[x['repository_url'] for x in v]) for k,v in sorted(coverage.items())]
 writecsv(OUT/'programmer_version_coverage.csv',accountrows,list(accountrows[0]))
 stats=dict(repositories=len(repo_output),accounts=len(coverage),repositories_with_pre2022_history=sum(x['commits_examined']>0 for x in repo_output),repositories_without_pre2022_history=[x['repo'] for x in repo_output if not x['commits_examined']],commits_examined=len(allcommits),nonmerge_commits=sum(len(x['parents'])<=1 for x in allcommits),mainline_commits=sum(x['on_default_first_parent'] for x in allcommits),inferred_feature_versions=len(milestones),repair_commits_folded_into_milestones=sum(x['repair_commit_count'] for x in milestones),classification_counts=dict(collections.Counter(x['classification'] for x in allcommits)),manual_commit_overrides=sum(x['semantic_review_status']=='manually_reviewed' for x in allcommits),historical_actions_queries=len(repo_output),historical_actions_runs_returned=sum(x['pre2022_actions_run_count_available'] for x in repo_output),working_versions_test_certified=0,working_version_count=None,code_executed_during_audit=False,diff_coverage_all_repositories_verified=all(x['diff_coverage_verified'] for x in repo_output))
 (OUT/'audit_statistics.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2))
 notes=f'''# GitHub commit and milestone audit

## What was completed

All {stats['repositories']} inventoried repositories were screened using complete available pre-2022 git histories and file diffs. This covers {stats['commits_examined']:,} commits, including {stats['nonmerge_commits']:,} nonmerge commits. Independent metadata enumeration verifies that every eligible commit has a diff record. Both author and committer timestamps must fall before 2022-01-01 00:00 UTC.

The audit found {stats['inferred_feature_versions']:,} **history-inferred feature/repair milestones** on the current default branch's first-parent history. This is an automated screening estimate. It is not a count of test-certified working or bug-free versions. The main counts are in `repository_versions.csv`, one row per repository, including repositories with zero candidates or no eligible history. `feature_milestones.csv` contains the candidate snapshot SHA and URL for every inferred version. `commit_classifications.csv` contains each commit's complete message, file stats, evidence, label and classification method. `repositories/` contains the same structured detail per project, while `raw_diffs/` contains the full original git diff streams, compressed with XZ (or gzip in intermediate checkpoints).

## Classification

The classifier considers the subject and description, changed-file roles, added/removed source lines, declarations, and integrated branch history. Labels distinguish feature candidates, bug fixes, mixed changes, refactoring/performance, removals, documentation/examples, tests, dependency/build changes, source header compatibility, formatting/comments/version constants, and ambiguous source edits. Source declarations are corroboration rather than proof of user-visible functionality. Generic merge commits are also checked against the commits introduced by their non-first-parent branches. Net source changes still need to be present. This is deterministic static screening, not an LLM semantic review of every commit. {stats['manual_commit_overrides']} Kilo commit labels received explicit manual diff-review overrides; the remaining labels are marked `not_manually_reviewed`.

## Version grouping

Versions are counted on a single first-parent mainline, not by adding branch and merge counts together. A source-bearing initial commit or a feature/mixed integration starts a candidate version. Following repair commits are folded into that candidate, and its selected snapshot is the last detected repair, or the feature commit when no subsequent repair is detected. Documentation, tests and build metadata alone do not start new feature versions. A subsequent detected feature starts the next candidate. An ambiguous source change, refactor/performance change or removal ends the interval rather than assuming it preserves the feature set. This deliberately leaves gaps requiring review. Features introduced through several consecutive feature commits can therefore be over-split until their shared feature set is reviewed. Unrecognized feature descriptions can also be missed. Repair grouping follows adjacency on the mainline and does not prove that every following fix repairs the immediately preceding feature. Detailed SHA lists permit regrouping.

The default branch is the branch recorded in the existing bare clone's HEAD at audit time. Historical default-branch changes and unreachable/deleted branches are not reconstructed. All fetched refs are included in the commit table, but side branches do not receive independent version counts. Source-role rules exclude tests, examples, generated/vendor files and known metadata paths; unusual layouts can still be misclassified. The original human-attribution/collaboration screening remains in the updated repository inventory.

## Working status and test evidence

`working_version_count` is blank and explicitly `unknown`, rather than zero. `inferred_version_count` is the estimate produced by the requested message/description/diff analysis. Zero test-certified working versions means none were certified, not that the repositories do not work. No repository source was executed in this audit. Build success, test-suite success and feature acceptance tests were not established.

Historical GitHub Actions queries were made for all {stats['historical_actions_queries']} repositories, using the before-2022 creation filter; {stats['historical_actions_runs_returned']} matching runs were returned. Their raw responses are preserved in `ci_runs/`. This does not imply that historical CI never ran, and it does not cover legacy Travis/status checks or independent test records. The API query was separately checked against an active repository's current run query to confirm that the date filter—not the absence of all Actions activity—produced the empty historical result.

To call a candidate a validated working version, define feature acceptance criteria for its cumulative feature set, restore its historical toolchain/dependencies, and run those criteria plus the relevant regression tests. Passing those tests supports an operational definition of working; message/diff inspection alone does not establish it.

## Use and reproducibility

Start with `repository_versions.csv`, filter by the existing individual-attribution recommendation, then use `feature_milestones.csv` to inspect the selected code snapshots and repair chains. Do not train or report a benchmark using these as certified working milestones without validation. CSVs use UTF-8 with BOM and quoted multiline fields. With Python, raise `csv.field_size_limit(20_000_000)` before reading the commit table.

`audit_histories.py` collects/checks full git diffs and screens commits; `finish_audit.py` regenerates tables and this package from cached evidence. To regenerate CSVs from the packaged screened records without network access, run `python finish_audit.py --reuse-screened --export-only`. Re-running classification requires local git histories or cloning the repositories. ZIP rebuilding also requires the prior base ZIP at the script's configured path. The input repository list and manually reviewed overrides are included. The audit date is 2026-10-11 UTC. Full repository clones are not included; diff evidence and pinned snapshot URLs are included.
'''
 (OUT/'README.md').write_text(notes)
 # Counts and SHA relationships must reconcile before packaging.
 assert len(repo_output)==706 and len({x['repo'] for x in repo_output})==706
 for row,s in zip(rows,summaries):
  d=json.loads((ROOT/'repositories'/(row['repo'].replace('/','__')+'.json')).read_text());cs={c['sha']:c for c in d['commits']}
  assert len(d['milestones'])==s['candidate_versions']
  for m in d['milestones']:
   assert m['feature_sha'] in cs and m['selected_snapshot_sha'] in cs
   assert cs[m['selected_snapshot_sha']]['on_default_first_parent']
   assert cs[m['feature_sha']]['classification'] in a.FEATURES
   assert all(cs[x]['classification']=='bug_fix' for x in m['repair_commit_shas'])
   assert m['validation_status']=='not_tested' and m['bug_free_verified'] is None
 for path,count in [(OUT/'repository_versions.csv',706),(OUT/'commit_classifications.csv',len(allcommits)),(OUT/'feature_milestones.csv',len(milestones))]:
  csv.field_size_limit(20_000_000)
  assert sum(1 for _ in csv.DictReader(path.open(encoding='utf-8-sig')))==count
 (OUT/'validation.json').write_text(json.dumps({'repository_count':706,'all_commit_diff_coverage_verified':True,'milestone_counts_reconcile':True,'selected_snapshot_relationships_verified':True,'CSV_round_trip_verified':True,'working_status_kept_unknown':True},indent=2))
 if '--export-only' in sys.argv:
  print(json.dumps({'stats':stats,'directory':str(OUT)},indent=2),flush=True);return
 # Update the single existing combined dataset package while preserving corpus content.
 original=ROOT.parent/'final-deliverable/human_breadth_dataset.zip';final=OUT/'human_breadth_dataset.zip';prefix='human_breadth_dataset/'
 additions={}
 deliverable_names={'README.md','repository_versions.csv','programmer_repositories.csv','commit_classifications.csv','feature_milestones.csv','programmer_version_coverage.csv','audit_statistics.json','validation.json'}
 for f in OUT.iterdir():
  if f.is_file() and f.name in deliverable_names:additions[prefix+'github/milestone_audit/'+f.name]=f.read_bytes()
 for dirname in ['repositories','raw_diffs','ci_runs']:
  for f in sorted((ROOT/dirname).iterdir()):
   if dirname=='raw_diffs' and f.name.endswith('.gitlog.gz') and f.with_suffix('.xz').exists():continue
   if f.is_file():additions[prefix+'github/milestone_audit/'+dirname+'/'+f.name]=f.read_bytes()
 for name in ['audit_histories.py','finish_audit.py','input_repositories.csv','manual_overrides.json','repair_bundle.py','compress_evidence.py']:
  if not (ROOT/name).exists():continue
  additions[prefix+'github/milestone_audit/'+name]=(ROOT/name).read_bytes()
 for key in ['github/programmer_repositories.csv','collection/output/programmer_repositories.csv']:
  additions[prefix+key]=(OUT/'programmer_repositories.csv').read_bytes()
 additions[prefix+'github/repository_versions.csv']=(OUT/'repository_versions.csv').read_bytes()
 additions[prefix+'github/feature_milestones.csv']=(OUT/'feature_milestones.csv').read_bytes()
 with zipfile.ZipFile(original) as zin:
  prior_readme=zin.read(prefix+'README.md').decode()
  additions[prefix+'README.md']=(prior_readme+'\n## Updated GitHub milestone audit\n\nThe complete commit/diff screen and per-repository inferred version counts are now in `github/milestone_audit/`. Start with `github/repository_versions.csv` and `github/feature_milestones.csv`. Candidate feature/repair milestones remain untested; working-version counts are explicitly unknown. The English, Chinese and French text data are unchanged.\n').encode()
  additions[prefix+'docs/github_milestone_audit.md']=(OUT/'README.md').read_bytes()
  additions[prefix+'validation.json']=json.dumps({'original_corpus_validation':json.loads(zin.read(prefix+'validation.json')),'github_milestone_audit':json.loads((OUT/'validation.json').read_text()),'audit_statistics':stats},indent=2).encode()
  legacy_manifest=json.loads(zin.read(prefix+'collection/output/file_manifest.json'))
  for entry in legacy_manifest:
   target=prefix+'collection/output/'+entry['file']
   if target in additions:
    data=additions[target];entry['bytes']=len(data);entry['sha256']=hashlib.sha256(data).hexdigest()
  additions[prefix+'collection/output/file_manifest.json']=json.dumps(legacy_manifest,ensure_ascii=False,indent=2).encode()
  manifest={}
  with zipfile.ZipFile(final,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as zout:
   for info in zin.infolist():
    if info.filename in additions or info.filename==prefix+'checksums.json':continue
    data=zin.read(info.filename);zout.writestr(info.filename,data);manifest[info.filename[len(prefix):]]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
   for name,data in additions.items():
    zout.writestr(name,data);manifest[name[len(prefix):]]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
   zout.writestr(prefix+'checksums.json',json.dumps(manifest,ensure_ascii=False,indent=2))
 with zipfile.ZipFile(final) as z:
  assert z.testzip() is None
  checks=json.loads(z.read(prefix+'checksums.json'))
  for n,m in checks.items():
   b=z.read(prefix+n);assert len(b)==m['bytes'] and hashlib.sha256(b).hexdigest()==m['sha256']
 print(json.dumps({'stats':stats,'zip':str(final),'bytes':final.stat().st_size},indent=2),flush=True)
if __name__=='__main__':main()
