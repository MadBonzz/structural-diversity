"""Equal repository weights. Keep dependent repositories in the same fold and resampling block."""
import os
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[key]='1'
from agenda import ROOT,PILOT,WAVE,load,related,table,Counter,h,sha
from collections import defaultdict
import csv,itertools,math
import analysis as a
from rubric import RUBRIC
import numpy as np

def swaps(n):
    n=int(n)
    if n<=12:return a.signs(n)
    rng=np.random.default_rng(631955+n)
    return np.vstack([np.ones((1,n),dtype=np.int8),rng.integers(0,2,(1999,n),dtype=np.int8)*2-1])

def weights(idx):
    return np.array([np.bincount(x,minlength=max(idx)+1) for x in a.draws(max(idx)+1)])

def classify(x,idx,permutation=False):
    # No project contributes more than two rows. All transformations fit within the training fold.
    n=max(idx)+1
    group=np.repeat(idx,2)
    flips=swaps(n) if permutation else np.ones((1,n))
    y=.5+(np.tile([0.,1.],len(idx))[:,None]-.5)*flips[:,group].T
    probs=np.full_like(y,np.nan)
    for block in range(n):
        test=group==block;train=~test
        assert not set(group[train])&set(group[test])
        w=np.full(train.sum(),1./train.sum())
        z,t,_=a.standardize(x[train],x[test],w)
        for start in range(0,len(flips),128):
            s=slice(start,start+128)
            probs[test,s]=a.sigmoid(t@a.logit(z,y[train,s],w))
    assert np.isfinite(probs).all()
    correct=((probs>=.5)==y)
    scores=correct.mean(axis=0)
    base=probs[:,0]
    rank=(base[1::2]>base[::2])+.5*(base[1::2]==base[::2])
    w=weights(idx)[:,idx]
    acc=correct[:,0].reshape(-1,2).mean(1)
    result=dict(accuracy=float(scores[0]),human_recall=float(correct[::2,0].mean()),
                model_recall=float(correct[1::2,0].mean()),paired_ranking=float(rank.mean()),
                interval_fixed_predictions=a.ci((w@acc)/w.sum(1)))
    if permutation:result.update(p=float(np.mean(scores>=scores[0]-1e-10)),swaps=len(scores))
    return result,base

def breadth(data,keep,provider,dims,idx):
    keys=list(keep);values=[];missing=0
    for i,j in itertools.combinations(range(len(keys)),2):
        k,l=keys[i],keys[j];pair=[]
        for r,s in itertools.product(keep[k],keep[l]):
            h1,h2,m1,m2=[data[t]['series'] for t in ((k,'human',0),(l,'human',0),(k,provider,r),(l,provider,s))]
            v=a.distance([h1,h2,m1,m2,h1,m2,m1,h2],dims)
            if v is not None:pair.append(v)
        if not pair:missing+=1;continue
        values.append([idx[i],idx[j],*np.mean(pair,axis=0)])
    if not values:return {'status':'insufficient coverage'}
    u,v,hh,mm,hm,mh=np.array(values).T
    u=u.astype(int);v=v.astype(int)
    delta=hh-mm;cross=hm-mh
    # Swap score per pair is ((d+c) * left + (d-c) * right) / 2.
    # Sum coefficients before multiplying to avoid allocations proportional to draws x pairs.
    n=max(idx)+1
    coefs=(np.bincount(u,delta+cross,minlength=n)+np.bincount(v,delta-cross,minlength=n))/(2*len(delta))
    perm=swaps(n)@coefs
    assert np.isclose(perm[0],np.mean(delta))
    boot=[]
    for counts in np.array_split(weights(idx),20):
        w=counts[:,u]*counts[:,v]
        w=w[w.sum(1)>0]
        boot.extend((w@delta)/w.sum(1))
    return dict(historical=float(hh.mean()),model=float(mm.mean()),delta=float(delta.mean()),
                interval=a.ci(boot),valid_bootstrap=len(boot),repository_pairs=len(delta),missing_pairs=missing,
                p=float(np.mean(np.abs(perm)>=abs(perm[0])-1e-10)),swaps=len(perm))

def read_rows(p):
    with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))

