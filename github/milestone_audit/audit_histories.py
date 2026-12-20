#!/usr/bin/env python3
"""Exhaustive pre-2022 commit/diff screening. Does not certify absence of bugs."""
import csv, json, re, subprocess, gzip, lzma, pathlib, concurrent.futures, collections, datetime, os, time, hashlib
ROOT=pathlib.Path(__file__).resolve().parent
GITROOT=ROOT.parent/'corpus-work/source/git-histories'
CUTOFF=datetime.datetime(2022,1,1,tzinfo=datetime.timezone.utc)
for d in ['raw_diffs','repositories','errors']:(ROOT/d).mkdir(exist_ok=True)
SOURCE={'.py','.js','.ts','.tsx','.jsx','.c','.h','.cpp','.cc','.hpp','.go','.rs','.rb','.php','.java','.cs','.swift','.m','.lua','.el','.clj','.hs','.ml','.scala','.kt','.zig','.erl','.ex','.exs','.sh','.html','.css','.vue','.svelte','.pl','.pm','.r','.R','.sql','.f90','.tcl'}
FIX=re.compile(r'\b(fix(?:ed|es|ing)?|bug(?:s|fix)?|regression|crash(?:es)?|leak|incorrect|broken|segfault|overflow|off.by.one|workaround|hotfix|repair|prevent|handle errors?)\b',re.I)
FEAT=re.compile(r'\b(feat(?:ure)?(?:s)?|add(?:ed|s|ing)?|implement(?:ed|s|ing|ation)?|support(?:ed|s|ing)?|introduc(?:e|ed|es|ing)|enable(?:d|s)?|allow(?:s|ed)?|expose|provide(?:s)?)\b',re.I)
REFACTOR=re.compile(r'\b(refactor|cleanup|clean.up|reorganize|rename|simplify|extract|reformat|style|deduplicate|optimi[sz]e|performance|speed.up)\b',re.I)
REMOVE=re.compile(r'\b(remove|delete|drop|disable|deprecat(?:e|ed|ion))\b',re.I)
DEP=re.compile(r'\b(dependenc(?:y|ies)|bump|upgrade|downgrade|deps|vendor|lockfile)\b',re.I)
RELEASE=re.compile(r'\b(release|version|publish)\b',re.I)
FUN=re.compile(r'^\+\s*(?:(?:export|public|async|static|inline)\s+)*(?:def\s+([\w]+)|(?:async\s+)?function\s+([\w]+)|func\s+(?:\([^)]*\)\s*)?([\w]+)|(?:pub\s+)?fn\s+([\w]+)|class\s+([\w]+)|(?:[\w*]+\s+)+([\w]+)\s*\([^;]*\)\s*\{)',re.M)
def run(p,args,timeout=120):
 return subprocess.check_output(['git','-c','core.hooksPath=/dev/null','-C',str(p),*args],stderr=subprocess.PIPE,timeout=timeout)
def kind(f):
 s=f.lower();base=pathlib.PurePosixPath(f).name.lower()
 if re.search(r'(^|/)(vendor|vendors|third_party|node_modules|dist|coverage|generated)(/|$)',s) or base.endswith('.min.js'):return 'vendor_generated'
 if re.search(r'(^|/)(test|tests|spec|specs|fixtures|__tests__)(/|$)',s) or re.search(r'(^test_|_test\.|\.test\.|\.spec\.)',base):return 'tests'
 if re.search(r'(^|/)(docs?|examples?|demo|demos|benchmarks?)(/|$)',s) or base.startswith(('readme','license','changelog','authors','contributing','history','todo','copying')) or pathlib.Path(f).suffix.lower() in {'.md','.rst','.txt','.adoc'}:return 'docs_examples'
 if base in {'package.json','package-lock.json','yarn.lock','pnpm-lock.yaml','cargo.toml','cargo.lock','go.mod','go.sum','requirements.txt','gemfile','gemfile.lock','composer.json','composer.lock','setup.py','pyproject.toml','pom.xml'}:return 'dependency_build'
 if pathlib.Path(f).suffix in SOURCE:return 'source'
 if s.startswith('.github/') or base.startswith(('.travis','.gitignore','.gitattributes','.npmignore')) or base in {'makefile','cmakelists.txt','dockerfile','tox.ini'} or pathlib.Path(f).suffix in {'.yml','.yaml','.json','.toml','.ini'}:return 'config_build'
 return 'other'
