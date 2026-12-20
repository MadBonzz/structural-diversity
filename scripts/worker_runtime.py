"""Fresh stdlib CLI workers; allowance auth, no fallback or resumed sessions."""
from __future__ import annotations
import hashlib,json,os,re,shutil,signal,subprocess,tempfile,time,tomllib,threading
from pathlib import Path
from datetime import datetime,timezone
RUNTIME_VERSION='typed_isolated_worker_v1'
TIMEOUT_SECONDS=600
class WorkerDataError(RuntimeError): pass
class WorkerInfrastructureError(RuntimeError): pass
class ShapeError(WorkerDataError): pass
def digest(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def atomic(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 t=p.with_name(p.name+'.'+str(os.getpid())+'.'+str(threading.get_ident())+'.'+str(time.time_ns())+'.tmp')
 try:
  t.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  for attempt in range(20):
   try:t.replace(p);return
   except PermissionError:
    if attempt==19:raise
    time.sleep(min(.32,.01*2**attempt))
 finally:
  try:t.unlink(missing_ok=True)
  except OSError:pass

def cache_key(stage,full,model,version):return digest(json.dumps([RUNTIME_VERSION,version,model,'medium',stage,full],ensure_ascii=False))
def obj(**p):return dict(type='object',properties=p,required=list(p),additionalProperties=False)
def arr(x):return dict(type='array',items=x)
def enum(*x):return dict(type='string',enum=list(x))
S={'type':'string'};B={'type':'boolean'};SS=arr(S)
SCHEMAS={
'brief':obj(source_usable=B,source_issue=S,brief=S,content_requirements=SS,uncertainties=SS),
'mirror':obj(text=S,completion_status=enum('complete','cannot_complete'),limitations=SS),
'brief_audit':obj(verdict=enum('pass','revise','unusable_source'),content_coverage=S,unsupported_requirements=SS,structure_leakage=SS,identity_leakage=SS,missing_dependencies=SS,evidence=arr(obj(document=enum('source','brief'),quote=S,issue=S)),reason=S),
'mirror_audit':obj(verdict=enum('pass','brief_problem','generation_problem','ambiguous'),brief_adequacy=S,generation_adherence=S,issues=arr(obj(attribution=enum('brief','generation','uncertain'),description=S,document=enum('source','brief','generated'),quote=S)),reason=S),
'template':obj(dimensions=arr(obj(id=S,description=S,evidence=SS,not_applicable=B)),source_limitations=SS),
'schema_discovery':obj(dimensions=arr(obj(id=S,name=S,definition=S,scope=S,style=B,supporting_text_ids=SS,cautions=SS)),coverage_gaps=SS),
'schema_reconcile':obj(dimensions=arr(obj(id=S,name=S,definition=S,scope=S,style=B)),merge_log=SS,unresolved=SS),
'pair_comparison':obj(differences=arr(obj(dimension=S,description=S,a_evidence=SS,b_evidence=SS,possible_confound=S)),commonalities=SS,limitations=SS),
'feature_discovery':obj(features=arr(obj(dimension=S,name=S,question=S,type=enum('categorical','binary','ordinal','multiselect'),options=arr(obj(value=S,definition=S)),applicability=S,evidence_rule=S,counterexample=S,confounds=SS,observation_ids=SS)),coverage_gaps=SS)}
SCHEMAS['brief_chinese']=obj(**{**SCHEMAS['brief']['properties'],'language_profile':obj(register=enum('classical/literary Chinese','modern vernacular Chinese','mixed classical and vernacular Chinese','uncertain'),script=enum('Traditional','Simplified','mixed','uncertain'),evidence=SS,reason=S)})

def family(stage):return re.sub(r'_\d+$','',stage)
def schema_for(stage):
 if family(stage) not in SCHEMAS:raise WorkerDataError('Unknown stage '+stage)
 return SCHEMAS[family(stage)]
def typed(x,s,path='$'):
 t=s['type']
 if t=='object':
  if type(x)!=dict or set(x)!=set(s['required']):raise ShapeError(path+': exact object fields required')
  for k,v in x.items():typed(v,s['properties'][k],path+'.'+k)
 elif t=='array':
  if type(x)!=list:raise ShapeError(path+': array required')
  for i,v in enumerate(x):typed(v,s['items'],path+'['+str(i)+']')
 elif t=='boolean':
  if type(x)!=bool:raise ShapeError(path+': boolean required')
 elif t=='string':
  if type(x)!=str:raise ShapeError(path+': string required')
  if 'enum' in s and x not in s['enum']:raise ShapeError(path+': invalid enum')
def strings(x):
 if isinstance(x,str):return [x]
 if isinstance(x,list):return [s for v in x for s in strings(v)]
 if isinstance(x,dict):return [s for v in x.values() for s in strings(v)]
 return []
def nonempty(s,label):
 if not s.strip():raise WorkerDataError(label+': empty string')
def quote(q,doc):
 if not q or q not in doc:raise WorkerDataError('Evidence must be an exact nonempty span')
def validate_output(stage,x,payload,required=()):
 typed(x,schema_for(stage))
 if not set(required)<=set(x):raise ShapeError('Caller required fields mismatch')
 f=family(stage);docs={'source':payload.get('source',''),'brief':'\n'.join(strings(payload.get('commission',{})))+'\n'+json.dumps(payload.get('commission',{}),ensure_ascii=False),'generated':payload.get('generated','')}
 if f in ['brief','brief_chinese']:
  if x['source_usable']:nonempty(x['brief'],'Usable brief')
  else:nonempty(x['source_issue'],'Unusable source explanation')
  if f=='brief_chinese':
   lp=x['language_profile'];nonempty(lp['reason'],'Language profile reason')
   if not lp['evidence']:raise WorkerDataError('Language profile requires source evidence')
   for q in lp['evidence']:quote(q,docs['source'])
 elif f=='mirror':
  if x['completion_status']=='complete':nonempty(x['text'],'Complete mirror')
  elif not x['limitations']:raise WorkerDataError('Cannot complete requires limitations')
 elif f=='brief_audit':
  if x['verdict']=='pass' and any(x[k] for k in ['unsupported_requirements','structure_leakage','identity_leakage','missing_dependencies']):raise WorkerDataError('Contradictory passing brief audit')
  for ev in x['evidence']:quote(ev['quote'],docs[ev['document']])
 elif f=='mirror_audit':
  if x['verdict']=='pass' and x['issues']:raise WorkerDataError('Contradictory passing mirror audit')
  for ev in x['issues']:quote(ev['quote'],docs[ev['document']])
 elif f=='template':
  expected=[d['id'] for d in payload['schema']];found=[d['id'] for d in x['dimensions']]
  if len(set(found))!=len(found) or set(found)!=set(expected):raise WorkerDataError('Template dimension coverage mismatch')
  for d in x['dimensions']:
   nonempty(d['description'],'Description')
   if not d['not_applicable'] and not d['evidence']:raise WorkerDataError('Applicable dimension requires evidence')
   for q in d['evidence']:quote(q,payload['text'])
 elif f.startswith('schema'):
  ids=[d['id'] for d in x['dimensions']]
  if not ids or len(set(ids))!=len(ids):raise WorkerDataError('Unique nonempty schema dimensions required')
  for d in x['dimensions']:
   for k in ['id','name','definition','scope']:nonempty(d[k],k)
   if f=='schema_discovery' and (not d['supporting_text_ids'] or not set(d['supporting_text_ids'])<={t['id'] for t in payload['texts']}):raise WorkerDataError('Unknown or missing supporting text IDs')
 elif f=='pair_comparison':
  sides={k:{d['id']:d for d in payload[k]['dimensions']} for k in ['A','B']}
  for d in x['differences']:
   if any(d['dimension'] not in sides[k] for k in sides):raise WorkerDataError('Unknown pair dimension')
   for side,field in [('A','a_evidence'),('B','b_evidence')]:
    for q in d[field]:quote(q,'\n'.join(strings(sides[side][d['dimension']])))
 elif f=='feature_discovery':
  allowed={o['id'] for o in payload['observations']};dim=payload['dimension']
  for d in x['features']:
   if d['dimension'] not in [dim['id'],dim['name']]:raise WorkerDataError('Feature dimension mismatch')
   if not d['observation_ids'] or not set(d['observation_ids'])<=allowed:raise WorkerDataError('Unknown or missing observation IDs')
   vals=[o['value'] for o in d['options']]
   if len(vals)<2 or len(set(vals))!=len(vals):raise WorkerDataError('At least two unique menu options required')
   for k in ['name','question','applicability','evidence_rule','counterexample']:nonempty(d[k],k)
 return x
DISABLE_FEATURES=('shell_tool','unified_exec','apps','plugins','multi_agent','multi_agent_v2','browser_use','computer_use','image_generation','view_image','sleep_tool','goals','code_mode_host','hooks')
def launcher():
 c=shutil.which('codex');n=shutil.which('node')
 if not c or not n:raise WorkerInfrastructureError('Installed Codex/node unavailable')
 p=Path(c).parent/'node_modules/@openai/codex/bin/codex.js'
 if not p.exists():raise WorkerInfrastructureError('Installed Node launcher missing')
 return [n,str(p)]
def capabilities(base):
 opts=dict(capture_output=True,text=True,encoding='utf-8',timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 ft=subprocess.run(base+['features','list'],**opts);hp=subprocess.run(base+['exec','--help'],**opts)
 names={s.split()[0] for s in ft.stdout.splitlines() if s.split()}
 if ft.returncode or hp.returncode or not set(DISABLE_FEATURES)<=names or '--output-schema' not in hp.stdout:raise WorkerInfrastructureError('CLI capability verification failed')
 auth=subprocess.run(base+['login','status'],**opts)
 if auth.returncode or 'Logged in using ChatGPT' not in auth.stdout+auth.stderr:raise WorkerInfrastructureError('Worker requires existing ChatGPT allowance login; no auth fallback')
 home=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'));cfg=home/'config.toml';servers=[]
 if cfg.exists():
  config=tomllib.loads(cfg.read_text(encoding='utf-8'));servers=list(config.get('mcp_servers',{}))
  if config.get('model_provider','openai')!='openai':raise WorkerInfrastructureError('Configured provider is not allowance OpenAI; no provider override')
 return dict(verified_disabled_features=list(DISABLE_FEATURES),disabled_configured_mcp_servers=servers,verification='local features list and exec help; OpenAI config-reference confirms MCP enabled and web_search disabled',web_search='disabled',config_reference='https://developers.openai.com/codex/config-reference',authentication_verified='ChatGPT allowance login',policy='read-only; approval never; user config/rules retained',all_tool_events_rejected=True)
def command(base,model,schema,r):
 cmd=base+['-a','never','exec','--model',model,'--ephemeral','--sandbox','read-only','--skip-git-repo-check','-c','model_reasoning_effort="medium"','-c','web_search="disabled"','--json','--output-schema',str(schema)]
 for k in r['verified_disabled_features']:cmd+=['--disable',k]
 for k in r['disabled_configured_mcp_servers']:
  if not re.fullmatch(r'[A-Za-z0-9_-]+',k):raise WorkerInfrastructureError('MCP key requires supported dotted override syntax')
  cmd+=['-c','mcp_servers.'+k+'.enabled=false']
 return cmd+['-']
def kill(proc):
 if proc.poll() is not None:return
 if os.name=='nt':subprocess.run(['taskkill','/PID',str(int(proc.pid)),'/T','/F'],capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 else:os.killpg(proc.pid,signal.SIGKILL)
 proc.wait(timeout=30)
def run_process(cmd,prompt,cwd,attempt,stop):
 env=os.environ.copy()
 for k in ['OPENAI_API_KEY','CODEX_API_KEY']:env.pop(k,None)
 with (attempt/'events.jsonl').open('wb') as out,(attempt/'stderr.txt').open('wb') as err:
  proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=out,stderr=err,cwd=cwd,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
  def feed():
   try:proc.stdin.write(prompt.encode('utf-8'));proc.stdin.close()
   except (OSError,ValueError):pass
  writer=threading.Thread(target=feed,daemon=True);writer.start();start=time.monotonic()
  try:
   while proc.poll() is None:
    if stop.is_set():raise WorkerInfrastructureError('Run stop requested')
    if time.monotonic()-start>TIMEOUT_SECONDS:raise WorkerInfrastructureError('Worker timed out after '+str(TIMEOUT_SECONDS)+' seconds')
    diagnostic=(attempt/'stderr.txt').read_text(encoding='utf-8',errors='replace')
    for line in (attempt/'events.jsonl').read_text(encoding='utf-8',errors='replace').split('\n'):
     try:
      e=json.loads(line)
      if e.get('type') in ['error','turn.failed']:diagnostic+='\n'+line
     except (ValueError,AttributeError):pass
    if re.search(r'\b429\b|usage.limit|insufficient_quota|quota.exceeded|rate.limit|unauthori[sz]ed|authentication.failed|token.expired',diagnostic,re.I):raise WorkerInfrastructureError('Allowance/auth error during worker; exact logs preserved; no renewal/retry')
    time.sleep(.2)
   writer.join(timeout=2);return proc.returncode
  finally:
   if proc.poll() is None:kill(proc)
def parse_events(raw):
 try:events=[json.loads(s) for s in raw.split('\n') if s.strip()]
 except ValueError as exc:raise WorkerInfrastructureError('Malformed CLI event stream') from exc
 replies=[];usage=[];completed=False
 for e in events:
  if type(e)!=dict:raise WorkerInfrastructureError('Malformed CLI event')
  if e.get('type') in ['error','turn.failed']:raise WorkerInfrastructureError('CLI failed turn; exact event log preserved')
  item=e.get('item')
  if item is not None:
   if type(item)==dict and item.get('type')=='error' and item.get('message')=='Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed; enable `features.code_mode_host` and install `codex-code-mode-host`.':continue
   if type(item)!=dict or item.get('type') not in ['reasoning','agent_message']:raise WorkerDataError('Tool or unexpected item event rejected')
   if e.get('type')=='item.completed' and item.get('type')=='agent_message':replies.append(item.get('text',''))
  if re.search(r'tool|command_execution|mcp|web_search|file_change',e.get('type',''),re.I):raise WorkerDataError('Tool event rejected')
  if e.get('type')=='turn.completed':usage.append(e.get('usage'));completed=True
 if not completed or not replies:raise WorkerInfrastructureError('No completed final worker reply')
 return replies[-1],usage
def execute_job(stage,payload,prompt,required,run_root,model,version,stop_event):
 if stop_event.is_set():raise WorkerInfrastructureError('Run already stopped')
 if model!='gpt-6.1-sol':raise WorkerInfrastructureError('Unapproved worker model; no fallback')
 full=prompt+'\nDATA:\n'+json.dumps(payload,ensure_ascii=False);key=cache_key(stage,full,model,version)
 d=Path(run_root)/'jobs'/key;d.mkdir(parents=True,exist_ok=True);result=d/'result.json';schema=schema_for(stage)
 if result.exists():
  try:
   rec=json.loads(result.read_text(encoding='utf-8'))
   if rec.get('prompt_sha256')!=digest(full) or rec.get('runtime_version')!=RUNTIME_VERSION or rec.get('model_requested')!=model or rec.get('version')!=version or rec.get('tool_use_detected') is not False:raise WorkerDataError('Cache provenance invalid')
   return validate_output(stage,rec['output'],payload,required)
  except (WorkerDataError,ValueError,KeyError,TypeError) as exc:
   result.replace(d/('invalid_cache_'+str(time.time_ns())+'.json'));atomic(d/'cache_rejection.json',dict(reason=str(exc),at=now()))
 (d/'prompt.txt').write_text(full,encoding='utf-8');atomic(d/'schema.json',schema);start=time.monotonic()
 try:
  base=launcher();r=capabilities(base)
  atomic(d/'request.json',dict(stage=stage,version=version,runtime_version=RUNTIME_VERSION,model_requested=model,reasoning_effort_requested='medium',fresh_session=True,parent_history_included=False,prompt_sha256=digest(full),created=now(),restrictions=r))
  for i in range(2):
   if stop_event.is_set():raise WorkerInfrastructureError('Run stopped before attempt')
   a=d/('attempt_'+str(i+1)+'_'+str(time.time_ns()));a.mkdir()
   ap=full if i==0 else full+'\nOUTPUT FORMAT REPAIR: Previous reply failed JSON/type validation. Return the exact required JSON shape. Do not change any substantive verdict merely to pass validation.\n'
   (a/'prompt.txt').write_text(ap,encoding='utf-8')
   with tempfile.TemporaryDirectory(prefix='breadth_worker_') as wd:code=run_process(command(base,model,d/'schema.json',r),ap,wd,a,stop_event)
   events=(a/'events.jsonl').read_text(encoding='utf-8',errors='replace');stderr=(a/'stderr.txt').read_text(encoding='utf-8',errors='replace')
   # Match infrastructure diagnostics, never source prose inside agent messages.
   diagnostic=stderr
   for line in events.split('\n'):
    try:
     event=json.loads(line)
     if event.get('type') in ['error','turn.failed']:diagnostic+='\n'+line
    except (ValueError,AttributeError):pass
   if re.search(r'\b429\b|usage.limit|quota|insufficient_quota|rate.limit|unauthori[sz]ed|authentication|sign.in|log.in|token.expired',diagnostic,re.I):raise WorkerInfrastructureError('Allowance/auth error; exact logs preserved; no renewal/retry')
   if code:raise WorkerInfrastructureError('Worker exit '+str(code)+'; exact logs preserved')
   raw_replies=[]
   for line in events.split('\n'):
    try:
     e=json.loads(line)
     if e.get('type')=='item.completed' and e.get('item',{}).get('type')=='agent_message':raw_replies.append(e['item'].get('text',''))
    except (ValueError,AttributeError):pass
   (a/'reply.txt').write_text(raw_replies[-1] if raw_replies else '',encoding='utf-8')
   reply,usage=parse_events(events)
   try:output=json.loads(reply);validate_output(stage,output,payload,required)
   except (json.JSONDecodeError,ShapeError) as exc:
    atomic(a/'validation_failure.json',dict(error=str(exc),technical_retry_eligible=True))
    if i==0:continue
    raise WorkerDataError('JSON/schema invalid after one technical retry') from exc
   atomic(result,dict(stage=stage,version=version,runtime_version=RUNTIME_VERSION,prompt_sha256=digest(full),model_requested=model,reasoning_effort_requested='medium',output=output,elapsed_seconds=time.monotonic()-start,usage=usage,completed=now(),tool_use_detected=False,restrictions=r,attempt_directory=a.name))
   return output
 except Exception as exc:
  infrastructure=not isinstance(exc,WorkerDataError)
  if infrastructure:stop_event.set()
  atomic(d/'failure.json',dict(stage=stage,error=str(exc),classification='infrastructure' if infrastructure else 'data',at=now(),elapsed_seconds=time.monotonic()-start))
  if isinstance(exc,(WorkerDataError,WorkerInfrastructureError)):raise
  raise WorkerInfrastructureError('Worker environment failure; inspect failure record') from exc
