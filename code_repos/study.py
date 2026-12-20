"""Run the repository study in its own namespace. No new jobs on status, check or verify."""
import os
for env in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[env]='1'
import argparse,time,sys,shutil
from concurrent.futures import ThreadPoolExecutor
from specs import (ROOT,WAVE,PILOT,AREA,load,table,h,sha,Counter,old,writer,judge,Hold,precheck,
                   choose,validate_steps,inspect_task,offline,configuration)
from agenda import related,build,shortlist
from cohort import panel,calibration,analysis,evidence,data,verify_ratings,oracle,check_policy,queued
import estimate

FROZEN=ROOT/'frozen'
JR=ROOT/'ratings'
OUT=ROOT/'results'
PLAN=FROZEN/'plan.json'
START=FROZEN/'screen.json'
def register():
    if not __debug__:raise Hold('Run with assertions enabled')
    writer.ROOT=ROOT/'runs'
    for mod in [writer,panel,judge,calibration,data,analysis,evidence,oracle,verify_ratings]:
        mod.BASE=ROOT
        if hasattr(mod,'JR'):mod.JR=JR
        if mod is not writer and hasattr(mod,'ROOT'):mod.ROOT=writer.ROOT
        if hasattr(mod,'OUT'):mod.OUT=OUT
        if hasattr(mod,'plan'):mod.plan=check_plan
        if hasattr(mod,'freeze_codebook'):mod.freeze_codebook=check_policy
    writer.TASKS.clear()
    check_policy()

def tools():
    for f in ('blind.cjs','syntax.cjs','oracle.cjs'):
        if not (ROOT/f).exists():shutil.copyfile(PILOT/f,ROOT/f)
        assert (ROOT/f).read_bytes()==(PILOT/f).read_bytes()

def digests():
    paths=[ROOT/f for f in ('screen.py','agenda.py','manual_repos.py','repairs.py','specs.py','checks.cjs','design.md','estimate.py')]
    paths+=[PILOT/f for f in ('run.py','bench.cjs','validate.py','panel.py','rubric.py','syntax.cjs','oracle.cjs','blind.cjs','calibration.py','data.py','analysis.py','evidence.py','judge_policy.json','ratings/calibration.json')]
    paths+=[WAVE/f for f in ('harvest.py','contracts.py','cohort.py','frozen/agenda.json','references.json')]
    return {p.relative_to(ROOT.parent).as_posix():sha(p.read_bytes())for p in paths}

def screening():
    return dict(version=1,hashes=digests(),inputs={n:sha((FROZEN/n).read_bytes())for n in ('agenda.json','manual.json')})

def check(workers):
    if not START.exists():
        build()
        agenda=load(ROOT/'candidates.json')
    else:
        if load(START)!=screening():raise Hold('Frozen candidate protocol or files changed')
        agenda=load(FROZEN/'agenda.json')
        assert shortlist()[0]==agenda
    checked=precheck(agenda,workers)
    if START.exists():assert checked==load(FROZEN/'manual.json')
    rows=[]
    for item in checked:
        m=next(x for x in agenda if x['id']==item['id'])
        for i,s in enumerate(choose(m,item['ids'])):
            rows.append(dict(repo=item['repo'],id=item['id'],file=m['file'],stage=i+1,
                             authors=len(s['authors']),commit=s['commit'],url=s['url'],
                             requirement=item['steps'][i][0],reference_passes=len(item['checks'][i]['core']),
                             predecessor_failures=len(item['checks'][i]['before'])))
    table(ROOT/'validated_milestones.csv',rows)
    return agenda,checked

def lock_screen(workers):
    if START.exists():
        if load(START)!=screening():raise Hold('Frozen candidate protocol or files changed')
        return load(FROZEN/'agenda.json'),load(FROZEN/'manual.json')
    agenda,checked=check(workers)
    writer.freeze(FROZEN/'agenda.json',agenda)
    writer.freeze(FROZEN/'manual.json',checked)
    writer.freeze(START,screening())
    return agenda,checked

