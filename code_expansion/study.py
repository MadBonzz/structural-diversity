"""Resumable study runner. No live calls on status, check or analyze."""
import os
for env in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[env]='1'
from contracts import *
from inference import summarize
from harvest import pool_path,active_downloads
import time,argparse
from corpus import table
def legacy_deadlines():
    path=BASE/'legacy_deadlines.json'
    return load(path)['unavailable'] if path.exists() else {}
def collection():
    names=(BASE/'candidates.txt').read_text().split()
    path=BASE/'collection_errors.json'
    try:errors=load(path) if path.exists() else {}
    except (ValueError,OSError):errors={}
    errors={k:v for k,v in errors.items() if not v.startswith('ConnectionError')}
    errors.update(legacy_deadlines())
    errors={k:v for k,v in errors.items()if not pool_path(k).exists()}
    done=sum(pool_path(x).exists() or x in errors for x in names)
    return done,len(names),len(errors)
def report_downloads(previous=None):
    now=time.monotonic()
    sizes=dict(active_downloads())
    for repo,size in sizes.items():
        speed=''
        if previous and repo in previous[1] and now>previous[0]:
            diff=size-previous[1][repo]
            if diff>0:speed=f'  +{diff/1e6:.2f} MB  ({diff/1000/(now-previous[0]):.0f} kB/s)'
            elif diff==0:speed='  no new bytes since last reading'
            else:speed='  new Git pack'
        label='Expired fetch still transferring' if repo in legacy_deadlines() else 'Downloading'
        print(label,repo,f'{size/1e6:.1f} MB'+speed,flush=True)
    return now,sizes
def await_sources():
    # Recognize the original reader, which had no completion marker.
    last=-1;stamp=time.monotonic();reading=None
    while not (BASE/'collection_complete.json').exists():
        writer.guard()
        n,total,errors=collection()
        if (n==total or len(select())>=110) and not (BASE/'collector.lock').exists():
            save(BASE/'collection_complete.json',dict(screened=n,unavailable=errors))
            return
        if n!=last:
            stamp=time.monotonic();last=n
            print('Collection',n,'of',total,'resolved;',len(candidates()),'candidate groups',flush=True)
        if not reading or time.monotonic()-reading[0]>=15:
            reading=report_downloads(reading)
        if reading[1]:
            stamp=time.monotonic()
        if n==0 or time.monotonic()-stamp>420:
            raise Hold('Collector not progressing. Check its terminal and run harvest.py collect again if stopped.')
        time.sleep(8)
def status(previous=None):
    n,total,errors=collection()
    print('Repositories resolved',n,'of',total,'including',errors,'collection failures')
    reading=report_downloads(previous)
    print('Potential separate groups',len(candidates()))
    decisions=list((BASE/'contracts').glob('*/*/decision.json'))
    print('Screening decisions',dict(collections.Counter(load(p)['status']for p in decisions)))
    if not (FROZEN/'plan.json').exists():
        if (FROZEN/'agenda.json').exists():print('Candidate list locked. Task checks must finish before generation.')
        elif (BASE/'collection_complete.json').exists() or n==total:print('Collection finished. Task preparation has not started.')
        else:print('Waiting for collection to finish before generation.')
        return reading
    activate()
    print('Locked projects',len(writer.TASKS))
    writer.status()
    if (JR/'Q-panel.json').exists():
        jobs=panel.schedule(load(JR/'Q-panel.json'),'Q')
        print('Evaluation ratings',sum((judge.location(j)/'result.json').exists()for j in jobs),'of',len(jobs))
    for p in writer.PROVIDERS:
        passed={k for k,r in writer.order() if writer.ready(p,k,r)}
        print(p,'matched developers',len(passed))
    return reading
def watch():
    print('Refreshing every 15 seconds. Ctrl+C stops this monitor only.',flush=True)
    reading=None
    try:
        while True:
            print(time.strftime('\n%H:%M:%S'),flush=True)
            try:reading=status(reading)
            except (FileNotFoundError,PermissionError,json.JSONDecodeError):
                print('A checkpoint is being saved. Refreshing shortly.')
            if (BASE/'REPORT.md').exists():
                print('Analysis available in code_expansion/REPORT.md')
                return
            sys.stdout.flush()
            time.sleep(15)
    except KeyboardInterrupt:print('Monitor closed.')
def check_references():
    agenda=load(FROZEN/'agenda.json')
    assert load(FROZEN/'plan.json')['candidates']==digest(encode(agenda))
    refs=load(BASE/'references.json')
    rows=[]
    for key,t in list(writer.TASKS.items()):
        ref=refs[key];x=next(r for r in agenda if identifier(r)==key)
        stages=[{**s,'code':(BASE/'reference'/key/f'{i}.js').read_bytes().decode()} for i,s in enumerate(ref['stages'],1)]
        for s in stages:
            assert any(src['blob']==s['blob'] and src['commit']==s['commit'] for src in x['stages'])
        checks=validate_contract({'group':t['group'],'stages':stages},t['steps'],'test-'+key)
        for i,(s,c)in enumerate(zip(stages,checks),1):
            assert s['core']==c['core'] and s['before']==c['before']
            rows.append(dict(project=key,group=t['group'],repo=s['repo'],stage=i,commit=s['commit'],url=s['url'],
                file=s['file'],requirement=t['steps'][i-1][0],reference_passes=len(c['core']),prior_failures=len(c['before'])))
    table(OUT/'milestones.csv',rows)
    print('Reference milestones verified',len(rows),flush=True)
def generate():
    if panel.finished('Q'):return
    with ThreadPoolExecutor(2)as pool:
        futures=[pool.submit(writer.work,p,'run') for p in writer.PROVIDERS]
        success=[f.result()for f in futures]
    if not all(success) or not panel.finished('Q'):
        raise Hold('A provider is unfinished. Inspect the dispatch record before resuming.')
def full(action,workers):
    if action=='status':status();return
    if action=='check':
        prepare(workers,True)
        return
    if action in ('run','prepare') and not (FROZEN/'plan.json').exists():
        await_sources()
        prepare(workers)
    if not (FROZEN/'plan.json').exists():raise Hold('No frozen expansion cohort. Run prepare first.')
    activate()
    if action in ('run','prepare','verify'):check_references()
    if action=='prepare':status();return
    if action=='run':generate()
    if action=='verify':
        evidence.audit('Q')
        if (JR/'Q-panel.json').exists():verify_ratings.audit_events()
        return
    if not panel.finished('Q'):raise Hold('Finish the new provider histories before scoring.')
    if action in ('run','finish'):
        with writer.lock('judge'):judge.run_jobs('Q',workers)
    summarize()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['status','watch','check','prepare','run','finish','analyze','verify'])
    ap.add_argument('--workers',type=int,default=12,choices=range(1,17))
    args=ap.parse_args()
    register()
    if args.action=='watch':return watch()
    if args.action=='status':status();return
    with writer.lock('expansion'):full(args.action,args.workers)
if __name__=='__main__':
    try:main()
    except (Hold,judge.rt.WorkerInfrastructureError,judge.rt.WorkerDataError)as exc:
        print('HOLD',exc,flush=True);sys.exit(2)
