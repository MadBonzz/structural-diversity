"""Descriptive evaluation-only attrition. Never use these columns as classifier inputs."""
from collections import Counter
from corpus import BASE, load, table, save, sha
from run import order, plan, completed, parse_answer, path, PROVIDERS, TASKS

OUT=BASE/'results'

def attempts(p,k,r,v,n):
    prior=None
    for a in range(1,n+1):
        here=path(p,k,r)/str(v)/str(a)
        src,status=parse_answer(p,load(here/'reply.json')['raw'])
        dev=load(here/'dev.json')
        passed=set(dev.values())=={'pass'}
        sealed=load(here/'sealed.json') if passed else {}
        yield dict(provider=p,project=k,replicate=r,stage=v,attempt=a,
                   source_sha=sha(src) if src else '',parse_status=status,
                   same_as_previous=bool(a>1 and src and src==prior),
                   development_pass=passed,load_error='load_error' in dev.values(),
                   concealed_pass=(set(sealed.values())=={'pass'} if passed else ''))
        prior=src

def diagnose():
    histories=[];answers=[];stages=[];summary={};first=[]
    for p in PROVIDERS:
        for k,r in order():
            if not k.startswith('Q'):continue
            rows=completed(p,k,r)
            passed=sum(x['outcome']=='pass' for x in rows)
            n=len(TASKS[k]['steps'])
            terminal=('complete' if passed==n else rows[-1]['outcome'] if passed<len(rows) else 'pending')
            histories.append(dict(provider=p,project=k,replicate=r,planned=n,passed=passed,terminal=terminal,rows=rows))
            for v,row in enumerate(rows,1):
                answers.extend(attempts(p,k,r,v,row['attempts']))
        hs=[h for h in histories if h['provider']==p]
        submitted=[a for a in answers if a['provider']==p]
        repairs=[a for a in submitted if a['attempt']>1]
        totals=Counter(h['terminal'] for h in hs)
        for deps in (False,True):
            sample=[h for h in hs if bool(TASKS[h['project']]['deps'])==deps and h['rows']]
            counts=Counter()
            for h in sample:
                stage=h['rows'][0]
                last=path(p,h['project'],h['replicate'])/'1'/str(stage['attempts'])
                outcome=stage['outcome']
                if outcome=='development_failure' and 'load_error' in load(last/'dev.json').values():
                    outcome='load_error'
                counts[outcome]+=1
            first.append(dict(provider=p,listed_dependencies=deps,first_stage_resolved=len(sample),
                         load_error=counts['load_error'],other_development_failure=counts['development_failure'],
                         concealed_failure=counts['sealed_failure'],accepted=counts['pass'],
                         all_stages_passed=sum(h['terminal']=='complete' for h in sample)))
        summary[p]=dict(planned=len(hs),completed=totals['complete'],development_failure=totals['development_failure'],
            sealed_failure=totals['sealed_failure'],pending=totals['pending'],
            passed_first=sum(h['passed']>=1 for h in hs),accepted=sum(h['passed'] for h in hs),
            replies=len(submitted),repairs=len(repairs),identical_repairs=sum(x['same_as_previous'] for x in repairs),
            load_errors=sum(x['load_error'] for x in submitted),
            unparsed=sum(x['parse_status']!='saved' for x in submitted))
        for rep in (1,2):
            for v in range(1,max(h['planned'] for h in hs)+1):
                planned=[h for h in hs if h['planned']>=v and h['replicate']==rep]
                measured=[h['rows'][v-1] for h in planned if len(h['rows'])>=v]
                by=Counter(x['outcome'] for x in measured)
                stages.append(dict(provider=p,replicate=rep,milestone=v,planned=len(planned),
                        attempted_and_resolved=len(measured),accepted=by['pass'],
                        development_failure=by['development_failure'],sealed_failure=by['sealed_failure'],
                        not_reached=sum(len(h['rows'])<v and h['terminal']!='pending' for h in planned),
                        pending=sum(len(h['rows'])<v and h['terminal']=='pending' for h in planned)))
    if answers:table(OUT/'evaluation_attempts.csv',answers)
    table(OUT/'evaluation_survival.csv',stages)
    table(OUT/'first_milestone.csv',first)
    save(OUT/'evaluation_outcomes.json',summary)
    return summary

if __name__=='__main__':
    plan()
    print(diagnose())
