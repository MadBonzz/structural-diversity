"""Protocol safeguards for the second cohort. Raw pilot data are read only."""
from harvest import BASE,PILOT,load,save,blob,digest,author_ok,select,norm,REPOS,okay,eligible_path
import sys,json,os,re,shutil,datetime,collections
sys.path.insert(0,str(PILOT))
import run as writer,panel,validate,evidence,judge,calibration,data,analysis,oracle,verify_ratings
from run import Hold,freeze,encode,write
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
FROZEN=BASE/'frozen'
OUT=BASE/'results'
JR=BASE/'ratings'
P_GATE=PILOT/'ratings'/'calibration.json'
MAX_GROUPS=100
R=2
def register():
    assert __debug__
    writer.ROOT=BASE/'runs'
    # All mutable destinations belong to the new cohort. The original harness and prompt stay in the pilot.
    for m in (panel,judge,calibration,data,analysis,oracle,verify_ratings):
        m.JR=JR
    for m in (data,analysis,oracle):
        m.OUT=OUT
    for m in (panel,judge,evidence,verify_ratings,data,analysis,oracle):
        m.BASE=BASE
    for m in (data,analysis,panel,judge,oracle):m.ROOT=writer.ROOT
    for n in ('blind.cjs','syntax.cjs','oracle.cjs'):
        dest=BASE/n
        if not dest.exists():shutil.copyfile(PILOT/n,dest)
        assert dest.read_bytes()==(PILOT/n).read_bytes()
    # No pilot authorization, API checkpoint, task or scoring job is inherited.
    writer.TASKS.clear()
    for mod in [writer,panel,judge,analysis,data,oracle]:
        mod.plan=check_plan
    for mod in [judge,calibration,panel,verify_ratings]:
        mod.freeze_codebook=check_policy
    check_policy()
def check_policy():
    original=load(PILOT/'judge_policy.json')
    assert all(digest((PILOT/name).read_bytes())==sha for name,sha in original['digests'].items())
    assert original['policy']==panel.POLICY and original['questions']==panel.RUBRIC
    assert original['instruction']==panel.INSTRUCTION
    gate=load(P_GATE)
    assert gate['passed'] and len(gate['eligible'])==22
    return gate
def check_plan():
    plan=load(FROZEN/'plan.json')
    assert plan['script_sha']==hashes()
    assert plan['models']==writer.MODELS and plan['repetitions']==R
    assert plan['inputs']=={k:digest((BASE/k).read_bytes()) for k in ('references.json','frozen/tasks.json')}
    assert plan['calibration']==digest(P_GATE.read_bytes())
    assert plan['order']==[list(x) for x in writer.order()]
    assert plan['prompts']==prompts()
    assert load(JR/'calibration.json')==check_policy()
    assert writer.TASKS==load(FROZEN/'tasks.json')
    refs=load(BASE/'references.json')
    assert set(refs)==set(writer.TASKS)
    assert len(set(x['group'] for x in refs.values()))==len(refs)
    for k,ref in refs.items():
        assert ref['group']==writer.TASKS[k]['group']
        for i,t in enumerate(ref['stages'],1):
            assert blob((BASE/'reference'/k/f'{i}.js').read_bytes())==t['blob']
    return plan
def hashes():
    scripts=['run.py','validate.py','bench.cjs','panel.py','rubric.py','blind.cjs','syntax.cjs','calibration.py','analysis.py','data.py','evidence.py']
    own=['cohort.py','contracts.py','harvest.py','inference.py','design.md','manual.py','candidates.txt']
    return {**{f:digest((PILOT/f).read_bytes())for f in scripts},
            **{'wave/'+f:digest((BASE/f).read_bytes())for f in own}}
def prompts():
    return {k:[digest(writer.prompt(k,v,None,None))for v in range(1,4)] for k in writer.TASKS}
def activate():
    writer.TASKS.clear()
    writer.TASKS.update(load(FROZEN/'tasks.json'))
    check_plan()
def check_record(rec):
    assert author_ok(rec['author']) and norm(rec['author'])==rec['group']
    assert rec['repo'].lower() not in REPOS and eligible_path(rec['file'])
    prev=-1
    for s in rec['stages']:
        assert s['index']>prev and datetime.datetime.fromisoformat(s['date']).timestamp()<1640995200
        assert s['url']=='https://github.com/'+rec['repo']+'/commit/'+s['commit']
        assert s['blob']==blob(s['code'].encode())
        assert okay(s['code'])
        prev=s['index']
    assert len(rec['stages'])>=3
