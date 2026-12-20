"""Collect versioned acceptance checks and syntax measurements, then fit on whole histories."""
from collections import Counter
import csv
import hashlib
import json
import platform
import subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from restore import BASE, SPEC, blob, restore

OUT = BASE/'results'
SIDES = ('reference', 'independent', 'agents')
# First feasibility pass used two projects per session. Independent pass used one per session.
PAIRS = dict(zip("ABCDEF", "123231"))

def dump(file, data):
    (OUT/file).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n',encoding='utf8')

def table(file, rows):
    with (OUT/file).open('w',encoding='utf8',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def check(key, probe=False):
    project,side,stage=key
    p=subprocess.run(['node','--permission','--allow-fs-read=.', 'check.cjs',project,side,str(stage), 'probe' if probe else 'gate'],
        cwd=BASE,capture_output=True,text=True,encoding='utf8',timeout=10)
    try:
        info=json.loads(p.stdout)
    except ValueError:
        raise RuntimeError((key,p.stderr[:500],p.stdout[:500]))
    assert (info['code'],info['side'],int(info['version']))==key
    assert bool(p.returncode)==any(not r['pass'] for r in info['results'])
    return info['results']

def collect():
    # Require all planned projects and snapshots. No silently discarded failed milestones.
    OUT.mkdir(exist_ok=True)
    recorded=json.loads((BASE/'history.json').read_text(encoding='utf8'))
    assert [r for project in SPEC for r in restore(project)]==recorded
    keys=[(code,side,v) for code in SPEC for side in SIDES for v in [1,2,3]]
    files=[]
    sources={}
    for project,side,v in keys:
        root=BASE/side/project/str(v)
        paths=sorted(root.rglob('*.js'))
        if side=='reference':
            stage=next(x for x in recorded if x['project']==project and x['stage']==v)
            assert {p.relative_to(root).as_posix():blob(p.read_bytes()) for p in paths}==stage['blobs']
        else:
            assert paths==[root/'index.js']
        files.append([p.relative_to(BASE).as_posix() for p in paths])
        sources.update({p.relative_to(BASE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    frozen=BASE/'frozen_sources.json'
    if frozen.exists():
        assert sources==json.loads(frozen.read_text(encoding='utf8')), 'snapshot changed'
    rows=[]
    same={}
    with ThreadPoolExecutor(4) as pool:
        for (project,side,v),results in zip(keys,pool.map(check,keys)):
            titles=[(r['stage'],r['name']) for r in results]
            assert titles and titles==same.setdefault((project,v),titles)
            assert set(r['stage'] for r in results)==set(range(1,v+1))
            for r in results:
                rows.append(dict(project=project,side=side,milestone=v,first_required=r['stage'],
                    test=r['name'],passed=int(r['pass']),error=r.get('error','')))
    table('validation.csv',rows)
    passed=sum(r['passed'] for r in rows)
    print(f'Passed {passed}/{len(rows)} case executions on {len(keys)} snapshots.')
    if passed!=len(rows):
        raise ValueError('Incomplete contracts. Inspect validation.csv before modeling.')
    if not frozen.exists():
        frozen.write_text(json.dumps(sources,indent=2)+'\n',encoding='utf8')
    raw=json.loads(subprocess.run(['node','--expose-internals','structure.cjs'],input=json.dumps(files),
        cwd=BASE,capture_output=True,text=True,encoding='utf8',timeout=30,check=True).stdout)
    data=dict(zip(keys,raw.pop('data'),strict=True))
    dump('runtime.json',{**raw,'python':platform.python_version(),'numpy':np.__version__,
        'unique_cases':sum(len(same[c,3]) for c in SPEC),'executions':len(rows),'snapshots':len(keys)})
    snapshots=[]
    changes=[]
    for (project,side,v),s in data.items():
        meta=dict(project=project,side=side,milestone=v)
        snapshots.append({**meta, 'nodes':s['nodes'],'functions':s['functions'],**s['metrics']})
        if v==1:
            continue
        old=data[project,side,v-1]
        shared=sum((Counter(old['shapes'])&Counter(s['shapes'])).values())
        s['delta']={name:s['metrics'][name]-x for name,x in old['metrics'].items()}
        s['delta'].update(retained=shared/old['functions'],unmatched=1-shared/s['functions'])
        changes.append({**meta,'node_change':s['nodes']-old['nodes'],
            'function_change':s['functions']-old['functions'],'same_shape_count':shared,**s['delta']})
    table('snapshots.csv',snapshots)
    table('transitions.csv',changes)
    with ThreadPoolExecutor(4) as pool:
        tests=list(pool.map(lambda key:check(key,True),keys))
    audit=[]
    for (project,side,v),results in zip(keys,tests):
        assert len(results)==v
        for test in results:
            audit.append(dict(project=project,side=side,milestone=v,first_required=test['stage'],
                test=test['name'],passed=int(test['pass']),error=test.get('error','')))
    table('edge_cases.csv',audit)
    failed={r['project'] for r in audit if not r['passed'] and r['side']!='agents'}
    print('Extra probes:',len(audit),'cases,',sum(1-r['passed'] for r in audit),'failures.')
    print('Fresh pairs with a failed extra probe:',sorted(failed))
    return data,[p for p in SPEC if p not in failed]

def features(data, project, side, variant):
    """The exclusive allowlist of features used to fit or score a trajectory."""
    final={'final_'+k:x for k,x in data[project,side,3]['metrics'].items()}
    path={f'd{v-1}{v}_'+k:x for v in [2,3] for k,x in data[project,side,v]['delta'].items()}
    return {'final':final,'changes':path,'combined':{**final,**path}}[variant]

def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x,-500,500)))

def fit(x,y):
    # Optimize average log loss plus 0.5 * ||w||^2. Never penalize the intercept.
    assert np.mean(y)==0.5
    center=x.mean(axis=0)
    scale=x.std(axis=0)
    constant=scale<1e-10
    scale[constant]=1.
    z=np.column_stack([np.ones(len(y)), (x-center)/scale])
    z[:,1:][:,constant]=0.
    w=np.zeros(z.shape[1])
    penalty=np.eye(len(w))
    penalty[0,0]=0
    for _ in range(60):
        p=sigmoid(z@w)
        g=z.T@(p-y)/len(y)+penalty@w
        h=(z.T*(p*(1-p)))@z/len(y)+penalty
        if np.max(np.abs(g))<1e-11:
            break
        w-=np.linalg.solve(h,g)
    else:
        raise ArithmeticError('fit did not converge')
    assert np.isfinite(w).all()
    return {'center':center.tolist(),'scale':scale.tolist(),'intercept':float(w[0]),'weights':w[1:].tolist()}

def predict(model,x):
    return sigmoid((x-model['center'])/model['scale']@model['weights']+model['intercept'])

def cross_validate(x,y,groups):
    out=np.full(len(y),np.nan)
    for g in np.unique(groups):
        test=groups==g
        assert test[::2].tolist()==test[1::2].tolist()
        out[test]=predict(fit(x[~test],y[~test]),x[test])
    assert np.isfinite(out).all()
    return out

def hits(probs,y):
    return int(((probs>=.5)==y).sum())

def model_suite(data,strict):
    import itertools
    predictions=[]
    scores=[]
    artifacts={}
    nulls=[]
    runs=[
            ('fresh','independent',list(SPEC)),
            ('fresh_without_F','independent',list('ABCDE')),
            ('first_pass','agents',list(SPEC))]
    if 2<=len(strict)<len(SPEC):
        runs.append(('extra_checks','independent',strict))
    import breadth
    breadth.summarize(data,runs,table,PAIRS)
    for name,arm,projects in runs:
        units=[(c,s) for c in projects for s in ('reference',arm)]
        y=np.array([int(s==arm) for c,s in units])
        grouping={c:c if arm=='independent' else PAIRS[c] for c in projects}
        groups=np.array([grouping[c] for c,s in units])
        blocks=sorted(set(groups))
        for variant in ['final','changes','combined']:
            vectors=[features(data,c,s,variant) for c,s in units]
            names=list(vectors[0])
            assert all(list(v)==names for v in vectors)
            x=np.array([list(v.values()) for v in vectors],dtype=float)
            assert x.shape==(len(y),dict(final=8,changes=20,combined=28)[variant])
            assert np.isfinite(x).all()
            probs=cross_validate(x,y,groups)
            actual=hits(probs,y)
            for (c,s),g,target,p in zip(units,groups,y,probs):
                predictions.append(dict(run=name,model=variant,project=c,side=s,held_out=g,
                    true_ai=int(target),score_ai=float(p),predicted_ai=int(p>=.5),correct=int((p>=.5)==target)))
            # Enumerate paired label swaps by held-out block; refit in every permutation.
            perm=[]
            for flags in itertools.product([0,1],repeat=len(blocks)):
                toggle=dict(zip(blocks,flags))
                labels=y^np.array([toggle[g] for g in groups])
                n=hits(cross_validate(x,labels,groups),labels)
                perm.append(n)
                nulls.append(dict(run=name,model=variant,flipped_blocks=' '.join(k for k in blocks if toggle[k]),correct=n))
            assert perm[0]==actual
            equal_or_better=sum(n>=actual for n in perm)
            human_hits=int((probs[::2]<.5).sum())
            ai_hits=int((probs[1::2]>=.5).sum())
            assert human_hits+ai_hits==actual
            wins=int((probs[1::2]>probs[::2]).sum())
            scores.append(dict(run=name,model=variant,predictors=len(names),folds=len(blocks),
                correct=actual,total=len(y),accuracy=actual/len(y),human_correct=human_hits,ai_correct=ai_hits,
                pairs_ai_higher=wins,pairs=len(projects),as_good_swaps=equal_or_better,swaps=len(perm),
                permutation_tail=equal_or_better/len(perm)))
            print(f'{name} {variant}: {actual}/{len(y)}, historical {human_hits}, replay {ai_hits}, AI ranked higher {wins}/{len(projects)}, swap tail {equal_or_better}/{len(perm)}')
            if name=='fresh':
                artifacts[variant]={'features':names,**fit(x,y)}
                table('features_'+variant+'.csv',[
                    {'project':c,'side':s,**v} for (c,s),v in zip(units,vectors)])
    table('predictions.csv',predictions)
    table('classification.csv',scores)
    table('label_swaps.csv',nulls)
    dump('models.json',artifacts)

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Use an interpreter with assertions enabled.')
    model_suite(*collect())