def classify(c):
 msg=c['message']; files=c['files'];source=[f for f in files if kind(f)=='source']; cats=collections.Counter(kind(f) for f in files)
 subject=msg.splitlines()[0] if msg.splitlines() else ''
 if len(c['parents'])>1 and subject.lower().startswith(('merge pull request','merge branch')):
  body=[l.strip() for l in msg.splitlines()[1:] if l.strip()]
  if body:subject=body[0]
 # A repair subject takes precedence over incidental feature language in its explanation.
 reasons=[]; feat=bool(FEAT.search(subject));fix=bool(FIX.search(subject)) or bool(FIX.search(msg));ref=bool(REFACTOR.search(subject));dep=bool(DEP.search(subject))
 # Interface evidence is corroboration, never treated as proof of user-visible behavior.
 active=False;added=[];removed=[];declarations=[];file=''
 for line in c['patch'].splitlines():
  if line.startswith('diff --git '):active=False
  if line.startswith('+++ b/'):
   file=line[6:];active=kind(file)=='source'
  elif line.startswith('--- a/') and not active:
   file=line[6:];active=kind(file)=='source'
  if not active or not line.startswith(('+','-')) or line.startswith(('+++','---')):continue
  text=line[1:].strip()
  # Ignore comment-only, blank and version-constant edits when identifying a feature.
  if not text or text.startswith(('//','/*','* ','*/')) or (pathlib.Path(file).suffix in {'.py','.sh','.rb','.pl','.r','.R'} and text.startswith('#')) or (pathlib.Path(file).suffix=='.el' and text.startswith(';')):continue
  if re.match(r'(?:#define\s+\w*VERSION\b|(?:const\s+)?(?:\w*VERSION\w*|__version__|version)\s*[:=])',text,re.I):continue
  (added if line[0]=='+' else removed).append(re.sub(r'\s+',' ',text))
  if line[0]=='+' and len(line)<1000:declarations.extend(FUN.findall(line))
 newfunc=[next(x for x in m if x) for m in declarations][:100]
 # Moving the same statements can change behavior. Equal line multisets must not
 # make a code edit disappear as metadata; uncertain formatting remains reviewable.
 code_changed=bool(added or removed)
 c.update(file_categories=dict(cats),source_files=source,added_symbols=newfunc,message_feature_signal=feat,message_fix_signal=fix,added_source_code_lines=len(added),removed_source_code_lines=len(removed),source_code_changed=code_changed,source_evidence_excerpt=added[:12]+['REMOVED: '+x for x in removed[:8]])
 if not files:label='empty_or_metadata';reasons.append('no textual/file changes')
 elif not source:
  label='tests_only' if set(cats)=={'tests'} else 'docs_examples_only' if set(cats)<={'docs_examples','other'} and cats.get('docs_examples') else 'dependency_build' if dep or cats.get('dependency_build') else 'config_other'
  reasons.append('no non-test/non-example source-file changes')
 elif not code_changed:label='source_comments_format_metadata';reasons.append('source changes only affect comments, blank lines or recognized version constants')
 elif not c['parents']:label='initial_feature_candidate';reasons.append('root commit introduces source code')
 elif feat and fix:label='mixed_feature_fix';reasons.append('feature and repair language with source changes')
 elif fix:label='bug_fix';reasons.append('repair language with source changes')
 elif all(x.startswith(('#include','#define','#ifdef','#ifndef','#if ','#endif','#else','#undef','#elif')) for x in added+removed):label='source_build_compatibility';reasons.append('source patch only changes preprocessor directives/headers')
 elif ref:label='refactor_performance';reasons.append('refactor/performance language with source changes')
 elif dep:label='dependency_build';reasons.append('dependency update language')
 elif feat and added:
  label='feature_addition_candidate';reasons.append('feature language corroborated by source changes')
 elif REMOVE.search(msg):label='removal_change';reasons.append('removal/deprecation language with source changes')
 elif RELEASE.search(msg):label='release_metadata';reasons.append('release/version language; needs behavior review')
 else:label='ambiguous_source_change';reasons.append('source changed but feature versus repair cannot be resolved by rules')
 if newfunc:reasons.append('added declarations: '+', '.join(newfunc[:12]))
 if len(c['parents'])>1:reasons.append('merge compared against first parent; mainline integration may represent several changes')
 c.update(classification=label,classification_basis='; '.join(reasons),classification_method='deterministic_message_and_full_diff_screen_v1',semantic_review_status='not_manually_reviewed')