def candidates():
    # Prefer complete local Git provenance. Connector candidates must have verified ancestry.
    # Hand-verified complete sequences take priority over alternative modules by the same person.
    pool=[]
    for folder in ('curated','connector'):
        for f in sorted((BASE/folder).glob('*.json')):
            rec=load(f)
            if not all(okay(s['code'])for s in rec['stages']):continue
            if not author_ok(rec['author']) or rec['repo'].lower() in REPOS:continue
            if rec.get('chain'):
                chain=rec['chain']
                assert len(chain)==rec['ahead_by']+1 and chain[0][0]==rec['start']
                assert all(chain[x['index']]==[x['commit'],rec['author']]for x in rec['stages'])
            pool.append(rec)
    from manual import MANUAL
    pool=[x for x in pool if x['repo'] in MANUAL]+select()+[x for x in pool if x['repo'] not in MANUAL]
    used=set();groups=set();files=set();out=[]
    aliases={'lukeed':'lukeedwards','dtao':'dantao','substack':'jameshalliday',
             'ljharb':'jordanharband','mcollina':'matteocollina','juliangruber':'juliangruber',
             'dominictarr':'dominictarr','isaaczschlueter':'isaacs','isaacschlueter':'isaacs'}
    existing_owners={n.split('/')[0]for n in REPOS}
    used_owners=set()
    for rec in pool:
        if any('<%=' in s['code'] for s in rec['stages']):continue
        if re.search(r'(seedrandom|prng|randombytes|xorshift|xor128|credential|crypt|secure|token|hash|cipher|sha\d|password|server|session|^jwt|cookie-signature)',rec['repo']+'/'+rec['file'],re.I):continue
        ids={s['blob']for s in rec['stages']}
        owner=rec['repo'].split('/')[0].lower()
        if owner in existing_owners or owner in used_owners:continue
        group=aliases.get(rec['group'],rec['group'])
        if used&ids or group in groups or rec['repo'].lower() in files:continue
        check_record(rec)
        out.append(rec)
        used|=ids;groups.add(group);files.add(rec['repo'].lower());used_owners.add(owner)
    return sorted(out,key=lambda x:digest('candidate-v1|'+x['group']))[:110]
def install(approved,agenda):
    if not approved:raise Hold('No validated contracts yet. No writer calls made.')
    refs={};tasks={};groups=set()
    for rec in approved[:MAX_GROUPS]:
        k=rec['id'];entry=rec['source']
        check_record(entry)
        assert entry['group'] not in groups
        groups.add(entry['group'])
        stages=[]
        tasks[k]=dict(group=entry['group'],style='module',deps='',steps=rec['steps'])
        for i,stage in enumerate(entry['stages'],1):
            src=stage['code'].encode()
            p=BASE/'reference'/k/f'{i}.js'
            p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():p.write_bytes(src)
            assert p.read_bytes()==src
            stages.append({**{name:v for name,v in stage.items()if name!='code'},'authors':{entry['author']:1},
                'file':entry['file'],'repo':entry['repo'],'core':rec['checks'][i-1]['core'],'before':rec['checks'][i-1]['before']})
        refs[k]=dict(group=entry['group'],method=entry['method'],stages=stages)
    freeze(BASE/'references.json',refs)
    freeze(FROZEN/'tasks.json',tasks)
    writer.TASKS.clear();writer.TASKS.update(tasks)
    freeze(JR/'calibration.json',check_policy())
    freeze(FROZEN/'plan.json',dict(models=writer.MODELS,repetitions=R,temperature=1,script_sha=hashes(),
        order=[list(x)for x in writer.order()],prompts=prompts(),calibration=digest(P_GATE.read_bytes()),
        candidates=digest(encode(agenda)),inputs={k:digest((BASE/k).read_bytes())for k in ('references.json','frozen/tasks.json')}))
    check_plan()
def queued(sequence,fn,workers):
    seq=iter(sequence)
    with ThreadPoolExecutor(workers)as pool:
        active=set()
        while True:
            while len(active)<workers:
                item=next(seq,None)
                if item is None:break
                active.add(pool.submit(fn,item))
            if not active:return
            finished,active=wait(active,return_when=FIRST_COMPLETED)
            for f in finished:f.result()
