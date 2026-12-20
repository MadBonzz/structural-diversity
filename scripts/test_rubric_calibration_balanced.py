import unittest,tempfile,json
from pathlib import Path
from rubric_calibration_balanced_analysis import agreement,assess_answer
from rubric_calibration_balanced import duplicate,signature,configure_schemas,validation
import worker_runtime as rt

class CalibrationTests(unittest.TestCase):
 def test_progress_retries_transient_windows_lock(self):
  from unittest.mock import patch
  from rubric_calibration_balanced import write_progress
  import os
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'progress.md';path.write_text('old');replace=os.replace
   with patch('rubric_calibration_balanced.os.replace',side_effect=[PermissionError('locked'),None]) as mocked, patch('rubric_calibration_balanced.time.sleep'):
    # Second call performs the real replace so content and cleanup are tested.
    count=[0]
    def attempt(src,dst):
     count[0]+=1
     if count[0]==1:raise PermissionError('locked')
     return replace(src,dst)
    mocked.side_effect=attempt
    self.assertIsNone(write_progress(path,'new'))
   self.assertEqual(path.read_text(),'new');self.assertEqual(list(Path(tmp).glob('*.tmp')),[])
 def test_progress_persistent_lock_preserves_scoring(self):
  from unittest.mock import patch
  from rubric_calibration_balanced import write_progress
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'progress.md';path.write_text('old')
   with patch('rubric_calibration_balanced.os.replace',side_effect=PermissionError('locked')) as mocked, patch('rubric_calibration_balanced.time.sleep'):
    self.assertIn('locked',write_progress(path,'new'));self.assertEqual(mocked.call_count,20)
   self.assertEqual(path.read_text(),'old');self.assertEqual(list(Path(tmp).glob('*.tmp')),[])
 def test_perfect_agreement_not_constant(self):
  result=agreement([{i:('yes',) for i in range(5)},{i:('no',) for i in range(5)}])
  self.assertEqual(result['nominal_alpha'],1);self.assertEqual(result['mean_pairwise_cohen_kappa'],1)
 def test_constant_alpha_undefined_not_perfect(self):
  result=agreement([{i:('yes',) for i in range(5)}]*3)
  self.assertIsNone(result['nominal_alpha']);self.assertEqual(result['pairwise_exact'],1)
 def test_hand_calculated_nominal_alpha(self):
  # Two units x two observations: one disagreement, one agreement.
  result=agreement([{0:'a',1:'b'},{0:'a',1:'a'}])
  self.assertAlmostEqual(result['nominal_alpha'],0)
  self.assertAlmostEqual(result['released_alpha_approximation'],-1/3)
 def test_invalid_missing_not_imputed(self):
  result=agreement([{0:'yes',1:'yes'},{0:'no'}])
  self.assertEqual(result['units_with_at_least_two_valid_repeats'],1)
  self.assertEqual(result['valid_pairwise_comparisons'],1)
 def test_multiselect_canonical_and_exclusive(self):
  f={'type':'multiselect','options':[{'value':x,'definition':'select alone' if x=='none' else x} for x in ['a','b','none']]}
  self.assertEqual(assess_answer(f,['b','a'])[0],('a','b'))
  self.assertEqual(assess_answer(f,[]),((),[]))
  self.assertIn('exclusive_option_combined',assess_answer(f,['a','none'])[1])
  self.assertIn('off_menu',assess_answer(f,['x'])[1])
 def test_single_empty_is_invalid(self):
  f={'type':'binary','options':[{'value':'yes','definition':'yes'},{'value':'no','definition':'no'}]}
  self.assertIn('single_choice_cardinality',assess_answer(f,[])[1])
 def test_near_duplicate_and_distinct(self):
  a=' '.join('word'+str(i) for i in range(50))
  self.assertTrue(duplicate(signature(a,'English'),signature(a.upper(),'English')))
  self.assertFalse(duplicate(signature(a,'English'),signature('entirely different','English')))
 def test_raw_off_menu_preserved_for_measurement(self):
  book={'dimensions':[{'id':'d'}],'features':[{'id':'F1','dimension':'d'}]}
  configure_schemas(book)
  out={'answers':{'F1':['off_menu']},'menu_gaps':[]}
  self.assertEqual(validation('calibration_d_0',out,{}),out)
  with self.assertRaises(rt.ShapeError):validation('calibration_d_0',{'answers':{},'menu_gaps':[]},{})
 def test_end_to_end_analysis_without_inference(self):
  from rubric_calibration_balanced import POLICY
  from rubric_calibration_balanced_analysis import analyze
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'steps').mkdir()
   f={'id':'F1','dimension':'d','type':'binary','options':[{'value':'yes','definition':'present'},{'value':'no','definition':'absent'}]}
   def save(name,value):(root/name).write_text(json.dumps(value),encoding='utf-8')
   save('rubric.json',{'features':[f],'dimensions':[{'id':'d'}]});save('policy.json',POLICY)
   meta=[{'id':l+str(i),'language':l,'cohort':'blog'} for l in ['English','French','Chinese'] for i in range(2)]
   save('private_source_keys.json',meta);ledger=[]
   for m in meta:
    for repeat in range(3):
     key=m['id']+'_'+str(repeat);ledger.append({'key':key,'text_id':m['id'],'repeat':repeat,'dimension':'d'})
     save('steps/'+key+'.json',{'key':key,'output':{'answers':{'F1':['yes' if m['id'].endswith('0') else 'no']},'menu_gaps':[]}})
   save('job_manifest.json',ledger)
   result=analyze(root)
   self.assertEqual(result['answer_records'],18)
   for m in result['by_language'].values():self.assertEqual(m['nominal_alpha'],1);self.assertEqual(m['defined_cohen_pairs'],3)
   self.assertTrue((root/'calibrated_rubric_v1.json').exists())
   features=json.loads((root/'feature_reliability.json').read_text())
   self.assertTrue(all(x['invalid_rate']==0 and x['menu_gap_rate']==0 for x in features))
   ledger.append(ledger[0]);save('job_manifest.json',ledger)
   with self.assertRaisesRegex(RuntimeError,'duplicate scoring design'):analyze(root)

if __name__=='__main__':unittest.main()
