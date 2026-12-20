import collections,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import paper_rubric_author90 as a
import paper_rubric_run as r
import paper_rubric_prompts as p
import worker_runtime as rt

class AuthorPanelTests(unittest.TestCase):
 def test_selection_uses_order_not_completion(self):
  groups=[{'id':str(i),'members':{'A':str(i)}} for i in range(5)]
  private={str(i):{'language':'English','author':author,'completed':i>2} for i,author in enumerate(['a','b','a','b','c'])}
  self.assertEqual([g['id'] for g in a.first_per_author(groups,private)],['0','1','4'])
  for x in private.values():x['completed']=not x['completed']
  self.assertEqual([g['id'] for g in a.first_per_author(groups,private)],['0','1','4'])
 def test_real_manifest_balanced_and_interleaved(self):
  m,docs=a.prepare();private={x['id']:x for x in r.read(a.RUN/'private_source_keys.json')}
  langs=[private[next(iter(g['members'].values()))]['language'] for g in m['groups']]
  self.assertEqual(langs,list(a.LANGUAGES)*30)
  self.assertEqual(len({(x['language'],x['author']) for x in private.values()}),90)
  self.assertEqual(len(docs),269)
  ledger=r.read(a.RUN/'reuse_ledger.json')
  self.assertEqual(len(ledger['pending_at_freeze']),208)
  self.assertEqual(len(ledger['preserved_completed_templates_outside_panel']),15)
 def test_all_reused_templates_validate_without_inference(self):
  docs={d['id']:d for d in r.read(a.RUN/'input_documents.json')};dims=r.read(a.OLD/'discovered_schema.json')['dimensions']
  ledger=r.read(a.RUN/'reuse_ledger.json')
  with tempfile.TemporaryDirectory() as td,patch.object(r,'RUN',Path(td)),patch.object(r.Runner,'heartbeat'),patch.object(r.Runner,'report'):
   (Path(td)/'steps').mkdir();r.STOP.clear();runner=r.Runner()
   try:
    with patch.object(rt,'execute_job',side_effect=AssertionError('Reused templates must not call a model')):
     count=0
     for item in ledger['reused_steps']:
      if item['stage']!='paper_template':continue
      (Path(td)/'steps'/(item['key']+'.json')).write_bytes((a.RUN/'steps'/(item['key']+'.json')).read_bytes())
      runner.job('paper_template',{'text':docs[item['document_id']]['text'],'schema':dims},p.TEMPLATE);count+=1
     self.assertEqual(count,61)
   finally:runner.finished.set();runner.thread.join()
 def test_child_processes_use_configured_entrypoint(self):
  source=Path(r.__file__).read_text(encoding='utf-8')
  self.assertIn("str(ENTRYPOINT),'run'",source)
  self.assertIn("str(ENTRYPOINT),'watchdog'",source)

if __name__=='__main__':unittest.main()
