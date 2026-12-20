import contextlib
import concurrent.futures
import io
import json
import os
import tempfile
import threading
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

import breadth_pilot as pilot
from breadth_pilot_analysis import analyze_groups, breadth, pair_distances
from breadth_pilot_sample import collisions

class PilotTests(unittest.TestCase):
    def test_score_command_only_judges_saved_pairs_and_resumes(self):
        ids = ("ready","partial","missing","invalid","held","done")
        rows = {wid:{"work_id":wid,"language":"English","author":"A","text":wid} for wid in ids}
        book = {"dimensions":[{"id":"style"}],"features":[]}
        with (tempfile.TemporaryDirectory() as td, patch.object(pilot,"RUN",Path(td)),
              patch.object(pilot.generation,"RUN",Path(td)), patch("sys.argv",["pilot","score","--scoring-workers","24"]),
              patch.object(pilot,"initialize",return_value=(rows,book,{})), patch.object(pilot.rt,"launcher"),
              patch.object(pilot.rt,"capabilities"), patch.object(pilot.api,"request",side_effect=AssertionError("writer API")),
              patch.object(pilot,"generate_work",side_effect=AssertionError("generation")),
              patch.object(pilot,"work_job",return_value={}) as calls, patch.object(pilot.judge,"validation",return_value={}),
              contextlib.redirect_stdout(io.StringIO())):
            for wid in ids:
                for source in pilot.SOURCES[1:]:
                    if wid=="missing" and source=="cohere":
                        continue
                    status = "cannot_complete" if (wid,source)==("invalid","groq") else "complete"
                    pilot.rt.atomic(pilot.checkpoint(wid,source),{"status":status,"text":wid+"-"+source})
            pilot.rt.atomic(pilot.checkpoint("partial","human_scores"),{"body_sha256":pilot.rt.digest("partial"),"dimensions":{"style":{}}})
            pilot.rt.atomic(pilot.checkpoint("held","writer_hold"),{"provider":"cohere"})
            pilot.rt.atomic(pilot.checkpoint("done","outcome"),{"matched":True})
            pilot.main()
            pilot.main()
            tags = [call.args[-1] for call in calls.call_args_list]
            self.assertCountEqual(tags,["ready-human","ready-groq","ready-cohere","partial-groq","partial-cohere"])
            counts = pilot.read_json(Path(td)/"worker_counts.json")
            self.assertEqual((counts["work_slots"],counts["scoring_slots"]),(0,24))
            for wid in ("missing","invalid","held"):
                self.assertFalse(pilot.checkpoint(wid,"outcome").exists())
            for wid in ("ready","partial"):
                self.assertTrue(pilot.read_json(pilot.checkpoint(wid,"outcome"))["matched"])

    def test_resume_skips_held_work_and_scores_an_independent_pair(self):
        rows = {wid:{"work_id":wid,"language":"English","author":"A","text":"sample"} for wid in ("held","ready")}
        def cached_writer(wid,provider,commission,stop):
            self.assertEqual(wid,"ready")
            return {"status":"complete","text":"cached writer text"}
        with tempfile.TemporaryDirectory() as td, patch.object(pilot,"RUN",Path(td)), \
                patch.object(pilot,"make_brief",return_value={"status":"complete","commission":{}}) as brief, \
                patch.object(pilot,"make_mirror",side_effect=cached_writer) as writer:
            pilot.rt.atomic(pilot.checkpoint("held","writer_hold"),{"provider":"cohere"})
            for _ in range(2):
                pilot.run(rows,{"dimensions":[]},2,2)
            self.assertFalse(pilot.checkpoint("held","outcome").exists())
            self.assertTrue(pilot.read_json(pilot.checkpoint("ready","outcome"))["matched"])
            self.assertEqual(brief.call_count,1)
            self.assertEqual(writer.call_count,2)

    def test_invalid_brief_or_audit_is_local_and_its_saved_reply_is_reused(self):
        brief = {"source_usable":True,"source_issue":"","brief":"Describe a river.",
                 "content_requirements":[],"uncertainties":[]}
        profile = {"register":"modern vernacular Chinese","script":"Traditional",
                   "reason":"Source language.","evidence":["AB"]}
        audit = {"verdict":"pass","content_coverage":"adequate","unsupported_requirements":[],
                 "structure_leakage":[],"identity_leakage":[],"missing_dependencies":[],"evidence":[],"reason":"ok"}
        rows = {wid:{"work_id":wid,"author":"A","language":lang,"text":source,"register":"modern"}
                for wid,lang,source in (("bad","Chinese","A\nB"),("audit","English","invalid audit"),
                                        ("good","English","a river"),("other","Chinese","AB"))}
        def launch(cmd,prompt,cwd,attempt,stop):
            stage = pilot.read_json(attempt.parent/"request.json")["stage"]
            payload = json.loads(prompt.split("\nDATA:\n",1)[1])
            if stage=="brief_chinese":
                out = {**brief,"language_profile":profile}
            elif stage=="brief_audit":
                out = dict(audit)
                if payload["source"]=="invalid audit":
                    out["evidence"] = [{"document":"source","quote":"missing","issue":"unsupported"}]
            else:
                out = brief
            events = [{"type":"item.completed","item":{"type":"agent_message","text":json.dumps(out)}},
                      {"type":"turn.completed","usage":{}}]
            (attempt/"events.jsonl").write_text("\n".join(map(json.dumps,events)),encoding="utf-8")
            (attempt/"stderr.txt").write_text("",encoding="utf-8")
            return 0
        with tempfile.TemporaryDirectory() as td, patch.object(pilot,"RUN",Path(td)), \
                patch.object(pilot.rt,"launcher",return_value=[]), patch.object(pilot.rt,"capabilities",return_value={}), \
                patch.object(pilot.rt,"command",return_value=[]), patch.object(pilot.rt,"run_process",side_effect=launch) as cli, \
                patch.object(pilot.CliLaunchPacer,"wait_for_slot"), \
                patch.object(pilot,"make_mirror",return_value={"status":"complete","text":"A river."}) as writers:
            pilot.run(rows,{"dimensions":[]},1,2)
            for wid,stage in (("bad","brief_chinese"),("audit","brief_audit")):
                result = pilot.read_json(pilot.checkpoint(wid,"outcome"))
                self.assertFalse(result["matched"])
                self.assertEqual(result["validation"]["stage"],stage)
                self.assertEqual(result["validation"]["reason"],"Evidence must be an exact nonempty span")
                job = Path(td)/"j"/"jobs"/result["validation"]["job_key"]
                self.assertTrue((job/"failure.json").is_file())
                self.assertFalse((job/"result.json").exists())
                # Simulate a stop between recording the job failure and the work outcome.
                pilot.checkpoint(wid,"outcome").unlink()
                pilot.checkpoint(wid,"brief").unlink()
            attempts = cli.call_count
            pilot.run(rows,{"dimensions":[]},1,2)
            self.assertEqual(cli.call_count,attempts)
            self.assertEqual(writers.call_count,4)
            for wid in ("good","other"):
                self.assertTrue(pilot.read_json(pilot.checkpoint(wid,"outcome"))["matched"])

    def test_invalid_score_does_not_stop_other_works_or_mask_an_infrastructure_error(self):
        def score(stage,payload,prompt,stop,tag):
            if tag.startswith("fatal-"):
                raise pilot.rt.WorkerInfrastructureError("judge unavailable")
            return {}
        def validate(stage,output,payload):
            if stage=="calibration_bad_0":
                raise pilot.rt.WorkerDataError("Unknown or repeated menu-gap ID")
            return output
        with tempfile.TemporaryDirectory() as td, patch.object(pilot,"RUN",Path(td)), \
                patch.object(pilot,"work_job",side_effect=score), patch.object(pilot.judge,"validation",side_effect=validate), \
                concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            stop = threading.Event()
            texts = dict.fromkeys(pilot.SOURCES,"a text")
            pilot.score_work("a",texts,{},{"bad":[],"good":[]},stop,pool)
            self.assertFalse(stop.is_set())
            self.assertEqual(pilot.read_json(pilot.checkpoint("a","outcome"))["scoring"],"invalid_score_output")
            pilot.score_work("b",texts,{},{"good":[]},stop,pool)
            self.assertTrue(pilot.read_json(pilot.checkpoint("b","outcome"))["matched"])
            with self.assertRaisesRegex(pilot.rt.WorkerInfrastructureError,"judge unavailable"):
                pilot.score_work("fatal",texts,{},{"good":[]},stop,pool)
            self.assertTrue(stop.is_set())
            self.assertFalse(pilot.checkpoint("fatal","outcome").exists())

    def test_catalog_throttle_is_paced_and_retried_only_before_turn_start(self):
        message = ("2026-12-01T23:42:32Z ERROR codex_models_manager::manager: failed to refresh available models: "
                   "exceeded retry limit, last status: 429 Too Many Requests, request id: req_example")
        with tempfile.TemporaryDirectory() as td:
            attempt = Path(td)
            stderr = attempt/"stderr.txt"
            events = attempt/"events.jsonl"
            elapsed = 10.
            stop = Mock()
            stop.is_set.return_value = False
            def advance(delay):
                nonlocal elapsed
                elapsed += delay
            stop.wait.side_effect = advance
            def throttle(*args):
                stderr.write_text(message,encoding="utf-8")
                events.write_text('{"type":"thread.started"}\n',encoding="utf-8")
                raise pilot.rt.WorkerInfrastructureError("Allowance/auth error during worker; exact logs preserved")
            def success(*args):
                stderr.write_text("",encoding="utf-8")
                events.write_text('{"type":"turn.completed"}\n',encoding="utf-8")
                return 0
            starts = []
            def launch(*args):
                starts.append(elapsed)
                return (throttle if len(starts)==1 else success)(*args)
            with patch.object(pilot.time,"monotonic",side_effect=lambda:elapsed):
                pacer = pilot.CliLaunchPacer(launch)
                self.assertEqual(pacer.run([], "text", attempt, attempt, stop),0)
                self.assertEqual(pacer.run([], "text", attempt, attempt, stop),0)
            self.assertEqual(starts,[10.,70.,71.5])
            self.assertEqual(pilot.read_json(attempt/"catalog_throttle_1"/"cooldown.json")["seconds"],60)
            stderr.write_text(message,encoding="utf-8")
            events.write_text('{"type":"thread.started"}\n{"type":"turn.started"}\n',encoding="utf-8")
            self.assertFalse(pilot.catalog_throttled_before_turn(attempt))
            events.write_text('{"type":"thread.started"}\n',encoding="utf-8")
            for error in (message+"\nusage limit exceeded","429 Too Many Requests","unauthorized"):
                stderr.write_text(error,encoding="utf-8")
                self.assertFalse(pilot.catalog_throttled_before_turn(attempt))

    def test_https_transport_recovery_keeps_terminal_and_tool_checks(self):
        detail = ("unexpected status 403 Forbidden: Unknown error, url: "
                  "wss://chatgpt.com/backend-api/codex/responses, cf-ray: a635dbf4993b61cc-ORD")
        start = {"type":"turn.started"}
        retry = {"type":"error","message":f"Reconnecting... 2/5 ({detail})"}
        switch = {"type":"item.completed","item":{"type":"error","message":pilot.FALLBACK_NOTICE+detail}}
        reply = {"type":"item.completed","item":{"type":"agent_message","text":"{}"}}
        end = {"type":"turn.completed","usage":{"output_tokens":2}}
        def stream(*events):
            return "\n".join(json.dumps(event) for event in events)
        original_parser = pilot.rt.parse_events
        with pilot.pilot_runtime(16):
            self.assertEqual(pilot.rt.parse_events(stream(start,retry,switch,reply,end)),("{}",[end["usage"]]))
            for events in ((start,retry,switch,reply), (start,retry,switch,end), (start,retry,reply,end),
                           (start,retry,switch,{"type":"turn.failed"},reply,end),
                           (start,{"type":"error","message":"quota exceeded"},retry,switch,reply,end),
                           (start,retry,switch,{"type":"item.started","item":{"type":"command_execution"}},reply,end),
                           (start,retry,switch,reply,end,{"type":"turn.failed"})):
                with self.subTest(events=events), self.assertRaises((pilot.rt.WorkerInfrastructureError,pilot.rt.WorkerDataError)):
                    pilot.rt.parse_events(stream(*events))
        self.assertIs(pilot.rt.parse_events,original_parser)

    def test_completed_direct_reconnect_requires_clean_final_turn(self):
        start = {"type":"turn.started"}
        detail = ("unexpected status 403 Forbidden: Unknown error, url: "
                  "wss://chatgpt.com/backend-api/codex/responses, cf-ray: 1234abcd-EWR")
        retry = {"type":"error","message":f"Reconnecting... 2/5 ({detail})"}
        again = {"type":"error","message":f"Reconnecting... 3/5 ({detail})"}
        reply = {"type":"item.completed","item":{"type":"agent_message","phase":"final_answer","text":"{}"}}
        end = {"type":"turn.completed","usage":{"output_tokens":2}}
        def parse(*events):
            return pilot.parse_pilot_events("\n".join(json.dumps(e) for e in events))
        self.assertEqual(parse(start,retry,again,reply,end),("{}",[end["usage"]]))
        for events in (
            (start,retry,reply), (start,retry,reply,{"type":"turn.completed"}),
            (start,retry,reply,reply,end), (start,retry,{"type":"turn.failed"},reply,end),
            (start,retry,{"type":"error","message":"quota exceeded"},reply,end),
            (start,retry,{"type":"item.started","item":{"type":"command_execution"}},reply,end),
            (start,retry,reply,end,{"type":"turn.failed"}),
            (start,retry,{"type":"item.completed","item":dict(reply["item"],phase="commentary")},end),
        ):
            with self.subTest(events=events), self.assertRaises((pilot.rt.WorkerInfrastructureError,pilot.rt.WorkerDataError)):
                parse(*events)

    def test_completed_timeout_and_identical_replay(self):
        start = {"type":"turn.started"}
        answer = {"type":"item.completed","item":{"type":"agent_message","phase":"final_answer","text":"{}"}}
        changed = {"type":"item.completed","item":dict(answer["item"],text='{"other":1}')}
        timed = {"type":"error","message":"Reconnecting... 2/5 (request timed out)"}
        idle = {"type":"error","message":"Reconnecting... 2/5 (stream disconnected before completion: idle timeout waiting for websocket)"}
        end = {"type":"turn.completed","usage":{"output_tokens":2}}
        def parse(*events):
            return pilot.parse_pilot_events("\n".join(json.dumps(e) for e in (start,*events)))
        self.assertEqual(parse(idle,answer,end),("{}",[end["usage"]]))
        self.assertEqual(parse(answer,timed,answer,end),("{}",[end["usage"]]))
        for events in ((answer,timed,changed,end), (answer,timed,answer), (idle,answer,answer,end),
                       (answer,timed,{"type":"turn.failed"},answer,end),
                       (answer,timed,{"type":"error","message":"quota exceeded"},answer,end),
                       (idle,{"type":"item.started","item":{"type":"command_execution"}},answer,end),
                       (idle,answer,{"type":"turn.completed","usage":{}})):
            with self.subTest(events=events), self.assertRaises((pilot.rt.WorkerInfrastructureError,pilot.rt.WorkerDataError)):
                parse(*events)

    def test_initiating_job_survives_cancellation_race(self):
        stop = pilot.PilotStop()
        fatal = pilot.rt.WorkerInfrastructureError("CLI failed turn")
        cancelled = pilot.rt.WorkerInfrastructureError("Run stopped before CLI startup")
        with self.assertRaisesRegex(pilot.rt.WorkerInfrastructureError, "brief .*job .*CLI failed turn") as error:
            with pilot.pilot_runtime(0,stop), patch.object(pilot.rt,"execute_job",side_effect=[cancelled,fatal]):
                for tag in ("cancelled", "fatal"):
                    with self.assertRaises(pilot.rt.WorkerInfrastructureError):
                        pilot.work_job("brief",{},"test",stop,tag)
                raise cancelled
        self.assertIs(error.exception.__cause__,fatal)

    def test_shared_scoring_pool_fills_24_slots_and_scores_each_item_once(self):
        dimensions = {str(i):[{"id":str(i)}] for i in range(12)}
        calls = Counter()
        lock = threading.Lock()
        filled = threading.Event()
        active = peak = 0
        def worker(stage,payload,prompt,stop,tag):
            nonlocal active,peak
            with lock:
                calls[tag,stage] += 1
                active += 1
                peak = max(peak,active)
                if active==24:
                    filled.set()
            try:
                self.assertTrue(filled.wait(5))
                return payload["features"][0]["id"]
            finally:
                with lock:
                    active -= 1
        with tempfile.TemporaryDirectory() as td, patch.object(pilot,"RUN",Path(td)), patch.object(
                pilot,"work_job",side_effect=worker), patch.object(pilot.judge,"validation",side_effect=lambda stage,out,payload:out):
            stop = threading.Event()
            with (concurrent.futures.ThreadPoolExecutor(max_workers=24) as scoring,
                  concurrent.futures.ThreadPoolExecutor(max_workers=2) as works):
                jobs = [works.submit(pilot.score_text,wid,"human","sample",dimensions,stop,scoring) for wid in ("a","b")]
                for job in jobs:
                    job.result()
                pilot.score_text("a","human","sample",dimensions,stop,scoring)
            self.assertEqual(peak,24)
            self.assertEqual(len(calls),24)
            self.assertEqual(set(calls.values()),{1})
            for wid in ("a","b"):
                saved = pilot.read_json(pilot.checkpoint(wid,"human_scores"))
                self.assertEqual(saved["dimensions"],{dim:dim for dim in dimensions})

    def test_generation_fills_16_provider_slots_and_continues_while_scoring_waits(self):
        together = threading.Barrier(16,timeout=10)
        generated_last = threading.Event()
        lock = threading.Lock()
        requests = 0
        original_locks = pilot.api.LOCKS.copy()
        rows = {i:{"author":"A","language":"English","work_id":str(i)} for i in range(17)}
        out = {"completion_status":"complete","text":"A complete text.","limitations":[]}
        raw = {"model":pilot.api.MODELS["groq"],"choices":[{"finish_reason":"stop",
               "message":{"content":json.dumps(out)}}]}
        def transport(provider,url,payload):
            nonlocal requests
            with lock:
                requests += 1
                first_wave = requests <= 16
            if first_wave:
                together.wait()
            else:
                generated_last.set()
            return raw,{}
        def generate(row,stop):
            wid = row["work_id"]
            commission = {"brief":wid,"writing_conditions":{"approximate_length_max":100}}
            pilot.obtain_writer_result("groq",commission,pilot.writer_io_path(Path(td)/wid),stop)
            return wid,{},{}
        def score(*args):
            self.assertTrue(generated_last.wait(10))
        with tempfile.TemporaryDirectory() as td, patch.object(pilot.api,"request",side_effect=transport), patch.object(
                pilot,"generate_work",side_effect=generate), patch.object(pilot,"score_work",side_effect=score) as scores:
            pilot.run(rows,{"dimensions":[]},16,24)
        self.assertEqual(requests,17)
        self.assertEqual(scores.call_count,17)
        self.assertEqual(pilot.api.LOCKS,original_locks)

    def test_writer_retries_explicit_server_error_only(self):
        failure = pilot.api.ApiBlocked("cohere HTTP 500")
        failure.code = 500
        stop = Mock()
        stop.wait.return_value = False
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with patch.object(pilot.api,"generate",side_effect=[failure,{"ok":True}]) as generate:
                self.assertEqual(pilot.obtain_writer_result("cohere",{},root,stop),{"ok":True})
                self.assertEqual(generate.call_count,2)
                stop.wait.assert_called_once_with(5)
            with patch.object(pilot.api,"generate",side_effect=failure) as generate:
                with self.assertRaises(pilot.api.ApiBlocked):
                    pilot.obtain_writer_result("cohere",{},root,stop)
                self.assertEqual(generate.call_count,3)
            with patch.object(pilot.api,"generate",side_effect=pilot.api.ApiBlocked("unknown delivery")) as generate:
                with self.assertRaises(pilot.api.ApiBlocked):
                    pilot.obtain_writer_result("cohere",{},root,stop)
                generate.assert_called_once()

    @unittest.skipUnless(os.name=="nt","Windows extended path regression")
    def test_atomic_groq_response_beyond_windows_path_limit(self):
        parent = pilot.writer_io_path(Path(tempfile.gettempdir()))
        with tempfile.TemporaryDirectory(dir=parent) as td:
            root = Path(td)/("work-"+"x"*80)/("id-"+"y"*45)
            out = {"completion_status":"complete","text":"A complete text.","limitations":[]}
            raw = {"model":pilot.api.MODELS["groq"],"choices":[{"finish_reason":"stop",
                   "message":{"content":json.dumps(out)}}]}
            with patch.object(pilot.api,"request",return_value=(raw,{})) as http:
                commission = {"brief":"Example.","writing_conditions":{"approximate_length_max":100}}
                record = pilot.obtain_writer_result("groq",commission,root,threading.Event())
                self.assertEqual(record["output"],out)
                response = next(root.glob("api_jobs/*/attempts/*/response_1.json"))
                self.assertGreater(len(str(response))-4,259)
                self.assertEqual(pilot.read_json(response),raw)
                pilot.obtain_writer_result("groq",commission,root,threading.Event())
                http.assert_called_once()

    def test_crash_retry_applies_to_only_the_approved_dispatch(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root/"api_jobs"/"key"
            one = folder/"attempts"/"01"
            one.mkdir(parents=True)
            pilot.rt.atomic(folder/"request.json",{"provider":"groq"})
            dispatch = one/"http_1.json"
            pilot.rt.atomic(dispatch,{"state":"request_in_flight"})
            pilot.rt.atomic(one/"crash_replacement.json",{"replace_once":True,"provider":"groq",
                           "request_hash":"key","original_attempt":"01","dispatch_sha256":pilot.digest_file(dispatch)})
            with patch.object(pilot.api,"generate",return_value={"request_hash":"key"}) as http:
                pilot.obtain_writer_result("groq",{},root,threading.Event())
                pilot.rt.atomic(folder/"attempts"/"02"/"http_1.json",{"state":"request_in_flight"})
                with self.assertRaisesRegex(RuntimeError,"Unconfirmed"):
                    pilot.obtain_writer_result("groq",{},root,threading.Event())
                http.assert_called_once()

    def test_overlap_against_old_body_and_between_selected_candidates(self):
        words = ["token"+str(i) for i in range(100)]
        old = {"work_id":"old","text":" ".join(words)}
        rows = [{"work_id":"excerpt","text":" ".join(words[30:70])},
                {"work_id":"a","text":" ".join(reversed(words))},
                {"work_id":"b","text":" ".join(reversed(words))}]
        previous, neighbors = collisions(rows,[old],"English")
        self.assertEqual(previous,{"excerpt":"old"})
        self.assertEqual(neighbors,{"a":{"b"},"b":{"a"}})

    def test_common_support_and_human_minus_model_sign(self):
        samples = []
        for i in range(4):
            samples.append({"human":{"a":(str(i),),"extra":("x",)},
                            "groq":{"a":("same",),"extra":(str(i),)},"cohere":{"a":("same",)}})
        pairs, counts = pair_distances(samples,["a","extra"])
        self.assertEqual(counts,[1]*6)
        self.assertEqual(breadth(pairs),[1.,0.,0.])
        result = analyze_groups({("English","A","blog"):samples},
                                {"English":{"structure":["a"],"style":["extra"]}},draws=30)
        self.assertEqual(len(result["language_results"]),2)
        for row in result["language_results"]:
            self.assertEqual(row["mean_human_minus_model"],1)
            self.assertEqual(row["hierarchical_95pct_interval"],[1,1])

    def test_recover_persisted_writer_reply_and_block_uncertain_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root/"api_jobs"/"key"
            attempt = folder/"attempts"/"stamp"
            attempt.mkdir(parents=True)
            (folder/"request.json").write_text('{"provider":"groq"}')
            (attempt/"http_1.json").write_text('{"state":"request_in_flight"}')
            with patch.object(pilot.api,"generate",side_effect=AssertionError("Unexpected writer call")):
                with self.assertRaisesRegex(RuntimeError,"Unconfirmed"):
                    pilot.obtain_writer_result("groq",{},root,threading.Event())
                out = {"text":"mirror","completion_status":"complete","limitations":[]}
                raw = {"model":pilot.api.MODELS["groq"],"choices":[{"finish_reason":"stop","message":{"content":json.dumps(out)}}]}
                (attempt/"response_1.json").write_text(json.dumps(raw))
                saved = pilot.obtain_writer_result("groq",{},root,threading.Event())
                self.assertEqual(saved["output"],out)

    def test_complete_triplets_and_checkpoint_resume(self):
        features = [{"id":fid,"name":fid,"dimension":dim,"type":"binary","question":"Present?",
                     "options":[{"value":v,"definition":v} for v in ("yes","no")],
                     "applicability":"all","evidence_rule":"visible"}
                    for fid,dim in (("X","x"),("Y","y"))]
        book = {"dimensions":[{"id":"x"},{"id":"y"}],"features":features}
        rows = {str(i):{"language":"English","author":"A","cohort":"blog_extension","work_id":str(i),
                        "text":f"source {i}","register":"modern English"} for i in range(2)}
        def worker(stage,payload,prompt,stop,tag):
            if stage=="brief":
                return {"brief":"Describe a river.","source_usable":True,"source_issue":"",
                        "content_requirements":[],"uncertainties":[]}
            if stage=="brief_audit":
                return {"verdict":"pass"}
            self.assertEqual(set(payload),{"text","features"})
            return {"answers":{f["id"]:["yes" if payload["text"]=="source 1" else "no"] for f in payload["features"]},"menu_gaps":[]}
        def writer(provider,commission,root,stop):
            self.assertEqual(commission["brief"],"Describe a river.")
            return {"output":{"text":"writer text","limitations":[],"completion_status":"complete"},"request_hash":"abc"}
        with tempfile.TemporaryDirectory() as td, patch.object(pilot,"RUN",Path(td)), patch.object(
                pilot,"work_job",side_effect=worker) as jobs, patch.object(pilot,"obtain_writer_result",side_effect=writer) as writers:
            with patch.dict(pilot.rt.SCHEMAS):
                pilot.judge.configure_schemas(book)
                policy = {"primary_feature_ids":{"English":{"structure":["X"],"style":["Y"]}},"sample_sha256":"fixture"}
                with self.assertRaisesRegex(ValueError,"unresolved"):
                    pilot.evaluate(rows,book,policy)
                pilot.run(rows,book,16,24)
                pilot.run(rows,book,16,24)
                self.assertEqual(writers.call_count,4)
                self.assertEqual(jobs.call_count,16)
                with contextlib.redirect_stdout(io.StringIO()):
                    result = pilot.evaluate(rows,book,policy)
                self.assertEqual(result["matched_triplets"],2)
                self.assertTrue(all(r["mean_human_minus_model"]==1 for r in result["language_results"]))
