"""Secondary criterion audit. Never choose features or models using these labels."""
from data import *
from calibration import verified_panel,records

def benchmark(prefix='Q',rated=False):
    seq=list(histories(prefix))
    raw=subprocess.run(['node','--expose-internals',str(BASE/'oracle.cjs')],text=True,
                    encoding='utf8',input=encode([x[3]for x in seq]),capture_output=True,check=True)
    counts=json.loads(raw.stdout)
    labels={}
    if rated:
        panel=verified_panel(prefix)
        scores=records(panel,prefix)
        labels={(r['key'],r['source'],r['replicate'],r['stage']):scores[uid]for uid,r in panel.items()if not r['truth']}
    out=[]
    for (k,p,r,_),states in zip(seq,counts,strict=True):
        for v,(a,b) in enumerate(zip(states,states[1:]),2):
            for f in a:
                if a[f] and b[f]:continue # the identity of sites would need manual review
                expected='yes' if b[f] else 'no'
                answers=labels.get((k,p,r,v),{}).get(f,[])
                out.append(dict(key=k,source=p,replicate=r,stage=v,feature=f,prior=a[f],
                    current=b[f],expected=expected,answer=answers[0] if answers else '',
                    correct=int(answers[0]==expected)if answers else ''))
    table(OUT/(prefix+'_criteria.csv'),out)
    for f in sorted(set(x['feature']for x in out)):
        rows=[x for x in out if x['feature']==f]
        print(prefix,f,len(rows),'checkable,',sum(x['expected']=='yes' for x in rows),'positive,',
              sum(x['correct']==1 for x in rows),'correct of',sum(x['answer']!=''for x in rows),'rated')
if __name__=='__main__':
    for prefix in 'CQ':
        benchmark(prefix,(JR/('transfer.json'if prefix=='Q'else'calibration.json')).exists())
