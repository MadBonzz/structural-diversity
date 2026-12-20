"""Offline checks only. No fake completions enter the study's runs or ratings."""
import unittest, tempfile, inspect, contextlib, io, subprocess
import numpy as np
import run,analysis,calibration,panel,rubric,controls,judge,evidence
from corpus import BASE,load,sha
from validate import check,TASKS
from unittest.mock import patch

class Replay(unittest.TestCase):
    def test_exact_single_replacement(self):
        with tempfile.TemporaryDirectory(dir=BASE)as td,patch.object(run,'ROOT',run.Path(td)),contextlib.redirect_stdout(io.StringIO()):
            where=run.path('groq','CF',1)/'1'/'1'
            text=run.prompt('CF',1,None,None)
            body=run.wire('groq',text)[1]
            sent={'at':run.now(),'payload':sha(run.encode(body))}
            run.write(where/'sent.json',sent)
            run.write(run.ROOT/'approved_replacements.json',{'requests':{'groq/CF-1/1/1':dict(
                provider='groq',dispatch_sha=sha((where/'sent.json').read_bytes()),original=sent,
                max_replacements=1,possible_duplicate_charge=True)}})
            with patch.object(run.api,'request',return_value=({'message':'offline fixture'},{}))as call:
                with self.assertRaises(run.Hold):
                    run.approved_retry('groq',where,{'other':1})
                reply=run.obtain('groq',where,text)
                self.assertTrue(reply['replacement'])
                self.assertEqual(run.obtain('groq',where,text),reply)
                self.assertEqual(load(where/'sent.json'),sent)
                # A crash after sending the replacement must never allow a third dispatch.
                (where/'reply.json').rename(where/'archived_reply.json')
                with self.assertRaises(run.UncertainDispatch):run.obtain('groq',where,text)
                call.assert_called_once()
                self.assertTrue(load(where/'replacement_sent.json')['possible_duplicate_charge'])

    def test_saved_request_audit(self):
        # Transport fixtures from a prior feasibility replay in a temporary directory only.
        for provider in ['cohere','groq']:
            with tempfile.TemporaryDirectory(dir=BASE)as td,patch.object(run,'ROOT',run.Path(td)),contextlib.redirect_stdout(io.StringIO()):
                prior=None
                for v in (1,2,3):
                    code=(panel.LAB/'independent'/'A'/str(v)/'index.js').read_text(encoding='utf8')
                    raw={'message':{'content':[{'text':code}]},'finish_reason':'COMPLETE'} if provider=='cohere' else {
                        'choices':[{'message':{'content':code},'finish_reason':'stop'}]}
                    with patch.object(run.api,'request',return_value=(raw,{})):
                        item=run.stage(provider,'CA',1,v,prior)
                    self.assertEqual(item['outcome'],'pass')
                    prior=item['code']
                self.assertEqual(len(evidence.trace(provider,'CA',1)),3)
                job=run.path(provider,'CA',1)/'2'/'1'
                payload=load(job/'prompt.json')
                payload['messages'][0]['content']+=' unseen extra context'
                run.write(job/'prompt.json',payload)
                with self.assertRaisesRegex(ValueError,'prompt boundary'):
                    evidence.trace(provider,'CA',1,False)

    def test_hold_skips_only_affected_history(self):
        with tempfile.TemporaryDirectory(dir=BASE)as td,patch.object(run,'ROOT',run.Path(td)),contextlib.redirect_stdout(io.StringIO()):
            seen=[]
            def stage(p,k,r,v,prior):
                seen.append((k,v))
                if k=='CA':raise run.UncertainDispatch('no reply')
                return dict(outcome='pass',code='x')
            with patch.object(run,'preflight'),patch.object(run,'stage',side_effect=stage),patch.object(run,'order',return_value=[('CA',1),('CC',1)]):
                self.assertFalse(run.work('cohere','run'))
            self.assertEqual(seen,[('CA',1),('CC',1),('CC',2),('CC',3)])

    def test_judge_https_fallback(self):
        msg=('unexpected status 403 Forbidden: Unknown error, url: '
             'wss://chatgpt.com/backend-api/codex/responses, cf-ray: 0123456789abcdef-ORD')
        warning=dict(type='error',id='x',severity='warning',message='Falling back from WebSockets to HTTPS transport. '+msg)
        events=[dict(type='turn.started'),dict(type='error',message='Reconnecting... 2/5 ('+msg+')'),
                dict(type='item.completed',item=warning),dict(type='item.completed',item=dict(type='agent_message',text='{}')),
                dict(type='turn.completed',usage={})]
        def parse(xs):return judge.parse_rating_events('\n'.join(run.encode(x) for x in xs))
        self.assertEqual(parse(events),('{}',[{}]))
        for change in [dict(severity='error'),dict(message=warning['message']+' extra'),dict(type='command_execution')]:
            with self.assertRaises(judge.rt.WorkerDataError):
                parse(events[:2]+[dict(type='item.completed',item={**warning,**change})]+events[3:])
        for seq in [events[:-1],events+[events[-1]],events[:1]+[dict(type='turn.failed')]+events[1:],
                    events[:1]+[dict(type='error',message='Reconnecting... something else')]+events[1:]]:
            with self.assertRaises(judge.rt.WorkerInfrastructureError):parse(seq)

    def test_judge_sse_reconnect(self):
        start=dict(type='turn.started')
        retry=dict(type='error',message='Reconnecting... 1/5 (stream disconnected before completion: idle timeout waiting for SSE)')
        end=dict(type='turn.completed',usage={'output_tokens':20})
        def answer(text):
            return dict(type='item.completed',item=dict(type='agent_message',phase='final_answer',text=text))
        def parse(*events):return judge.parse_rating_events('\n'.join(run.encode(e) for e in events))
        expected=('{}',[end['usage']])
        self.assertEqual(parse(start,retry,answer('{}'),end),expected)
        self.assertEqual(parse(start,answer('{}'),retry,answer('{}'),end),expected)
        for seq in ((start,retry,end),(start,retry,answer('{}')),
                    (start,retry,answer('{}'),dict(type='turn.failed'),end),
                    (start,answer('{}'),retry,answer('{"other":true}'),end),
                    (start,dict(retry,message=retry['message']+' extra'),answer('{}'),end)):
            with self.assertRaises(judge.rt.WorkerInfrastructureError):parse(*seq)
        with self.assertRaises(judge.rt.WorkerDataError):
            parse(start,retry,dict(type='item.completed',item=dict(type='command_execution')),answer('{}'),end)

    def test_judge_restart(self):
        with tempfile.TemporaryDirectory(dir=BASE)as td:
            path=run.Path(td)
            for n in (1,2):
                attempt=path/f'try{n}';attempt.mkdir()
                (attempt/'stderr.txt').write_text('failed to initialize in-process app-server client')
                (attempt/'events.jsonl').write_text('')
            self.assertEqual(judge.select_attempt(path),path/'try3')
            (path/'try3').mkdir()
            f=path/'try3'/'events.jsonl'
            f.write_text('{"type":"turn.started"}')
            with self.assertRaises(run.Hold):judge.select_attempt(path)
            f.write_text('{"type":"turn.completed"}')
            self.assertEqual(judge.select_attempt(path),path/'try3')

    def test_sources(self):
        run.plan()
        refs=load(BASE/'references.json')
        self.assertEqual(sum(len(x['stages'])for x in refs.values()),84)
        self.assertEqual(len({s['commit']for x in refs.values()for s in x['stages']}),84)
        self.assertEqual(len({x['repo'] for x in [z['stages'][0]for z in refs.values()]}),26)
        for k,p,r,seq in panel.histories('C'):
            if p not in ('independent','agents'):continue
            for i,code in enumerate(seq,1):
                self.assertEqual(set(check(code,k,i).values()),{'pass'})
    def test_visible_boundary(self):
        for k,spec in TASKS.items():
            for v in range(1,len(spec['steps'])+1):
                req=run.prompt(k,v,'own earlier state',None)
                self.assertIn('own earlier state',req)
                self.assertNotIn('github.com/',req)
                self.assertNotIn('/reference/',req)
                for i,(brief,dev,hidden)in enumerate(spec['steps'],1):
                    self.assertEqual(run.encode(brief) in req,i<=v)
                    self.assertEqual(run.encode(dev) in req,i<=v)
                    self.assertNotIn(run.encode(hidden),req)
    def test_provider_and_mask(self):
        self.assertEqual(run.MODELS,{p:run.api.MODELS[p]for p in run.PROVIDERS})
        a='// user-note\nfunction abc(input){return input.privateName+"secret"}'
        b='function renamed(item) { /* x */ return item.otherName + "xyz" }'
        pairs=panel.blind([[a,a],[b,b]])
        self.assertEqual(*pairs)
        self.assertFalse(any(t in str(pairs)for t in ['secret','user-note','privateName']))
        for x in panel.prepare('C').values():
            s=panel.message(x,'state')
            self.assertNotIn('github.com/',s)
            self.assertNotIn(x['key']+'-',s)
    def test_loader_restrictions(self):
        for bad in ["require('fs')","require('net')","require('child_process')","Function('return 1')()"]:
            self.assertEqual(check(bad,'Q01',1,'dev'),{'1D':'load_error'})
        self.assertEqual(check("module.exports=()=>({})",'Q01',1,'dev'),{'1D':'failed'})
    def test_provider_parsers(self):
        a={'choices':[{'message':{'content':'module.exports = 2'},'finish_reason':'stop'}]}
        self.assertEqual(run.parse_answer('groq',a)[1],'saved')
        a['choices'][0]['finish_reason']='length'
        self.assertEqual(run.parse_answer('groq',a)[1],'incomplete')
        b={'message':{'content':[{'text':'const x=1'}]},'finish_reason':'COMPLETE'}
        self.assertEqual(run.parse_answer('cohere',b)[0],'const x=1')
        b['message']['tool_calls']=[{}]
        self.assertEqual(run.parse_answer('cohere',b)[1],'incomplete')
    def test_hold(self):
        with tempfile.TemporaryDirectory(dir=BASE) as td:
            d=run.Path(td)
            run.write(d/'sent.json',{})
            with patch.object(run.api,'request',side_effect=AssertionError('unexpected request')):
                with self.assertRaises(run.Hold):run.obtain('groq',d,'data')
    def test_failures_and_restart(self):
        # Development success followed by a sealed failure must be final.
        with tempfile.TemporaryDirectory(dir=BASE)as td,patch.object(run,'ROOT',run.Path(td)),contextlib.redirect_stdout(io.StringIO()):
            count=[]
            def fake(p,trial,msg):
                count.append(msg)
                text="module.exports=()=>{}" if len(count)==1 else "module.exports={parse:()=>({x:'a b',y:null}),stringify:()=> 'a=x%20z'}"
                return {'raw':{'message':{'content':[{'text':text}]},'finish_reason':'COMPLETE'}}
            row=run.stage('cohere','Q01',1,1,None,fake)
            self.assertEqual(row['outcome'],'sealed_failure')
            self.assertEqual(len(count),2)
            self.assertIn('1D',count[-1])
            self.assertNotIn('1H',count[-1])
            self.assertEqual(row,run.stage('cohere','Q01',1,1,None,fake))
            self.assertEqual(len(count),2)
            self.assertFalse(run.ready('cohere','Q01',1))
            self.assertEqual(run.stage('cohere','Q03',1,1,None,fake)['attempts'],3)
    def test_reliability(self):
        import rubric_calibration_balanced_analysis as text_study
        for v in [[['yes']*3,['no']*3],[['yes','yes','no'],['yes','gap','no'],['yes','gap','invalid']],[['yes']*3]*2]:
            ours=calibration.agreement(v)
            old=text_study.agreement([{i+1:x for i,x in enumerate(seq)if x in ('yes','no')}for seq in v])
            self.assertAlmostEqual(ours['alpha'],old['nominal_alpha'],places=12)
        self.assertTrue(all(a=='invalid'for a in rubric.parse('state',{'before':['a'],'after':['b']},{'S1':dict(answer='yes',before=-1,after=2)}).values()))
    def test_gate(self):
        examples=panel.prepare('C')
        seq={}
        for i,(k,item) in enumerate(examples.items()):
            seq[k]={q:[item['truth'].get(q,'yes' if i%2 else 'no')]*3 for qs in rubric.RUBRIC.values()for q in qs}
        stats=calibration.summarize(examples,seq)
        self.assertTrue(stats['passed'])
        self.assertEqual(len(stats['eligible']),30)
        for k in seq:seq[k]['I1']=['no']*3
        self.assertNotIn('I1',calibration.summarize(examples,seq)['eligible'])
        for k in seq:
            if examples[k]['truth']:seq[k]={q:['gap']*3 for q in seq[k]}
        self.assertFalse(calibration.summarize(examples,seq)['passed'])

