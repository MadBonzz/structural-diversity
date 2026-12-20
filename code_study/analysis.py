"""Developer-block inference, repeated model completions and locked structural predictions."""
from data import *
import itertools
from collections import defaultdict
from calibration import records,verified_panel
import math
BOOT=2000
SEED=502461

def matched(data,provider,subset='common'):
    keep={}
    for k in sorted(TASKS):
        if k[0]!='Q':continue
        reps=[]
        for r in (1,2):
            if subset=='first' and r!=1:continue
            needed=PROVIDERS if subset!='pair' else [provider]
            if not all((k,p,r)in data for p in needed):continue
            if subset=='similar_size':
                if any(np.any(np.abs(np.log(data[k,p,r]['nodes']/data[k,'human',0]['nodes']))>math.log(1.5)) for p in needed):continue
            reps.append(r)
        if reps:keep[k]=reps
    return keep
def groups(keep):
    names=[TASKS[k]['group']for k in keep]
    labels,idx=np.unique(names,return_inverse=True)
    return labels,idx
def signs(n):
    return 1-2*((np.arange(1<<n)[:,None]>>np.arange(n)[None,:])&1)
def draws(n):
    return np.random.default_rng(SEED).integers(0,n,(BOOT,n))
def ci(x):
    if not len(x):return [None,None]
    return np.quantile(x,[.025,.975]).tolist()

def nanavg(x,axis):
    count=np.isfinite(x).sum(axis)
    return np.where(count>0,np.nansum(x,axis)/np.maximum(count,1),np.nan)

def matrix(data,keep,p,field):
    rows=[]
    for k,reps in keep.items():
        rows.extend([data[k,'human',0][field],nanavg(np.stack([data[k,p,r][field]for r in reps]),0)])
    return np.stack(rows)

def weight(idx):
    return 1./np.bincount(idx)[idx]/len(np.unique(idx))
def standardize(train,test,w):
    # Missing entries are mean-imputed inside each training fold only.
    active=np.isfinite(train)
    m=np.nansum(train*w[:,None],0)/np.maximum((active*w[:,None]).sum(0),1e-14)
    centered=np.nan_to_num(train-m)
    scale=np.sqrt((centered**2*w[:,None]).sum(0))
    mask=scale>1e-10
    def apply(x):
        return np.column_stack((np.ones(len(x)),np.nan_to_num((x[:,mask]-m[mask])/scale[mask])))
    return apply(train),apply(test),dict(mean=m.tolist(),sd=scale.tolist(),kept=mask.tolist())
def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x,-450,450)))
def logit(z,y,weights):
    # Logistic loss with mean weights and L2 coefficient 1, unpenalized intercept.
    # Solve all paired label flips in batches with accelerated gradient. Each
    # training group is balanced under every flip. Stop on a gradient check.
    if y.ndim==1:y=y[:,None]
    b=np.zeros((z.shape[1],y.shape[1]))
    ztw=z.T*weights[None,:]
    bound=1+.25*np.linalg.eigvalsh(ztw@z)[-1]
    prev=b.copy()
    for i in range(600):
        v=b+i/(i+3)*(b-prev)
        gradient=ztw@(sigmoid(z@v)-y)
        gradient[1:]+=v[1:]
        if np.max(np.abs(gradient))<2e-8:return v
        prev,b=b,v-gradient/bound
        if i%80==79:prev=b.copy()
    raise ArithmeticError('logit convergence failed')
def developer_mean(values,idx):
    return np.stack([values[idx==i].mean(axis=0)for i in range(max(idx)+1)])
