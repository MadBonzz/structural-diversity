import json,tempfile,unittest
from pathlib import Path
import rubric_embedding_progress as p

class ProgressTests(unittest.TestCase):
 def test_stopped_worker_never_shows_running(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   (root/'embedding_progress.json').write_text(json.dumps({'phase':'embedding','completed':2,'total':669}))
   (root/'embedding_config.json').write_text(json.dumps({'device':'cuda:0'}))
   status=p.status(root,'stopped_requires_review')
   self.assertEqual(status['phase'],'stopped');self.assertEqual(status['remaining'],667)
   self.assertIn('2/669',' '.join(p.lines(status)))
 def test_timing_gpu_and_failure_visible(self):
  info={'phase':'failed','completed':4,'total':669,'remaining':665,'percent':.6,'device':'cuda:0','last_progress_age_seconds':3,'last_inference_seconds':2,'eta_seconds':1330,'error':'native exit','runtime':{'pid':123,'gpu':{'utilization_percent':20,'memory_used_mib':3200,'memory_total_mib':6141}}}
  output=' '.join(p.lines(info))
  for expected in ('failed','cuda:0','20%','3200/6141','native exit'):self.assertIn(expected,output)

if __name__=='__main__':unittest.main()
