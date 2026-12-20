import unittest
from api_mirror_runtime import decode_mirror_json
from worker_runtime import WorkerDataError
class DecodeTests(unittest.TestCase):
 def test_valid(self):
  self.assertEqual(decode_mirror_json('{"text":"A \\"quote\\".","completion_status":"complete","limitations":[]}')['text'],'A "quote".')
 def test_literal_quotes_newlines(self):
  raw='{"text":"A "quote".\nNext line.","completion_status":"complete","limitations":[]}'
  self.assertEqual(decode_mirror_json(raw)['text'],'A "quote".\nNext line.')
 def test_refusal_stays_refusal(self):
  x=decode_mirror_json('{"text":"","completion_status":"cannot_complete","limitations":["Unavailable"]}')
  self.assertEqual(x['completion_status'],'cannot_complete')
 def test_truncated_rejected(self):
  with self.assertRaises(WorkerDataError):decode_mirror_json('{"text":"unfinished')
 def test_missing_completion_rejected(self):
  with self.assertRaises(WorkerDataError):decode_mirror_json('{"text":"hello","limitations":[]}')
 def test_no_plain_prose_acceptance(self):
  with self.assertRaises(WorkerDataError):decode_mirror_json('An article.')
if __name__=='__main__':unittest.main()
