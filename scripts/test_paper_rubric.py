import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import paper_rubric_prompts as p
import paper_rubric_run as r
import worker_runtime as rt

class PaperRubricTests(unittest.TestCase):
 def test_union_merges_stable_identity_with_seeded_variants(self):
  from paper_rubric_union import combine
  keys=[(0,'d'),(1,'d'),(2,'d')]
  proposals=[{'features':[{'name':'Text Closure','question':str(i)}]} for i in range(3)]
  a=combine(keys,proposals);b=combine(keys,proposals)
  self.assertEqual(a,b);self.assertEqual(len(a['features']),1);self.assertEqual(a['raw_proposals'],3)
  self.assertEqual(len(a['variants'][0]['variants']),3)

 def test_schema_panel_balances_languages_cohorts_and_authors(self):
  rows=[dict(language=l,cohort=c,author='a'+str(a),work_id=l+c+str(a)+str(w)) for l in ['English','French','Chinese'] for c in ['blog','literary'] for a in range(6) for w in range(5)]
  a=r.schema_sample(rows);b=r.schema_sample(list(reversed(rows)))
  self.assertEqual([x['work_id'] for x in a],[x['work_id'] for x in b]);self.assertEqual(len(a),18)
  self.assertEqual(len({(x['language'],x['cohort'],x['author']) for x in a}),18)
  self.assertTrue(all(sum(x['language']==l and x['cohort']==c for x in a)==3 for l in ['English','French','Chinese'] for c in ['blog','literary']))
 def test_unknown_template_quote_rejected(self):
  payload={'text':'Original source.','schema':[{'id':'x','fields':[{'id':'f'}]}]}
  out={'dimensions':[{'id':'x','fields':[{'id':'f','description':'d','evidence':['invented'],'not_applicable':False}]}],'source_limitations':[]}
  with self.assertRaises(rt.WorkerDataError):p.validate('paper_template',out,payload)
  out['dimensions'][0]['fields'][0]['evidence']=['Original source.'];p.validate('paper_template',out,payload)
 def test_quality_votes_cannot_contradict_criteria(self):
  review=dict(feature_id='f',exhaustive_resolvable_values=True,text_only=False,self_explanatory=True,single_construct=True,decision='retain',reason='r')
  with self.assertRaises(rt.WorkerDataError):p.validate('paper_quality',{'reviews':[review]},{'features':[{'id':'f'}]})
 def test_style_majority_and_ties_preserved(self):
  features=[{'id':'a','schema_dimension':'structure'},{'id':'b','schema_dimension':'style'},{'id':'c','schema_dimension':'structure'}]
  votes=[{'reviews':[{'feature_id':'a','dependence':['high','high','low'][i]},{'feature_id':'b','dependence':'low'},{'feature_id':'c','dependence':['low','medium','high'][i]}]} for i in range(3)]
  out=r.codebook([{'id':'style','style':True},{'id':'structure','style':False}],features,votes)
  self.assertEqual([f['strict_structural_eligible'] for f in out],[False,False,True]);self.assertTrue(out[2]['style_vote_tie'])
 def test_frozen_inputs_reject_changes(self):
  with tempfile.TemporaryDirectory() as td:
   path=Path(td)/'freeze.json';r.freeze(path,{'x':1});r.freeze(path,{'x':1})
   with self.assertRaises(RuntimeError):r.freeze(path,{'x':2})
 def test_reuse_and_independent_votes(self):
  with tempfile.TemporaryDirectory() as td,patch.object(r,'RUN',Path(td)),patch.object(r.Runner,'heartbeat'),patch.object(r.Runner,'report'):
   r.STOP.clear();runner=r.Runner(2)
   out={'reviews':[{'feature_id':'f','dependence':'low','reason':'content'}]};payload={'features':[{'id':'f'}]}
   with patch.object(rt,'execute_job',return_value=out) as call:
    runner.job('paper_style_0',payload,p.STYLE);runner.job('paper_style_0',payload,p.STYLE);runner.job('paper_style_1',payload,p.STYLE)
    self.assertEqual(call.call_count,2)
   runner.finished.set();runner.thread.join()
 def test_incomplete_stage_never_advances(self):
  with tempfile.TemporaryDirectory() as td,patch.object(r,'RUN',Path(td)),patch.object(r.Runner,'heartbeat'),patch.object(r.Runner,'report'):
   r.STOP.clear();runner=r.Runner(2);out={'reviews':[{'feature_id':'f','dependence':'low','reason':'content'}]}
   def job(stage,*args):
    if stage=='paper_style_0':raise rt.WorkerDataError('bad evidence')
    return out
   with patch.object(runner,'job',side_effect=job):
    with self.assertRaises(r.StageIncomplete):runner.batch('test',[('paper_style_'+str(i),{'features':[{'id':'f'}]},p.STYLE) for i in range(2)])
   runner.finished.set();runner.thread.join()

if __name__=='__main__':unittest.main()
