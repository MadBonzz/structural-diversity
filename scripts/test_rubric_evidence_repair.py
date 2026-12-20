import copy,unittest
import rubric_evidence_repair as e
import worker_runtime as rt

class EvidenceRepairTests(unittest.TestCase):
 def setUp(self):
  self.payload={'text':'Exact source phrase. Another exact span.'}
  self.output={'dimensions':[{'id':'d','fields':[{'id':'f','description':'Existing description','not_applicable':False,'evidence':['Exact source phrase.','invented phrase']}]}],'source_limitations':['unchanged']}
 def test_only_invalid_slot_changes(self):
  before=copy.deepcopy(self.output);slots=e.slots_for(self.output,self.payload)
  result,audit=e.apply_repairs(self.output,self.payload,slots,{'repairs':[{'slot':'0','status':'supported','quote':'Another exact span.','reason':'Direct source evidence'}]})
  expected=copy.deepcopy(before);expected['dimensions'][0]['fields'][0]['evidence'][1]='Another exact span.'
  self.assertEqual(result,expected);self.assertEqual(self.output,before);self.assertEqual(len(audit),1)
 def test_unsupported_never_counts_as_success(self):
  with self.assertRaises(rt.WorkerDataError):e.apply_repairs(self.output,self.payload,e.slots_for(self.output,self.payload),{'repairs':[{'slot':'0','status':'unsupported','quote':'','reason':'No support'}]})
 def test_replacement_still_requires_exact_source(self):
  with self.assertRaises(rt.WorkerDataError):e.apply_repairs(self.output,self.payload,e.slots_for(self.output,self.payload),{'repairs':[{'slot':'0','status':'supported','quote':'Another exact SPAN.','reason':'Claimed support'}]})
 def test_missing_or_duplicate_slots_rejected(self):
  with self.assertRaises(rt.WorkerDataError):e.apply_repairs(self.output,self.payload,e.slots_for(self.output,self.payload),{'repairs':[]})

if __name__=='__main__':unittest.main()
