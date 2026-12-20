"""Offline full-pipeline fixtures, run only inside a temporary cohort."""
from pathlib import Path
import sys,shutil,subprocess,tempfile
from unittest.mock import patch

def run():
    import study as s
    import specs,estimate,agenda
    import numpy as np
    from manual_repos import other
    assert s.ROOT.name.startswith('repo_fixture_')
    s.register()
    assert s.writer.ROOT==s.ROOT/'runs' and s.judge.JR==s.ROOT/'ratings' and s.data.OUT==s.ROOT/'results'
    assert s.evidence.BASE==s.ROOT and s.old.validate.BASE==s.PILOT
    assert not s.writer.TASKS
    # Check transitive links and full refits with one independent group per repository.
    groups=agenda.union_groups({'a':{'1'},'b':{'1','2'},'c':{'2'},'d':{'3'}})
    assert groups['a']==groups['c']!=groups['d']
    assert estimate.swaps(25).shape==(2000,25)
    x=np.random.default_rng(50).normal(size=(10,6));x[2,2]=np.nan
    pa,va=estimate.a.predict_cv(x,np.arange(5),True)
    pb,vb=estimate.classify(x,np.arange(5),True)
    assert np.allclose(va,vb) and pa['accuracy']==pb['accuracy'] and pa['p']==pb['p']
    refs,data,dims=estimate.extract(s.PILOT)
    keep=dict(list(estimate.select(refs,data,'groq','pair').items())[:5])
    ids=np.arange(len(keep))
    with patch.object(estimate.a,'groups',return_value=(list(keep),ids)):
        original=estimate.a.breadth(data,keep,'groq',dims,'pair')
    now=estimate.breadth(data,keep,'groq',dims,ids)
    for k in ('historical','model','delta','p','interval'):assert np.allclose(original[k],now[k])
    # Explicitly check correlated swaps against direct enumeration.
    ix=np.array([0,1,0,2,3])
    blocked=estimate.breadth(data,keep,'groq',dims,ix)
    ds=[]
    for flip in estimate.swaps(4):
        dif=[]
        import itertools
        for (i,k),(j,l) in itertools.combinations(enumerate(keep),2):
            tmp=[]
            for r,t in itertools.product(keep[k],keep[l]):
                a,b=data[k,'human',0]['series'],data[k,'groq',r]['series']
                c,d=data[l,'human',0]['series'],data[l,'groq',t]['series']
                if flip[ix[i]]<0:a,b=b,a
                if flip[ix[j]]<0:c,d=d,c
                dist=estimate.a.distance([a,c,b,d],dims)
                if dist is not None:tmp.append(dist[0]-dist[1])
            if tmp:dif.append(np.mean(tmp))
        ds.append(np.mean(dif))
    assert np.isclose(ds[0],blocked['delta']) and np.mean(np.abs(ds)>=abs(ds[0])-1e-10)==blocked['p']
    # Pick three distinct starter tasks. Use one to exercise prospective automated editing.
    items=[r for r in s.load(s.ROOT/'candidates.json') if r['repo'] in ('isaacs/once','component/emitter','juliangruber/balanced-match')]
    assert len(items)==3
    sample=items[-1]
    triple,steps=other.pop(sample['repo'])
    def fake_cli(path,prompt,schema):
        if path.name=='review':
            return dict(standalone=True,chronological=True,blind=True,adequate=True,reason='fixture')
        assert path.parent.name==sample['id']
        if path.name=='pick':return dict(feasible=True,first=triple[0],second=triple[1],third=triple[2],reason='fixture')
        pos=int(path.name[-1])-1
        assert steps[pos][0] not in prompt
        return dict(zip(specs.STEPS,steps[pos]))
    with patch.object(s,'build'),patch.object(s,'configuration'),patch.object(specs,'cli',fake_cli):
        s.prepare(3)
        s.prepare(3)
    assert len(s.writer.TASKS)==3
    s.verify_refs(3)
    # Replacing tests by a later existing case cannot pass both predecessor checks.
    bad=[list(z) for z in steps];bad[1][2]=bad[0][2]
    try:specs.validate_steps(sample,triple,bad)
    except ValueError as e:assert 'predecessor' in str(e)
    else:raise AssertionError('preceding version passed')
    for expr in ["X=()=>1;ok(X())","ok(X(process))","ok(X());while(true){}"]:
        try:specs.static_checks([['Test one public input',expr,'ok(X(2))']]*3)
        except ValueError:pass
        else:raise AssertionError('unsafe test accepted')
    def fake(p,url,body):
        import json
        raw=body['messages'][0]['content']
        inp=json.loads(raw.split('\n')[-1])
        k=next(k for k,t in s.writer.TASKS.items() if inp['requirements_in_order'][0]['requirement']==t['steps'][0][0])
        tasks=s.writer.TASKS[k]['steps']
        v=len(inp['requirements_in_order'])
        assert inp['requirements_in_order']==[dict(requirement=z[0],development_check=z[1])for z in tasks[:v]]
        assert all(z[2]not in raw for z in tasks)
        assert all(z[0]not in raw for z in tasks[v:])
        assert inp['your_current_file']==(None if v==1 else (s.ROOT/'reference'/k/f'{v-1}.js').read_text(encoding='utf8').strip())
        code=(s.ROOT/'reference'/k/f'{v}.js').read_text(encoding='utf8')
        if p=='cohere':return {'message':{'content':[{'text':code}]},'finish_reason':'COMPLETE'},{}
        return {'choices':[{'message':{'content':code},'finish_reason':'stop'}]},{}
    with patch.object(s.writer,'preflight'),patch.object(s.writer.api,'request',side_effect=fake)as api:
        s.generate()
        s.generate()
        assert api.call_count==36
        path=s.writer.ROOT/'uncertain'
        s.writer.write(path/'sent.json',{})
        try:s.writer.obtain('groq',path,'sample')
        except s.writer.UncertainDispatch:pass
        else:raise AssertionError('unresolved dispatch was repeated')
        assert api.call_count==36
    original=s.judge.rating
    def fixture(job,row,config):
        uid,dim,r=job;d=s.judge.location(job)
        prompt=s.panel.message(row,dim)
        s.writer.freeze(d/'schema.json',s.panel.schema(dim))
        s.writer.freeze(d/'request.json',dict(model=s.panel.POLICY['model'],replicate=r+1,prompt=prompt))
        encode=s.writer.encode
        output={q:dict(before=1,after=1,answer='yes'if row['stage']==2 else 'no')for q in s.panel.RUBRIC[dim]}
        events=[dict(type='turn.started'),dict(type='item.completed',item=dict(type='agent_message',text=encode(output))),dict(type='turn.completed',usage={})]
        (d/'try1').mkdir()
        (d/'try1'/'events.jsonl').write_text('\n'.join(encode(e)for e in events),encoding='utf8')
        original(job,row,config)
    with patch.object(s.judge,'rating',fixture),patch.object(s.judge,'capabilities',return_value=([],None)):
        s.judge.run_jobs('Q',4)
    s.summarize()
    s.status()
    out=s.ROOT/'estimates'/s.ROOT.name
    assert (out/'REPORT.md').exists()
    assert all(r['rq5']['judge']['accuracy']==.5 and abs(r['rq4']['delta'])<1e-9
               for r in s.load(out/'inference.json')['estimates'] if r['subset']=='pair')
    print('PASS offline repository replay, admission, swaps, classifier, recovery, auditing and report')

if __name__=='__main__':
    if sys.argv[1:]==['--inside']:run()
    else:
        import json
        src=Path(__file__).parent.resolve()
        with tempfile.TemporaryDirectory(dir=src.parent,prefix='repo_fixture_')as td:
            dest=Path(td)
            for pattern in ('*.py','*.cjs','design.md'):
                for f in src.glob(pattern):shutil.copyfile(f,dest/f.name)
            rows=json.loads((src/'candidates.json').read_text(encoding='utf8'))
            (dest/'candidates.json').write_text(json.dumps([r for r in rows if r['repo'] in
                ('isaacs/once','component/emitter','juliangruber/balanced-match')]),encoding='utf8')
            subprocess.run([sys.executable,'-B','-X','utf8',str(dest/'test_repos.py'),'--inside'],cwd=dest,check=True)
