"""450-text v2 sample, verified artifact migration, and independent mirror queues."""
from __future__ import annotations
import argparse,collections,concurrent.futures,copy,hashlib,json,os,re,subprocess,sys,threading,time
from pathlib import Path
import dual_pipeline as d
import resilient_queue as q
import sampling
import api_mirror_runtime as api
from worker_runtime import atomic,digest,now,validate_output
ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'analysis_v2_run'
OLD=ROOT/'analysis_api_run'
VERSION='length_v2_450_three_models_v1'
SEED='length_v2_sample5_20261012_v1'
def corpus():
 path=ROOT/'corpus_v2/human_texts.csv';checksum=hashlib.sha256(path.read_bytes()).hexdigest()
 expected=d.p.read_json(ROOT/'corpus_v2/checksums.json')['human_texts.csv']
 if checksum!=expected:raise RuntimeError('Active corpus file checksum mismatch')
 rows=d.p.rows_csv(path)
 for r in rows:
  meta=json.loads(r.pop('provenance_json'));r.update({k:v for k,v in meta.items() if k not in r})
  r['cohort']='blog_extension' if r.get('cohort')=='blog_extension' else 'historical_main'
  if digest(r['text'])!=r['text_sha256']:raise RuntimeError('Source hash mismatch')
 return rows,checksum
def selected_rows():
 rows,checksum=corpus();m=d.p.read_json(RUN/'corpus/generation_sample.json')
 if checksum!=m['canonical_file_sha256']:raise RuntimeError('Frozen sample source changed')
 return sampling.validate_sample(m,rows,d.p.corpus_fingerprint(rows))
def fingerprint(row):
 return digest(json.dumps({'version':VERSION,'source':row['text_sha256'],'brief_protocol':d.p.experiment_fingerprint(row),'models':api.MODELS,'api_protocol':api.VERSION},sort_keys=True))
def configure():
 d.RUN=RUN;d.p.RUN=RUN;d.VERSION=VERSION;d.selected_rows=selected_rows;d.fingerprint=fingerprint
 # Legacy reuse is performed explicitly during prepare, with a migration ledger.
 d.legacy_pair=lambda row:None
def eligible_reuse(row,oldrow,b,s):
 if row['author']!=oldrow['author'] or row['language']!=oldrow['language']:return False
 if row['text']!=oldrow['text'] or s.get('source_hash')!=row['text_sha256']:return False
 if not b.get('brief',{}).get('source_usable') or b.get('audit',{}).get('verdict')!='pass':return False
 if b.get('fingerprint')!=s.get('fingerprint'):return False
 return b.get('commission')==d.p.commission(row,b['brief'])
