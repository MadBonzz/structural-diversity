"""Checkpointed SlopShape-method discovery on all 360 multilingual groups.
No generation, API mirrors, existing rubrics, or source identity enters inference.
"""
from __future__ import annotations
import argparse,collections,concurrent.futures,hashlib,itertools,json,os,subprocess,sys,threading,time,traceback
from pathlib import Path
import worker_runtime as rt
import paper_rubric_prompts as prompts
import exploration_360 as generation
import expanded_pipeline as base
ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'analysis_exploration_360'/'rubric_paper_v1'
VERSION='slopshape_multilingual_discovery_360_v1'
MODEL='gpt-6.1-sol'
ENTRYPOINT=Path(__file__).resolve()
PROVIDERS=('groq','cohere')
SEED='human_schema_18_20261013'
STOP=threading.Event()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def atomic(p,x):rt.atomic(p,x)
def freeze(path,value):
 if path.exists():
  if read(path)!=value:raise RuntimeError('Frozen inputs changed: '+str(path))
 else:atomic(path,value)
def rank(x):return digest([SEED,x])
def schema_sample(rows):
 strata=collections.defaultdict(list)
 for r in rows:strata[(r['language'],r['cohort'])].append(r)
 if len(strata)!=6:raise RuntimeError('Expected six language/cohort strata')
 chosen=[]
 for key in sorted(strata):
  authors=collections.defaultdict(list)
  for r in strata[key]:authors[r['author']].append(r)
  if len(authors)<3:raise RuntimeError('Insufficient human schema authors')
  for author in sorted(authors,key=lambda a:rank([key,a]))[:3]:
   chosen.append(min(authors[author],key=lambda r:rank(r['work_id'])))
 return chosen

def prepare():
 rows=generation.selected_rows();docs=[];groups=[];private=[];missing=[]
 for i,row in enumerate(rows):
  wid=row['work_id'];oid='O'+str(i+1).zfill(3);folder=generation.RUN/'works'/wid
  brief=read(folder/'brief.json')
  if brief.get('fingerprint')!=generation.v.fingerprint(row) or not brief['brief'].get('source_usable') or brief.get('audit',{}).get('verdict')!='pass':
   raise RuntimeError('Usable source-audited brief required: '+wid)
  available=[('human',row['text'],{})]
  for provider in PROVIDERS:
   record=read(folder/(provider+'_generated.json'))
   if record.get('fingerprint')!=generation.v.fingerprint(row):raise RuntimeError('Mirror fingerprint mismatch')
   out=record['api_record']['output']
   if out.get('completion_status')=='complete' and out.get('text','').strip():
    available.append((provider,out['text'],record['api_record'].get('recovery',{})))
   else:missing.append({'work_id':wid,'language':row['language'],'provider':provider,'disposition':out.get('completion_status')})
  permutation=sorted(available,key=lambda t:rank([wid,t[0],'blind']))
  members={}
  for label,(source,text,recovery) in zip('ABC',permutation):
   tid=oid+'_'+label;members[label]=tid
   docs.append({'id':tid,'text':text})
   private.append({'id':tid,'work_id':wid,'source':source,'language':row['language'],'cohort':row['cohort'],'author':row['author'],'recovery':recovery})
  groups.append({'id':oid,'members':members})
 if len(docs)!=1077 or len(missing)!=3:raise RuntimeError('Frozen expected coverage changed; inspect before modifying protocol')
 human_by_work={p['work_id']:p['id'] for p in private if p['source']=='human'}
 samples=schema_sample(rows)
 manifest={'version':VERSION,'groups':groups,'document_hashes':{d['id']:digest(d['text']) for d in docs},
  'group_count':360,'document_count':1077,'human_count':360,'mirror_counts':{'groq':357,'cohere':360},
  'missing':missing,'authors':90,'languages':{'English':120,'French':120,'Chinese':120},
  'schema_sample_ids':[human_by_work[r['work_id']] for r in samples],
  'schema_sampling':'Same fixed 18 human texts for all three independent runs; 3 distinct authors from each language x cohort stratum; seeded hash order.',
  'selection_bias':'Existing completion-retained 360 detailed-brief condition; exploratory only.',
  'schema_model':MODEL,'inference_model':MODEL,'model_reasoning_effort':'medium',
  'dedup_model':'codefuse-ai/F2LLM-4B','dedup_primary':'single linkage cosine similarity .85',
  'dedup_sensitivity':'average linkage cosine distance .15 (released code)',
  'source_keys_worker_visible':False,'gemini_excluded':True}
 RUN.mkdir(parents=True,exist_ok=True)
 freeze(RUN/'input_manifest.json',manifest)
 freeze(RUN/'private_source_keys.json',private)
 freeze(RUN/'input_documents.json',docs)
 freeze(RUN/'prompt_manifest.json',{'version':VERSION,'prompts':{k:getattr(prompts,k) for k in ('SCHEMA','RECONCILE','TEMPLATE','COMPARE','FEATURES','QUALITY','STYLE')},'schemas':{k:v for k,v in rt.SCHEMAS.items() if k.startswith('paper_')}})
 return manifest,docs

