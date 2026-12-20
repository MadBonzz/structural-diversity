import json,tempfile,threading,unittest,urllib.error,io
from pathlib import Path
from unittest.mock import patch
import api_mirror_runtime as a
import dual_pipeline as d
import expanded_pipeline as p
from worker_runtime import WorkerDataError
class ApiTests(unittest.TestCase):
    def test_groq_has_single_message_and_no_tools(self):
        url,wire=a.wire_request('groq','commission only',32768)
        self.assertEqual(len(wire['messages']),1);self.assertEqual(wire['tool_choice'],'none');self.assertNotIn('tools',wire)
        self.assertEqual(wire['model'],'openai/gpt-oss-120b');self.assertNotIn('key',url)
    def test_gemma_has_no_chat_history_or_tools(self):
        url,wire=a.wire_request('gemini','commission only',32768)
        self.assertEqual(len(wire['contents']),1);self.assertNotIn('tools',wire);self.assertNotIn('systemInstruction',wire)
        self.assertIn('gemma-4-31b-it',url)
    def test_cohere_single_message_cap_and_complete_parser(self):
        url,wire=a.wire_request('cohere','commission only',32768)
        self.assertEqual(wire['model'],'c4ai-aya-expanse-32b')
        self.assertEqual(wire['max_tokens'],4096)
        self.assertEqual(len(wire['messages']),1);self.assertNotIn('tools',wire)
        output={'text':'A complete work','completion_status':'complete','limitations':[]}
        raw={'finish_reason':'COMPLETE','message':{'content':[{'type':'text','text':json.dumps(output)}]},'usage':{}}
        self.assertEqual(a.parse_response('cohere',raw)[0],output)
        raw['finish_reason']='MAX_TOKENS'
        with self.assertRaises(WorkerDataError):a.parse_response('cohere',raw)
    def test_literal_newline_transport_recovery_preserves_text(self):
        text='{"text":"First line.\nSecond line.","completion_status":"complete","limitations":[]}'
        raw={'finish_reason':'COMPLETE','message':{'content':[{'type':'text','text':text}]}}
        self.assertEqual(a.parse_response('cohere',raw)[0]['text'],'First line.\nSecond line.')
    def test_groq_truncation_not_complete(self):
        with self.assertRaises(WorkerDataError):a.parse_response('groq',{'choices':[{'finish_reason':'length','message':{'content':'{}'}}]})
    def test_gemma_discards_thought_parts(self):
        body={'text':'A completed work.','completion_status':'complete','limitations':[]}
        raw={'modelVersion':'gemma-4-31b-it','candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'private reasoning','thought':True},{'text':json.dumps(body)}]}}]}
        self.assertEqual(a.parse_response('gemini',raw)[0],body)
    def test_unexpected_tool_use_rejected(self):
        with self.assertRaises(WorkerDataError):a.parse_response('gemini',{'candidates':[{'finishReason':'STOP','content':{'parts':[{'functionCall':{'name':'search'}}]}}]})
    def test_credential_not_exposed_in_error(self):
        err=urllib.error.HTTPError('https://example.test',401,'bad',{},io.BytesIO(b'bad secret-key'))
        with patch.object(a,'credentials',return_value={'groq':'secret-key'}),patch.object(a.urllib.request,'urlopen',side_effect=err):
            with self.assertRaises(a.ApiBlocked) as caught:a.request('groq','https://api.groq.com/openai/v1/models')
        self.assertNotIn('secret-key',str(caught.exception))
    def test_temporary_server_error_retries_and_preserves_failure(self):
        err=a.ApiBlocked('gemini HTTP 500');err.code=500
        raw={'modelVersion':'gemma-4-31b-it','candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps({'text':'Valid work','completion_status':'complete','limitations':[]})}]}}]}
        class Stop:
            def is_set(self):return False
            def wait(self,seconds):return False
        with tempfile.TemporaryDirectory() as tmp,patch.object(a,'request',side_effect=[err,(raw,{})]) as req:
            result=a.generate('gemini',{'writing_conditions':{'approximate_length_max':100}},'PROMPT',tmp,Stop())
            self.assertEqual(req.call_count,2)
            self.assertEqual(result['attempt'],2)
            self.assertEqual(len(list(Path(tmp).glob('api_jobs/*/attempts/*/failure_1.json'))),1)
    def test_groq_parse_failure_is_data_error_and_never_rerolled(self):
        err=urllib.error.HTTPError('https://example.test',400,'bad',{},io.BytesIO(b'{"error":{"code":"output_parse_failed"}}'))
        commission={'writing_conditions':{'approximate_length_max':100}}
        with tempfile.TemporaryDirectory() as tmp,patch.object(a,'credentials',return_value={'groq':'secret-key'}),patch.object(a.urllib.request,'urlopen',side_effect=err) as request:
            for _ in range(2):
                with self.assertRaises(WorkerDataError):a.generate('groq',commission,'PROMPT',tmp,threading.Event())
            self.assertEqual(request.call_count,1)
class DualTests(unittest.TestCase):
    def row(self):return dict(work_id='test',text='River crosses valley.',text_sha256=p.digest('River crosses valley.'),language='English',register='modern English',author='Author',cohort='historical_main')
    def brief(self,r):
        b={'source_usable':True,'source_issue':'','brief':'Write about a river.','content_requirements':[],'uncertainties':[]}
        return dict(brief=b,commission=p.commission(r,b),audit={'verdict':'pass'},provenance='test')
    def fake_generate(self,calls):
        def generate(provider,commission,prompt,root,stop):
            calls.append((provider,commission));return {'output':{'text':'River crosses valley.','completion_status':'complete','limitations':[]},'model_requested':a.MODELS[provider],'request_hash':provider}
        return generate
    def test_both_models_and_resume_without_calls(self):
        r=self.row();calls=[]
        class Runner:
            def job(self,*args):return {'verdict':'pass'}
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'RUN',Path(tmp)),patch.object(d,'get_brief',return_value=self.brief(r)),patch.object(d,'legacy_pair',return_value=None),patch.object(d,'generate',side_effect=self.fake_generate(calls)):
            first=d.process_work(r,Runner());second=d.process_work(r,Runner())
            self.assertEqual(set(first['mirrors']),{'groq','gemini','cohere'});self.assertEqual(len(calls),3);self.assertEqual(first,second)
            self.assertNotIn('source',calls[0][1]);self.assertNotIn('author',calls[0][1])
    def test_one_invalid_provider_does_not_block_other(self):
        r=self.row();calls=[];good=self.fake_generate(calls)
        def generate(provider,*args):
            if provider=='groq':raise WorkerDataError('invalid JSON')
            return good(provider,*args)
        class Runner:
            def job(self,*args):return {'verdict':'pass'}
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'RUN',Path(tmp)),patch.object(d,'get_brief',return_value=self.brief(r)),patch.object(d,'legacy_pair',return_value=None),patch.object(d,'generate',side_effect=generate):
            s=d.process_work(r,Runner());self.assertEqual(s['status'],'pair_outputs_incomplete');self.assertIn('gemini',s['mirrors'])
    def test_exhausted_server_error_is_deferred_and_other_provider_continues(self):
        r=self.row();calls=[];good=self.fake_generate(calls)
        def generate(provider,*args):
            if provider=='groq':
                error=a.ApiBlocked('HTTP 500');error.code=500;raise error
            return good(provider,*args)
        class Runner:
            def job(self,*args):return {'verdict':'pass'}
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'RUN',Path(tmp)),patch.object(d,'get_brief',return_value=self.brief(r)),patch.object(d,'legacy_pair',return_value=None),patch.object(d,'generate',side_effect=generate):
            result=d.process_work(r,Runner())
            self.assertEqual(result['status'],'pair_outputs_incomplete')
            self.assertIn('groq',result['mirror_deferred'])
            self.assertIn('gemini',result['mirrors'])
    def test_auth_error_still_stops_run(self):
        r=self.row();error=a.ApiBlocked('HTTP 401');error.code=401
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'RUN',Path(tmp)),patch.object(d,'get_brief',return_value=self.brief(r)),patch.object(d,'legacy_pair',return_value=None),patch.object(d,'generate',side_effect=error):
            with self.assertRaises(a.ApiBlocked):d.process_work(r,None)
if __name__=='__main__':unittest.main()
