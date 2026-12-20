import json,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
import resilient_queue as q
import dual_pipeline as d
import api_mirror_runtime as api
from worker_runtime import atomic,WorkerDataError,WorkerInfrastructureError

class Clock:
    def __init__(self):self.now=1000.
    def __call__(self):return self.now

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.clock=Clock()
        self.row={'work_id':'one','text':'A river flows.','text_sha256':d.p.digest('A river flows.'),
                  'language':'English','register':'modern English','author':'A','cohort':'historical_main'}
        self.queue=q.Queue(self.root,[self.row],self.clock,lambda:0)
    def tearDown(self):self.queue.close();self.temp.cleanup()
    def brief(self):
        b={'source_usable':True,'source_issue':'','brief':'Write about a river','content_requirements':[],'uncertainties':[]}
        atomic(self.root/'works/one/brief.json',{'fingerprint':d.fingerprint(self.row),'brief':b,
               'commission':d.p.commission(self.row,b),'audit':{'verdict':'pass'},'provenance':'test'})
        self.queue.reconcile()
    def task(self,lane):
        return self.queue.ready(lane)[0]
    def error(self,code,retry=0):
        e=api.ApiBlocked('provider HTTP '+str(code));e.code=code;e.retry_after=retry;return e
    def test_dependencies_and_independent_lanes(self):
        self.assertEqual(self.queue.ready('groq'),[])
        self.brief();groq=self.task('groq');gemma=self.task('gemini')
        self.queue.start(gemma)
        self.assertEqual(self.task('groq')['id'],groq['id'])
        self.assertEqual(self.queue.ready('sol'),[])
    def test_429_honors_long_retry_after_without_blocking_other_provider(self):
        self.brief();t=self.task('groq');self.queue.start(t);self.queue.failure(t,self.error(429,120))
        self.assertEqual(self.queue.ready('groq'),[])
        self.assertEqual(len(self.queue.ready('gemini')),1)
        task=next(x for x in self.queue.all() if x['id']==t['id'])
        self.assertEqual(task['state'],'retry');self.assertGreaterEqual(task['next_at'],1120)
        self.clock.now=task['next_at'];self.assertEqual(len(self.queue.ready('groq')),1)
    def test_error_headers_honor_daily_reset(self):
        self.brief();t=self.task('groq');self.queue.start(t);e=self.error(429)
        e.rate_headers={'x-ratelimit-remaining-requests':'0','x-ratelimit-reset-requests':'2h3m'}
        self.queue.failure(t,e)
        row=next(x for x in self.queue.all() if x['id']==t['id'])
        self.assertGreaterEqual(row['next_at'],1000+7380)
    def test_exponential_backoff_and_circuit_cooldown(self):
        self.brief();delays=[]
        for _ in range(4):
            t=self.task('gemini');self.queue.start(t);self.queue.failure(t,self.error(503))
            current=next(x for x in self.queue.all() if x['id']==t['id'])
            delays.append(current['next_at']-self.clock.now);self.clock.now=current['next_at']
        self.assertEqual(delays,[15,30,60,120])
    def test_network_timeout_is_retryable(self):
        self.brief();t=self.task('gemini');self.queue.start(t);self.queue.failure(t,TimeoutError())
        self.assertEqual(next(x for x in self.queue.all() if x['id']==t['id'])['state'],'retry')
    def test_data_failure_is_terminal_and_not_retried(self):
        self.brief();t=self.task('groq');self.queue.start(t);self.queue.failure(t,WorkerDataError('malformed'))
        self.clock.now+=10000;self.assertEqual(self.queue.ready('groq'),[])
        self.assertEqual(next(x for x in self.queue.all() if x['id']==t['id'])['state'],'failed')
    def test_auth_blocks_only_its_provider(self):
        self.brief();t=self.task('groq');self.queue.start(t);self.queue.failure(t,self.error(401))
        self.assertEqual(self.queue.ready('groq'),[])
        self.assertEqual(len(self.queue.ready('gemini')),1)
    def test_sol_allowance_does_not_cancel_api_jobs_with_saved_briefs(self):
        self.brief()
        self.queue.block('sol','Allowance/auth error');self.queue.db.commit()
        self.assertEqual(len(self.queue.ready('groq')),1);self.assertEqual(len(self.queue.ready('gemini')),1)
    def test_retry_deadline_survives_restart(self):
        self.brief();t=self.task('groq');self.queue.start(t);self.queue.failure(t,self.error(429,500))
        self.queue.close();self.queue=q.Queue(self.root,[self.row],self.clock,lambda:0)
        self.assertEqual(self.queue.ready('groq'),[])
        self.clock.now+=501;self.assertEqual(len(self.queue.ready('groq')),1)
    def test_interrupted_task_recovers_saved_generation_without_recall(self):
        self.brief();t=self.task('groq');self.queue.start(t)
        atomic(self.root/'works/one/groq_generated.json',{'fingerprint':d.fingerprint(self.row),
            'api_record':{'output':{'text':'A river flows.','completion_status':'complete','limitations':[]}}})
        self.queue.close();self.queue=q.Queue(self.root,[self.row],self.clock,lambda:0)
        self.assertEqual(self.queue.ready('groq'),[])
        self.assertEqual(self.queue.ready('sol'),[])
        for provider in ('gemini','cohere'):self.queue.set('one/mirror/'+provider,'failed')
        self.assertEqual(self.queue.ready('sol')[0]['stage'],'audit_groq')
    def test_usage_proactively_paces_next_request(self):
        self.brief();t=self.task('groq');self.queue.start(t)
        self.queue.success(t,{'usage':{'total_tokens':4000,'completion_tokens':3000},
            'rate_headers':{'x-ratelimit-limit-tokens':'8000','x-ratelimit-remaining-tokens':'4000'}})
        lane=dict(self.queue.db.execute("SELECT * FROM lanes WHERE name='groq'").fetchone())
        self.assertGreaterEqual(lane['next_at'],self.clock.now+34.5)
    def test_refusal_is_not_sent_to_audit(self):
        self.brief()
        atomic(self.root/'works/one/groq_generated.json',{'fingerprint':d.fingerprint(self.row),
            'api_record':{'output':{'text':'','completion_status':'cannot_complete','limitations':['Cannot']}}})
        self.queue.reconcile()
        for provider in ('gemini','cohere'):self.queue.set('one/mirror/'+provider,'failed')
        self.queue.ready('sol')
        audit=next(t for t in self.queue.all() if t['stage']=='audit_groq')
        self.assertEqual(audit['state'],'skipped')
    def test_live_snapshot_names_wait_and_active_request(self):
        self.brief();t=self.task('gemini');self.queue.start(t);self.clock.now+=20
        snap=self.queue.snapshot()
        self.assertEqual(snap['state'],'running')
        self.assertEqual(snap['active_requests_or_sol_jobs'][0]['elapsed_seconds'],20)
    def test_retry_budget_is_bounded(self):
        self.brief()
        for _ in range(6):
            t=self.task('gemini');self.queue.start(t);self.queue.failure(t,self.error(500))
            current=next(x for x in self.queue.all() if x['id']==t['id'])
            self.clock.now=max(self.clock.now,current['next_at'])+1000
        self.assertEqual(current['classification'],'retry_budget_exhausted')
    def test_cohere_has_independent_lane(self):
        self.brief();task=self.task('cohere');self.queue.start(task)
        self.queue.failure(task,self.error(429,300))
        self.assertEqual(len(self.queue.ready('groq')),1)
        self.assertEqual(len(self.queue.ready('gemini')),1)
        self.assertEqual(self.queue.ready('cohere'),[])
    def test_duration_headers(self):
        self.assertEqual(q.duration('2m3.5s'),123.5)
        self.assertEqual(q.duration('500ms'),.5)
    def test_realistic_error_sequence_eventually_completes(self):
        self.brief()
        for code in (429,500,503):
            t=self.task('groq');self.queue.start(t);self.queue.failure(t,self.error(code,3))
            current=next(x for x in self.queue.all() if x['id']==t['id']);self.clock.now=current['next_at']+1
        t=self.task('groq');self.queue.start(t);self.queue.success(t,{'usage':{'total_tokens':100}})
        self.assertEqual(next(x for x in self.queue.all() if x['id']==t['id'])['state'],'done')
        self.assertEqual(len(self.queue.ready('gemini')),1)

if __name__=='__main__':unittest.main()