class StageIncomplete(RuntimeError):pass
class Runner:
 def __init__(self,workers=2):
  self.workers=workers;self.lock=threading.RLock();self.tasks={};self.phase='starting';self.state='running';self.error='';self.started=rt.now();self.finished=threading.Event()
  for p in (RUN/'tasks').glob('*.json'):
   record=read(p)
   if record['state']=='running':record['state']='pending';record['error']='Recovered interrupted task'
   self.tasks[record['id']]=record
  self.thread=threading.Thread(target=self.heartbeat,daemon=True);self.thread.start()
 def heartbeat(self):
  while not self.finished.is_set():
   try:
    if (RUN/'pause.request').exists() or (generation.RUN/'pause.request').exists():STOP.set()
    self.report()
   except Exception as exc:
    atomic(RUN/'heartbeat_error.json',{'error':str(exc),'at':rt.now()})
   self.finished.wait(5)
 def report(self):
  with self.lock:
   counts=collections.defaultdict(collections.Counter)
   active=[]
   for t in self.tasks.values():
    counts[rt.family(t['stage'])][t['state']]+=1
    if t['state']=='running':active.append({'id':t['id'],'stage':t['stage'],'started':t.get('started'),'attempt':t.get('attempts',0)})
   summary={'version':VERSION,'pid':os.getpid(),'state':self.state,'phase':self.phase,'error':self.error,'started':self.started,'heartbeat':rt.now(),'heartbeat_unix':time.time(),'active_jobs':active,'by_stage':{k:dict(v) for k,v in counts.items()},'workers':self.workers,'model':MODEL,'scope':'candidate rubric discovery; no final-corpus scoring or human validation'}
   from rubric_embedding_progress import status as embedding_status, lines as embedding_lines
   summary['embedding']=embedding_status(RUN/'embedding_dedup',self.state)
   atomic(RUN/'live_status.json',summary)
   manifest=read(RUN/'input_manifest.json')
   group_count=manifest['group_count'];document_count=manifest['document_count']
   lines=['# Rubric exploration: '+str(group_count)+' groups','','Updated: '+summary['heartbeat'],'','State: '+self.state,'Phase: '+self.phase,'',
    'Frozen inputs: '+str(manifest['human_count'])+' human texts; mirrors: '+json.dumps(manifest['mirror_counts'])+'. Gemini is excluded. No new briefs or mirrors.','',
    '| Stage | Done | Running | Pending/retry | Failed |','|---|---:|---:|---:|---:|']
   for stage,c in sorted(counts.items()):lines.append('| '+stage+' | '+str(c['done'])+' | '+str(c['running'])+' | '+str(c['pending']+c['retry'])+' | '+str(c['failed'])+' |')
   lines+=embedding_lines(summary['embedding'])
   lines+=['','Extraction target: '+str(document_count)+' templates; matched comparison target: '+str(group_count)+' groups. Later task counts depend on discovered dimensions/features.','',
    'Fresh isolated GPT-6.1 Sol sessions receive only their stage prompt and data, never this conversation or source keys. Each successful output is checkpointed.','',
    'Outputs are candidate features, not a validated final instrument. Repeat reliability, format sensitivity, full scoring and human annotation remain separate later stages.','',
    'Protocol: '+str((RUN/'protocol.md').relative_to(ROOT)),
    'Live status: '+str((RUN/'live_status.json').relative_to(ROOT)),'']
   if self.error:lines+=['Last error: '+self.error,'']
   text='\n'.join(lines)
   (RUN/'progress.md').write_text(text,encoding='utf-8')
   (ROOT/'progress.md').write_text(text,encoding='utf-8')
   (generation.RUN/'progress.md').write_text(text,encoding='utf-8')
 def register(self,stage,payload,prompt):
  key=digest([VERSION,MODEL,stage,payload,prompt,rt.schema_for(stage)])
  with self.lock:
   if key not in self.tasks:
    self.tasks[key]={'id':key,'stage':stage,'state':'pending','attempts':0,'created':rt.now()}
    atomic(RUN/'tasks'/(key+'.json'),self.tasks[key])
  return key
 def update(self,key,**kw):
  with self.lock:
   self.tasks[key].update(kw);atomic(RUN/'tasks'/(key+'.json'),self.tasks[key])
 def job(self,stage,payload,prompt):
  key=self.register(stage,payload,prompt);path=RUN/'steps'/(key+'.json')
  if path.exists():
   saved=read(path)
   if saved['key']!=key:raise RuntimeError('Checkpoint key changed')
   result=prompts.validate(stage,saved['output'],payload)
   self.update(key,state='done',completed=saved['completed']);return result
  previous=self.tasks[key].get('error','')
  if self.tasks[key]['state']=='failed':
   if stage=='paper_template':
    from rubric_evidence_repair import repair
    return repair(self,key,payload)
   raise rt.WorkerDataError(previous)
  for attempt in range(self.tasks[key]['attempts'],2):
   if STOP.is_set():raise rt.WorkerInfrastructureError('Run stop requested')
   self.update(key,state='running',started=rt.now(),attempts=attempt+1,error='')
   active_prompt=prompt if attempt==0 else prompt+'\nTECHNICAL VALIDATION REPAIR: '+previous+'\nKeep the same substantive task; satisfy exact field/ID/evidence rules.\n'
   try:
    result=rt.execute_job(stage,payload,active_prompt,rt.schema_for(stage)['required'],RUN/'workers',MODEL,VERSION,STOP)
    from rubric_evidence_normalization import normalize, VERSION as normalization_version
    result,evidence_corrections=normalize(rt.family(stage),result,payload)
    prompts.validate(stage,result,payload)
    atomic(path,{'key':key,'stage':stage,'output':result,'completed':rt.now(),'attempt':attempt+1,
     'evidence_normalization':{'version':normalization_version,'corrections':evidence_corrections,'raw_worker_output_preserved':True}})
    self.update(key,state='done',completed=rt.now(),error='');self.report();return result
   except rt.WorkerDataError as exc:
    previous=str(exc);self.update(key,state='retry' if attempt==0 else 'failed',error=previous)
   except BaseException as exc:
    # Interrupted/allowance jobs resume from their checkpoint, not a scientific resample.
    self.update(key,state='pending',attempts=attempt,error=str(exc));STOP.set();raise
  if stage=='paper_template':
   from rubric_evidence_repair import repair
   return repair(self,key,payload)
  raise rt.WorkerDataError(previous)
 def batch(self,phase,jobs):
  self.phase=phase
  for stage,payload,prompt in jobs:self.register(stage,payload,prompt)
  self.report();out=[None]*len(jobs);errors=[]
  with concurrent.futures.ThreadPoolExecutor(max_workers=self.workers) as pool:
   pending={};cursor=0
   while cursor<len(jobs) or pending:
    while cursor<len(jobs) and len(pending)<self.workers and not STOP.is_set():
     pending[pool.submit(self.job,*jobs[cursor])]=cursor;cursor+=1
    if not pending:break
    done,_=concurrent.futures.wait(pending,timeout=1,return_when=concurrent.futures.FIRST_COMPLETED)
    for future in done:
     index=pending.pop(future)
     try:out[index]=future.result()
     except rt.WorkerDataError as exc:errors.append({'index':index,'error':str(exc)})
     except BaseException as exc:STOP.set();errors.append({'index':index,'error':str(exc),'infrastructure':True})
  if errors or STOP.is_set():
   atomic(RUN/(phase+'_errors.json'),errors)
   if STOP.is_set():
    root_cause=next((e['error'] for e in errors if any(s in e['error'].lower() for s in ('allowance','auth','quota','rate limit'))),None)
    raise rt.WorkerInfrastructureError(root_cause or next((e['error'] for e in errors if e.get('infrastructure')),'Run stop requested'))
   raise StageIncomplete(phase+': '+str(len(errors))+' failed tasks; no incomplete stage passed downstream')
  return out

