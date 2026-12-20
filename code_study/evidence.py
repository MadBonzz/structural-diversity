"""Audit each completed writer trajectory from original API records, without any network."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import run as runner
from corpus import BASE, load, sha, table
from validate import check, TASKS

def require(condition, key, problem):
    if not condition:
        raise ValueError(f'{key}: {problem}')

def trace(provider,key,repeat,rerun=True):
    base=runner.path(provider,key,repeat)
    verified=[]
    state=None
    for v,row in enumerate(runner.completed(provider,key,repeat),1):
        previous=state
        where=base/str(v)
        identify=f'{provider}/{key}-{repeat}/{v}'
        n=row['attempts']
        require(type(n)==int and 1<=n<=3,identify,'repair count')
        require({int(a.name) for a in where.iterdir() if a.is_dir() and a.name.isdigit()}==set(range(1,n+1)),
                identify,'missing or extra attempts')
        feedback=None
        for a in range(1,n+1):
            job=where/str(a)
            case=identify+f'/{a}'
            # Recreate the request without passing the human file, the other writer, or sealed tests.
            expected=runner.wire(provider,runner.prompt(key,v,state,feedback))[1]
            require(load(job/'prompt.json')==expected,case,'prompt boundary or model settings changed')
            sent=load(job/'sent.json')
            require(sent['payload']==sha(runner.encode(expected)),case,'sent payload hash')
            reply=load(job/'reply.json')
            marker=job/'replacement_sent.json'
            require(bool(reply.get('replacement'))==marker.exists(),case,'replacement ledger')
            if marker.exists():
                authorization=runner.approved_retry(provider,job,expected)
                actual=load(marker)
                require(authorization is not None and all(actual.get(k)==v for k,v in authorization.items()),
                        case,'scope of retry approval')
                require(reply['dispatch_sha']==sha(marker.read_bytes()),case,'retry dispatch hash')
            code,finish=runner.parse_answer(provider,reply['raw'])
            dev=load(job/'dev.json')
            if rerun:
                test=check(code,key,v,'dev') if code else {'response':finish}
                require(test==dev,case,'development checks did not reproduce')
            require(set(dev)==({str(i)+'D' for i in range(1,v+1)}if code else {'response'}),case,'development coverage')
            passed=set(dev.values())=={'pass'}
            require(passed==(job/'sealed.json').is_file(),case,'sealed check timing')
            if passed:
                require(a==n,case,'another response after development success')
                hidden=load(job/'sealed.json')
                require(set(hidden)=={str(i)+'H' for i in range(1,v+1)},case,'sealed coverage')
                if rerun:require(hidden==check(code,key,v,'hidden'),case,'sealed checks did not reproduce')
                result='pass' if set(hidden.values())=={'pass'} else 'sealed_failure'
            else:
                if code:state=code
                feedback={k:value for k,value in dev.items()if value!='pass'}
                result='development_failure'
            verified.append(dict(provider=provider,project=key,replicate=repeat,stage=v,attempt=a,
                prompt_sha=sent['payload'],reply_sha=sha((job/'reply.json').read_bytes()),
                status=result,reran_tests=rerun,possible_duplicate_charge=marker.exists()))
        require(result!='development_failure' or n==3,identify,'development ended before budget')
        require(result==row['outcome'] and row['code']==code,identify,'selected response inconsistent with checks')
        require(row['prior']==sha(previous or ''),identify,'prior implementation mismatch')
        if result!='pass':
            require(not any((base/str(i)).exists() for i in range(v+1,len(TASKS[key]['steps'])+1)),
                    identify,'future requirement released after failure')
        state=code
    return verified

def audit(prefix=None,rerun=True):
    runner.plan()
    selected=[(p,k,r)for p in runner.PROVIDERS for k,r in runner.order() if not prefix or k.startswith(prefix)]
    with ThreadPoolExecutor(4)as pool:
        ledgers=list(pool.map(lambda item:trace(*item,rerun=rerun),selected))
    rows=[row for ledger in ledgers for row in ledger]
    if rows and rerun:
        table(BASE/'results'/('verified_'+(prefix or 'all')+'.csv'),rows)
    print('Verified writer responses:',len(rows),'histories with completed stages:',sum(map(bool,ledgers)),
          'of',len(selected),flush=True)
    return rows

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--prefix',choices=['C','Q'])
    args=parser.parse_args()
    audit(args.prefix)
