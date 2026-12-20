import json,tempfile,unittest
from pathlib import Path
import expanded_pipeline as p
class FakeRunner:
    def __init__(self,unusable=False):self.calls=[];self.unusable=unusable
    def job(self,stage,payload,prompt,required):
        self.calls.append((stage,payload))
        if stage=='brief':return {'source_usable':not self.unusable,'source_issue':'','brief':'Write about a river.','content_requirements':['Describe a river.'],'uncertainties':[]}
        if stage=='mirror':return {'text':'River crosses valley.','completion_status':'complete','limitations':[]}
        if stage=='brief_audit':return {'verdict':'pass','content_coverage':'adequate','unsupported_requirements':[],'structure_leakage':[],'identity_leakage':[],'missing_dependencies':[],'evidence':[],'reason':'adequate'}
        return {'verdict':'pass','brief_adequacy':'adequate','generation_adherence':'adequate','issues':[],'reason':'adequate'}
class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.previous=p.RUN;p.RUN=Path(self.temp.name)
        self.row={'work_id':'test','text':'SECRET SOURCE PROSE','text_sha256':p.digest('SECRET SOURCE PROSE'),'author':'SECRET AUTHOR','title':'SECRET TITLE','language':'English','register':'modern English'}
    def tearDown(self):p.RUN=self.previous;self.temp.cleanup()
    def test_mirror_receives_only_commission(self):
        f=FakeRunner();s=p.process_work(self.row,f)
        payload=next(data for stage,data in f.calls if stage=='mirror')
        encoded=json.dumps(payload)
        for secret in ['SECRET SOURCE PROSE','SECRET AUTHOR','SECRET TITLE','work_id','rubric','hypothesis']:self.assertNotIn(secret,encoded)
        self.assertEqual(set(payload),{'commission'})
        self.assertEqual(s['status'],'pair_accepted')
    def test_unusable_source_does_not_generate(self):
        f=FakeRunner(True);s=p.process_work(self.row,f)
        self.assertEqual([x[0] for x in f.calls],['brief'])
        self.assertEqual(s['status'],'unusable_source_no_mirror')
    def test_completed_work_not_repeated(self):
        f=FakeRunner();p.process_work(self.row,f);g=FakeRunner();p.process_work(self.row,g);self.assertEqual(g.calls,[])
    def test_changed_source_invalidates_work_summary(self):
        f=FakeRunner();p.process_work(self.row,f)
        self.row['text']='Changed';self.row['text_sha256']=p.digest('Changed')
        g=FakeRunner();p.process_work(self.row,g);self.assertTrue(g.calls)
    def test_chinese_writer_uses_source_profile_not_era_metadata(self):
        self.row.update(language='Chinese',register='modern Chinese',text='古文',text_sha256=p.digest('古文'))
        class ChineseRunner(FakeRunner):
            def job(self,stage,payload,prompt,required):
                if stage=='brief_chinese':
                    self.calls.append((stage,payload));b=super().job('brief',payload,prompt,required)
                    b['language_profile']={'register':'classical/literary Chinese','script':'Traditional','evidence':['古文'],'reason':'literary grammar'}
                    return b
                return super().job(stage,payload,prompt,required)
        f=ChineseRunner();p.process_work(self.row,f)
        data=next(v for k,v in f.calls if k=='mirror')['commission']
        self.assertEqual(data['writing_conditions']['target_register'],'classical/literary Chinese')
        self.assertEqual(data['writing_conditions']['target_script'],'Traditional')
        self.assertNotIn('language_profile',data);self.assertNotIn('古文',json.dumps(data,ensure_ascii=False))
    def test_source_profile_does_not_change_english_conditions(self):
        self.assertEqual(p.commission(self.row,{'brief':'ok','content_requirements':[]})['writing_conditions'],p.conditions(self.row))
if __name__=='__main__':unittest.main()
