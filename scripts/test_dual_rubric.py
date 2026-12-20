"""Offline contract tests: no worker subprocess or API calls."""
import collections
import copy
import json
from pathlib import Path
import tempfile
import unittest
import dual_rubric as dr
import worker_runtime as rt


def corpus():
    rows=[]
    summaries={}
    for language in ('English','French','Chinese'):
        for cohort in ('historical_main','blog_extension'):
            for author in range(15):
                work_id=f'{language}_{cohort}_{author}'
                row={'work_id':work_id,'author':f'{language}_{cohort}_author{author}',
                     'language':language,'cohort':cohort,'text':f'Human {work_id} full text.'}
                rows.append(row)
                summaries[work_id]={'status':'flagged','mirrors':{
                    p:{'mirror':{'text':f'Mirror {p} {work_id} full text.','completion_status':'complete'},
                       'audit':{'verdict':'generation_problem'},'length_ok':False} for p in dr.PROVIDERS}}
    return rows,summaries


class FakeRunner:
    def __init__(self):
        self.calls=[]

    def job(self,stage,payload,prompt,required):
        self.calls.append((stage,copy.deepcopy(payload),prompt))
        family=rt.family(stage)
        dim={'id':'organization','name':'Organization','definition':'Arrangement of information.',
             'scope':'Complete works','style':False}
        if family=='dual_schema':
            return {'dimensions':[{**dim,'supporting_text_ids':[payload['texts'][0]['id']],'cautions':[]}],
                    'coverage_gaps':[]}
        if family=='dual_reconcile':
            return {'dimensions':[dim],'merge_log':['Three equivalent proposals merged.'],'unresolved':[]}
        if family=='dual_template':
            return {'dimensions':[{'id':'organization','description':'Arranged sequentially.',
                    'evidence':[payload['text'][:12]],'not_applicable':False}],'source_limitations':[]}
        if family=='dual_compare':
            return {'differences':[{'dimension':'organization','description':'Three arrangements differ.',
                    'evidence':[{'source':s,'quote':payload['templates'][s]['dimensions'][0]['evidence'][0]}
                                for s in 'ABCD'],'possible_confound':'Check supplied content diagnostics.'}],
                    'commonalities':['All contain a complete text.'],'limitations':[]}
        if family=='dual_features':
            return {'features':[{'dimension':'organization','name':'Explicit return','question':'Does the ending return to an earlier idea?',
                    'type':'binary','options':[{'value':'yes','definition':'An explicit return exists.'},
                    {'value':'no','definition':'No explicit return exists.'}],'applicability':'Complete texts.',
                    'evidence_rule':'Locate the return or ending.','counterexample':'A repeated word alone is insufficient.',
                    'confounds':['Extremely short works.'],'observation_ids':[payload['observations'][0]['id']]}],
                    'coverage_gaps':[]}
        if family=='dual_quality':
            return {'reviews':[{'feature_id':f['id'],'answerable_text_alone':True,'locatable_evidence':True,
                    'self_explanatory':True,'single_construct':True,'formatting_only':False,
                    'decision':'retain','reason':'Observable single construct.'} for f in payload['features']]}
        if family=='dual_dedup':
            return {'clusters':[{'representative_id':payload['features'][0]['id'],
                    'member_ids':[f['id'] for f in payload['features']],'reason':'Identical question, menu and applicability.'}],
                    'unresolved':[]}
        if family=='dual_score':
            return {'scores':[{'feature_id':f['id'],'status':'scored',
                    'values':['yes' if '_0 ' in payload['text'] else 'no'],
                    'evidence':[payload['text'][:12]],'reason':'Exact text evidence.'} for f in payload['features']]}
        raise AssertionError(stage)