def plan_contents():
    return dict(protocol=1,screen=sha(START.read_bytes()),inputs={
        n:sha((ROOT/n).read_bytes())for n in ['references.json','frozen/tasks.json','frozen/decisions.json']},
        models=writer.MODELS,temperature=1,repetitions=2,max_answers=3,
        order=[list(t)for t in writer.order()],
        prompts={k:[sha(writer.prompt(k,v,None,None))for v in (1,2,3)]for k in writer.TASKS})

def check_plan():
    assert load(START)==screening()
    assert load(PLAN)==plan_contents()
    assert load(JR/'calibration.json')==check_policy()
    refs=load(ROOT/'references.json')
    assert writer.TASKS==load(FROZEN/'tasks.json')
    assert set(refs)==set(writer.TASKS)
    assert len({r['stages'][0]['repo'].lower()for r in refs.values()})==len(refs)
    assert {d['id']for d in load(FROZEN/'decisions.json')if d['status']=='approved'}==set(refs)
    blocks=related(refs)
    for k,r in refs.items():
        assert r['group']==writer.TASKS[k]['group']==blocks[k]
        for i,s in enumerate(r['stages'],1):
            assert h.blob((ROOT/'reference'/k/f'{i}.js').read_bytes())==s['blob']
            assert len(s['core'])==i*2 and set(s['core'].values())=={'pass'}
            if i>1:assert len(s['before'])==2 and set(s['before'].values())=={'failed'}
    return load(PLAN)

def activate():
    tools()
    writer.TASKS.clear()
    writer.TASKS.update(load(FROZEN/'tasks.json'))
    check_plan()

def install(agenda,decisions):
    refs={};tasks={};rows=[]
    for m,d in zip(agenda,decisions,strict=True):
        assert d['id']==m['id'] and d['repo']==m['repo']
        if d['status']!='approved':continue
        k=m['id'];stages=[]
        for i,(s,tests)in enumerate(zip(choose(m,d['ids']),d['checks'],strict=True),1):
            path=ROOT/'reference'/k/f'{i}.js'
            path.parent.mkdir(exist_ok=True,parents=True)
            if not path.exists():path.write_bytes(s['code'].encode())
            assert path.read_bytes()==s['code'].encode()
            stages.append(dict(**{k:v for k,v in s.items()if k!='code'},repo=m['repo'],file=m['file'],**tests))
            rows.append(dict(project=k,repo=m['repo'],file=m['file'],stage=i,commit=s['commit'],url=s['url'],
                        contributors=len(s['authors']),requirement=d['steps'][i-1][0]))
        refs[k]=dict(stages=stages,method=d['method'])
        tasks[k]=dict(style='module',deps='',steps=d['steps'])
    if not refs:raise Hold('No approved histories')
    for k,group in related(refs).items():
        refs[k]['group']=tasks[k]['group']=group
    writer.freeze(FROZEN/'decisions.json',decisions)
    writer.freeze(ROOT/'references.json',refs)
    writer.freeze(FROZEN/'tasks.json',tasks)
    writer.freeze(JR/'calibration.json',check_policy())
    writer.TASKS.clear()
    writer.TASKS.update(tasks)
    table(OUT/'milestones.csv',rows)
    writer.freeze(PLAN,plan_contents())
    activate()

def prepare(workers):
    if PLAN.exists():activate();return
    agenda,checked=lock_screen(workers)
    by_key={d['id']:d for d in checked}
    pending=[m for m in agenda if not (AREA/m['id']/'decision.json').exists()]
    print('Remaining specification decisions',len(pending),'of',len(agenda),flush=True)
    if pending:
        configuration()
        # Confirm one worker can start before filling the pool.
        inspect_task(pending[0],by_key)
        queued(pending[1:],lambda m:inspect_task(m,by_key),workers)
    decisions=[load(AREA/m['id']/'decision.json')for m in agenda]
    table(ROOT/'decisions.csv',[{k:d[k]for k in ['id','repo','route','status','reason']}for d in decisions])
    install(agenda,decisions)