def predict_cv(x,idx,permutation=False,transfer_x=None):
    y=np.tile([0,1],len(idx))
    group=np.repeat(idx,2);n=max(idx)+1
    flips=signs(n) if permutation else np.ones((1,n))
    labels=.5+(y[:,None]-.5)*flips[:,group].T
    scores=np.full_like(labels,np.nan)
    for g in range(n):
        test=group==g;train=~test
        assert not set(group[train])&set(group[test])
        w=weight(group[train])
        z,t,_=standardize(x[train],(x if transfer_x is None else transfer_x)[test],w)
        # Flipping the held-out group alone cannot change training labels.
        for start in range(0,len(flips),128):
            y0=labels[train,start:start+128]
            scores[test,start:start+128]=sigmoid(t@logit(z,y0,w))
    assert np.isfinite(scores).all()
    correct=((scores>=.5)==labels).astype(float)
    acc=developer_mean(correct,group)
    p=scores[:,0]
    ranks=(p[1::2]>p[::2])+.5*(p[1::2]==p[::2])
    stats=dict(accuracy=float(acc[:,0].mean()),
        interval_fixed_oof=ci(acc[:,0][draws(n)].mean(axis=1)),
        human_recall=float(developer_mean(correct[::2,0],idx).mean()),
        model_recall=float(developer_mean(correct[1::2,0],idx).mean()),
        paired_ranking=float(developer_mean(ranks,idx).mean()))
    if permutation:
        perm=acc.mean(axis=0)
        stats.update(swaps=len(perm),p=float(np.mean(perm>=perm[0]-1e-10)))
    return stats,p