class RubricTests(unittest.TestCase):
    def test_namespaced_schemas_leave_legacy_unchanged(self):
        self.assertEqual(rt.SCHEMAS['dual_template'],rt.SCHEMAS['template'])
        self.assertNotIn('dual_compare', ('pair_comparison',))
        self.assertEqual(rt.schema_for('dual_score_4'),rt.SCHEMAS['dual_score'])

    def test_template_exact_original_text_evidence(self):
        payload={'text':'A full text.','schema':[{'id':'d'}]}
        output={'dimensions':[{'id':'d','description':'A structure.','evidence':['invented'],
                             'not_applicable':False}],'source_limitations':[]}
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_template',output,payload)
        output['dimensions'][0]['evidence']=['full text']
        dr.validate('dual_template',output,payload)
        output['dimensions'][0]['id']='wrong'
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_template',output,payload)

    def comparison_fixture(self):
        payload={'schema':[{'id':'d'}],'texts':{s:s+' exact source.' for s in 'ABCD'},
            'templates':{s:{'dimensions':[{'id':'d','evidence':[s+' exact'],'description':'Invented description'}]} for s in 'ABCD'}}
        output={'differences':[{'dimension':'d','description':'Two differ.',
            'evidence':[{'source':'A','quote':'A exact'},{'source':'B','quote':'B exact'}],
            'possible_confound':''}],'commonalities':[],'limitations':[]}
        return payload,output

    def test_comparison_needs_multiple_sources(self):
        payload,output=self.comparison_fixture()
        dr.validate('dual_compare',output,payload)
        output['differences'][0]['evidence']=output['differences'][0]['evidence'][:1]
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_compare',output,payload)

    def test_comparison_evidence_cannot_quote_description(self):
        payload,output=self.comparison_fixture()
        output['differences'][0]['evidence'][0]['quote']='Invented description'
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_compare',output,payload)

    def test_quality_gate_checks_all_flags(self):
        payload={'features':[{'id':'F1'}]}
        review={'feature_id':'F1','answerable_text_alone':True,'locatable_evidence':True,
                'self_explanatory':True,'single_construct':False,'formatting_only':False,
                'decision':'retain','reason':'Claimed pass.'}
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_quality',{'reviews':[review]},payload)
        review['decision']='reject'
        dr.validate('dual_quality',{'reviews':[review]},payload)
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_quality',{'reviews':[review,review]},payload)

    def test_dedup_requires_partition_and_member_representative(self):
        payload={'features':[{'id':'F1'},{'id':'F2'}]}
        output={'clusters':[{'representative_id':'F1','member_ids':['F1','F2'],'reason':'Equivalent'}],'unresolved':[]}
        dr.validate('dual_dedup',output,payload)
        output['clusters'][0]['member_ids']=['F1']
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_dedup',output,payload)
        output['clusters'][0]['member_ids']=['F1','F2']
        output['clusters'][0]['representative_id']='F9'
        with self.assertRaises(rt.WorkerDataError):
            dr.validate('dual_dedup',output,payload)

    def test_score_menu_evidence_and_missingness(self):
        payload={'text':'Observable text.','features':[{'id':'F1','type':'binary','options':[{'value':'yes'},{'value':'no'}]}]}
        score={'feature_id':'F1','status':'scored','values':['yes'],'evidence':['Observable'],'reason':'Observed'}
        dr.validate('dual_score',{'scores':[score]},payload)
        for change in ({'values':['invented']},{'evidence':['fabricated']},
                       {'values':['yes','no']},{'status':'not_applicable'}):
            with self.assertRaises(rt.WorkerDataError):
                dr.validate('dual_score',{'scores':[{**score,**change}]},payload)
        dr.validate('dual_score',{'scores':[{**score,'status':'uncertain','values':[],'evidence':[]}]},payload)

    def test_incomplete_coverage_never_calls_model(self):
        rows,summaries=corpus()
        del summaries[rows[-1]['work_id']]['mirrors']['gemini']
        runner=FakeRunner()
        with tempfile.TemporaryDirectory() as folder:
            result=dr.develop(rows,summaries,runner,folder)
            self.assertEqual(result['status'],'incomplete_coverage')
            self.assertEqual(len(result['missing_authors']),1)
            self.assertEqual(result['expected_authors'],90)
            self.assertFalse(runner.calls)
            self.assertFalse((Path(folder)/'rubric/discovery_panel.json').exists())

    def test_priority_ignores_audit_and_freezes_selection(self):
        rows,summaries=corpus()
        second={**rows[0],'work_id':'second','text':'Second human.'}
        rows.insert(1,second)
        summaries['second']=copy.deepcopy(summaries[rows[0]['work_id']])
        for p in dr.PROVIDERS:
            summaries['second']['mirrors'][p]['audit']['verdict']='pass'
        with tempfile.TemporaryDirectory() as folder:
            selected,coverage=dr.panel(rows,summaries,Path(folder))
            self.assertEqual(selected[0]['work_id'],rows[0]['work_id'])
            self.assertEqual(coverage['available_authors'],90)
            summaries[rows[0]['work_id']]['mirrors']['gemini']['mirror']['text']=''
            _,coverage=dr.panel(rows,summaries,Path(folder))
            self.assertEqual(coverage['status'],'incomplete_coverage')
            self.assertIn(rows[0]['work_id'],coverage['work_ids'])

    def test_frozen_panel_rejects_text_and_order_changes(self):
        rows,summaries=corpus()
        with tempfile.TemporaryDirectory() as folder:
            dr.panel(rows,summaries,Path(folder))
            with self.assertRaises(RuntimeError):
                dr.panel(list(reversed(rows)),summaries,Path(folder))
            summaries[rows[0]['work_id']]['mirrors']['groq']['mirror']['text']+='Changed.'
            with self.assertRaises(RuntimeError):
                dr.panel(rows,summaries,Path(folder))

    def test_full_discovery_and_checkpoint_resume(self):
        rows,summaries=corpus()
        runner=FakeRunner()
        with tempfile.TemporaryDirectory() as folder:
            result=dr.develop(rows,summaries,runner,folder)
            self.assertEqual(result['status'],'candidates_ready')
            self.assertEqual(result['candidate_count'],3)
            self.assertEqual(len(result['features']),1)
            schemas=[c for c in runner.calls if rt.family(c[0])=='dual_schema']
            self.assertEqual(len(schemas),3)
            self.assertTrue(all(len(c[1]['texts'])==18 for c in schemas))
            self.assertTrue(all('Mirror' not in t['text'] for c in schemas for t in c[1]['texts']))
            samples=dr.read(Path(folder)/'rubric/schema_samples.json')['work_ids']
            self.assertEqual(len({i for sample in samples for i in sample}),54)
            compares=[c for c in runner.calls if rt.family(c[0])=='dual_compare']
            self.assertEqual(len(compares),90)
            self.assertTrue(all(set(c[1]['templates'])==set('ABCD') for c in compares))
            # Model names exist in synthetic source prose, but no metadata mapping is supplied.
            self.assertTrue(all('sources' not in c[1] and 'texts' not in c[1] for c in compares))
            initial=len(runner.calls)
            self.assertEqual(dr.develop(rows,summaries,runner,folder),result)
            self.assertEqual(len(runner.calls),initial)

    def test_checkpoint_invalid_output_rejected_without_model(self):
        with tempfile.TemporaryDirectory() as folder:
            runner=FakeRunner()
            payload={'text':'Actual text','schema':[{'id':'organization'}]}
            dr.step(folder,runner,'dual_template',payload,dr.TEMPLATE)
            checkpoint=next((Path(folder)/'steps').glob('*.json'))
            record=dr.read(checkpoint)
            record['output']['dimensions'][0]['evidence']=['fake']
            dr.atomic(checkpoint,record)
            with self.assertRaises(rt.WorkerDataError):
                dr.step(folder,runner,'dual_template',payload,dr.TEMPLATE)
            self.assertEqual(len(runner.calls),1)

    def test_nominal_alpha_known_cases(self):
        self.assertEqual(dr.nominal_alpha([['a','a'],['b','b']])['alpha'],1)
        self.assertAlmostEqual(dr.nominal_alpha([['a','b'],['a','b']])['alpha'],-.5)
        self.assertEqual(dr.nominal_alpha([['a',None,'a'],['b','b',None]])['alpha'],1)
        self.assertIsNone(dr.nominal_alpha([['a','a'],['a','a']])['alpha'])
        self.assertIsNone(dr.nominal_alpha([['a',None],[None,None]])['alpha'])

    def test_full_calibration_balanced_frozen_and_resumable(self):
        rows,summaries=corpus()
        runner=FakeRunner()
        with tempfile.TemporaryDirectory() as folder:
            dr.develop(rows,summaries,runner,folder)
            before=len(runner.calls)
            result=dr.calibrate(rows,summaries,runner,folder)
            self.assertEqual(len(runner.calls)-before,300)
            self.assertEqual(result['status'],'model_repeat_calibrated')
            self.assertFalse(result['human_validated'])
            self.assertEqual(len(result['features']),1)
            self.assertEqual(result['reliability'][0]['alpha'],1)
            manifest=dr.read(Path(folder)/'rubric/calibration_manifest.json')
            counts=collections.Counter(t['source'] for t in manifest['private_text_keys'])
            self.assertEqual(counts,{'human':15,'groq':15,'gemini':15,'cohere':15})
            count=len(runner.calls)
            self.assertEqual(dr.calibrate(rows,summaries,runner,folder),result)
            self.assertEqual(len(runner.calls),count)
            with self.assertRaises(RuntimeError):
                dr.calibrate(rows,summaries,runner,folder,threshold=.7)


if __name__=='__main__':
    import collections
    unittest.main()