def extract(base):
    src=base/'results'
    refs={k:x for k,x in load(base/'references.json').items()if k.startswith('Q')}
    assert len(refs)==len(set(x['stages'][0]['repo'].lower()for x in refs.values()))
    order=load(src/'rating_order.json')
    assert order==load(PILOT/'results/rating_order.json')
    dims=[np.array([i for i,q in enumerate(order) if q in fields])for fields in RUBRIC.values()]
    assert len(dims)==6 and all(len(x) for x in dims)
    examples={(k,'human',0)for k in refs}
    terminal={}
    for row in read_rows(src/'attrition.csv'):
        k,p,r=row['project'],row['provider'],int(row['replicate'])
        if k not in refs:continue
        assert (k,p,r)not in terminal and row['terminal'] in ('complete','development_failure','sealed_failure')
        terminal[k,p,r]=row['terminal']
        if row['terminal']=='complete':
            assert int(row['passed'])==int(row['planned'])==len(refs[k]['stages'])
            examples.add((k,p,r))
    assert set(terminal)==set(itertools.product(refs,('groq','cohere'),(1,2)))
    def files(name):
        rows=defaultdict(dict)
        for row in read_rows(src/name):
            key=(row['project'],row['source'],int(row['replicate']))
            if key not in examples:continue
            i=int(row['stage'])
            assert i not in rows[key]
            rows[key][i]=row
        return rows
    scores=files('transition_ratings.csv')
    states=files('Q_snapshots.csv');diffs=files('Q_transitions.csv')
    data={}
    for t in sorted(examples):
        n=len(refs[t[0]]['stages'])
        assert sorted(states[t])==list(range(1,n+1))
        assert sorted(scores[t])==sorted(diffs[t])==list(range(2,n+1))
        z=np.array([[{'yes':1.,'no':0.,'gap':np.nan,'invalid':np.nan}[scores[t][i][q]] for q in order]for i in range(2,n+1)])
        nodes=np.array([float(states[t][i]['nodes'])for i in range(1,n+1)])
        log=np.log(nodes)
        end=np.array([float(x)for x in list(states[t][n].values())[6:]])
        dif=np.array([[float(x)for x in list(diffs[t][i].values())[6:]]for i in range(2,n+1)])
        assert len(end)==8 and dif.shape==(n-1,10)
        data[t]=dict(series=z,judge=np.r_[a.nanavg(z,0),z[-1]-z[0]],nodes=nodes,
                     size=np.r_[log[0],log[-1],log[-1]-log[0]],final=end,changes=np.r_[dif.mean(0),dif[-1]-dif[0]])
    return refs,data,dims

def select(refs,data,p,subset):
    out={}
    for k in sorted(refs):
        reps=[]
        for r in [1,2]:
            if (k,p,r)not in data:continue
            if subset=='first' and r!=1:continue
            if subset=='common' and not all((k,q,r)in data for q in ('groq','cohere')):continue
            if subset=='similar_size' and np.any(np.abs(np.log(data[k,p,r]['nodes']/data[k,'human',0]['nodes']))>math.log(1.5)):continue
            if subset=='multi' and len(refs[k]['stages'][-1]['authors'])<2:continue
            reps.append(r)
        if reps:out[k]=reps
    return out