def migrate(rows,oldrows):
 oldmap={(r['author'],r['text_sha256']):r for r in oldrows};ledger=[]
 for row in rows:
  oldrow=oldmap.get((row['author'],row['text_sha256']))
  if not oldrow:continue
  folder=OLD/'works'/oldrow['work_id']
  if not (folder/'brief.json').exists() or not(folder/'summary.json').exists():continue
  b=d.p.read_json(folder/'brief.json');s=d.p.read_json(folder/'summary.json')
  if not eligible_reuse(row,oldrow,b,s):continue
  stage='brief_chinese' if row['language']=='Chinese' else 'brief'
  validate_output(stage,b['brief'],{'source':row['text']})
  validate_output('brief_audit',b['audit'],{'source':row['text'],'commission':b['commission']})
  dest=RUN/'works'/row['work_id'];oldfp=b['fingerprint'];fp=d.fingerprint(row)
  provenance={'old_work_id':oldrow['work_id'],'source_text_sha256':row['text_sha256'],'old_fingerprint':oldfp,
              'rule':'identical source bytes, author, language, commission controls and passing brief audit',
              'brief_path':str((folder/'brief.json').relative_to(ROOT)),'brief_file_sha256':hashlib.sha256((folder/'brief.json').read_bytes()).hexdigest()}
  b=copy.deepcopy(b);b.update(fingerprint=fp,work_id=row['work_id'],reuse_provenance=provenance,provenance='verified_v2_migration',updated=now())
  atomic(dest/'brief.json',b);item=dict(work_id=row['work_id'],old_work_id=oldrow['work_id'],brief=True,providers=[],audit_providers=[],legacy_sol=False)
  for provider in api.MODELS:
   file=folder/(provider+'_generated.json')
   if not file.exists():continue
   g=d.p.read_json(file)
   if g.get('fingerprint')!=oldfp:continue
   rec=g['api_record']
   if rec.get('model_requested')!=api.MODELS[provider]:continue
   # Preserve complete, flagged and cannot-complete outcomes alike; never select by a passing mirror audit.
   validate_output('mirror',rec['output'],{})
   full=d.p.MIRROR+'\nDATA:\n'+json.dumps({'commission':b['commission']},ensure_ascii=False)
   _,payload=api.wire_request(provider,full,4096 if provider=='cohere' else 32768)
   request_hash=digest(json.dumps([api.VERSION,provider,api.MODELS[provider],payload],ensure_ascii=False,sort_keys=True))
   if rec['request_hash']!=request_hash:continue
   g=copy.deepcopy(g);g.update(fingerprint=fp,reuse_provenance={**provenance,'old_generated_file':str(file.relative_to(ROOT))})
   atomic(dest/file.name,g);item['providers'].append(provider)
   oldjob=OLD/'api_jobs'/request_hash
   atomic(RUN/'api_jobs'/request_hash/'result.json',rec)
   if (oldjob/'request.json').exists():atomic(RUN/'api_jobs'/request_hash/'request.json',d.p.read_json(oldjob/'request.json'))
   atomic(RUN/'api_jobs'/request_hash/'migration.json',{'original_job_directory':str(oldjob.relative_to(ROOT)),'original_artifacts_unchanged':True,'imported':now()})
   af=folder/(provider+'.json')
   if af.exists():
    a=d.p.read_json(af)
    if a.get('fingerprint')==oldfp:
     a.update(fingerprint=fp,reuse_provenance=provenance);atomic(dest/af.name,a);item['audit_providers'].append(provider)
  lf=OLD/'legacy_sol'/(oldrow['work_id']+'.json')
  if lf.exists():
   legacy=d.p.read_json(lf)
   if legacy.get('source_hash')==row['text_sha256']:
    atomic(RUN/'legacy_sol'/(row['work_id']+'.json'),legacy);item['legacy_sol']=True
  ledger.append(item)
 atomic(RUN/'corpus/reuse_ledger.json',ledger)
 return ledger
def prepare():
 configure();rows,checksum=corpus();manifest=RUN/'corpus/generation_sample.json'
 if manifest.exists():
  selected_rows();return status()
 oldrows=d.p.rows_csv(ROOT/'analysis_run/corpus/expanded_human_texts.csv')
 oldbyid={r['work_id']:r for r in oldrows};newbyid={r['work_id']:r for r in rows};newhash={(r['author'],r['text_sha256']):r for r in rows}
 oldsample=d.p.read_json(OLD/'corpus/generation_sample.json');anchors=set();mapping=[]
 for oid in oldsample['work_ids']:
  o=oldbyid[oid];n=newbyid.get(oid) or newhash.get((o['author'],o['text_sha256']))
  if n and n['author']==o['author'] and n['language']==o['language']:
   anchors.add(n['work_id']);mapping.append({'previous_work_id':oid,'work_id':n['work_id'],'source_unchanged':o['text']==n['text']})
 sampling.SEED=SEED
 m,ledger=sampling.build_sample(rows,d.p.corpus_fingerprint(rows),anchors,5,length_metric=lambda r:int(r['length_count']))
 m.update(created=now(),canonical_file_sha256=checksum,corpus_path='corpus_v2/human_texts.csv',
          legacy_pairs=[],models=api.MODELS,brief_model='gpt-6.1-sol',run_version=VERSION,
          anchor_rule='Retain previous frozen sample texts still in v2, independent of completion and mirror/audit outcomes; fill using measured-length quintile, genre and date balance.',
          selection_uses_model_outputs=False,retained_previous_sample_mapping=mapping,
          length_metric='v2 length_count: words for English/French; Han characters for Chinese',
          scope='briefs with source-only audits, then independently queued three-provider mirrors; no automatic mirror judging or rubric exploration in this invocation')
 assert len(m['work_ids'])==450 and m['authors']==90
 assert collections.Counter(x['language'] for x in ledger)=={'English':150,'French':150,'Chinese':150}
 atomic(manifest,m);d.p.write_csv(RUN/'corpus/generation_sample.csv',ledger)
 chosen=sampling.validate_sample(m,rows,m['corpus_hash'])
 d.p.write_csv(RUN/'corpus/author_coverage.csv',[{'language':k[0],'cohort':k[1],'author':k[2],'selected':5} for k in m['author_order']])
 reuse=migrate(chosen,oldrows)
 atomic(RUN/'protocol.json',{'version':VERSION,'models':api.MODELS,'brief_model':'gpt-6.1-sol','isolated_fresh_sessions':True,
 'expected_briefs':450,'expected_mirrors':1350,'independent_lanes':['sol','groq','gemini','cohere'],
 'reuse_is_not_quality_acceptance':True,'source_limits':'v2 corpus limits apply to human sources; mirror commissions preserve existing source-relative +/-15% length protocol',
 'stop_file':'analysis_v2_run/pause.request','generation_only':True,'legacy_run_remains_paused':True,
 'retry_policy':'provider-local persistent pacing, Retry-After, bounded transient retries; no cross-provider failure barrier; no rerolls for quality',
 'codex_docs':'https://learn.chatgpt.com/docs/non-interactive-mode'})
 print(json.dumps({'retained_previous_sample':len(anchors),'reused_briefs':len(reuse),'reused_responses':dict(collections.Counter(p for x in reuse for p in x['providers']))}),flush=True)
 return status()
