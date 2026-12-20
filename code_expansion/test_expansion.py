"""Isolated no-network integration tests. Test records never enter the actual sample."""
import os,sys,subprocess,shutil,tempfile
from pathlib import Path
SRC=Path(__file__).resolve().parent
def inside():
    import study as s
    import inference as inf
    import numpy as np
    from unittest.mock import patch
    s.register()
    assert s.writer.ROOT.is_relative_to(SRC) and s.evidence.BASE==SRC and s.judge.JR.is_relative_to(SRC)
    assert len(s.writer.TASKS)==0
    assert inf.swaps(9).shape==(512,9) and inf.swaps(55).shape==(2000,55)
    assert (inf.swaps(55)[0]==1).all() and np.array_equal(inf.swaps(55),inf.swaps(55))
    entries=s.candidates()
    assert len(entries)==3
    s.save(s.BASE/'collection_complete.json',{})
    with patch.object(s.judge.rt,'run_process',side_effect=AssertionError('offline test')):
        s.prepare(3)
    s.activate();s.check_references()
    assert len(s.writer.TASKS)==3
    # Fixture replies reproduce each known reference. Only exercises caching, verification,
    # dimension transfer and null inference. Both writers are deliberately identical.
    s.writer.preflight=lambda p:None
    def fake(p,url,body):
        request=s.json.loads(body['messages'][0]['content'].split('\n')[-1])
        brief=request['requirements_in_order'][-1]['requirement']
        k=next(k for k,t in s.writer.TASKS.items() if brief in [i[0]for i in t['steps']])
        step=len(request['requirements_in_order'])
        source=(s.BASE/'reference'/k/f'{step}.js').read_text(encoding='utf8')
        assert request['your_current_file']==(None if step==1 else (s.BASE/'reference'/k/f'{step-1}.js').read_text(encoding='utf8').strip())
        if p=='cohere':return {'message':{'content':[{'text':source}]},'finish_reason':'COMPLETE'},{}
        return {'choices':[{'message':{'content':source},'finish_reason':'stop'}]},{}
    s.writer.api.request=fake
    s.generate()
    s.writer.api.request=lambda *a:(_ for _ in ()).throw(AssertionError('reissued'))
    s.generate()
    assert s.panel.finished('Q')
    s.judge.capabilities=lambda:([],None)
    def fixture(job,row,config):
        uid,dim,r=job
        d=s.judge.location(job)
        prompt=s.panel.message(row,dim)
        s.freeze(d/'schema.json',s.panel.schema(dim))
        s.freeze(d/'request.json',dict(model=s.panel.POLICY['model'],replicate=r+1,prompt=prompt))
        output={q:dict(before=1,after=1,answer='yes' if row['stage']==2 else 'no')for q in s.panel.RUBRIC[dim]}
        events=[dict(type='turn.started'),dict(type='item.completed',item=dict(type='agent_message',text=s.encode(output))),dict(type='turn.completed',usage={})]
        (d/'try1').mkdir()
        (d/'try1'/'events.jsonl').write_text('\n'.join(s.encode(e)for e in events),encoding='utf8')
        original(job,row,config)
    original=s.judge.rating
    s.judge.rating=fixture
    s.full('finish',3)
    results=s.load(s.OUT/'inference.json')
    assert len(results)==8 and (s.BASE/'REPORT.md').is_file()
    assert all(x['projects']==3 for x in results)
    assert all(x['rq5']['judge']['accuracy']==.5 for x in results)
    assert len(s.panel.prepare('Q'))==30
    s.status()
    print('PASS: temporary integration fixture, no real API or CLI jobs')
if __name__=='__main__':
    if sys.argv[1:]==['--inside']:inside()
    else:
        with tempfile.TemporaryDirectory(prefix='expansion_test_',dir=SRC.parent)as tmp:
            root=Path(tmp)
            for name in ['design.md','candidates.txt','study.py','contracts.py','cohort.py','test_expansion.py','inference.py','harvest.py','manual.py']:
                shutil.copyfile(SRC/name,root/name)
            for item in ['curated/nearest-color.json','connector/lukeed__flattie.json','connector/dmnd__dedent.json']:
                dest=root/item
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(SRC/item,dest)
            subprocess.run([sys.executable,'-B','-X','utf8',str(root/'test_expansion.py'),'--inside'],check=True,cwd=root)