def verify_refs(workers):
    refs=load(ROOT/'references.json')
    def verify(m):
        k=m['id']
        if k not in refs:return
        r=refs[k]
        ids=[s['index']for s in r['stages']]
        results=validate_steps(m,ids,writer.TASKS[k]['steps'])
        for src,s,case in zip(choose(m,ids),r['stages'],results,strict=True):
            assert all(s[f]==src[f]for f in ('blob','commit','date','authors','emails'))
            assert all(s[f]==case[f]for f in ('core','before'))
    queued(load(FROZEN/'agenda.json'),verify,min(workers,6))
    print('Verified',len(refs),'repositories and',3*len(refs),'historical milestones',flush=True)

def generate():
    if panel.finished('Q'):return
    with ThreadPoolExecutor(2)as pool:
        jobs=[pool.submit(writer.work,p,'run')for p in writer.PROVIDERS]
        outcomes=[f.result()for f in jobs]
    if not all(outcomes)or not panel.finished('Q'):
        raise Hold('Generation incomplete. Inspect dispatch markers before resuming.')

def summarize():
    check_plan()
    q=calibration.verified_panel('Q')
    calibration.transfer()
    scores=calibration.records(q,'Q')
    verify_ratings.audit_events()
    data.attrition()
    d=data.syntax_data()
    eligible=check_policy()['eligible']
    data.annotate(d,q,scores,eligible)
    h.save(OUT/'rating_order.json',[k for qs in panel.RUBRIC.values()for k in qs if k in eligible])
    oracle.benchmark('Q',True)
    estimate.analyze(ROOT,ROOT/'estimates'/ROOT.name)
    print('See code_repos/estimates/'+ROOT.name+'/REPORT.md')

def status():
    source=FROZEN/'agenda.json' if START.exists()else ROOT/'candidates.json'
    if not source.exists():print('No candidate list yet. Run check.');return
    agenda=load(source)
    print('Candidate repositories',len(agenda),'including',sum(offline(m) for m in agenda),'hand-prepared tasks')
    print('Specification decisions',dict(Counter(load(f)['status']for f in AREA.glob('*/decision.json'))))
    print('CLI answers recorded',sum(1 for f in AREA.glob('*/*/answer.json')))
    if not PLAN.exists():print('Awaiting independent review and inclusion decisions. No writer calls yet.');return
    activate()
    print('Locked repositories',len(writer.TASKS),'linked blocks',len(set(t['group']for t in writer.TASKS.values())))
    writer.status()
    for p in writer.PROVIDERS:
        print(p,'matched repositories',len({k for k,r in writer.order()if writer.ready(p,k,r)}))
    if (JR/'Q-panel.json').exists():
        jobs=panel.schedule(load(JR/'Q-panel.json'),'Q')
        print('Ratings saved',sum((judge.location(j)/'result.json').is_file()for j in jobs),'of',len(jobs))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['status','watch','check','prepare','run','finish','analyze','verify'])
    parser.add_argument('--workers',type=int,choices=range(1,17),default=12)
    args=parser.parse_args()
    register()
    action=args.action;workers=args.workers
    if action=='status':return status()
    if action=='watch':
        while True:
            print(time.strftime('%H:%M:%S'))
            status();sys.stdout.flush()
            if (ROOT/'estimates'/ROOT.name/'REPORT.md').exists():return
            time.sleep(15)
    with writer.lock('repos'):
        if action=='check':return check(workers)
        if action in ('run','prepare'):prepare(workers)
        elif not PLAN.exists():raise Hold('Run prepare before this step')
        else:activate()
        if action in ('prepare','run','verify'):verify_refs(workers)
        if action=='prepare':return status()
        if action=='verify':
            evidence.audit('Q')
            if (JR/'Q-panel.json').exists():verify_ratings.audit_events()
            return
        if action=='run':generate()
        if not panel.finished('Q'):raise Hold('Writer history decisions are incomplete')
        if action in ('run','finish'):
            with writer.lock('judge'):judge.run_jobs('Q',workers)
        summarize()

if __name__=='__main__':
    try:main()
    except (Hold,judge.rt.WorkerInfrastructureError,judge.rt.WorkerDataError)as exc:
        print('HOLD',exc,flush=True);sys.exit(2)
    except KeyboardInterrupt:
        writer.stop.set();print('Interrupted. Existing records are preserved.')