def analyze(base,dest):
    refs,data,dims=extract(base)
    groups=related(refs)
    predictions=[];results=[];tests=[]
    manifest=[dict(project=k,repo=r['stages'][0]['repo'],block=groups[k],contributors=len(r['stages'][-1]['authors']),
                   groq=sum((k,'groq',i)in data for i in (1,2)),cohere=sum((k,'cohere',i)in data for i in (1,2)))
              for k,r in refs.items()]
    dest.mkdir(exist_ok=True,parents=True)
    table(dest/'repositories.csv',manifest)
    for p in ('groq','cohere'):
        for subset in ('pair','first','common','similar_size','multi'):
            keep=select(refs,data,p,subset)
            labels,idx=np.unique([groups[k] for k in keep],return_inverse=True)
            row=dict(provider=p,subset=subset,included=keep,repos=len(keep),blocks=len(labels),
                     complete_runs=sum(map(len,keep.values())))
            results.append(row)
            if len(labels)<2:
                row['status']='fewer than two independent blocks'
                continue
            row['rq4']=breadth(data,keep,p,dims,idx)
            row['rq5']={}
            for name in ['judge','size','final','changes']:
                x=a.matrix(data,keep,p,name)
                stat,probs=classify(x,idx,subset=='pair' and name=='judge')
                row['rq5'][name]=stat
                for i,k in enumerate(keep):
                    predictions.append(dict(project=k,held_out=groups[k],provider=p,subset=subset,features=name,
                        human_probability_ai=probs[i*2],replay_probability_ai=probs[i*2+1]))
            if subset=='pair':
                tests.extend(x for x in [row['rq4'],row['rq5']['judge']] if 'p'in x)
                print(p,len(keep),'matched repositories in',len(labels),'blocks',flush=True)
    a.holm(tests+[{'p':1.} for _ in range(4-len(tests))])
    if predictions:table(dest/'predictions.csv',predictions)
    transfer=load(base/'ratings/transfer.json')
    inputs=['references.json','ratings/transfer.json']+['results/'+f for f in ['rating_order.json','transition_ratings.csv','Q_snapshots.csv','Q_transitions.csv','attrition.csv']]
    h.save(dest/'inference.json',dict(wave=base.name,source_hashes={p:sha((base/p).read_bytes())for p in inputs},
                                    passed_transfer=transfer['passed'],estimates=results))
    lines=['# Repository-level replay results','',
           f"Exploratory analysis of {len(refs)} evaluation repositories from `{base.name}`. Each measured history follows one module. Calibration cases are excluded. The original transfer check failed. This cohort’s transfer check {'passed' if transfer['passed'] else 'failed'}.",
           '', 'Each repository contributes one pair per writer that completed at least one run. The model’s completed repeats are averaged. Repositories linked by owner or recorded contributor remain together during training, testing, bootstrap draws and label swaps.',
           '', '| Writer | Matched repos | Blocks | Completed runs | Human distance | Replay distance | RQ4 difference (95% interval) | RQ5 balanced accuracy (95% interval) |',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in results:
        if r['subset']!='pair':continue
        d=r.get('rq4',{});c=r.get('rq5',{}).get('judge',{})
        def stat(x,v,interval):
            if v not in x:return 'Unavailable'
            lo,hi=x[interval]
            return f'{x[v]:.1%} ({lo:.1%} to {hi:.1%})' if lo is not None else f'{x[v]:.1%}'
        lines.append('| '+' | '.join(map(str,[r['provider'],r['repos'],r['blocks'],r['complete_runs'],
            *([f"{d[k]:.1%}" for k in ('historical','model')]if 'delta'in d else ['—','—']),
            stat(d,'delta','interval'),stat(c,'accuracy','interval_fixed_predictions')]))+' |')
    for r in results:
        if r['subset']!='pair' or 'rq5' not in r:continue
        d=r['rq4'];c=r['rq5']['judge']
        lines+=['',f"### {r['provider']}",'']
        if 'p'in d:lines.append(f"RQ4 used {d['repository_pairs']} repository pairs. Two-sided swap p = {d['p']:.4f}, Holm-adjusted p = {d['holm_p']:.4f}.")
        lines+=['',f"RQ5 paired ranking reached {c['paired_ranking']:.1%}. The one-sided refit swap p was {c['p']:.4f}, Holm-adjusted p = {c['holm_p']:.4f}. Accuracy was {r['rq5']['size']['accuracy']:.1%} using size alone, {r['rq5']['final']['accuracy']:.1%} using final syntax and {r['rq5']['changes']['accuracy']:.1%} using syntax changes."]
    lines+=['', 'Positive distance differences mean more varied human histories. RQ5 intervals resample held-out predictions with the predictions fixed. Uncertainty from retraining is excluded from those intervals. The two writer samples can differ. Missing comparisons are unavailable.','',
            '[Repository and block assignments](repositories.csv) · [All estimates and sensitivity subsets](inference.json)']
    (dest/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    return results

if __name__=='__main__':
    for base in (PILOT,WAVE,ROOT):
        if (base/'ratings/transfer.json').exists()and(base/'results/transition_ratings.csv').exists():
            analyze(base,ROOT/'estimates'/base.name)
        else:print(base.name,'pending completed scores')
