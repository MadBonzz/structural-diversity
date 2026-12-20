"""Reference restoration and cumulative functionality checks."""
from corpus import *
from tasks import TASKS
import subprocess,os,shutil
from concurrent.futures import ThreadPoolExecutor

def check(code,key,v,mode='both',previous=False):
    spec=TASKS[key]
    cases=[(i+1,t,s[t]) for i,s in enumerate(spec['steps'][:v]) for t in (1,2)
           if (mode=='both' or (mode=='dev')==(t==1)) and (not previous or i+1==v)]
    runner=BASE/'bench.cjs'
    args=[shutil.which('node'),'--permission','--allow-fs-read='+str(runner),'--max-old-space-size=100',str(runner)]
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','TMP','TEMP')}
    payload=dict(source=code,stage=v,style=spec['style'],tests=[s[2] for s in cases])
    try:
        result=subprocess.run(args,cwd=BASE,input=json.dumps(payload),capture_output=True,
                              encoding='utf8',timeout=16,env=env)
        if result.returncode:
            raise RuntimeError('Runner failure '+str(result.returncode)+' '+result.stderr[:120])
        outcomes=json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        outcomes=['timeout']*len(cases)
    return {str(i)+('D' if t==1 else 'H'):out for (i,t,_),out in zip(cases,outcomes,strict=True)}

def legacy(key):
    old=BASE.parent/'replay_lab'
    out=[]
    for row in load(old/'history.json'):
        if row['project']!=key[1]:continue
        paths=old/'reference'/key[1]/str(row['stage'])
        sources={k:(paths/k).read_bytes() for k in row['blobs']}
        assert {p:blob(b) for p,b in sources.items()}==row['blobs']
        src=next(b for p,b in sources.items() if p!='iterator.js').decode()
        if 'iterator.js' in sources:
            src+='\n'+sources['iterator.js'].decode().replace("var Yallist = require('./yallist.js')","")
        out.append(dict(repo=row['repo'],file=list(row['blobs']),index=row['mainline_index'],
            authors={row['author']:len(row['source_commits_since_previous'])},
            commit=row['sha'],date=row['date'],url=row['url'],blob=blob(src.encode()),code=src,
            edits=row['source_commits_since_previous']))
    return out

def audit(key):
    spec=TASKS[key]
    stages=legacy(key) if key.startswith('C') else recover(*parse(spec['spec']))
    assert len(stages)==len(spec['steps'])
    old=None
    for i,stage in enumerate(stages,1):
        src=stage.pop('code')
        p=BASE/'reference'/key/f'{i}.js'
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_bytes(src.encode('utf8'))
        assert blob(p.read_bytes())==stage['blob']
        stage['core']=check(src,key,i)
        stage['before']=check(old,key,i,previous=True) if old else {}
        old=src
    return dict(group=spec['group'],stages=stages)
def validate(keys=None):
    keys=keys or list(TASKS)
    with ThreadPoolExecutor(4) as pool:
        rows=dict(zip(keys,pool.map(audit,keys)))
    if set(keys)==set(TASKS):save(BASE/'references.json',rows)
    print(len(rows),'projects',sum(len(r['stages'])for r in rows.values()),'stages')
    for k,r in rows.items():
        for i,s in enumerate(r['stages'],1):
            misses={j:v for j,v in s['core'].items()if v!='pass'}
            if misses or (s['before'] and set(s['before'].values())=={'pass'}):print(k,i,misses,'earlier',s['before'])
    return rows
if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    validate(sys.argv[1:])
