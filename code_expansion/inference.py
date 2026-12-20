"""Held-out developer analyses for the new evaluation set only."""
from cohort import *
import numpy as np
from corpus import table
_original_signs=analysis.signs
def swaps(n):
    n=int(n)
    if n<=12:return _original_signs(n)
    # First row is the observed assignment. Include it in the upper-tail count.
    r=np.random.default_rng(631955+n)
    return np.vstack([np.ones((1,n),dtype=np.int8),r.integers(0,2,(1999,n),dtype=np.int8)*2-1])
def summarize():
    check_plan()
    q=calibration.verified_panel('Q')
    transfer=calibration.transfer()
    gate=check_policy()
    ratings=calibration.records(q,'Q')
    data.attrition()
    d=data.syntax_data()
    dims=data.annotate(d,q,ratings,gate['eligible'])
    save(OUT/'rating_order.json',[k for fields in panel.RUBRIC.values()for k in fields if k in gate['eligible']])
    # The pilot enumerated 2**n label swaps. Use bounded random swaps for larger cohorts.
    analysis.signs=swaps
    runs=analysis.analyze(d,dims,transfer['passed'])
    pairs=[];tests=[]
    for r in runs:
        if r['subset']!='pair':continue
        if r.get('rq5'):
            keep=r['included'];names,idx=analysis.groups(keep)
            x=analysis.matrix(d,keep,r['provider'],'judge')
            stat,_=analysis.predict_cv(x,idx,True)
            assert np.isclose(stat['accuracy'],r['rq5']['judge']['accuracy'])
            r['rq5']['judge']=stat
            tests.append(stat)
            if 'p'in r['rq4']:tests.append(r['rq4'])
        pairs.append(r)
    # Four planned single-writer tests. An unestimable contrast uses a conservative
    # placeholder only inside the multiplicity calculation, never in reported results.
    analysis.holm(tests+[{'p':1.0} for _ in range(4-len(tests))])
    for row in runs:row['descriptive_only']=True  # pilot transfer failed
    save(OUT/'inference.json',runs)
    oracle.benchmark('Q',True)
    verify_ratings.audit_events()
    lines=['# Historical code replay · expansion','','The pilot is excluded from these estimates. One project per developer. All analyses are exploratory because the original judge failed transfer.','',
           f"New projects assessed: {len(writer.TASKS)}. New transfer check passed: {transfer['passed']}.",
           '', '| Writer | Completed histories | Projects | Developers | RQ4 distance difference | RQ5 balanced accuracy |',
           '|---|---:|---:|---:|---:|---:|']
    for r in pairs:
        diff=r.get('rq4',{}).get('delta')
        acc=r.get('rq5',{}).get('judge',{}).get('accuracy')
        lines.append('| '+' | '.join(map(str,[writer.MODELS[r['provider']],sum(map(len,r['included'].values())),r['projects'],r['developers'],
            'Unavailable' if diff is None else f'{diff:.3f}','Unavailable' if acc is None else f'{acc:.1%}']))+' |')
    lines+=['','Positive RQ4 differences mean historical projects were more varied. Each writer is matched only to human projects it completed. The two rows can have different samples. Missing comparisons have no assigned score.',
            '',f"Projects with both writers passing on the same replicate: {next(r['projects']for r in runs if r['subset']=='common')}.",
            '', '[All estimates, uncertainty and inclusion lists](results/inference.json) · [Functional outcomes](results/attrition.csv) · [Reliability](ratings/transfer.csv) · [Plan](design.md)']
    (BASE/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print('\n'.join(lines))
