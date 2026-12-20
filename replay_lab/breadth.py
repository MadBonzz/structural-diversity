"""Collection-level descriptive geometry. Pooled scales here never enter model fitting."""
import itertools
import numpy as np

def summarize(data, runs, table, pairs):
    paths=[]
    summary=[]
    for run,arm,projects in runs:
        # Project, origin, stage, metric. Use all eight snapshot rates, equally weighted.
        cube=np.array([[[list(data[c,s,i]['metrics'].values()) for i in [1,2,3]]
                            for s in ['reference',arm]] for c in projects])
        scale=cube.std(axis=(0,1,2))
        delta=np.diff(cube,axis=2)/np.where(scale>1e-10,scale,1.)
        lengths=np.linalg.norm(delta,axis=3)
        for i,c in enumerate(projects):
            for j,s in enumerate(['reference',arm]):
                paths.append(dict(run=run,project=c,side=s,step12=lengths[i,j,0],
                    step23=lengths[i,j,1],path=lengths[i,j].sum(),
                    mean_retained=np.mean([data[c,s,v]['delta']['retained'] for v in (2,3)])))
        def spread(group):
            return np.mean([np.linalg.norm(a-b) for a,b in itertools.combinations(group,2)])
        # Swaps in pairs or, for the shared-session pass, paired session blocks.
        groups=[pairs[c] if arm=='agents' else c for c in projects]
        blocks=sorted(set(groups))
        a,b=spread(delta[:,0]),spread(delta[:,1])
        diffs=[]
        for flips in itertools.product([0,1],repeat=len(blocks)):
            idx=[flips[blocks.index(g)] for g in groups]
            other=[1-k for k in idx]
            diffs.append(spread(delta[range(len(projects)),idx])-spread(delta[range(len(projects)),other]))
        tail=sum(abs(x)>=abs(a-b)-1e-10 for x in diffs)
        summary.append(dict(run=run,projects=len(projects),human_mean_distance=a,ai_mean_distance=b,
            human_minus_ai=a-b,two_sided_as_extreme=tail,total_swaps=len(diffs),
            human_median_path=np.median(lengths[:,0].sum(axis=1)),ai_median_path=np.median(lengths[:,1].sum(axis=1))))
    table('paths.csv',paths)
    table('breadth.csv',summary)
