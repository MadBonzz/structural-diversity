"""Persistent independent queues: Sol briefs/audits, Groq mirrors, Gemma mirrors."""
from __future__ import annotations
import collections,concurrent.futures,json,math,os,random,re,sqlite3,threading,time,traceback
from pathlib import Path
import dual_pipeline as d
import api_mirror_runtime as api
from worker_runtime import atomic,now,WorkerDataError,WorkerInfrastructureError
TERMINAL={'done','failed','skipped','blocked'}
TRANSIENT={0,408,409,425,429,500,502,503,504}
VERSION='resilient_queue_v2_three_models'

def duration(value):
    try:return max(0,float(value))
    except (ValueError,TypeError):pass
    units={'ms':.001,'s':1,'m':60,'h':3600,'d':86400}
    return sum(float(n)*units[u] for n,u in re.findall(r'([0-9.]+)(ms|s|m|h|d)',str(value)))

class Queue:
    def __init__(self,root,rows,clock=time.time,jitter=lambda:random.uniform(0,3),include_audits=True):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.clock=clock;self.jitter=jitter;self.rows={r['work_id']:r for r in rows}
        self.db=sqlite3.connect(self.root/'queue.sqlite3')
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,work TEXT,stage TEXT,lane TEXT,
          state TEXT DEFAULT 'pending',attempts INTEGER DEFAULT 0,next_at REAL DEFAULT 0,
          started REAL,updated REAL,error TEXT,classification TEXT,fp TEXT);
        CREATE TABLE IF NOT EXISTS lanes(name TEXT PRIMARY KEY,next_at REAL DEFAULT 0,
          blocked TEXT,failures INTEGER DEFAULT 0,last_started REAL,last_success REAL,
          last_error TEXT,tpm REAL,completion_estimate REAL DEFAULT 1500);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,time REAL,task TEXT,event TEXT,detail TEXT);
        """)
        for lane,tpm in [('sol',None)]+[(provider,8000 if provider=='groq' else None) for provider in api.MODELS]:
            self.db.execute('INSERT OR IGNORE INTO lanes(name,tpm) VALUES (?,?)',(lane,tpm))
        for r in rows:
            fp=d.fingerprint(r)
            for stage,lane in [('brief','sol')]+[('mirror',provider) for provider in api.MODELS]+([('audit_'+provider,'sol') for provider in api.MODELS] if include_audits else []):
                key=r['work_id']+'/'+stage+('/'+lane if stage=='mirror' else '')
                old=self.db.execute('SELECT fp FROM tasks WHERE id=?',(key,)).fetchone()
                if old and old['fp']!=fp:raise RuntimeError('Queue fingerprint changed: '+key)
                self.db.execute('INSERT OR IGNORE INTO tasks(id,work,stage,lane,fp,updated) VALUES (?,?,?,?,?,?)',
                                (key,r['work_id'],stage,lane,fp,self.clock()))
        # A dead process cannot own a task. Artifacts are reconciled before re-dispatch.
        self.db.execute("UPDATE tasks SET state='pending',error='Recovered interrupted attempt' WHERE state='running'")
        self.db.commit()
        self.reconcile()
    def event(self,task,event,detail=''):
        self.db.execute('INSERT INTO events(time,task,event,detail) VALUES (?,?,?,?)',
                        (self.clock(),task,event,detail))
    def set(self,key,state,error=None,classification=None,next_at=0):
        self.db.execute('UPDATE tasks SET state=?,error=?,classification=?,next_at=?,updated=? WHERE id=?',
                        (state,error,classification,next_at,self.clock(),key))
    def all(self):
        return [dict(r) for r in self.db.execute('SELECT * FROM tasks ORDER BY rowid')]
    def reconcile(self):
        for t in self.all():
            r=self.rows[t['work']];folder=self.root/'works'/t['work']
            filename='brief.json' if t['stage']=='brief' else t['lane']+'_generated.json' if t['stage']=='mirror' else t['stage'][6:]+'.json'
            file=folder/filename
            if file.exists():
                saved=d.p.read_json(file)
                if saved.get('fingerprint')==t['fp']:
                    self.set(t['id'],'done')
        self.db.commit()
    def dependencies(self,t,lookup):
        folder=self.root/'works'/t['work'];brief=lookup[t['work']+'/brief']
        if t['stage']=='brief':return True
        if brief['state'] in {'failed','blocked','skipped'}:
            self.set(t['id'],'skipped','Brief unavailable','dependency');return False
        if brief['state']!='done':return False
        b=d.p.read_json(folder/'brief.json')
        if not b['brief'].get('source_usable') or 'commission' not in b:
            self.set(t['id'],'skipped','Source unusable or language control unresolved','dependency');return False
        if t['stage']=='mirror':return True
        provider=t['stage'][6:];mirror=lookup[t['work']+'/mirror/'+provider]
        if mirror['state'] in {'failed','blocked','skipped'}:
            self.set(t['id'],'skipped','Mirror unavailable','dependency');return False
        if mirror['state']!='done':return False
        rec=d.p.read_json(folder/(provider+'_generated.json'))['api_record']['output']
        if rec['completion_status']!='complete' or not rec['text'].strip():
            self.set(t['id'],'skipped','Model could not complete the mirror','generation_refusal');return False
        return True
    def ready(self,lane,slots=1):
        tasks=self.all();lookup={t['id']:t for t in tasks};resource=dict(self.db.execute('SELECT * FROM lanes WHERE name=?',(lane,)).fetchone())
        if resource['blocked']:return []
        ready=[]
        generating=any(t['stage'] in ('brief','mirror') and t['state'] not in TERMINAL for t in tasks)
        generation_blocked=any(t['stage'] in ('brief','mirror') and t['state']=='blocked' for t in tasks)
        for t in tasks:
            if t['lane']!=lane or t['state'] not in {'pending','retry'}:continue
            if t['stage'].startswith('audit_'):
                if generating:continue
                if generation_blocked:
                    self.set(t['id'],'blocked','Generation blocked; audit waits for all three providers','generation_barrier');continue
            if not self.dependencies(t,lookup):continue
            if t['next_at']<=self.clock() and resource['next_at']<=self.clock():ready.append(t)
        # New commissions and existing audits both make progress.
        ready.sort(key=lambda t:(t['attempts']>0,t['updated']))
        self.db.commit()
        return ready[:slots]
    def start(self,t):
        stamp=self.clock()
        self.db.execute("UPDATE tasks SET state='running',attempts=attempts+1,started=?,updated=? WHERE id=?",(stamp,stamp,t['id']))
        # Persist a conservative reservation before the network call, including across crashes.
        if t['lane']!='sol':
            resource=dict(self.db.execute('SELECT * FROM lanes WHERE name=?',(t['lane'],)).fetchone())
            b=d.p.read_json(self.root/'works'/t['work']/'brief.json')
            prompt_estimate=len(json.dumps(b['commission'],ensure_ascii=False).encode('utf-8'))/3+400
            gap=max(2,60*(prompt_estimate+resource['completion_estimate'])/resource['tpm']*1.15) if resource['tpm'] else 10
            self.db.execute('UPDATE lanes SET next_at=MAX(next_at,?),last_started=? WHERE name=?',(stamp+gap,stamp,t['lane']))
        else:self.db.execute('UPDATE lanes SET last_started=? WHERE name=?',(stamp,t['lane']))
        self.event(t['id'],'started');self.db.commit()
    def success(self,t,result):
        self.set(t['id'],'done')
        stamp=self.clock()
        if t['stage']=='mirror':
            headers={k.lower():v for k,v in result.get('rate_headers',{}).items()}
            usage=result.get('usage',{})
            if t['lane']=='cohere':usage={'total_tokens':sum(usage.get('tokens',{}).get(k,0) for k in ('input_tokens','output_tokens')),'completion_tokens':usage.get('tokens',{}).get('output_tokens',0)}
            total=usage.get('total_tokens',usage.get('totalTokenCount',0))
            resource=dict(self.db.execute('SELECT * FROM lanes WHERE name=?',(t['lane'],)).fetchone())
            tpm=float(headers.get('x-ratelimit-limit-tokens',resource['tpm'] or 0)) or None
            wait=max(2,60*total/tpm*1.15) if tpm else 10
            if float(headers.get('x-ratelimit-remaining-tokens',1e12))<resource['completion_estimate']+1500:
                wait=max(wait,duration(headers.get('x-ratelimit-reset-tokens',0))+1)
            if float(headers.get('x-ratelimit-remaining-requests',1e12))<1:
                wait=max(wait,duration(headers.get('x-ratelimit-reset-requests',0))+1)
            completion=usage.get('completion_tokens',usage.get('candidatesTokenCount',1500))
            self.db.execute('UPDATE lanes SET next_at=MAX(next_at,?),tpm=?,completion_estimate=? WHERE name=?',
                            (stamp+wait,tpm,.7*resource['completion_estimate']+.3*completion,t['lane']))
        self.db.execute('UPDATE lanes SET failures=0,last_success=?,last_error=NULL WHERE name=?',(stamp,t['lane']))
        self.event(t['id'],'completed');self.db.commit()
    def failure(self,t,exc):
        stamp=self.clock();message=str(exc);lane=t['lane']
        attempts=self.db.execute('SELECT attempts FROM tasks WHERE id=?',(t['id'],)).fetchone()[0]
        resource=dict(self.db.execute('SELECT * FROM lanes WHERE name=?',(lane,)).fetchone())
        count=resource['failures']+1
        self.db.execute('UPDATE lanes SET failures=?,last_error=? WHERE name=?',(count,message,lane))
        if isinstance(exc,WorkerDataError):
            self.set(t['id'],'failed',message,'invalid_output')
        elif lane=='sol' and isinstance(exc,WorkerInfrastructureError) and re.search(r'allowance|auth|quota|usage.limit',message,re.I):
            self.block(lane,message)
        elif isinstance(exc,api.ApiBlocked) and getattr(exc,'code',0) in (401,403):
            self.block(lane,message)
        elif isinstance(exc,api.ApiBlocked) and getattr(exc,'code',0) not in TRANSIENT:
            self.set(t['id'],'failed',message,'provider_request_error')
        elif isinstance(exc,(api.ApiBlocked,WorkerInfrastructureError,TimeoutError,OSError)):
            code=getattr(exc,'code',0)
            limit=12 if code==429 else 6
            if attempts>=limit:self.set(t['id'],'failed',message,'retry_budget_exhausted')
            else:
                delay=max(getattr(exc,'retry_after',0),min(900,15*2**min(attempts-1,6))+self.jitter())
                if code==429:
                    headers=getattr(exc,'rate_headers',{})
                    delay=max(delay,60,duration(headers.get('x-ratelimit-reset-tokens',0))+1)
                    if float(headers.get('x-ratelimit-remaining-requests',1e12))<1:
                        delay=max(delay,duration(headers.get('x-ratelimit-reset-requests',0))+1)
                if count>=3:delay=max(delay,min(900,60*2**min(count-3,4)))
                self.set(t['id'],'retry',message,'transient',stamp+delay)
                self.db.execute('UPDATE lanes SET next_at=MAX(next_at,?) WHERE name=?',(stamp+delay,lane))
        else:
            self.set(t['id'],'failed',message,'unexpected_exception')
            # Avoid consuming a whole queue on a systemic coding/configuration defect.
            if count>=3:self.block(lane,'Repeated unexpected errors: '+message)
        self.event(t['id'],'error',message);self.db.commit()
    def block(self,lane,message):
        self.db.execute('UPDATE lanes SET blocked=? WHERE name=?',(message,lane))
        self.db.execute("UPDATE tasks SET state='blocked',error=?,classification='lane_blocked' WHERE lane=? AND state IN ('pending','retry','running')",(message,lane))
    def snapshot(self):
        tasks=self.all();lanes=[dict(r) for r in self.db.execute('SELECT * FROM lanes')]
        running=[{k:t[k] for k in ('id','stage','lane','attempts','started')}|{'elapsed_seconds':round(self.clock()-t['started'],1)} for t in tasks if t['state']=='running']
        waits=[t['next_at'] for t in tasks if t['state']=='retry']
        counters=collections.Counter(t['state'] for t in tasks)
        return {'version':VERSION,'pid':os.getpid(),'heartbeat':now(),'heartbeat_unix':self.clock(),
                'state':'running' if running else 'cooldown' if waits else 'idle',
                'tasks':dict(counters),'by_stage':{s:dict(collections.Counter(t['state'] for t in tasks if t['stage']==s)) for s in sorted({t['stage'] for t in tasks})},
                'active_requests_or_sol_jobs':running,'lanes':lanes,
                'next_retry_at':min(waits) if waits else None}
    def close(self):self.db.close()

def perform(t,row,root,stop):
    folder=Path(root)/'works'/row['work_id'];fp=d.fingerprint(row)
    runner=d.Runner(threading.Event())
    if t['stage']=='brief':return d.get_brief(row,runner)
    b=d.p.read_json(folder/'brief.json')
    if t['stage']=='mirror':
        rec=api.generate(t['lane'],b['commission'],d.p.MIRROR,root,stop,max_attempts=1)
        atomic(folder/(t['lane']+'_generated.json'),{'fingerprint':fp,'api_record':rec})
        return rec
    provider=t['stage'][6:]
    rec=d.p.read_json(folder/(provider+'_generated.json'))['api_record']
    audit=runner.job('mirror_audit',{'source':row['text'],'commission':b['commission'],'generated':rec['output']['text']},d.p.AUDIT_MIRROR,['verdict'])
    cond=b['commission']['writing_conditions'];body=rec['output']['text']
    length=sum('\u3400'<=c<='\u9fff' for c in body) if row['language']=='Chinese' else len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b",body))
    item={'fingerprint':fp,'mirror':rec['output'],'audit':audit,'model':rec['model_requested'],
          'provider':provider,'api_job':rec['request_hash'],'length':length,
          'length_ok':cond['approximate_length_min']<=length<=cond['approximate_length_max'],'updated':now()}
    item['accepted']=item['length_ok'] and rec['output']['completion_status']=='complete' and audit['verdict']=='pass' and b.get('audit',{}).get('verdict')=='pass'
    atomic(folder/(provider+'.json'),item);return item

def summaries(queue):
    tasks=queue.all();lookup={t['id']:t for t in tasks}
    for row in queue.rows.values():
        folder=queue.root/'works'/row['work_id'];bf=folder/'brief.json'
        if not bf.exists():continue
        b=d.p.read_json(bf);s={'work_id':row['work_id'],'source_hash':row['text_sha256'],'fingerprint':d.fingerprint(row),
            'brief':b['brief'],'brief_audit':b.get('audit'),'brief_provenance':b['provenance'],'mirrors':{},'updated':now()}
        if not b['brief'].get('source_usable'):s['status']='source_unusable'
        elif 'commission' not in b:s['status']='language_control_unresolved'
        else:
            s['commission']=b['commission']
            for provider in api.MODELS:
                f=folder/(provider+'.json')
                if f.exists() and d.p.read_json(f).get('fingerprint')==d.fingerprint(row):s['mirrors'][provider]=d.p.read_json(f)
            s['status']='paired_outputs_complete' if len(s['mirrors'])==len(api.MODELS) else 'pair_outputs_incomplete'
            s['queue_dispositions']={k:lookup[row['work_id']+'/'+k]['state'] for k in ['mirror/'+p for p in api.MODELS]+['audit_'+p for p in api.MODELS]}
        atomic(folder/'summary.json',s)

def rubric_phase(rows,root,heartbeat):
    from dual_rubric import develop,calibrate
    _,saved=d.status()
    runner=d.Runner(threading.Event())
    result=develop(rows,saved,runner,root)
    if result.get('status')=='candidates_ready':result=calibrate(rows,saved,runner,root)
    return result

def run():
    root=d.RUN;d.p.RUN=root;rows=d.selected_rows()
    with d.p.RunLock():
        queue=Queue(root,rows);stop=threading.Event();active={}
        pools={lane:concurrent.futures.ThreadPoolExecutor(max_workers=2 if lane=='sol' else 1) for lane in ('sol',*api.MODELS)}
        last_report=0;began=time.time();exit_state='finished';result=None
        try:
            while True:
                for future,t in list(active.items()):
                    if not future.done():continue
                    del active[future]
                    try:queue.success(t,future.result())
                    except BaseException as exc:queue.failure(t,exc)
                paused=(root/'pause.request').exists()
                if not paused:
                    for lane,pool in pools.items():
                        capacity=(2 if lane=='sol' else 1)-sum(t['lane']==lane for t in active.values())
                        for task in queue.ready(lane,capacity):
                            queue.start(task);active[pool.submit(perform,task,queue.rows[task['work']],root,stop)]=task
                snapshot=queue.snapshot()
                if paused:snapshot['state']='pausing'
                atomic(root/'live_status.json',snapshot)
                atomic(root/'supervisor.json',{'state':snapshot['state'],'phase':'independent_generation_then_audits','heartbeat':now(),'queue':snapshot['tasks']})
                if time.time()-last_report>=30:
                    summaries(queue);d.status();last_report=time.time()
                if paused and not active:exit_state='paused';break
                pending=any(t['state'] in {'pending','retry'} for t in queue.all())
                if not active and not pending:break
                if time.time()-began>86400 and not active:exit_state='checkpointed_after_24_hours';break
                time.sleep(2)
            summaries(queue);report,_=d.status()
            if exit_state=='finished' and not any(t['state']=='blocked' for t in queue.all()) and not queue.db.execute("SELECT blocked FROM lanes WHERE name='sol'").fetchone()[0]:
                future=pools['sol'].submit(rubric_phase,rows,root,None)
                while not future.done():
                    atomic(root/'live_status.json',{**queue.snapshot(),'state':'running','phase':'rubric_exploration','heartbeat':now(),'heartbeat_unix':time.time()})
                    time.sleep(2)
                try:result=future.result()
                except Exception as exc:result={'status':'stopped_with_checkpoint','error':str(exc)}
            final={**queue.snapshot(),'state':exit_state,'phase':'queue_pass_finished','rubric_result':result,'status':report}
            if exit_state=='finished' and (final['tasks'].get('blocked',0) or final['tasks'].get('failed',0)):
                final['state']='finished_with_blocked_or_failed_jobs'
            atomic(root/'live_status.json',final);atomic(root/'supervisor.json',final)
        finally:
            for pool in pools.values():pool.shutdown(wait=True)
            queue.close()
if __name__=='__main__':run()