def timegrid(a):
    # 2 and 3 equal-duration transitions align exactly on this six-bin grid.
    return a[np.arange(6)*len(a)//6]
def distance(traces,dims):
    stack=np.stack([timegrid(s)for s in traces])
    comparable=np.all(np.isfinite(stack),axis=0)
    av=[]
    for indices in dims:
        mask=comparable[:,indices]
        if not mask.any():return None
        av.append([np.mean((stack[i][:,indices]!=stack[i+1][:,indices])[mask])
                   for i in range(0,len(stack),2)])
    return np.mean(av,axis=0)

def breadth(data,keep,p,dims,subset):
    names,idx=groups(keep)
    n=len(names)
    paired=defaultdict(list);inner=defaultdict(list);missed=0
    keys=list(keep)
    for i,j in itertools.combinations(range(len(keys)),2):
        a,b=keys[i],keys[j];comparisons=[]
        # Both labels use the same time-feature cells even after a label swap.
        for r,s in itertools.product(keep[a],keep[b]):
            panel=[(a,'human',0),(b,'human',0),(a,p,r),(b,p,s)]
            if subset!='pair':
                other='cohere' if p=='groq' else 'groq'
                panel.extend([(a,other,r),(b,other,s)])
            tr=[data[key]['series']for key in panel]
            # HH, MM, HM, MH distances use identical coverage.
            vals=distance([tr[0],tr[1],tr[2],tr[3],tr[0],tr[3],tr[2],tr[1]]+tr[4:],dims)
            if vals is not None:comparisons.append(vals[:4])
        if not comparisons:missed+=1;continue
        if idx[i]==idx[j]:inner[int(idx[i])].append(np.mean(comparisons,0))
        else:paired[idx[i],idx[j]].append(np.mean(comparisons,0))
    if not paired:return {'status':'insufficient paired feature coverage'}
    # Pool both orderings for a given unordered developer pair.
    m=np.zeros((n,n,4));counts=np.zeros((n,n))
    for (i,j),values in paired.items():
        m[i,j]+=np.sum(values,axis=0);m[j,i]+=np.sum(values,axis=0)[[0,1,3,2]]
        counts[i,j]+=len(values);counts[j,i]+=len(values)
    m=m/np.maximum(counts,1)[:,:,None]
    u,v=np.where(np.triu(counts>0,1))
    vals=m[u,v]
    a,b=vals[:,:2].mean(axis=0)
    d=vals[:,0]-vals[:,1]
    permutations=signs(n)
    left,right=permutations[:,u],permutations[:,v]
    full=np.where(left==right,left*d,left*(vals[:,2]-vals[:,3])).mean(axis=1)
    assert np.isclose(full[0],a-b)
    cnt=np.array([np.bincount(x,minlength=n) for x in draws(n)])
    w=cnt[:,u]*cnt[:,v]
    w=w[w.sum(axis=1)>0]
    within=[np.mean(vs,0)[:2]for vs in inner.values()]
    return dict(historical=float(a),model=float(b),delta=float(a-b),interval=ci(w@d/w.sum(axis=1)),
        p=float(np.mean(np.abs(full)>=abs(a-b)-1e-10)),swaps=len(full),developer_pairs=len(vals),
        missing_pairs=missed,within_groups=len(inner),within_means=np.mean(within,0).tolist() if within else None)

def holm(tests):
    prev=0.
    for i,t in enumerate(sorted(tests,key=lambda a:a['p'])):
        prev=max(prev,min(1.,(len(tests)-i)*t['p']))
        t['holm_p']=prev
def analyze(data,dims=None,transfer_passed=False):
    predictions=[];results=[];tests=[];fitted={}
    for provider in PROVIDERS:
        for subset in ['common','pair','first','similar_size']:
            keep=matched(data,provider,subset)
            names,idx=groups(keep)
            rec=dict(provider=provider,subset=subset,projects=len(keep),developers=len(names),
                included=keep,descriptive_only=bool(len(names)<8 or not transfer_passed or subset!='common'))
            results.append(rec)
            if len(names)<2:
                rec['status']='insufficient completed developer groups'
                continue
            if dims:
                rq4=breadth(data,keep,provider,dims,subset)
                rec['rq4']=rq4
                if subset=='common' and 'p'in rq4:tests.append(rq4)
            rec['rq5']={}
            for name in ['size','final','changes']+(['judge'] if dims else []):
                x=matrix(data,keep,provider,name)
                primary=name=='judge' and subset=='common'
                measures,probs=predict_cv(x,idx,primary)
                rec['rq5'][name]=measures
                if primary:tests.append(measures)
                if subset in ('common','pair'):
                    g=np.repeat(idx,2);w=weight(g)
                    z,_,scale=standardize(x,x,w)
                    prefix='pair_' if subset=='pair' else ''
                    fitted[prefix+provider+'_'+name]=dict(**scale,subset=subset,projects=list(keep),
                        coef=logit(z,np.tile([0,1],len(idx)),w)[:,0].tolist())
                def save_scores(tag,pr):
                    for i,k in enumerate(keep):
                        for src,pos in [('human',0),(provider,1)]:
                            predictions.append(dict(key=k,held_out=TASKS[k]['group'],model=provider,
                                subset=subset,features=tag,source=src,score_ai=pr[2*i+pos],correct=int((pr[2*i+pos]>=.5)==pos)))
                save_scores(name,probs)
                if primary:
                    other='cohere' if provider=='groq' else 'groq'
                    train=matrix(data,keep,other,name)
                    transfer,pr=predict_cv(train,idx,False,x)
                    rec['rq5']['trained_on_'+other]=transfer
                    save_scores('trained_on_'+other,pr)
    if len(tests)==4:holm(tests)
    if predictions:table(OUT/'predictions.csv',predictions)
    if fitted:save(OUT/'fitted.json',fitted)
    save(OUT/'inference.json',results)
    return results

if __name__=='__main__':
    plan();overview()
    data=syntax_data()
    dims=None;transfer=False
    if (JR/'transfer.json').exists():
        import calibration
        freeze_codebook()
        gate=calibration.audit()
        assert gate['passed']
        panel=verified_panel('Q')
        ratings=records(panel,'Q')
        transfer=calibration.transfer()['passed']
        dims=annotate(data,panel,ratings,gate['eligible'])
        save(OUT/'rating_order.json',[q for fields in RUBRIC.values() for q in fields if q in gate['eligible']])
    for r in analyze(data,dims,transfer):
        if r['subset']=='common':print(r['provider'],r['projects'],'complete matched projects,',r['developers'],'groups',r.get('status',''))