def status():
 configure();rows=selected_rows();briefs=0;audited_briefs=0;generated=collections.Counter();complete=collections.Counter();refusals=collections.Counter();perlang=collections.defaultdict(collections.Counter);allthree=0
 for r in rows:
  f=RUN/'works'/r['work_id'];fp=d.fingerprint(r);bf=f/'brief.json'
  if bf.exists():
   b=d.p.read_json(bf)
   if b.get('fingerprint')==fp:
    usable=bool(b['brief'].get('source_usable') and b.get('commission'))
    briefs+=usable;audited_briefs+=usable and b.get('audit',{}).get('verdict')=='pass'
    perlang[r['language']]['briefs']+=usable
  n=0
  for p in api.MODELS:
   gf=f/(p+'_generated.json')
   if gf.exists():
    g=d.p.read_json(gf)
    if g.get('fingerprint')!=fp:continue
    generated[p]+=1;output=g['api_record']['output']
    ok=output['completion_status']=='complete' and bool(output['text'].strip())
    complete[p]+=ok;refusals[p]+=not ok;perlang[r['language']][p]+=ok;n+=ok
  allthree+=n==3
 reuse=d.p.read_json(RUN/'corpus/reuse_ledger.json') if (RUN/'corpus/reuse_ledger.json').exists() else []
 report={'updated':now(),'run_root':str(RUN.relative_to(ROOT)),'expected_texts':450,'expected_api_mirrors':1350,'saved_usable_briefs':briefs,
 'passing_brief_audits':audited_briefs,'generated_api_mirrors':{p:generated[p] for p in api.MODELS},
 'complete_api_mirror_texts':{p:complete[p] for p in api.MODELS},'cannot_complete':{p:refusals[p] for p in api.MODELS},
 'texts_with_all_three_complete':allthree,'by_language':{l:dict(perlang[l]) for l in ['English','French','Chinese']},
 'imported_briefs':len(reuse),'imported_responses':dict(collections.Counter(p for x in reuse for p in x['providers'])),
 'complete_generation_coverage':briefs==450 and all(complete[p]==450 for p in api.MODELS)}
 atomic(RUN/'status.json',report)
 lines=['# V2 generation progress','','Updated: '+report['updated'],'','Scope: 450 texts; five per author; 150 per language.','','- Saved usable briefs: '+str(briefs)+'/450; passing source-only audits: '+str(audited_briefs)+'.']
 for p in api.MODELS:lines.append('- '+api.MODELS[p]+': '+str(complete[p])+'/450 complete mirrors; '+str(refusals[p])+' cannot-complete responses.')
 lines+=['','Provider queues run independently. Counts include verified imports. Complete output is not the same as an audited/accepted pair.','See live_status.json for current jobs and provider-specific retry deadlines.','']
 (RUN/'progress.md').write_text('\n'.join(lines),encoding='utf8')
 return report
class GenerationQueue(q.Queue):
 def __init__(self,root,rows,**kw):super().__init__(root,rows,include_audits=False,**kw)
 def dependencies(self,t,lookup):
  if not super().dependencies(t,lookup):return False
  if t['stage']=='mirror':
   b=d.p.read_json(self.root/'works'/t['work']/'brief.json')
   if b.get('audit',{}).get('verdict')!='pass':
    self.set(t['id'],'skipped','Brief requires further source-only review after allowed repair','brief_review_required');return False
  return True
