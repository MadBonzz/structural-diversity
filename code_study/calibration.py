"""Blinded inter-repeat reliability, anchor checks and evaluation transfer."""
from panel import *
from judge import location
from rubric import parse
import itertools
from statistics import mean

def agreement(units):
    """Nominal coincidence alpha. Same pairable-unit weighting as text calibration."""
    margins=Counter(); expected=observed=0.;equal=total=n=0
    for seq in units:
        a=[x for x in seq if x in ('yes','no')]
        if len(a)<2:continue
        counts=Counter(a);m=len(a)
        margins.update(a);n+=m
        observed+=(m*m-sum(x*x for x in counts.values()))/(m-1)
        total+=m*(m-1)//2
        equal+=sum(c*(c-1)//2 for c in counts.values())
    if n>1:expected=(n*n-sum(c*c for c in margins.values()))/(n-1)
    return dict(alpha=1-observed/expected if expected else None,exact=equal/total if total else None,
                n=n,observed=observed,expected=expected)

def records(panel,prefix):
    rows=defaultdict(dict)
    for job in schedule(panel,prefix):
        uid,d,rep=job
        file=location(job)/'result.json'
        if not file.exists():raise Hold('Missing rating '+str(file))
        data=load(file)
        assert (data['id'],data['dimension'],data['replicate'])==(uid,d,rep+1)
        assert data['prompt_sha']==sha(message(panel[uid],d))
        answers=parse(d,panel[uid]['doc'],data['response'])
        assert data['answers']==answers
        for q,answer in answers.items():
            rows[uid].setdefault(q,[]).append(answer)
    return rows

def summarize(panel,rows,selected=None):
    transfer=selected is not None
    natural=[i for i,x in panel.items() if not x['truth'] and (not transfer or int(i[:8],16)/2**32<POLICY['transfer_fraction'])]
    controls=[i for i,x in panel.items()if x['truth']]
    eligible=[];report=[]
    for dim,fields in RUBRIC.items():
        for f in fields:
            if transfer and f not in selected:continue
            seq=[rows[i][f] for i in natural]
            assert all(len(a)==POLICY['repeats']for a in seq)
            metrics=agreement(seq)
            values=Counter(itertools.chain.from_iterable(seq))
            n=sum(values.values())
            valid=values['yes']+values['no']
            dominant=max(values['yes'],values['no'])/valid if valid else 1.
            invalid=values['invalid']/n if n else 1.
            gaps=values['gap']/n if n else 1.
            flags=[]
            if metrics['alpha'] is None or metrics['alpha']<POLICY['alpha']:flags.append('alpha')
            if invalid>POLICY['invalid']:flags.append('invalid')
            if gaps>POLICY['gaps']:flags.append('gap')
            if dominant>POLICY['dominance']:flags.append('degenerate')
            checks={}
            if not transfer:
                for category in ('yes','no'):
                    tests=[a==category for i in controls if panel[i]['truth'].get(f)==category for a in rows[i][f]]
                    checks[category]=mean(tests) if tests else None
                    if len(tests)<6 or mean(tests)<POLICY['anchor']:flags.append('control_'+category)
            if not flags:eligible.append(f)
            report.append(dict(dimension=dim,feature=f,**metrics,invalid=invalid,gaps=gaps,dominant=dominant,
                positive_control=checks.get('yes'),negative_control=checks.get('no'),reasons=' '.join(flags)))
    def pooled(sub):
        exp=sum(row['expected'] for row in sub)
        return 1-sum(row['observed']for row in sub)/exp if exp else None
    support=Counter(r['dimension']for r in report if r['feature']in eligible)
    retained=[r for r in report if r['feature']in eligible]
    alpha=pooled(retained)
    passed=bool(alpha is not None and alpha>=POLICY['alpha'] and
        sum(s>=POLICY['min_eligible'] for s in support.values())>=POLICY['min_domains'])
    if transfer:
        # No new weights or feature choices on evaluation data.
        passed=passed and len(eligible)==len(selected)
    else:
        passed=passed and len(natural)>=36 and len(controls)>=54
    return dict(passed=passed,retained_alpha=alpha,all_feature_alpha=pooled(report),
        scored_items=len(natural),control_items=len(controls),eligible=eligible,counts=dict(support),
        detail=report)

def verified_panel(prefix):
    panel=load(JR/(prefix+'-panel.json'))
    assert panel==prepare(prefix)
    return panel
def audit():
    freeze_codebook()
    panel=verified_panel('C')
    values=records(panel,'C')
    out=summarize(panel,values)
    out['natural_composition']=dict(Counter(p['source']for p in panel.values()if not p['truth']))
    freeze(JR/'calibration.json',out)
    table(JR/'feature_reliability.csv',out['detail'])
    print('Calibration passed:',out['passed'],'eligible:',len(out['eligible']),'alpha:',out['retained_alpha'])
    return out
def transfer():
    gate=load(JR/'calibration.json')
    assert gate['passed']
    panel=verified_panel('Q')
    rows=records(panel,'Q')
    out=summarize(panel,rows,gate['eligible'])
    freeze(JR/'transfer.json',out)
    table(JR/'transfer.csv',out['detail'])
    print('Transfer passed:',out['passed'],'rated twice more:',out['scored_items'])
    return out