def codebook(schema,features,style_reviews):
 style_dims={d['id'] for d in schema if d['style']};ratings=collections.defaultdict(list)
 for vote in style_reviews:
  for review in vote['reviews']:ratings[review['feature_id']].append(review['dependence'])
 result=[]
 for f in features:
  votes=ratings[f['id']]
  if len(votes)!=3:raise RuntimeError('Three independent style votes required')
  explicit=f['schema_dimension'] in style_dims;high=votes.count('high')>=2
  result.append({**f,'style_votes':votes,'explicit_style_dimension':explicit,'majority_high_style':high,
   'strict_structural_eligible':not(explicit or high),'style_vote_tie':len(set(votes))==3})
 return result

def render(schema,result):
 lines=['# Discovered rubric: candidate codebook','','This is a discovered and screened candidate instrument. Reliability, formatting sensitivity and human validation are not complete.','']
 for d in schema:
  lines+=['## '+d['name'],'',d['definition'],'','Scope: '+d['scope'],'','Template fields:','']
  for f in d['fields']:lines.append('- '+f['name']+' ('+f['level']+'): '+f['definition'])
  lines.append('')
  features=[f for f in result if f['schema_dimension']==d['id']]
  if not features:lines+=['No retained candidate features.','']
  for f in features:
   lines+=['### '+f['id']+' — '+f['name'],'',f['question'],'','Type: '+f['type'],'','Applicability: '+f['applicability'],'','Answer menu:','']
   lines+=['- '+o['value']+': '+o['definition'] for o in f['options']]
   lines+=['','Evidence: '+f['evidence_rule'],'','Counterexample: '+f['counterexample'],'','Confounds: '+('; '.join(f['confounds']) or 'None specified.'),'',
    'Strict structural eligible: '+str(f['strict_structural_eligible'])+'. Style votes: '+', '.join(f['style_votes'])+'.','']
 (RUN/'candidate_codebook.md').write_text('\n'.join(lines),encoding='utf-8')

