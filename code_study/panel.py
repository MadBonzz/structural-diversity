"""Construct pairs privately and expose only masked, numbered changes to raters."""
from run import *
from rubric import RUBRIC, POLICY, schema, INSTRUCTION
from controls import examples
from validate import check
LAB=BASE.parent/'replay_lab'
JR=BASE/'ratings'

def histories(prefix,include_pilot=True):
    refs=load(BASE/'references.json')
    for k,t in TASKS.items():
        if not k.startswith(prefix):continue
        n=len(t['steps'])
        historical=[(BASE/'reference'/k/f'{v}.js').read_bytes().decode()for v in range(1,n+1)]
        assert [blob(x.encode()) for x in historical]==[x['blob']for x in refs[k]['stages']]
        yield k,'human',0,historical
        if prefix=='C' and include_pilot:
            manifest=load(LAB/'frozen_sources.json')
            for folder in ('independent','agents'):
                a=[]
                for v in range(1,n+1):
                    name=f'{folder}/{k[1]}/{v}/index.js'
                    raw=(LAB/name).read_bytes()
                    assert sha(raw)==manifest[name]
                    a.append(raw.decode('utf8'))
                yield k,folder,0,a
        for p in PROVIDERS:
            for r in range(1,2 if prefix=='C' else 3):
                seq=[s['code'] for s in completed(p,k,r) if s['outcome']=='pass']
                if seq:yield k,p,r,seq

def finished(prefix):
    for p in PROVIDERS:
        for k,r in order():
            if k.startswith(prefix):
                rows=completed(p,k,r)
                if not rows or (rows[-1]['outcome']=='pass' and len(rows)!=len(TASKS[k]['steps'])):return False
    return True

def blind(changes):
    p=subprocess.run(['node','--expose-internals',str(BASE/'blind.cjs')],input=encode(changes),
                     text=True,encoding='utf8',capture_output=True,timeout=90)
    if p.returncode:raise RuntimeError('normalization failed '+p.stderr[:140])
    return json.loads(p.stdout)
def prepare(prefix='C'):
    plan()
    changes=[];meta=[]
    for k,p,r,a in histories(prefix):
        for v in range(1,len(a)):
            changes.append(a[v-1:v+1])
            meta.append(dict(key=k,source=p,replicate=r,stage=v+1,truth={}))
    if prefix=='C':
        for k,a,b,truth in examples():
            changes.append([a,b]);meta.append(dict(key=k,source='control',replicate=0,stage=2,truth=truth))
    docs=blind(changes)
    out={}
    for row,doc in zip(meta,docs,strict=True):
        uid=sha(encode([row,doc]))[:20]
        assert uid not in out
        out[uid]=dict(**row,doc=doc)
    return out
def schedule(panel,prefix='C'):
    jobs=[]
    for uid,row in panel.items():
        for dim,questions in RUBRIC.items():
            if row['truth'] and not row['truth'].keys()&questions.keys():continue
            # Replicate a fixed subset of evaluation *items*, all dimensions.
            n=POLICY['repeats'] if prefix=='C' or int(uid[:8],16)/2**32<POLICY['transfer_fraction'] else 1
            for rep in range(n):jobs.append((uid,dim,rep))
    return sorted(jobs,key=lambda x:sha('blind-order-1'+encode(x)))
def lock_panel(prefix,panel):
    if not finished(prefix):raise Hold('provider histories unfinished for '+prefix)
    freeze(JR/(prefix+'-panel.json'),panel)
def numbered(doc):
    return {key:{str(i):s for i,s in enumerate(lines,1)}for key,lines in doc.items()}
def message(row,dim):
    return INSTRUCTION+'\n'+encode({'questions':RUBRIC[dim],**numbered(row['doc'])})
def freeze_codebook():
    freeze(BASE/'judge_policy.json',dict(policy=POLICY,questions=RUBRIC,instruction=INSTRUCTION,
      digests={p:sha((BASE/p).read_bytes())for p in ('blind.cjs','rubric.py','controls.py','panel.py')}))

if __name__=='__main__':
    freeze_codebook()
    a=prepare('C')
    save(BASE/'calibration_preview.json',a)
    print(len(a),'calibration comparisons so far,',len(schedule(a)),'ratings planned')
    print('Q historical transitions',len(prepare('Q')))
