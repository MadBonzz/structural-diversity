import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import generation_recovery as gr
import resilient_queue as q
import dual_pipeline as d
import v2_generation as v
from worker_runtime import atomic
class RecoveryQueueTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.row={'work_id':'one'}
  self.patch=patch.object(d,'fingerprint',lambda r:'fp');self.patch.start()
  self.e=SimpleNamespace(RUN=self.root,read=lambda p:json.loads(Path(p).read_text(encoding='utf-8')),v=SimpleNamespace(fingerprint=lambda r:'fp'))
  self.cls=gr.install(self.e)
  atomic(self.root/'works/one/brief.json',{'fingerprint':'fp','brief':{'source_usable':True},'commission':{'writing_conditions':{'approximate_length_max':1000}},'audit':{'verdict':'pass'}})
 def tearDown(self):
  self.patch.stop();q.perform=gr.ORIGINAL_PERFORM;v.GenerationQueue=gr.BASE_QUEUE;self.tmp.cleanup()
 def test_gemma_disabled_other_lanes_ready(self):
  queue=self.cls(self.root,[self.row])
  self.assertEqual(queue.ready('gemini'),[])
  self.assertEqual(len(queue.ready('groq')),1)
  self.assertEqual(len(queue.ready('cohere')),1)
  queue.close()
 def test_refusal_does_not_hide_scheduled_recovery(self):
  queue=self.cls(self.root,[self.row])
  queue.set('one/mirror/groq','pending');queue.db.commit();queue.close()
  atomic(self.root/'works/one/groq_generated.json',{'fingerprint':'fp','api_record':{'output':{'completion_status':'cannot_complete','text':''}}})
  atomic(self.root/'recovery_tickets/one/groq.json',{'attempt':1})
  queue=self.cls(self.root,[self.row])
  self.assertEqual(len(queue.ready('groq')),1);queue.close()
 def test_complete_result_is_not_repeated(self):
  atomic(self.root/'works/one/groq_generated.json',{'fingerprint':'fp','api_record':{'output':{'completion_status':'complete','text':'Done'},'recovery':{'attempt':1}}})
  atomic(self.root/'recovery_tickets/one/groq.json',{'attempt':1})
  queue=self.cls(self.root,[self.row]);self.assertEqual(queue.ready('groq'),[]);queue.close()
if __name__=='__main__':unittest.main()
