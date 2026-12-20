"""Reconcile the first calibration batch, without authorizing evaluation or changing eligibility."""
from calibration import *
def audit_initial():
    freeze_codebook()
    preview=load(BASE/'calibration_preview.json')
    initial={uid:row for uid,row in preview.items() if row['source']in ('human','agents','independent','control')}
    current=prepare('C')
    assert len(initial)==90 and all(current[uid]==r for uid,r in initial.items())
    jobs=schedule(initial,'C')
    assert len(jobs)==870
    missing=sum(not (location(j)/'result.json').exists() for j in jobs)
    print('Initial rating files',len(jobs)-missing,'of',len(jobs))
    if missing:return
    ratings=records(initial,'C')
    result=summarize(initial,ratings)
    result['status']='descriptive initial batch only, do not authorize evaluation'
    result['would_pass_on_subset']=result.pop('passed')
    result['sources']=dict(Counter(item['source'] for item in initial.values()))
    result['calls']=len(jobs)
    result['deferred_generation_calls']=len(schedule(current,'C'))-len(jobs)
    folder=BASE/'results'
    save(folder/'initial_batch_diagnostic.json',result)
    table(folder/'initial_batch_features.csv',result['detail'])
    print('Provisional initial batch only:',result['all_feature_alpha'],result['retained_alpha'],len(result['eligible']),result['counts'])
    print('Answer counts',Counter(x for item in ratings.values()for seq in item.values()for x in seq))
if __name__=='__main__':audit_initial()
