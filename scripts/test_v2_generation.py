import tempfile,unittest,threading,copy
from pathlib import Path
from unittest.mock import patch
import v2_generation as v
from worker_runtime import atomic
class V2Tests(unittest.TestCase):
 def row(self):
  return {'work_id':'one','text':'A river flows.','text_sha256':v.digest('A river flows.'),'language':'English','register':'modern English','author':'A','cohort':'historical_main'}
 def brief(self,r):
  b={'source_usable':True,'source_issue':'','brief':'Write about a river','content_requirements':[],'uncertainties':[]}
  return {'fingerprint':v.d.fingerprint(r),'brief':b,'commission':v.d.p.commission(r,b),'audit':{'verdict':'pass'},'provenance':'test'}
 def test_generation_only_and_three_independent_lanes(self):
  with tempfile.TemporaryDirectory() as td:
   r=self.row();qq=v.GenerationQueue(Path(td),[r])
   self.assertEqual(len(qq.all()),4)
   atomic(Path(td)/'works/one/brief.json',self.brief(r));qq.reconcile()
   qq.block('groq','test rate/auth outage');qq.db.commit()
   self.assertEqual(len(qq.ready('gemini')),1);self.assertEqual(len(qq.ready('cohere')),1)
   qq.block('sol','test exhausted allowance');qq.db.commit()
   self.assertEqual(len(qq.ready('gemini')),1);self.assertEqual(len(qq.ready('cohere')),1);qq.close()
 def test_unpassed_brief_does_not_generate(self):
  with tempfile.TemporaryDirectory() as td:
   r=self.row();qq=v.GenerationQueue(Path(td),[r]);b=self.brief(r);b['audit']['verdict']='revise'
   atomic(Path(td)/'works/one/brief.json',b);qq.reconcile()
   for lane in v.api.MODELS:self.assertEqual(qq.ready(lane),[])
   qq.close()
 def test_changed_source_and_conditions_rejected_for_reuse(self):
  r=self.row();b=self.brief(r);s={'source_hash':r['text_sha256'],'fingerprint':b['fingerprint']}
  self.assertTrue(v.eligible_reuse(r,r,b,s))
  old={**r,'text':'Other text.'};self.assertFalse(v.eligible_reuse(r,old,b,s))
  b=copy.deepcopy(b);b['commission']['writing_conditions']['target_language']='French'
  self.assertFalse(v.eligible_reuse(r,r,b,s))
 def test_model_change_invalidates_new_run_fingerprint(self):
  r=self.row();before=v.fingerprint(r)
  with patch.dict(v.api.MODELS,{'cohere':'different-model'}):self.assertNotEqual(v.fingerprint(r),before)
 def test_frozen_sample_author_and_language_coverage(self):
  rows=v.selected_rows()
  from collections import Counter
  self.assertEqual(Counter(r['language'] for r in rows),{'English':150,'French':150,'Chinese':150})
  self.assertEqual(set(Counter((r['language'],r['author']) for r in rows).values()),{5})
if __name__=='__main__':unittest.main()
