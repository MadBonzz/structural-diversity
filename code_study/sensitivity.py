"""Exploratory single-writer diagnostics, separate from the fixed primary analysis.

This module never generates, scores or changes the retained criteria. It needs the
completed primary output. It asks whether the single-writer summary changes with
replicate, implementation size, developer composition or dimension.
"""
import csv
import numpy as np
import analysis as a
from data import OUT, JR, RUBRIC, PROVIDERS, annotate, syntax_data, load, table, save
from calibration import audit, verified_panel, records, transfer

def filters(data,keep,p):
    yield 'all passing',keep
    for r in (1,2):
        yield f'replicate {r}',{k:[r] for k,rr in keep.items() if r in rr}
    sizes={k:[r for r in rr if np.all(np.abs(np.log(data[k,p,r]['nodes']/data[k,'human',0]['nodes']))<=np.log(1.5))] for k,rr in keep.items()}
    yield 'size ratio at most 1.5 throughout',{k:rr for k,rr in sizes.items() if rr}
    yield 'both replicates passed',{k:rr for k,rr in keep.items() if len(rr)==2}

def conditions(data,dims,results):
    out=[];influence=[];by_dim=[]
    for p in PROVIDERS:
        keep=a.matched(data,p,'pair')
        if not keep:continue
        for name,sub in filters(data,keep,p):
            groups,idx=a.groups(sub)
            row=dict(provider=p,subset=name,histories=sum(map(len,sub.values())),projects=len(sub),developers=len(groups),
                     human=None,model=None,delta=None,judge=None,paired_ranking=None,syntax_change=None,final=None,size=None,
                     exploratory_swap_p=None,assignments=None)
            out.append(row)
            if len(groups)<2:continue
            dist=a.breadth(data,sub,p,dims,'pair')
            if 'delta' in dist:row.update(human=dist['historical'],model=dist['model'],delta=dist['delta'])
            for key,field in [('judge','judge'),('changes','syntax_change'),('size','size'),('final','final')]:
                permute=(name=='all passing' and key=='judge')
                stat,_=a.predict_cv(a.matrix(data,sub,p,key),idx,permutation=permute)
                if permute:row.update(exploratory_swap_p=stat['p'],assignments=stat['swaps'])
                row[field]=stat['accuracy']
                if key=='judge':row['paired_ranking']=stat['paired_ranking']
            if name=='all passing':
                full=next(r for r in results if r['provider']==p and r['subset']=='pair')
                assert full['included']==sub
                assert np.isclose(row['judge'],full['rq5']['judge']['accuracy'])
                if 'delta' in dist:assert np.isclose(row['delta'],full['rq4']['delta'])
        groups,idx=a.groups(keep)
        if len(groups)<3:continue
        for i,g in enumerate(groups):
            sub={k:keep[k] for k,j in zip(keep,idx) if j!=i}
            _,remaining=a.groups(sub)
            dist=a.breadth(data,sub,p,dims,'pair')
            stat,_=a.predict_cv(a.matrix(data,sub,p,'judge'),remaining)
            influence.append(dict(provider=p,omitted=str(g),projects=len(sub),developers=len(groups)-1,
                                delta=dist.get('delta'),judge=stat['accuracy']))
        rating_order=load(OUT/'rating_order.json')
        for dim in dims:
            name=next(n for n,fields in RUBRIC.items() if rating_order[dim[0]] in fields)
            dist=a.breadth(data,keep,p,[dim],'pair')
            by_dim.append(dict(provider=p,dimension=name,criteria=' '.join(rating_order[i] for i in dim),
                               human=dist.get('historical'),model=dist.get('model'),delta=dist.get('delta')))
    if out:table(OUT/'secondary_checks.csv',out)
    if influence:table(OUT/'secondary_influence.csv',influence)
    if by_dim:table(OUT/'secondary_dimensions.csv',by_dim)
    return out,influence,by_dim

def validity():
    out=[]
    for prefix in ('C','Q'):
        with (OUT/(prefix+'_criteria.csv')).open(encoding='utf8') as f:rows=list(csv.DictReader(f))
        if not rows or not all(row['answer'] for row in rows):raise ValueError('Run oracle.py first')
        for feature in sorted({r['feature'] for r in rows}):
            checks=[r for r in rows if r['feature']==feature]
            first=dict(panel=prefix,feature=feature,retained=feature in load(OUT/'rating_order.json'))
            for kind in ['yes','no']:
                s=[r for r in checks if r['expected']==kind]
                first[kind+'_correct']=sum(r['answer']==kind for r in s)
                first[kind+'_total']=len(s)
            out.append(first)
    table(OUT/'observable_checks.csv',out)
    return out

