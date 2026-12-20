import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import expanded_pipeline as p
class IntegrityTests(unittest.TestCase):
    def test_month_date_precision(self):
        self.assertEqual(p.date_bounds('2001-04'),('2001-04-01','2001-04-30','month'))
        self.assertLess(p.date_bounds('2022-10')[1],p.CUTOFF)
        self.assertGreaterEqual(p.date_bounds('2022-11')[1],p.CUTOFF)
        with self.assertRaises(ValueError):p.date_bounds('2022-02-30')
    def row(self):
        return {'work_id':'id','text':'A complete test text.','text_sha256':p.digest('A complete test text.'),'author':'Example','language':'English','register':'modern English','cohort':'historical_main'}
    def test_actual_body_tampering_detected(self):
        r=self.row();manifest={'corpus_hash':p.corpus_fingerprint([r])}
        p.verify_corpus([r],manifest)
        r['text']='Altered without updating the hash.'
        with self.assertRaises(RuntimeError):p.verify_corpus([r],manifest)
    def test_metadata_change_detected(self):
        r=self.row();manifest={'corpus_hash':p.corpus_fingerprint([r])}
        r['register']='different register'
        with self.assertRaises(RuntimeError):p.verify_corpus([r],manifest)
    def test_summary_fingerprint_depends_on_prompt_and_conditions(self):
        r=self.row();before=p.experiment_fingerprint(r);old=p.BRIEF
        try:
            p.BRIEF+=' changed';self.assertNotEqual(before,p.experiment_fingerprint(r))
        finally:p.BRIEF=old
        r['register']='changed';self.assertNotEqual(before,p.experiment_fingerprint(r))
    def test_equal_count_wrong_id_not_complete(self):
        old=p.RUN
        with tempfile.TemporaryDirectory() as tmp:
            try:
                p.RUN=Path(tmp);r=self.row();p.write_csv(p.RUN/'corpus/expanded_human_texts.csv',[r])
                p.atomic(p.RUN/'corpus/manifest.json',{'corpus_hash':p.corpus_fingerprint([r]),'rows':1})
                p.atomic(p.RUN/'works/wrong/summary.json',{'work_id':'wrong','status':'pair_accepted','experiment_fingerprint':p.experiment_fingerprint(r)})
                self.assertFalse(p.status()['coverage_complete'])
            finally:p.RUN=old
    def test_cli_routes_supervisor_and_export(self):
        with patch.object(p.sys,'argv',['expanded_pipeline.py','supervise','--workers','2']),patch.object(p,'supervise') as s:
            p.main();s.assert_called_once_with(2)
        with patch.object(p.sys,'argv',['expanded_pipeline.py','export']),patch.object(p,'export_artifacts') as e:
            p.main();e.assert_called_once_with()
    def test_coordinator_lock_rejects_duplicate_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'RUN',Path(tmp)):
            with p.RunLock():
                with self.assertRaises(RuntimeError):
                    with p.RunLock():pass
            with p.RunLock():pass
if __name__=='__main__':unittest.main()