def run():
 configure();rows=selected_rows()
 with d.p.RunLock():
  queue=GenerationQueue(RUN,rows);stop=threading.Event();active={};pools={lane:concurrent.futures.ThreadPoolExecutor(max_workers=2 if lane=='sol' else 1) for lane in ['sol',*api.MODELS]}
  began=time.time();last_report=0;exit_state='finished';deadline=False
  try:
   while True:
    for future,t in list(active.items()):
     if not future.done():continue
     del active[future]
     try:queue.success(t,future.result())
     except BaseException as exc:queue.failure(t,exc)
    paused=(RUN/'pause.request').exists();deadline=time.time()-began>=86400
    if not paused and not deadline:
     for lane,pool in pools.items():
      capacity=(2 if lane=='sol' else 1)-sum(t['lane']==lane for t in active.values())
      for task in queue.ready(lane,capacity):
       queue.start(task);active[pool.submit(q.perform,task,queue.rows[task['work']],RUN,stop)]=task
    snapshot=queue.snapshot()
    if paused:snapshot['state']='pausing'
    atomic(RUN/'live_status.json',snapshot)
    atomic(RUN/'supervisor.json',{'state':snapshot['state'],'phase':'independent_briefs_and_mirrors','heartbeat':now(),'queue':snapshot['tasks']})
    if time.time()-last_report>=30:status();last_report=time.time()
    if paused and not active:exit_state='paused';break
    if deadline and not active:exit_state='checkpointed_after_24_hours';break
    if not active and not any(t['state'] in {'pending','retry'} for t in queue.all()):break
    time.sleep(2)
   report=status();final={**queue.snapshot(),'state':exit_state,'phase':'generation_pass_finished','status':report}
   if exit_state=='finished' and not report['complete_generation_coverage']:final['state']='finished_with_missing_or_flagged_outputs'
   atomic(RUN/'live_status.json',final);atomic(RUN/'supervisor.json',final)
  finally:
   for pool in pools.values():pool.shutdown(wait=True)
   queue.close()
def watchdog():
 configure();guard=RUN/'watchdog';guard.mkdir(parents=True,exist_ok=True);d.p.RUN=guard
 with d.p.RunLock():
  for attempt in range(4):
   if (RUN/'pause.request').exists():break
   stamp=now().replace(':','-')
   with (RUN/('queue_'+stamp+'.stdout.log')).open('w',encoding='utf8') as out,(RUN/('queue_'+stamp+'.stderr.log')).open('w',encoding='utf8') as err:
    child=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'run'],cwd=ROOT,stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));start=time.time()
    while child.poll() is None:
     heartbeat=start
     try:
      live=d.p.read_json(RUN/'live_status.json')
      if live.get('pid')==child.pid:heartbeat=live.get('heartbeat_unix',start)
     except (OSError,ValueError):pass
     atomic(RUN/'active_launch.json',{'state':'running','watchdog_pid':os.getpid(),'child_pid':child.pid,'heartbeat':now(),'queue_heartbeat_unix':heartbeat,'restart_number':attempt})
     if time.time()-max(start,heartbeat)>180:
      if os.name=='nt':subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
      else:child.kill()
      break
     time.sleep(5)
    code=child.wait()
   if code==0:
    s=d.p.read_json(RUN/'supervisor.json');atomic(RUN/'active_launch.json',{'state':s['state'],'watchdog_pid':os.getpid(),'child_pid':child.pid,'heartbeat':now(),'exit_code':code});break
   atomic(RUN/'active_launch.json',{'state':'recovering_child_failure','watchdog_pid':os.getpid(),'child_pid':child.pid,'heartbeat':now(),'exit_code':code,'restart_number':attempt})
   time.sleep(min(30,5*2**attempt))
  else:atomic(RUN/'active_launch.json',{'state':'stopped_after_repeated_internal_failure','heartbeat':now()})
def launch():
 prepare()
 if (RUN/'pause.request').exists():raise RuntimeError('New-run pause exists; explicit resume required')
 out=(RUN/'watchdog.stdout.log').open('a',encoding='utf8');err=(RUN/'watchdog.stderr.log').open('a',encoding='utf8')
 child=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'watchdog'],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
 out.close();err.close();atomic(RUN/'launch_request.json',{'pid':child.pid,'requested':now(),'command':'v2_generation.py watchdog'})
 print(json.dumps({'launched_watchdog_pid':child.pid,'run_root':str(RUN.relative_to(ROOT))}),flush=True)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('command',choices=['prepare','status','run','watchdog','launch']);a=ap.parse_args()
 if a.command=='prepare':print(json.dumps(prepare()),flush=True)
 elif a.command=='status':print(json.dumps(status()),flush=True)
 else:globals()[a.command]()
if __name__=='__main__':main()