def develop(runner,manifest,docs):
 schema_docs=read(RUN/manifest['schema_input_documents']) if manifest.get('schema_input_documents') else docs
 byid={d['id']:d['text'] for d in schema_docs}
 texts=[{'id':'T'+str(i+1).zfill(2),'text':byid[tid]} for i,tid in enumerate(manifest['schema_sample_ids'])]
 proposals=runner.batch('human_schema_discovery',[('paper_schema_'+str(i),{'texts':texts},prompts.SCHEMA) for i in range(3)])
 atomic(RUN/'schema_proposals.json',proposals)
 schema=runner.batch('schema_consolidation',[('paper_reconcile',{'proposals':proposals},prompts.RECONCILE)])[0]
 atomic(RUN/'discovered_schema.json',schema);dims=schema['dimensions']
 templates=runner.batch('template_extraction',[('paper_template',{'text':d['text'],'schema':dims},prompts.TEMPLATE) for d in docs])
 template_map={d['id']:t for d,t in zip(docs,templates)}
 atomic(RUN/'templates.json',template_map)
 compare_jobs=[]
 for group in manifest['groups']:
  compare_jobs.append(('paper_compare',{'templates':{label:template_map[tid] for label,tid in group['members'].items()},'schema':dims},prompts.COMPARE))
 comparisons=runner.batch('matched_comparison',compare_jobs)
 observations=[{'id':g['id'],**o} for g,o in zip(manifest['groups'],comparisons)]
 atomic(RUN/'observations.json',observations)
 jobs=[];keys=[]
 for repeat in range(3):
  for dim in dims:
   notes=[{'id':o['id'],'differences':[x for x in o['differences'] if x['dimension']==dim['id']],
    'commonalities':[x for x in o['commonalities'] if x['dimension']==dim['id']]} for o in observations]
   jobs.append(('paper_features_'+str(repeat),{'dimension':dim,'observations':notes},prompts.FEATURES));keys.append((repeat,dim['id']))
 proposals=runner.batch('feature_discovery',jobs)
 from paper_rubric_union import combine
 union=combine(keys,proposals);candidates=union['features']
 atomic(RUN/'candidate_union.json',{**union,'runs':proposals})
 batches=[candidates[i:i+20] for i in range(0,len(candidates),20)]
 reviews=runner.batch('answerability_screen',[('paper_quality_'+str(vote),{'features':batch},prompts.QUALITY) for vote in range(2) for batch in batches])
 votes=collections.defaultdict(list)
 for review in reviews:
  for item in review['reviews']:votes[item['feature_id']].append(item)
 screened=[]
 for f in candidates:
  if len(votes[f['id']])!=2:raise RuntimeError('Two independent gate votes required')
  if all(v['decision']=='retain' for v in votes[f['id']]):screened.append(f)
 atomic(RUN/'answerability_screen.json',{'votes':dict(votes),'retained_features':screened,'rule':'Both independent votes must retain; errors never count as pass'})
 runner.phase='embedding_deduplication';runner.report()
 from rubric_embedding_dedup import deduplicate
 dedup=deduplicate(screened,RUN/'embedding_dedup')
 retained=dedup['features']
 atomic(RUN/'deduplicated_candidates.json',dedup)
 batches=[retained[i:i+20] for i in range(0,len(retained),20)]
 style=runner.batch('style_boundary',[('paper_style_'+str(vote),{'features':batch},prompts.STYLE) for vote in range(3) for batch in batches])
 atomic(RUN/'style_boundary.json',{'reviews':style,'rule':'Explicit style dimension OR majority-high excluded from strict structural variant; preserve all features in combined codebook; three-way ties disclosed'})
 features=codebook(dims,retained,style)
 result={'status':'discovery_complete_candidates_only','features':features,'dimensions':dims,
  'counts':{'union':len(candidates),'screened':len(screened),'deduplicated':len(features),'strict_structural':sum(f['strict_structural_eligible'] for f in features)},
  'human_validated':False,'repeat_reliability_complete':False,'format_sensitivity_complete':False,
  'source_groups':manifest['group_count'],'source_documents':manifest['document_count'],'missing_mirrors':manifest['missing'],
  'next_stages':['five-repeat 60-text scoring calibration','full feature application on separate final paper-aligned cohort','degeneracy/off-menu/stability filters','formatting sensitivity tests','human gold annotation'],
  'limitations':['Detailed exploratory briefs differ from paper short briefs','Completion-retained sample; all authors exposed in exploration','Sol judge and two generator models differ from paper','No discrimination or robustness claim can be made from discovery alone']}
 atomic(RUN/'candidate_codebook.json',result);render(dims,features)
 runner.phase='discovery_complete';runner.state='finished_candidate_discovery';runner.report()

