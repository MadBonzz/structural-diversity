"""Assemble accepted trajectories and audit loss. No tested code is loaded by the parser."""
from panel import *
import numpy as np
OUT=BASE/'results'

def attrition():
    counts=[];steps=[]
    for p in PROVIDERS:
        for k,r in order():
            n=len(TASKS[k]['steps'])
            rows=completed(p,k,r)
            passed=sum(a['outcome']=='pass' for a in rows)
            terminal=rows[-1]['outcome'] if rows and rows[-1]['outcome']!='pass' else ('complete' if passed==n else 'pending')
            counts.append(dict(project=k,group=TASKS[k]['group'],provider=p,replicate=r,
                planned=n,passed=passed,terminal=terminal,replies=sum(a['attempts']for a in rows)))
            for v in range(1,n+1):
                a=rows[v-1] if v<=len(rows) else {}
                steps.append(dict(project=k,provider=p,replicate=r,stage=v,
                    outcome=a.get('outcome','pending' if terminal=='pending' else 'not_reached'),attempts=a.get('attempts',0)))
    table(OUT/'attrition.csv',counts)
    table(OUT/'stages.csv',steps)
    return counts

def syntax_data(prefix='Q'):
    keys=[];inputs=[];states=[]
    for k,p,r,srcs in histories(prefix):
        for i,s in enumerate(srcs,1):
            inputs.append([s]);keys.append((k,p,r,i))
    cmd=['node','--expose-internals',str(BASE/'syntax.cjs')]
    proc=subprocess.run(cmd,input=encode(inputs),encoding='utf8',capture_output=True,timeout=120)
    if proc.returncode:raise ValueError('AST extraction failed '+proc.stderr[:300])
    data=json.loads(proc.stdout)['data']
    state={};summary={};transition=[]
    for (k,p,r,i),x in zip(keys,data,strict=True):
        meta=dict(project=k,source=p,replicate=r,stage=i)
        states.append(dict(**meta,nodes=x['nodes'],functions=x['functions'],**x['metrics']))
        key=(k,p,r)
        a=state.setdefault(key,[])
        if a:
            prev=a[-1]
            keep=sum((Counter(x['shapes'])&Counter(prev['shapes'])).values())
            x['delta']={f:z-prev['metrics'][f] for f,z in x['metrics'].items()}
            x['delta'].update(retained=keep/prev['functions'],unmatched=1-keep/x['functions'])
            transition.append(dict(**meta,nodes_diff=x['nodes']-prev['nodes'],functions_diff=x['functions']-prev['functions'],**x['delta']))
        a.append(x)
        if len(a)==len(TASKS[k]['steps']):
            deltas=np.array([list(z['delta'].values()) for z in a[1:]])
            size=np.log([z['nodes'] for z in a])
            summary[key]=dict(final=np.array(list(x['metrics'].values())),
                 changes=np.r_[deltas.mean(axis=0),deltas[-1]-deltas[0]],
                 size=np.array([size[0],size[-1],size[-1]-size[0]]),nodes=np.exp(size))
    table(OUT/(prefix+'_snapshots.csv'),states)
    table(OUT/(prefix+'_transitions.csv'),transition)
    return summary

def overview():
    attrition()
    syntax_data('C')
    summary=syntax_data('Q')
    refs=load(BASE/'references.json')
    manifest=[]
    for k,row in refs.items():
        for i,x in enumerate(row['stages'],1):
            manifest.append(dict(key=k,split='evaluation' if k[0]=='Q' else 'calibration',
                project=x['repo'],group=row['group'],git_author=next(iter(x['authors'])),
                stage=i,commit=x['commit'],date=x['date'][:10],url=x['url'],file=str(x['file']),
                requirement=TASKS[k]['steps'][i-1][0],passed=len(x['core']),
                prior_failures=sum(v=='failed' for v in x['before'].values())))
    table(OUT/'milestones.csv',manifest)
    h=[s['nodes']for (k,p,r),s in summary.items()if p=='human']
    snapshots=list(csv.DictReader((OUT/'Q_snapshots.csv').open()))
    edges=list(csv.DictReader((OUT/'Q_transitions.csv').open()))
    edges=[x for x in edges if x['source']=='human']
    human=dict(projects=len(h),authors=len({row['group'] for row in manifest if row['split']=='evaluation'}),
               transitions=len(edges),first_nodes=float(np.median([round(a[0])for a in h])),
               last_nodes=float(np.median([round(a[-1])for a in h])),
               median_shape_retention=float(np.median([float(x['retained']) for x in edges])),
               functions_increased=sum(int(x['functions_diff'])>0 for x in edges),
               functions_constant=sum(int(x['functions_diff'])==0 for x in edges),
               functions_decreased=sum(int(x['functions_diff'])<0 for x in edges))
    save(OUT/'historical.json',human)
    print(human)

def annotate(summary,panel,ratings,eligible):
    feature_order=[q for qs in RUBRIC.values() for q in qs if q in eligible]
    result=defaultdict(dict);rows=[]
    for uid,meta in panel.items():
        k,p,r,i=[meta[f]for f in ['key','source','replicate','stage']]
        values={q:ratings[uid][q][0] for q in feature_order}
        rows.append(dict(project=k,source=p,replicate=r,stage=i,**values))
        result[k,p,r][i]=[dict(yes=1.,no=0.).get(v,np.nan) for v in values.values()]
    table(OUT/'transition_ratings.csv',rows)
    for key,obj in summary.items():
        z=np.array([result[key][i]for i in range(2,len(obj['nodes'])+1)])
        count=np.isfinite(z).sum(axis=0)
        avg=np.nansum(z,axis=0)/np.maximum(count,1)
        avg[count==0]=np.nan
        obj['judge']=np.r_[avg,z[-1]-z[0]]
        obj['series']=z
    return [np.array([j for j,q in enumerate(feature_order)if q in fields])
            for fields in RUBRIC.values()if any(q in fields for q in feature_order)]

if __name__=='__main__':
    plan()
    overview()