def display(result,t):
    def percent(x):return '–' if x is None else f'{x:.1%}'
    def number(x):return '–' if x is None else f'{x:.3f}'
    excluded=[row for row in t['detail'] if row['reasons']]
    lines=['# Secondary checks of the matched histories','',
        'The two writers had no common successes. The comparisons here use only projects completed by the indicated writer. These checks were added after observing functional attrition. They cannot recover the primary comparison.',
        '', '## Reliability on the evaluation projects','',
        f"The judge made three independent passes on {t['scored_items']} changes. Pooled agreement across the original retained criteria was {number(t['all_feature_alpha'])}. The prespecified transfer check {'passed' if t['passed'] else 'failed'}. The original criteria remained fixed."]
    if excluded:
        lines+=['','| Criterion | Agreement α | Dominant answer share | Reasons |','|---|---:|---:|---|']
        for row in excluded:
            lines.append(f"| {row['feature']} | {number(row['alpha'])} | {percent(row['dominant'])} | {row['reasons']} |")
        lines+=['','A missing α can arise when every answer is identical. Consistent answers alone cannot establish that the judge detects a rare change. See the [feature definitions](../rubric.py) and [full transfer audit](../ratings/transfer.csv).']
    lines+=['','## Sensitivity to the matched sample','',
        'Distance is the proportion of structural decisions that differ across projects from different developers, averaged over time and weighted equally across dimensions. Positive differences mean historical projects were more varied. Accuracy is balanced across classes and averaged across held-out developers.',
        '', '| Writer | Condition | Runs | Projects | Developers | Human − model distance | Classifier using judge scores | Syntax change accuracy | Size accuracy |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for x in result['conditions']:
        lines.append(f"| {x['provider']} | {x['subset']} | {x['histories']} | {x['projects']} | {x['developers']} | {number(x['delta'])} | {percent(x['judge'])} | {percent(x['syntax_change'])} | {percent(x['size'])} |")
    lines+=['','Size matching requires the larger implementation to have at most 1.5 times the syntax node count of the smaller implementation at every checkpoint. Each row refits the classifier with that subset. Overlapping subsets are dependent. Small samples make the estimates unstable.']
    for p in PROVIDERS:
        for row in result['conditions']:
            if row['provider']==p and row.get('assignments'):
                lines+=['',f"As an exploratory check, the classifier using judge scores was refit under all {row['assignments']} developer-level label swaps for {p}. The share reaching at least the observed balanced accuracy was {number(row['exploratory_swap_p'])}. This unadjusted check was added after observing the overall accuracy."]
        inf=[x for x in result['leave_one_developer_out'] if x['provider']==p]
        if not inf:continue
        low,high=min(x['judge'] for x in inf),max(x['judge'] for x in inf)
        diff=[x['delta'] for x in inf if x['delta'] is not None]
        if diff:
            lines+=['',f'For {p}, dropping each developer in turn and rerunning the remaining cross-validation gave accuracies of {percent(low)} to {percent(high)}. Distance differences ranged from {number(min(diff))} to {number(max(diff))}. These are influence ranges. See the [omission results](secondary_influence.csv).']
    lines+=['','## Variation by dimension','',
        '| Writer | Dimension | Criteria | Historical | Generated | Difference |','|---|---|---|---:|---:|---:|']
    for x in result['by_dimension']:
        lines.append(f"| {x['provider']} | {x['dimension']} | {x['criteria']} | {number(x['human'])} | {number(x['model'])} | {number(x['delta'])} |")
    lines+=['','## Independent syntax checks','',
        'A syntax tree can establish some additions directly. Each fraction is the number of correct first-pass ratings divided by the checkable cases of that class. Cases with sites before and after the change are omitted because site identity may be ambiguous.',
        '', '| Sample | Construct | Positives correct | Negatives correct |','|---|---|---:|---:|']
    names={'C2':'Loop','E1':'Throw','E2':'Try and catch','K5':'Module import'}
    for x in result['observable_checks']:
        def fraction(k):
            return f"{x[k+'_correct']}/{x[k+'_total']}" if x[k+'_total'] else 'No cases'
        lines.append(f"| {'Calibration' if x['panel']=='C' else 'Evaluation'} | {names[x['feature']]} | {fraction('yes')} | {fraction('no')} |")
    lines+=['','These checks cover four observable criteria. The positive examples are scarce. Human review is still needed to establish whether judgments about intent and structure are valid.',
            '', '[Main study](../REPORT.md) · [Data](secondary_checks.json) · [Failure review](functional_review.md)']
    (OUT/'secondary_checks.md').write_text('\n'.join(lines)+'\n',encoding='utf8')

def run():
    assert (JR/'transfer.json').is_file()
    gate=audit()
    assert gate['passed']
    t=transfer()
    data=syntax_data()
    panel=verified_panel('Q')
    dims=annotate(data,panel,records(panel,'Q'),gate['eligible'])
    checks,influence,dimensional=conditions(data,dims,load(OUT/'inference.json'))
    measures=validity()
    result=dict(scope='Exploratory single-writer checks added after observing functional attrition. No change to eligibility, test outcomes or primary cohort.',
                transfer_passed=t['passed'],conditions=checks,leave_one_developer_out=influence,by_dimension=dimensional,observable_checks=measures)
    save(OUT/'secondary_checks.json',result)
    display(result,t)
    for row in checks:print(row)
    return result

if __name__=='__main__':run()
