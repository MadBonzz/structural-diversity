import unittest
from rubric_evidence_normalization import normalize
class EvidenceNormalizationTests(unittest.TestCase):
 def norm(self,q,text):
  raw={'dimensions':[{'id':'d','fields':[{'id':'f','evidence':[q]}]}]}
  out,changes=normalize('paper_template',raw,{'text':text})
  self.assertEqual(raw['dimensions'][0]['fields'][0]['evidence'],[q])
  return out['dimensions'][0]['fields'][0]['evidence'][0],changes
 def test_partial_dialogue(self):
  got,c=self.norm('"I must finish, sir."','"I must finish, sir. I cannot stay any longer."')
  self.assertEqual(got,'I must finish, sir.');self.assertEqual(len(c),1)
 def test_exact_quote_untouched(self):
  got,c=self.norm('"Hello."','She said "Hello."')
  self.assertEqual(got,'"Hello."');self.assertEqual(c,[])
 def test_wording_mismatch_stays_invalid(self):
  got,c=self.norm('"I will finish."','I must finish.')
  self.assertEqual(got,'"I will finish."');self.assertEqual(c,[])
 def test_whitespace_is_not_rewritten(self):
  got,c=self.norm('"two words"','two  words')
  self.assertEqual(c,[])
 def test_curly_boundary(self):
  got,c=self.norm('“The exact phrase.”','Earlier. The exact phrase. Later.')
  self.assertEqual(got,'The exact phrase.');self.assertEqual(len(c),1)
if __name__=='__main__':unittest.main()
