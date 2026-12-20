"""Blind, cached, independent change ratings using the text judge's isolated CLI."""
from panel import *
import tempfile,worker_runtime as rt
from rubric import parse

def capabilities():
    os.environ.setdefault('CODEX_HOME',str(Path.home()/'.codex'))
    launch=rt.launcher()
    return launch,rt.capabilities(launch)
def location(job):
    uid,d,r=job
    return JR/'jobs'/uid/(d[:3]+str(r+1))

_WS403=(r'unexpected status 403 Forbidden: Unknown error, url: '
        r'wss://chatgpt\.com/backend-api/codex/responses, cf-ray: [a-fA-F0-9]+-[A-Z]{3}')
_FALLBACK=re.compile(r'Falling back from WebSockets to HTTPS transport\. '+_WS403)
_RETRY=re.compile(r'Reconnecting\.\.\. [1-5]/5 \((?:'+_WS403+
                  r'|request timed out|stream disconnected before completion: idle timeout waiting for websocket)\)')
_SSE_RETRY=re.compile(r'Reconnecting\.\.\. [1-5]/5 \(stream disconnected before completion: idle timeout waiting for SSE\)')

def parse_rating_events(raw):
    """Accept transport notices only on a single successful turn. Keep the raw stream."""
    try:events=[json.loads(line) for line in raw.splitlines() if line.strip()]
    except ValueError:return rt.parse_events(raw)
    if not events or not all(isinstance(e,dict) for e in events):return rt.parse_events(raw)
    kinds=[e.get('type') for e in events]
    if (kinds.count('turn.started')!=1 or kinds.count('turn.completed')!=1 or
            kinds[-1]!='turn.completed' or 'turn.failed' in kinds):
        raise rt.WorkerInfrastructureError('Expected one successful judge turn, see retained CLI event log')
    start=kinds.index('turn.started')
    keep=[]
    sse_retry=False
    finals=[]
    for i,e in enumerate(events):
        if i>start and set(e)=={'type','message'} and e['type']=='error' and isinstance(e['message'],str):
            if _RETRY.fullmatch(e['message']) or _FALLBACK.fullmatch(e['message']):continue
            if _SSE_RETRY.fullmatch(e['message']):
                sse_retry=True
                continue
        item=e.get('item')
        if e.get('type')=='item.completed' and isinstance(item,dict) and item.get('type')=='agent_message':
            finals.append((i,item))
        if i>start and set(e)=={'type','item'} and e['type']=='item.completed':
            if (isinstance(item,dict) and set(item)=={'type','id','message','severity'}
                    and item['type']=='error' and item['severity']=='warning'
                    and isinstance(item['message'],str) and _FALLBACK.fullmatch(item['message'])):
                continue
        keep.append(e)
    # SSE reconnects can replay a final answer. Never pick between different replies.
    if sse_retry and (not finals or any(
            i<=start or item.get('phase','final_answer')!='final_answer'
            or not isinstance(item.get('text'),str) or not item['text'].strip()
            or item['text']!=finals[0][1].get('text') for i,item in finals)):
        raise rt.WorkerInfrastructureError('Missing or conflicting judge reply after SSE reconnect')
    return rt.parse_events('\n'.join(encode(e)for e in keep))

def rating(job,row,config):
    guard()
    uid,dim,rep=job
    path=location(job)
    result=path/'result.json'
    if result.exists():return
    launch,cap=config
    spec=path/'schema.json'
    msg=message(row,dim)
    freeze(spec,schema(dim))
    freeze(path/'request.json',dict(model=POLICY['model'],replicate=rep+1,prompt=msg))
    a=select_attempt(path)
    if not (a/'events.jsonl').exists():
        a.mkdir(parents=True,exist_ok=True)
        guard()
        cmd=rt.command(launch,POLICY['model'],spec,cap)
        with tempfile.TemporaryDirectory(prefix='js_change_') as empty:
            code=rt.run_process(cmd,msg,empty,a,stop)
        if code!=0:raise Hold('CLI exited '+str(code)+' at '+str(a))
    raw=(a/'events.jsonl').read_text(encoding='utf8')
    reply,usage=parse_rating_events(raw)
    try:response=json.loads(reply)
    except ValueError:response={}
    values=parse(dim,row['doc'],response)
    write(result,dict(id=uid,dimension=dim,replicate=rep+1,answers=values,response=response,
                      usage=usage,prompt_sha=sha(msg),at=now()))

def select_attempt(path):
    # One invocation can launch at most one call per job. Failed local startup
    # does not consume a dispatched turn. Retain every log and never reroll a reply.
    failures=0
    for n in range(1,1001):
        a=path/('try'+str(n))
        f=a/'events.jsonl'
        if not f.exists():return a
        stream=f.read_text(encoding='utf8')
        if '"turn.completed"' in stream:return a
        err=a/'stderr.txt'
        diagnostic=err.read_text(encoding='utf8',errors='replace') if err.exists() else ''
        if not stream.strip() and 'failed to initialize in-process app-server client' in diagnostic:continue
        if '"turn.failed"' not in stream:raise Hold('unconfirmed earlier judge dispatch at '+str(a))
        failures+=1
        if failures>=2:raise Hold('second judge infrastructure failure at '+str(a))
    raise Hold('excessive startup attempts at '+str(path))
def run_jobs(prefix,workers,limit=None):
    from evidence import audit as verify_writers
    freeze_codebook()
    if limit is None:verify_writers(prefix)
    panel=prepare(prefix)
    if limit is None:lock_panel(prefix,panel)
    pending=[j for j in schedule(panel,prefix) if not (location(j)/'result.json').exists()]
    if limit is not None:pending=pending[:limit]
    print(prefix,'ratings pending',len(pending),flush=True)
    if not pending:return
    config=capabilities()
    # Submit at most one job per slot, stop new work on infrastructure errors.
    it=iter(pending)
    from concurrent.futures import wait,FIRST_COMPLETED
    with ThreadPoolExecutor(workers) as pool:
        active={}
        completed_n=0
        while True:
            while len(active)<workers:
                j=next(it,None)
                if not j:break
                active[pool.submit(rating,j,panel[j[0]],config)]=j
            if not active:break
            done,_=wait(active,return_when=FIRST_COMPLETED)
            for f in done:
                j=active.pop(f)
                try:f.result()
                except Exception:
                    print('Check',location(j),flush=True)
                    raise
                completed_n+=1
                if completed_n%5==0 or completed_n==len(pending):print(prefix,completed_n,'/',len(pending),flush=True)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=('test','start','calibrate','score','full','status'))
    ap.add_argument('--workers',type=int,default=4,choices=range(1,17))
    a=ap.parse_args()
    if a.action=='status':
        status()
        for p in 'CQ':
            jobs=schedule(prepare(p),p)
            print(p,'saved',sum((location(j)/'result.json').exists()for j in jobs),'of',len(jobs),'at current coverage')
        return
    with lock('judge'):
        if a.action=='test':run_jobs('C',1,1);return
        if a.action=='start':run_jobs('C',a.workers,100000);return
        import calibration
        if a.action in ('calibrate','full'):
            run_jobs('C',a.workers)
        gate=calibration.audit()
        if not gate['passed']:raise Hold('Calibration did not pass. See calibration.json.')
        if a.action in ('score','full'):
            run_jobs('Q',a.workers)
            calibration.transfer()
if __name__=='__main__':
    try:main()
    except (Hold,rt.WorkerInfrastructureError,rt.WorkerDataError) as e:
        print('HOLD',e,flush=True);sys.exit(2)
