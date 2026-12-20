"""Two-provider recovery: preserve primary attempts, cap retries, and keep Gemini paused."""
from __future__ import annotations
import collections,json,sqlite3,threading,time,shutil
from pathlib import Path
import v2_generation as v
import resilient_queue as q
import api_mirror_runtime as api
from worker_runtime import atomic,now,WorkerDataError
BASE_QUEUE=v.GenerationQueue
ORIGINAL_PERFORM=q.perform
ACTIVE=('groq','cohere')
def dbopen(e):
 db=sqlite3.connect(e.RUN/'queue.sqlite3');db.row_factory=sqlite3.Row;return db
def replace_unusable(e):
 rows=e.selected_rows();allrows,_=e.original_rows();m=e.read(e.RUN/'corpus/generation_sample.json');selected=set(m['work_ids']);changed=[]
 for row in rows:
  bf=e.RUN/'works'/row['work_id']/'brief.json'
  if not bf.exists():continue
  b=e.read(bf)
  if b['brief'].get('source_usable') and b.get('commission'):continue
  # Replace only source-unusable texts, never mirror failures or unwanted contrasts.
  if b['brief'].get('source_usable'):continue
  attempted=set(m.get('excluded_source_ids',[]))|selected
  options=[r for r in allrows if r['language']==row['language'] and r['work_id'] not in attempted
    and not (e.OLD/'works'/r['work_id']/'brief.json').exists()]
  if not options:continue
  counts=collections.Counter((r['language'],r['author']) for r in rows)
  replacement=min(options,key=lambda r:(r['author']!=row['author'],counts[(r['language'],r['author'])],e.rank(r['work_id'])))
  version=str(time.time_ns());atomic(e.RUN/'corpus/selection_history'/('before_'+version+'.json'),m)
  record={'at':now(),'excluded_work_id':row['work_id'],'replacement_work_id':replacement['work_id'],
   'reason':'Source unusable: '+b['brief'].get('source_issue',''),'same_author':row['author']==replacement['author'],
   'selection_rule':'Unused original 450-sample text; prefer same author, then underrepresented author, then fixed hash; independent of mirror outcomes'}
  m['work_ids'][m['work_ids'].index(row['work_id'])]=replacement['work_id']
  m['source_hashes'].pop(row['work_id']);m['source_hashes'][replacement['work_id']]=replacement['text_sha256']
  m.setdefault('excluded_source_ids',[]).append(row['work_id']);m.setdefault('source_replacements',[]).append(record)
  selected.remove(row['work_id']);selected.add(replacement['work_id'])
  db=dbopen(e);saved=[dict(t) for t in db.execute('SELECT * FROM tasks WHERE work=?',(row['work_id'],))]
  atomic(e.RUN/'corpus/selection_history'/('excluded_tasks_'+version+'.json'),saved)
  db.execute('DELETE FROM tasks WHERE work=?',(row['work_id'],));db.commit();db.close()
  atomic(e.RUN/'corpus/generation_sample.json',m);changed.append(record)
 if changed:
  selectedrows=e.selected_rows()
  e.d.p.write_csv(e.RUN/'corpus/generation_sample.csv',[{k:r[k] for k in ('work_id','language','author','cohort','genre','length_count','length_unit','text_sha256')} for r in selectedrows])
 return changed
def repair_brief(e,row):
 folder=e.RUN/'works'/row['work_id'];old=e.read(folder/'brief.json')
 if old.get('audit',{}).get('verdict')=='pass':return old
 if any((folder/(p+'_generated.json')).exists() for p in ACTIVE):
  raise WorkerDataError('Cannot change a commission with existing active-provider mirrors')
 runner=e.d.Runner(threading.Event());chinese=row['language']=='Chinese'
 prompt=(e.d.p.BRIEF_CHINESE if chinese else e.d.p.BRIEF)+'\nSOURCE-ONLY FACTUAL REPAIR: Correct the defects identified in the audit using SOURCE. Keep the predeclared writing conditions. Do not add content or require external information. Do not change a verdict merely to satisfy a check. No mirror or rubric is available.'
 payload={'source':row['text'],'writing_conditions':e.d.p.conditions(row,old['brief']),'previous_commission':old['commission'],'brief_audit':old['audit']}
 new=runner.job('brief_chinese' if chinese else 'brief',payload,prompt,['source_usable','brief'])
 if not new.get('source_usable'):
  atomic(folder/'repair.json',{'fingerprint':e.v.fingerprint(row),'status':'unusable_repair','output':new});return old
 commission=e.d.p.commission(row,new)
 audit=runner.job('brief_audit',{'source':row['text'],'commission':commission},e.d.p.AUDIT_BRIEF,['verdict'])
 atomic(folder/'history/brief_before_additional_factual_repair.json',old)
 result={**old,'brief':new,'commission':commission,'audit':audit,'updated':now(),
   'attempts':old.get('attempts',[])+[new],'additional_source_only_repair':True}
 atomic(folder/'brief.json',result)
 atomic(folder/'repair.json',{'fingerprint':e.v.fingerprint(row),'status':'reviewed','audit':audit})
 return result