class Inference(unittest.TestCase):
    def test_classifier(self):
        idx=np.array([0,0,1,2,3,4,5])
        x=np.repeat(np.random.default_rng(10).normal(size=(7,4)),2,axis=0)
        stats,scores=analysis.predict_cv(x,idx,True)
        self.assertAlmostEqual(stats['accuracy'],.5)
        self.assertEqual(stats['p'],1)
        self.assertTrue(np.allclose(scores,.5))
        y=np.tile([-1.,1.],len(idx))[:,None]
        stats,scores=analysis.predict_cv(y,idx,True)
        self.assertEqual(stats['accuracy'],1.)
        self.assertEqual(stats['swaps'],64)
        self.assertEqual(stats['p'],2/64)
        # Modifying training entries for the held-out developer cannot affect that fold.
        alt=y.copy();alt[:4]*=-100
        _,scores2=analysis.predict_cv(alt,idx,transfer_x=y)
        self.assertTrue(np.allclose(scores[:4],scores2[:4]))
    def test_breadth(self):
        keys=['Q01','Q02','Q03','Q04'];data={}
        for i,k in enumerate(keys):
            for p,r in [('human',0),('cohere',1),('groq',1)]:
                data[k,p,r]=dict(series=np.full((2,2),i%2 if p=='human' else 0.))
        keep=analysis.matched(data,'groq')
        d=analysis.breadth(data,keep,'groq',[np.array([0,1])],'common')
        self.assertEqual(d['swaps'],16)
        self.assertAlmostEqual(d['delta'],4/6)
        self.assertEqual(d['developer_pairs'],6)
        self.assertEqual(d['model'],0)
        del data['Q01','cohere',1]
        self.assertEqual(len(analysis.matched(data,'groq')),3)
        self.assertEqual(len(analysis.matched(data,'groq','pair')),4)
    def test_holm(self):
        p=[{'p':x}for x in [.01,.017,.04,.02]]
        analysis.holm(p)
        self.assertTrue(np.allclose([r['holm_p'] for r in p],[.04,.051,.051,.051]))

if __name__=='__main__':unittest.main(verbosity=2)