def run(workers=2):
 base.RUN=RUN
 with base.RunLock():
  manifest,docs=prepare();runner=Runner(workers);code=0
  try:develop(runner,manifest,docs)
  except BaseException as exc:
   STOP.set();runner.error=str(exc)
   paused=(RUN/'pause.request').exists() or (generation.RUN/'pause.request').exists()
   if paused:runner.state='stopped_by_user';code=3
   elif isinstance(exc,rt.WorkerInfrastructureError):
    runner.state='stopped_infrastructure_checkpointed';code=4
    if any(word in str(exc).lower() for word in ('allowance','auth','quota','rate limit')):runner.state='stopped_allowance_or_auth_checkpointed';code=3
   else:runner.state='stopped_requires_review';code=2
   atomic(RUN/'last_error.json',{'error':str(exc),'traceback':traceback.format_exc(),'at':rt.now(),'exit_code':code})
  finally:
   runner.finished.set();runner.thread.join(timeout=10);runner.report()
  return code

def watchdog(workers=2):
 base.RUN=RUN/'watchdog'
 with base.RunLock():
  for restart in range(3):
   if (RUN/'pause.request').exists() or (generation.RUN/'pause.request').exists():return 3
   stamp=rt.now().replace(':','-')
   with (RUN/(stamp+'.stdout.log')).open('w',encoding='utf-8') as out,(RUN/(stamp+'.stderr.log')).open('w',encoding='utf-8') as err:
    child=subprocess.Popen([sys.executable,'-u',str(ENTRYPOINT),'run','--workers',str(workers)],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    started=time.time();stalled=False
    while child.poll() is None:
     live={}
     try:live=read(RUN/'live_status.json')
     except (OSError,ValueError):pass
     atomic(RUN/'active_launch.json',{'state':'running','watchdog_pid':os.getpid(),'child_pid':child.pid,'heartbeat':rt.now(),'restart':restart})
     hb=live.get('heartbeat_unix',started) if live.get('pid')==child.pid else started
     if time.time()-max(hb,started)>180:
      rt.kill(child);stalled=True;break
     time.sleep(5)
    code=child.wait()
   live=read(RUN/'live_status.json') if (RUN/'live_status.json').exists() else {}
   ended_state=live.get('state','process_ended') if live.get('pid')==child.pid else 'stopped_startup_failure'
   if ended_state=='running':ended_state='stopped_unexpected_exit'
   atomic(RUN/'active_launch.json',{'state':ended_state,'watchdog_pid':os.getpid(),'child_pid':child.pid,'exit_code':code,'heartbeat':rt.now(),'restart':restart,'stalled':stalled})
   if code!=4 and not stalled:return code
   if restart<2:time.sleep(15*(restart+1))
  return 4

def launch(workers=2):
 prepare()
 if (RUN/'pause.request').exists() or (generation.RUN/'pause.request').exists():raise RuntimeError('Explicit resume/remove pause marker required')
 with (RUN/'watchdog.stdout.log').open('a',encoding='utf-8') as out,(RUN/'watchdog.stderr.log').open('a',encoding='utf-8') as err:
  child=subprocess.Popen([sys.executable,'-u',str(ENTRYPOINT),'watchdog','--workers',str(workers)],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
 atomic(RUN/'launch_request.json',{'pid':child.pid,'at':rt.now(),'workers':workers})
 print(json.dumps({'watchdog_pid':child.pid,'run_root':str(RUN.relative_to(ROOT))}))
 return 0

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('command',choices=('prepare','run','watchdog','launch','status'));parser.add_argument('--workers',type=int,default=2);args=parser.parse_args()
 if not 1<=args.workers<=8:raise SystemExit('Workers must be 1..8')
 if args.command=='prepare':
  m,_=prepare();print(json.dumps({k:m[k] for k in ('group_count','document_count','human_count','mirror_counts','missing')}))
 elif args.command=='status':print(json.dumps(read(RUN/'live_status.json')))
 else:sys.exit(globals()[args.command](args.workers))