def perform(e,t,row,root,stop):
 if t['stage']=='brief_repair':return repair_brief(e,row)
 ticket=e.RUN/'recovery_tickets'/row['work_id']/(t['lane']+'.json')
 if t['stage']!='mirror' or not ticket.exists():return ORIGINAL_PERFORM(t,row,root,stop)
 if (e.RUN/'pause.request').exists():raise api.ApiBlocked('Run paused')
 data=e.read(ticket);folder=e.RUN/'works'/row['work_id'];b=e.read(folder/'brief.json')
 attempt_root=e.RUN/'recovery_requests'/row['work_id']/t['lane']/str(data['attempt'])
 rec=api.generate(t['lane'],b['commission'],e.d.p.MIRROR,attempt_root,stop,max_attempts=1)
 rec['recovery']={'attempt':data['attempt'],'reason':data['reason'],'primary_attempt_preserved':True,
  'not_first_shot':True,'request_directory':str(attempt_root.relative_to(e.ROOT))}
 atomic(folder/(t['lane']+'_generated.json'),{'fingerprint':e.v.fingerprint(row),'api_record':rec})
 return rec
def install(e):
 class FocusedQueue(BASE_QUEUE):
  def reconcile(self):
   previous={t['id']:t for t in self.all()}
   super().reconcile()
   for key,t in previous.items():
    if t['stage']!='mirror':continue
    ticket=Path(self.root)/'recovery_tickets'/t['work']/(t['lane']+'.json')
    gf=Path(self.root)/'works'/t['work']/(t['lane']+'_generated.json')
    if not ticket.exists():continue
    rec=e.read(gf)['api_record'] if gf.exists() else {}
    if rec.get('output',{}).get('completion_status')=='complete':continue
    if e.read(ticket)['attempt']>rec.get('recovery',{}).get('attempt',0):
     self.set(key,t['state'],t['error'],t['classification'],t['next_at'])
   self.db.commit()
  def __init__(self,root,rows,**kw):
   super().__init__(root,rows,**kw)
   self.block('gemini','Paused by user; finish only Groq and Cohere.')
   for row in rows:
    folder=Path(root)/'works'/row['work_id'];bf=folder/'brief.json'
    if not bf.exists():continue
    b=e.read(bf)
    if b.get('commission') and b.get('audit',{}).get('verdict')=='revise':
     key=row['work_id']+'/brief_repair'
     self.db.execute("INSERT OR IGNORE INTO tasks(id,work,stage,lane,fp,updated) VALUES (?,?,?,?,?,?)",
       (key,row['work_id'],'brief_repair','sol',e.v.fingerprint(row),self.clock()))
     for provider in ACTIVE:
      self.db.execute("UPDATE tasks SET state='pending',error=NULL,classification=NULL,next_at=0 WHERE id=? AND state='skipped' AND classification='brief_review_required'",(row['work_id']+'/mirror/'+provider,))
   self.db.commit()
  def ready(self,lane,slots=1):
   if lane=='gemini':return []
   return super().ready(lane,slots)
  def dependencies(self,t,lookup):
   if t['stage']=='brief_repair':return True
   review=lookup.get(t['work']+'/brief_repair')
   if t['stage']=='mirror' and review and review['state'] in ('pending','retry','running'):return False
   return super().dependencies(t,lookup)
 v.GenerationQueue=FocusedQueue
 q.perform=lambda t,row,root,stop:perform(e,t,row,root,stop)
 return FocusedQueue
def schedule_recoveries(e):
 db=dbopen(e);scheduled=[]
 for row in e.selected_rows():
  folder=e.RUN/'works'/row['work_id'];bf=folder/'brief.json'
  if not bf.exists():continue
  b=e.read(bf)
  if b.get('audit',{}).get('verdict')!='pass':continue
  for provider in ACTIVE:
   key=row['work_id']+'/mirror/'+provider;t=db.execute('SELECT * FROM tasks WHERE id=?',(key,)).fetchone()
   if not t or t['state'] in ('pending','retry','running','blocked'):continue
   gf=folder/(provider+'_generated.json');g=e.read(gf) if gf.exists() else None
   if g and g['api_record']['output'].get('completion_status')=='complete' and g['api_record']['output'].get('text','').strip():continue
   if not g and t['classification'] not in ('invalid_output','retry_budget_exhausted'):continue
   path=e.RUN/'recovery_tickets'/row['work_id']/(provider+'.json')
   prior=e.read(path) if path.exists() else {'attempt':0}
   attempt=prior['attempt']+1
   if attempt>2:continue
   reason='Previous response could not complete' if g else 'Previous request produced no valid complete output: '+str(t['error'])
   history=folder/'history'/provider/('before_recovery_'+str(attempt)+'.json')
   atomic(history,{'task':dict(t),'generated_record':g,'at':now()})
   ticket={'attempt':attempt,'reason':reason,'at':now(),'same_model_prompt_and_decoding':True,'history':str(history.relative_to(e.RUN))}
   atomic(path,ticket)
   db.execute("UPDATE tasks SET state='pending',attempts=0,next_at=0,error=NULL,classification='explicit_recovery',updated=? WHERE id=?",(time.time(),key))
   db.execute('INSERT INTO events(time,task,event,detail) VALUES (?,?,?,?)',(time.time(),key,'bounded_recovery_scheduled',json.dumps(ticket)))
   scheduled.append(key)
 db.commit();db.close()
 return scheduled
def run(e):
 # Three passes: outstanding initial jobs, then at most two recovery attempts.
 for cycle in range(3):
  if (e.RUN/'pause.request').exists():return
  replace_unusable(e);e.configure();v.run()
  if (e.RUN/'pause.request').exists():return
  changed=replace_unusable(e)
  retries=schedule_recoveries(e) if cycle<2 else []
  if not changed and not retries:break
 e.status()
 atomic(e.RUN/'rubric/deferred.json',{'state':'not_started','reason':'Generation only; rubric exploration deferred.','at':now()})
