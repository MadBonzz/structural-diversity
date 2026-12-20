"""Meaningful worker validation and lifecycle tests; no model calls."""
import json,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
import worker_runtime as w
class RuntimeTests(unittest.TestCase):
 def test_atomic_replace_retries_windows_reader_lock(self):
  with tempfile.TemporaryDirectory() as directory:
   dest=Path(directory)/'status.json';real=Path.replace;calls=[]
   def replacement(source,target):
    calls.append(1)
    if len(calls)<4:raise PermissionError('temporary Windows reader lock')
    return real(source,target)
   with patch.object(Path,'replace',replacement),patch.object(w.time,'sleep'):
    w.atomic(dest,{'saved':True})
   self.assertEqual(json.loads(dest.read_text()),{'saved':True})
   self.assertEqual(len(calls),4);self.assertEqual(list(Path(directory).glob('*.tmp')),[])
 def brief(self):return dict(source_usable=True,source_issue='',brief='Write about the river.',content_requirements=['river'],uncertainties=[])
 def test_boolean_is_not_integer_or_string(self):
  for value in [1,'true',None]:
   x=self.brief();x['source_usable']=value
   with self.assertRaises(w.ShapeError):w.validate_output('brief',x,{})
 def test_exact_nested_shape(self):
  with self.assertRaises(w.ShapeError):w.validate_output('mirror',dict(text='ok',completion_status='complete',limitations=[False]),{})
 def test_contradictory_audit_pass(self):
  x=dict(verdict='pass',content_coverage='adequate',unsupported_requirements=['invented'],structure_leakage=[],identity_leakage=[],missing_dependencies=[],evidence=[],reason='ok')
  with self.assertRaises(w.WorkerDataError):w.validate_output('brief_audit',x,{'source':'river'})
 def test_template_exact_evidence_and_coverage(self):
  payload=dict(text='The river flows.',schema=[dict(id='order')])
  good=dict(dimensions=[dict(id='order',description='Statement',evidence=['river flows'],not_applicable=False)],source_limitations=[])
  self.assertEqual(w.validate_output('template',good,payload),good)
  good['dimensions'][0]['evidence']=['river flowed']
  with self.assertRaises(w.WorkerDataError):w.validate_output('template',good,payload)
  good['dimensions']=[]
  with self.assertRaises(w.WorkerDataError):w.validate_output('template',good,payload)
 def test_cache_protocol_and_prompt_change_key(self):
  baseline=w.cache_key('brief','full','gpt-6.1-sol','v')
  with patch.object(w,'RUNTIME_VERSION','changed'):self.assertNotEqual(baseline,w.cache_key('brief','full','gpt-6.1-sol','v'))
  self.assertNotEqual(baseline,w.cache_key('brief','full changed','gpt-6.1-sol','v'))
 def test_started_tool_event_rejected(self):
  raw=json.dumps(dict(type='item.started',item=dict(type='command_execution',command='pwd')))
  with self.assertRaises(w.WorkerDataError):w.parse_events(raw)
 def test_unicode_line_separator_is_not_event_boundary(self):
  reply=json.dumps(dict(text='甲\u2028乙\u2029丙'),ensure_ascii=False)
  raw=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=reply)),ensure_ascii=False)+'\n'+json.dumps(dict(type='turn.completed',usage={}))
  self.assertEqual(w.parse_events(raw)[0],reply)
 def test_supportive_audit_evidence_can_pass(self):
  x=dict(verdict='pass',content_coverage='adequate',unsupported_requirements=[],structure_leakage=[],identity_leakage=[],missing_dependencies=[],evidence=[dict(document='source',quote='river',issue='covered')],reason='ok')
  self.assertEqual(w.validate_output('brief_audit',x,{'source':'river'}),x)
 def test_numeric_commission_evidence_is_valid_but_invented_numbers_are_not(self):
  x=dict(verdict='pass',content_coverage='adequate',unsupported_requirements=[],structure_leakage=[],identity_leakage=[],missing_dependencies=[],evidence=[dict(document='brief',quote='"approximate_length_min": 1224',issue='length control')],reason='ok')
  payload={'commission':{'writing_conditions':{'approximate_length_min':1224}}}
  self.assertEqual(w.validate_output('brief_audit',x,payload),x)
  x['evidence'][0]['quote']='"approximate_length_min": 999'
  with self.assertRaises(w.WorkerDataError):w.validate_output('brief_audit',x,payload)
 def test_final_message_requires_completed_turn(self):
  raw=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text='{}')))
  with self.assertRaises(w.WorkerInfrastructureError):w.parse_events(raw)
 def fake_runner(self,replies,stderr=''):
  calls=[]
  def run(cmd,prompt,cwd,attempt,stop):
   calls.append((prompt,cwd));reply=replies[min(len(calls)-1,len(replies)-1)]
   events=[dict(type='item.completed',item=dict(type='agent_message',text=reply)),dict(type='turn.completed',usage=dict(input_tokens=10,output_tokens=3))]
   (attempt/'events.jsonl').write_text('\n'.join(map(json.dumps,events)),encoding='utf-8')
   (attempt/'stderr.txt').write_text(stderr,encoding='utf-8');return 0
  return calls,run
 def invoke(self,root,run,stop):
  with patch.object(w,'launcher',return_value=['node','launcher']),patch.object(w,'capabilities',return_value=dict(verified_disabled_features=[],disabled_configured_mcp_servers=[])),patch.object(w,'run_process',side_effect=run):
   return w.execute_job('brief',{'source':'river'},'PROMPT',['brief'],root,'gpt-6.1-sol','v',stop)
 def test_invalid_cache_revalidated_and_replaced(self):
  with tempfile.TemporaryDirectory() as root:
   full='PROMPT\nDATA:\n'+json.dumps({'source':'river'},ensure_ascii=False);d=Path(root)/'jobs'/w.cache_key('brief',full,'gpt-6.1-sol','v');d.mkdir(parents=True)
   bad=self.brief();bad['source_usable']='true'
   w.atomic(d/'result.json',dict(prompt_sha256=w.digest(full),runtime_version=w.RUNTIME_VERSION,model_requested='gpt-6.1-sol',version='v',tool_use_detected=False,output=bad))
   calls,run=self.fake_runner([json.dumps(self.brief())]);stop=threading.Event()
   self.assertEqual(self.invoke(root,run,stop),self.brief())
   self.assertEqual(len(calls),1);self.assertFalse(stop.is_set());self.assertTrue(list(d.glob('invalid_cache_*')))
   self.assertFalse(Path(calls[0][1]).exists())
 def test_one_technical_retry_only(self):
  with tempfile.TemporaryDirectory() as root:
   calls,run=self.fake_runner(['bad',json.dumps(self.brief())]);self.invoke(root,run,threading.Event());self.assertEqual(len(calls),2)
 def test_substantive_invalid_not_retried(self):
  with tempfile.TemporaryDirectory() as root:
   bad=self.brief();bad['brief']='';calls,run=self.fake_runner([json.dumps(bad)]);stop=threading.Event()
   with self.assertRaises(w.WorkerDataError):self.invoke(root,run,stop)
   self.assertEqual(len(calls),1);self.assertFalse(stop.is_set())
 def test_quota_hard_stop_no_retry(self):
  with tempfile.TemporaryDirectory() as root:
   calls,run=self.fake_runner([json.dumps(self.brief())],stderr='429 usage limit reached exactly');stop=threading.Event()
   with self.assertRaises(w.WorkerInfrastructureError):self.invoke(root,run,stop)
   self.assertTrue(stop.is_set());self.assertEqual(len(calls),1)
 def test_source_quota_word_does_not_false_stop(self):
  with tempfile.TemporaryDirectory() as root:
   good=self.brief();good['brief']='Write about quota policy.';calls,run=self.fake_runner([json.dumps(good)]);stop=threading.Event()
   self.assertEqual(self.invoke(root,run,stop),good);self.assertFalse(stop.is_set())
 def test_disabled_code_mode_notice_is_allowed_but_other_errors_are_not(self):
  notice='Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed; enable `features.code_mode_host` and install `codex-code-mode-host`.'
  events=[dict(type='item.completed',item=dict(type='error',message=notice)),dict(type='item.completed',item=dict(type='agent_message',text='{}')),dict(type='turn.completed',usage={})]
  self.assertEqual(w.parse_events('\n'.join(map(json.dumps,events)))[0],'{}')
  events[0]['item']['message']='Other error'
  with self.assertRaises(w.WorkerDataError):w.parse_events('\n'.join(map(json.dumps,events)))
 def test_mcp_override_has_unquoted_safe_dotted_key(self):
  cmd=w.command(['node','codex'],'gpt-6.1-sol','schema.json',dict(verified_disabled_features=[],disabled_configured_mcp_servers=['atlas-review']))
  self.assertIn('mcp_servers.atlas-review.enabled=false',cmd)
  with self.assertRaises(w.WorkerInfrastructureError):w.command(['node','codex'],'gpt-6.1-sol','schema.json',dict(verified_disabled_features=[],disabled_configured_mcp_servers=['unsafe.key']))
if __name__=='__main__':unittest.main()
