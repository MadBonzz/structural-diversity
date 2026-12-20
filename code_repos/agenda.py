"""Build one candidate per distinct history. Keep failed specifications separate from frozen trials."""
from screen import *

def decisions():
    return {load(f)['repo'].lower():(load(f)['reason'],f.parent) for f in WAVE.glob('contracts/*/*/decision.json')
            if load(f)['status']=='excluded'}

def prior():
    return {r['stages'][0]['repo'].lower():r for p in (PILOT,WAVE)for r in load(p/'references.json').values()}

def union_groups(sets):
    parent={k:k for k in sets}
    def leader(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]]
            x=parent[x]
        return x
    owners={}
    for k,tags in sets.items():
        for tag in tags:
            a,b=leader(k),leader(owners.setdefault(tag,k))
            parent[max(a,b)]=min(a,b)
    return {k:leader(k)for k in sets}

def related(refs):
    # Make group assignments before filtering for model success. Links can be transitive.
    labels={}
    for k,r in refs.items():
        s=r['stages'][-1]
        tags={'owner/'+s['repo'].lower().split('/')[0]}
        for a in s['authors']:
            if len(h.norm(a))>=3:tags.add('name/'+h.norm(a))
        tags.update('mail/'+e for e in s.get('emails',[]) if e)
        labels[k]=tags
    return union_groups(labels)

def legacy_module(entry):
    return dict(repo=entry['repo'],file=entry['file'],stages=[
        dict(**s,authors={entry['author']:1},emails=[entry['email_id']] if entry.get('email_id') else [])
        for s in entry['stages']],legacy=True)

def shortlist():
    previous=prior();denied=decisions()
    old={x['repo'].lower():x for x in load(WAVE/'frozen/agenda.json')}
    retry={k for k,(why,_)in denied.items() if not why.startswith('No cumulative sequence')}
    assert len(retry)==14
    rows={repo.lower():cache(repo,source)for repo,source in load(CACHE/'inputs.json')}
    raw={k:list(r['modules'])for k,r in rows.items()}
    # A few older modules were sampled on a different grid. Retain those alternatives.
    for path in sorted((WAVE/'pool').glob('*.json')):
        for x in load(path):
            k=x['repo'].lower()
            if okay(k,x['file']) and all('<%=' not in s['code'] for s in x['stages']):
                if not any(v['file']==x['file'] for v in raw.get(k,[])):
                    raw.setdefault(k,[]).append(legacy_module(x))
    # Supplement Git lineage with selected commits where the full log isn't available.
    ids={k:set(r['commits']) for k,r in rows.items()}
    for k,r in list(previous.items())+list(old.items()):
        ids.setdefault(k,set()).update(s['commit']for s in r['stages'])
    for k,mods in raw.items():
        ids.setdefault(k,set()).update(s['commit'] for m in mods for s in m['stages'])
    groups=union_groups(ids)
    used={groups[k]:k for k in previous}
    blobs={s['blob']:k for k,r in previous.items()for s in r['stages']}
    out=[];ledger=[]
    for k in sorted(set(raw)|retry,key=lambda k:(k not in retry,k not in old,k)):
        mods=raw.get(k,[])
        candidates=list(mods)
        if k in retry:
            if not any(m['file']==old[k]['file']for m in candidates):
                candidates.append(legacy_module(old[k]))
        elif k in denied:
            # Reconsider a failed sequence only when new snapshots or a new module exist.
            known={s['blob']for s in old[k]['stages']}
            candidates=[m for m in candidates if any(s['blob'] not in known for s in m['stages'])]
        reason=None
        if k in previous:reason='previous reference'
        elif groups[k] in used:reason='shared history with '+used[groups[k]]
        elif not candidates:reason='no new sequence' if k in denied else 'no suitable module'
        elif k=='sindresorhus/got':reason='network timeouts require external services or timing'
        else:
            candidates=[m for m in candidates if not any(s['blob']in blobs for s in m['stages'])]
            if not candidates:reason='shared reference content'
        kind='repair' if k in retry else 'new snapshots' if k in denied else 'new repository'
        if not reason:
            def priority(m):
                return (not (k in retry and m['file']==old[k]['file']),len(m['stages'][-1]['authors'])<2,
                        -len(m['stages']),len(m['file']),m['file'])
            chosen=sorted(candidates,key=priority)[0]
            used[groups[k]]=k
            blobs.update({s['blob']:k for s in chosen['stages']})
            out.append(dict(**chosen,id=key(k),route=kind,old_reason=denied.get(k,('',))[0]))
        ledger.append(dict(repo=k,route=kind,modules=len(mods),decision=reason or 'candidate',
                           file=''if reason else chosen['file'],available_authors=''if reason else len(chosen['stages'][-1]['authors'])))
    assert len(out)==len({groups[x['repo'].lower()]for x in out})==len({x['id'] for x in out})
    return sorted(out,key=lambda m:m['id']),ledger

def build():
    out,ledger=shortlist()
    if (ROOT/'frozen/agenda.json').exists():
        assert load(ROOT/'frozen/agenda.json')==out,'frozen agenda differs'
    h.save(ROOT/'candidates.json',out)
    table(ROOT/'selection.csv',ledger)
    print('Candidates',len(out),Counter(x['route']for x in out))
    print('Multi-contributor modules available',sum(len(m['stages'][-1]['authors'])>1 for m in out))
    print('Exclusion ledger',Counter(x['decision'] for x in ledger))
if __name__=='__main__':build()