def parse(raw):
 for chunk in re.split(rb'\x1e(?=[0-9a-f]{40}\x00)',raw)[1:]:
  fields=chunk.split(b'\x00',6)
  if len(fields)!=7:raise ValueError('malformed git record')
  sha,parents,ad,cd,author,msg,patch=[x.decode('utf-8','replace') for x in fields]
  if datetime.datetime.fromisoformat(ad)>=CUTOFF or datetime.datetime.fromisoformat(cd)>=CUTOFF:continue
  num=collections.OrderedDict()
  for line in patch.splitlines():
   m=re.match(r'^(\d+|-)\t(\d+|-)\t(.+)$',line)
   if m:num[m[3]]={'additions':None if m[1]=='-' else int(m[1]),'deletions':None if m[2]=='-' else int(m[2])}
  c=dict(sha=sha.strip(),parents=parents.split(),author_date=ad,committer_date=cd,git_author=author,message=msg.rstrip(),files=list(num),file_stats=num,patch=patch)
  classify(c);yield c
FEATURES={'initial_feature_candidate','feature_addition_candidate','mixed_feature_fix'}
def audit(row):
 repo=row['repo'];safe=repo.replace('/','__');dest=ROOT/'repositories'/f'{safe}.json';p=GITROOT/repo
 if dest.exists() and os.environ.get('FORCE_RECLASSIFY')!='1':return json.loads(dest.read_text())['summary']
 try:
  if not p.exists():
   p.parent.mkdir(parents=True,exist_ok=True)
   subprocess.run(['git','clone','--bare','--quiet',row['repository_url']+'.git',str(p)],check=True,capture_output=True,timeout=240)
  # Populate blobs in one request instead of one lazy network request per historical file.
  rawpath=ROOT/'raw_diffs'/f'{safe}.gitlog.gz'
  xzpath=ROOT/'raw_diffs'/f'{safe}.gitlog.xz'
  if xzpath.exists():raw=lzma.open(xzpath,'rb').read()
  elif rawpath.exists():raw=gzip.open(rawpath,'rb').read()
  else:
   n=run(p,['rev-list','--all','--count']).strip()
   if n==b'0':raw=b''
   else:
    fetched=subprocess.run(['git','-c','core.hooksPath=/dev/null','-C',str(p),'-c','fetch.negotiationAlgorithm=noop','fetch','--refetch','--no-filter','--quiet','origin','+refs/heads/*:refs/heads/*','+refs/tags/*:refs/tags/*'],capture_output=True,timeout=240)
    if fetched.returncode:raise RuntimeError('full-blob fetch failed: '+fetched.stderr.decode(errors='replace')[-700:])
    raw=run(p,['log','--all','--reverse','--topo-order','--before=2022-01-01T00:00:00Z','--format=%x1e%H%x00%P%x00%aI%x00%cI%x00%aN%x00%B%x00','--numstat','--patch','--diff-merges=first-parent','--no-ext-diff','--no-textconv','--full-index'],timeout=300)
   with gzip.open(rawpath,'wb',compresslevel=6) as f:f.write(raw)
  commits=list(parse(raw));bysha={c['sha']:c for c in commits}
  overrides=json.loads((ROOT/'manual_overrides.json').read_text()).get(repo,{}) if (ROOT/'manual_overrides.json').exists() else {}
  for c in commits:
   if c['sha'] in overrides:
    c['classification']=overrides[c['sha']]['classification'];c['classification_basis']=overrides[c['sha']]['reason'];c['classification_method']='manual_diff_review_override';c['semantic_review_status']='manually_reviewed'
   if len(c['parents'])>1:
    introduced=run(p,['rev-list',*c['parents'][1:],'^'+c['parents'][0]]).decode().splitlines()
    labels=collections.Counter(bysha[s]['classification'] for s in introduced if s in bysha)
    c['integrated_commit_shas']=[s for s in introduced if s in bysha];c['integrated_classifications']=dict(labels)
    if c['semantic_review_status']!='manually_reviewed' and c['source_code_changed'] and c['classification']=='ambiguous_source_change':
     if any(labels[x] for x in FEATURES):
      c['classification']='mixed_feature_fix' if labels['bug_fix'] else 'feature_addition_candidate';c['classification_basis']='first-parent source diff integrates branch commits classified as feature additions'+(' and repairs' if labels['bug_fix'] else '');c['classification_method']='branch_history_and_full_diff_screen_v1'
     elif labels['bug_fix'] and not labels['ambiguous_source_change']:
      c['classification']='bug_fix';c['classification_basis']='first-parent source diff integrates repairs without detected feature additions';c['classification_method']='branch_history_and_full_diff_screen_v1'
  metadata=run(p,['log','--all','--before=2022-01-01T00:00:00Z','--format=%H%x00%aI%x00%cI']).decode().splitlines()
  expected=set()
  for line in metadata:
   f=line.split('\x00')
   if len(f)==3 and datetime.datetime.fromisoformat(f[1])<CUTOFF and datetime.datetime.fromisoformat(f[2])<CUTOFF:expected.add(f[0])
  if expected!=set(bysha):raise ValueError('diff coverage mismatch: missing '+str(len(expected-set(bysha)))+' extra '+str(len(set(bysha)-expected)))
  chain=run(p,['rev-list','--first-parent','--reverse','HEAD']).decode().splitlines() if commits else []
  main=[bysha[s] for s in chain if s in bysha];head=run(p,['rev-parse','HEAD']).decode().strip() if commits else ''
  # A conservative boundary: ambiguous/mixed/removal commits also end a repair-only interval.
  boundaries=FEATURES|{'ambiguous_source_change','removal_change','refactor_performance'}
  milestones=[];active=None
  for c in main:
   label=c['classification']
   if label in boundaries and active:
    active['boundary_sha']=c['sha'];active['boundary_classification']=label;milestones.append(active);active=None
   if label in FEATURES:
    active={'candidate_version':len(milestones)+1,'feature_sha':c['sha'],'feature_message':c['message'],'feature_classification':label,'selected_snapshot_sha':c['sha'],'selected_snapshot_date':c['committer_date'],'included_commit_shas':[c['sha']],'repair_commit_shas':[],'validation_status':'not_tested','bug_free_verified':None,'boundary_sha':None,'boundary_classification':None}
   elif active:
    active['included_commit_shas'].append(c['sha'])
    if label=='bug_fix':
     active['repair_commit_shas'].append(c['sha']);active['selected_snapshot_sha']=c['sha'];active['selected_snapshot_date']=c['committer_date']
  if active:milestones.append(active)
  for i,m in enumerate(milestones,1):
   m['candidate_version']=i;m['snapshot_url']=row['repository_url']+'/tree/'+m['selected_snapshot_sha'];m['working_version_number']=None
  mainshas={x['sha'] for x in main}
  for c in commits:
   c.pop('patch');c['on_default_first_parent']=c['sha'] in mainshas;c['commit_url']=row['repository_url']+'/commit/'+c['sha']
  counts=collections.Counter(c['classification'] for c in commits)
  summary=dict(account=row['account'],repo=repo,repository_url=row['repository_url'],audit_status='diff_screen_complete' if commits else 'no_pre2022_history',history_scope='all_fetched_refs; versions_on_current_default_first_parent',default_head_at_audit=head,commits_examined=len(commits),nonmerge_commits_examined=sum(len(c['parents'])<=1 for c in commits),mainline_commits_examined=len(main),candidate_versions=len(milestones),tested_working_versions=0,bug_free_version_count=None,bug_free_count_status='unknown_no_behavioral_validation',feature_candidates_all_refs=sum(counts[x] for x in FEATURES),bug_fix_commits=counts['bug_fix'],mixed_commits=counts['mixed_feature_fix'],ambiguous_source_commits=counts['ambiguous_source_change'],classification_counts=dict(counts),diff_coverage_verified=True,error='',screening_recommendation=row['screening_recommendation'])
  dest.write_text(json.dumps(dict(summary=summary,commits=commits,milestones=milestones),ensure_ascii=False))
  return summary
 except Exception as e:
  error={'repo':repo,'error':str(e)};(ROOT/'errors'/f'{safe}.json').write_text(json.dumps(error))
  return dict(account=row['account'],repo=repo,repository_url=row['repository_url'],audit_status='failed',candidate_versions=None,bug_free_version_count=None,tested_working_versions=0,error=str(e))
def main():
 rows=list(csv.DictReader((ROOT/'input_repositories.csv').open(encoding='utf-8-sig')))
 results=[];start=time.time()
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
  for future in concurrent.futures.as_completed([ex.submit(audit,r) for r in rows]):
   s=future.result();results.append(s)
   (ROOT/'progress.json').write_text(json.dumps({'completed':len(results),'total':len(rows),'statuses':dict(collections.Counter(x['audit_status'] for x in results)),'elapsed_seconds':round(time.time()-start)},indent=2))
   if len(results)%10==0 or s['audit_status']=='failed':print(json.dumps({'completed':len(results),'repo':s['repo'],'status':s['audit_status'],'commits':s.get('commits_examined'),'candidates':s.get('candidate_versions'),'error':s.get('error','')}),flush=True)
 (ROOT/'summaries.json').write_text(json.dumps(sorted(results,key=lambda x:x['repo']),ensure_ascii=False,indent=2))
 print((ROOT/'progress.json').read_text(),flush=True)
if __name__=='__main__':main()
