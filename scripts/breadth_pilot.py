"""Prepare, run, or analyze the matched held-out breadth pilot."""
import argparse
import concurrent.futures
import csv
import itertools
import json
import os
import re
import threading
import time
from collections import Counter, defaultdict
from contextlib import contextmanager

import api_mirror_runtime as api
import expanded_pipeline as generation
import rubric_calibration_balanced as judge
import worker_runtime as rt
from breadth_pilot_analysis import SOURCES, analyze_groups, canonical_answers, feature_sets
from breadth_pilot_sample import CAL, LANGUAGES, ROOT, RUN, digest_file, prepare, read_json, read_rows

VERSION = "heldout-breadth-30x20-v1"
FALLBACK_NOTICE = "Falling back from WebSockets to HTTPS transport. "
WEBSOCKET_403 = (r"unexpected status 403 Forbidden: Unknown error, url: "
                 r"wss://chatgpt\.com/backend-api/codex/responses, cf-ray: [a-fA-F0-9]+-[A-Z]{3}")
RECONNECT = re.compile(r"Reconnecting\.\.\. \d+/\d+ \(" + WEBSOCKET_403 + r"\)")
TIMEOUT_RECONNECT = re.compile(
    r"Reconnecting\.\.\. [1-5]/5 \((?:request timed out|"
    r"stream disconnected before completion: idle timeout waiting for websocket)\)")
HTTPS_SWITCH = re.compile(re.escape(FALLBACK_NOTICE) + WEBSOCKET_403)
frozen_parse_events = rt.parse_events
SHORT = """ Use exactly one content paragraph, at most 120 whitespace-delimited words for English/French,
or 240 non-whitespace characters for Chinese. Put all necessary content in brief. Return an empty
content_requirements list. Preserve the premise or subject without prescribing realization. """
PROTOCOL = {
    "condition":"One concise source-only paragraph (120 words EN/FR, 240 nonspace characters ZH). Existing broad language/register and +/-15% length controls. Fresh independent writers, no author or counterpart. One source-only audit; allow one brief repair before either writer sees it.",
    "judge":"Frozen GPT-6.1 Sol medium, one isolated pass per document, one call per dimension using the complete calibrated menus. Send only text and features. Use original body and unwrapped generated text without metadata or added title. Formatting and human validity remain untested.",
    "endpoints":"Strict-structural features and dedicated Writing Style features, separately, using the frozen provisional eligibility list for each language. Exclude menu gaps and invalid answers. Exact nominal mismatch including unordered multiselects and ordinal labels; equal feature weight. Each pair uses identical available features across its six documents.",
    "analysis":"Complete triplets only. Mean of pairwise work distances within author for each source. Positive human-minus-model difference means greater human breadth. Equal author weight within language. 2000 seeded hierarchical bootstrap draws, authors resampled within genre and matched work IDs within author, weighted distinct-work pairs. Pilot intervals are pointwise across 12 contrasts. Report attrition; do not select features or replace works by outcomes.",
}

def freeze(path, data):
    if path.exists():
        if read_json(path) != data:
            raise ValueError(f"Frozen artifact mismatch: {path.name}")
    else:
        rt.atomic(path, data)

def check_protocol(policy):
    path = RUN/"protocol.json"
    pins = dict(policy["implementation"])
    for name in ("completed_timeout", "completed_reconnect", "scoring_only", "writer_hold", "work_validation", "model_list_backoff", "completed_https_transport", "generation16_scoring24", "scoring_workers", "server_error_retry", "windows_checkpoint_write"):
        change = RUN/"operational_changes"/name/"revision.json"
        if not path.exists() or not change.exists():
            continue
        revision = read_json(change)
        if (digest_file(path) != revision["original_protocol_sha256"] or
                pins["breadth_pilot.py"] != revision["updated_runner_sha256"]):
            raise ValueError("Unrecognized pilot protocol or runner revision")
        pins["breadth_pilot.py"] = revision["original_runner_sha256"]
    freeze(path, {**policy, "implementation":pins})

def writer_io_path(path):
    """Use Windows extended-length paths for nested response and temp files."""
    if os.name != "nt":
        return path
    path = path.absolute()
    name = str(path)
    prefix = "\\\\?\\"
    if name.startswith(prefix):
        return path
    if name.startswith("\\\\"):
        return type(path)(prefix + "UNC\\" + name[2:])
    return type(path)(prefix + name)

def initialize():
    sample = prepare()
    entries = sample["works"]
    counts = Counter((r["language"],r["author"]) for r in entries)
    if len(counts)!=30 or set(counts.values())!={20} or len({r["work_id"] for r in entries})!=600:
        raise ValueError("Invalid author/work allocation")
    for lang in LANGUAGES:
        if sum(l == lang for l,_ in counts) != 10:
            raise ValueError("Expected 10 authors per language")
    required = {r["work_id"]:r for r in entries}
    rows = {r["work_id"]:r for r in read_rows(ROOT/"corpus_v2/human_texts.csv") if r["work_id"] in required}
    if rows.keys() != required.keys():
        raise ValueError("Selected source missing")
    for wid, r in rows.items():
        if required[wid]["text_sha256"] != rt.digest(r["text"]) or any(required[wid][k] != r[k]
                for k in ("language","author","cohort","title","length_count")):
            raise ValueError(f"Selected source changed: {wid}")
    names = ["rubric.json","scoring_prompt.json","calibrated_rubric_v1.json","policy.json"]
    checks = read_json(CAL/"completion_verification.json")["artifacts"]
    if digest_file(CAL/"calibrated_rubric_v1.json") != checks["calibrated_rubric_v1.json"]:
        raise ValueError("Feature eligibility differs from completed calibration")
    if digest_file(CAL/"rubric.json") != read_json(CAL/"input_manifest.json")["rubric_sha256"]:
        raise ValueError("Calibrated rubric has changed")
    book = read_json(CAL/"rubric.json")
    eligible = read_json(CAL/"calibrated_rubric_v1.json")["eligible_feature_ids_by_language"]
    if judge.PROMPT != read_json(CAL/"scoring_prompt.json")["prompt"]:
        raise ValueError("Judge prompt differs from calibration")
    judge.configure_schemas(book)
    policy = {**PROTOCOL,"version":VERSION,"sample_sha256":digest_file(RUN/"sample.json"),
              "models":{"judge":judge.POLICY["model"],**{s:api.MODELS[s] for s in SOURCES[1:]}},
              "max_mirrors":{"groq":600,"cohere":600},"primary_feature_ids":feature_sets(book,eligible),
              "calibration_files":{name:digest_file(CAL/name) for name in names},
              "implementation":{name:digest_file(ROOT/"scripts"/name) for name in
                  ("breadth_pilot.py","breadth_pilot_sample.py","breadth_pilot_analysis.py","api_mirror_runtime.py",
                   "worker_runtime.py","rubric_calibration_balanced.py","rubric_calibration_balanced_analysis.py","expanded_pipeline.py")}}
    check_protocol(policy)
    table = RUN/"human_sample.csv"
    if not table.exists():
        temp = table.with_suffix(".tmp")
        fields = ["language","author","cohort","work_id","title","text_sha256","length_count","text"]
        with temp.open("w",encoding="utf-8-sig",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows[r["work_id"]] for r in entries)
        temp.replace(table)
    return rows,book,policy

def preflight(*, scoring_only=False):
    errors = {}
    try:
        rt.capabilities(rt.launcher())
    except (OSError, RuntimeError) as exc:
        errors["judge"] = str(exc)[:250]
    writers = () if scoring_only else (("groq","https://api.groq.com/openai/v1/models"),
                                       ("cohere","https://api.cohere.com/v1/models/"+api.MODELS["cohere"]))
    for s,url in writers:
        try:
            data,_ = api.request(s,url)
            ids = [m.get("id") for m in data.get("data",[])] if s=="groq" else [data.get("name")]
            if api.MODELS[s] not in ids:
                errors[s] = "Requested model absent in provider metadata"
        except (OSError, RuntimeError) as exc:
            errors[s] = str(exc)[:250]
    rt.atomic(RUN/"preflight.json",{"at":rt.now(),"model_generations":0,"errors":errors})
    if errors:
        raise RuntimeError("Live preflight blocked: "+" | ".join(f"{s}: {e}" for s,e in errors.items()))

def checkpoint(wid, stage):
    return RUN/"works"/wid/(stage+".json")

class InvalidWorkOutput(Exception):
    """A completed model reply that failed content or schema validation."""
    def __init__(self, stage, reason, job_key):
        super().__init__(reason)
        self.details = {"stage":stage,"reason":reason,"job_key":job_key}

def check_failed_output(job, stage, payload, full, model, version):
    failure = job/"failure.json"
    if (job/"result.json").exists() or not failure.exists():
        return
    saved = read_json(failure)
    if saved["classification"]!="data":
        return
    request = read_json(job/"request.json")
    if (saved["stage"]!=stage or request["stage"]!=stage or request["version"]!=version
            or request["model_requested"]!=model or request["runtime_version"]!=rt.RUNTIME_VERSION
            or request["prompt_sha256"]!=rt.digest(full)):
        raise RuntimeError(f"Recorded failure provenance mismatch at {job}")
    # Retry indices start again on each invocation. Select by the timestamp.
    attempt = max(job.glob("attempt_*"),key=lambda a:int(a.name.rsplit("_",1)[1]))
    raw = (attempt/"events.jsonl").read_text(encoding="utf-8")
    reply,_ = parse_pilot_events(raw)
    try:
        rt.validate_output(stage,json.loads(reply),payload,rt.schema_for(stage)["required"])
    except (json.JSONDecodeError,rt.WorkerDataError) as exc:
        exhausted = (saved["error"]=="JSON/schema invalid after one technical retry"
                     and attempt.name.startswith("attempt_2_") and isinstance(exc,(json.JSONDecodeError,rt.ShapeError)))
        if str(exc)==saved["error"] or exhausted:
            raise InvalidWorkOutput(stage,saved["error"],job.name) from exc
    raise RuntimeError(f"Could not reproduce recorded {stage} validation failure at {job}")

class PilotStop(threading.Event):
    """Keep the initiating worker error even if a cancelled future finishes first."""
    def __init__(self):
        super().__init__()
        self.lock = threading.Lock()
        self.failure = None

    def record(self, exc, stage, job):
        if str(exc) in {"Run stopped before CLI startup", "Run already stopped", "Run stop requested"}:
            return
        with self.lock:
            if self.failure is None:
                self.failure = (exc, stage, job)

def work_job(stage, payload, prompt, stop, tag):
    model,version = judge.POLICY["model"],VERSION+"-"+tag
    full = prompt+"\nDATA:\n"+json.dumps(payload,ensure_ascii=False)
    job = RUN/"j"/"jobs"/rt.cache_key(stage,full,model,version)
    check_failed_output(job,stage,payload,full,model,version)
    try:
        return rt.execute_job(stage,payload,prompt,rt.schema_for(stage)["required"],RUN/"j",model,version,stop)
    except rt.WorkerInfrastructureError as exc:
        if isinstance(stop, PilotStop):
            stop.record(exc,stage,job.name)
        raise
    except rt.WorkerDataError:
        check_failed_output(job,stage,payload,full,model,version)
        raise

def make_brief(row, stop):
    wid = row["work_id"]
    path = checkpoint(wid,"brief")
    if path.exists():
        return read_json(path)
    lang = row["language"]
    stage = "brief_chinese" if lang=="Chinese" else "brief"
    prompt = (generation.BRIEF_CHINESE if lang=="Chinese" else generation.BRIEF) + SHORT
    payload = {"source":row["text"],"language":lang}
    reason = ""
    for iteration in range(2):
        if iteration:
            payload = {**payload,"previous_brief":brief,"source_only_feedback":reason}
        brief = work_job(stage,payload,prompt,stop,wid)
        if not brief["source_usable"]:
            reason = brief["source_issue"]
            break
        paragraph = brief["brief"].strip()
        within = (len("".join(paragraph.split()))<=240 if lang=="Chinese" else len(paragraph.split())<=120)
        if not within or not paragraph or re.search(r"\n\s*\n",paragraph) or brief["content_requirements"]:
            reason = "Use one paragraph within the fixed length cap and an empty requirements list."
            continue
        commission = generation.commission(row,brief)
        audit = work_job("brief_audit",{"source":row["text"],"commission":commission},
                         generation.AUDIT_BRIEF,stop,wid)
        if audit["verdict"]=="pass":
            result = {"status":"complete","commission":commission,"audit":audit}
            rt.atomic(path,result)
            return result
        reason = json.dumps(audit,ensure_ascii=False)
        if audit["verdict"]=="unusable_source":
            break
    result = {"status":"unusable_brief","reason":reason}
    rt.atomic(path,result)
    return result

def make_mirror(wid, provider, commission, stop):
    path = checkpoint(wid,provider)
    if path.exists():
        return read_json(path)
    generation_root = writer_io_path(RUN/"g"/wid)
    try:
        rec = obtain_writer_result(provider,commission,generation_root,stop)
        out = rec["output"]
        saved = {"status":out["completion_status"],"text":out["text"],
                 "limitations":out["limitations"],"request_hash":rec["request_hash"]}
        folder = generation_root/"api_jobs"/rec["request_hash"]
        original = sorted(folder.glob("attempts/*/crash_replacement.json"))
        if original:
            saved["crash_replacement_for_attempts"] = [p.parent.name for p in original]
    except rt.WorkerDataError as exc:
        saved = {"status":"invalid_writer_output","text":"","reason":str(exc)[:500]}
    rt.atomic(path,saved)
    return saved

def obtain_writer_result(provider, commission, root, stop):
    # A response can reach disk just before a crash. Reparse it locally rather
    # than charging a second generation. Both writers have separate request IDs.
    for request in (root/"api_jobs").glob("*/request.json"):
        if read_json(request)["provider"] != provider:
            continue
        folder = request.parent
        if (folder/"result.json").exists() or (folder/"terminal_output_failure.json").exists():
            break
        raw = sorted(folder.glob("attempts/*/response_*.json"))
        if raw:
            out,_,_ = api.parse_response(provider,read_json(raw[0]))
            return {"output":out,"request_hash":folder.name}
        dispatch = sorted(folder.glob("attempts/*/http_*.json"))
        if dispatch:
            last = read_json(dispatch[-1])
            if last["state"]=="request_in_flight" or (last["state"]=="http_error" and not last.get("code")):
                marker = dispatch[-1].parent/"crash_replacement.json"
                approval = read_json(marker) if marker.exists() else {}
                if not (approval.get("replace_once") is True and approval.get("provider")==provider
                        and approval.get("request_hash")==folder.name
                        and approval.get("original_attempt")==dispatch[-1].parent.name
                        and approval.get("dispatch_sha256")==digest_file(dispatch[-1])):
                    raise RuntimeError(f"Unconfirmed {provider} delivery at {folder}; check provider usage before resending")
    for attempt in range(3):
        try:
            return api.generate(provider,commission,generation.MIRROR,root,stop,max_attempts=1)
        except api.ApiBlocked as exc:
            code = getattr(exc,"code",None)
            if code not in (429,500,502,503,504) or attempt==2:
                raise
            delay = getattr(exc,"retry_after",0) or (60 if code==429 else 5*2**attempt)
            if stop.wait(max(1,delay)):
                raise RuntimeError("Run stopped during provider cooldown") from exc

def score_text(wid, source, text, dimensions, stop, scoring_pool):
    path = checkpoint(wid,source+"_scores")
    if path.exists():
        return
    def score_dimension(dim, features):
        stage = "calibration_"+dim+"_0"
        payload = {"text":text,"features":features}
        output = work_job(stage,payload,judge.PROMPT,stop,wid+"-"+source)
        try:
            return judge.validation(stage,output,payload)
        except rt.WorkerDataError as exc:
            full = judge.PROMPT+"\nDATA:\n"+json.dumps(payload,ensure_ascii=False)
            key = rt.cache_key(stage,full,judge.POLICY["model"],VERSION+"-"+wid+"-"+source)
            raise InvalidWorkOutput(stage,str(exc),key) from exc

    futures = {scoring_pool.submit(score_dimension,dim,features):dim for dim,features in dimensions.items()}
    results = {}
    invalid = {}
    try:
        for future in concurrent.futures.as_completed(futures):
            dim = futures[future]
            try:
                results[dim] = future.result()
            except InvalidWorkOutput as exc:
                invalid[dim] = exc
    except BaseException:
        stop.set()
        for future in futures:
            future.cancel()
        raise
    if invalid:
        raise next(invalid[dim] for dim in dimensions if dim in invalid)
    results = {dim:results[dim] for dim in dimensions}
    rt.atomic(path,{"body_sha256":rt.digest(text),"dimensions":results})

def generate_work(row, stop):
    wid = row["work_id"]
    if checkpoint(wid,"outcome").exists() or checkpoint(wid,"writer_hold").exists():
        return
    try:
        brief = make_brief(row,stop)
    except InvalidWorkOutput as exc:
        brief = {"status":"invalid_brief_output","validation":exc.details}
        rt.atomic(checkpoint(wid,"brief"),brief)
    if brief["status"]!="complete":
        outcome = {"matched":False,"brief":brief["status"]}
        if "validation" in brief:
            outcome["validation"] = brief["validation"]
        rt.atomic(checkpoint(wid,"outcome"),outcome)
        return
    mirrors = {s:make_mirror(wid,s,brief["commission"],stop) for s in SOURCES[1:]}
    statuses = {s:m["status"] for s,m in mirrors.items()}
    if any(value!="complete" for value in statuses.values()):
        rt.atomic(checkpoint(wid,"outcome"),{"matched":False,"writers":statuses})
        return
    return scoring_triplet(row,mirrors)

def scoring_triplet(row, mirrors):
    texts = {"human":row["text"],**{s:m["text"] for s,m in mirrors.items()}}
    return row["work_id"],texts,{s:m["status"] for s,m in mirrors.items()}

def load_ready_work(row, stop):
    wid = row["work_id"]
    if stop.is_set() or checkpoint(wid,"outcome").exists() or checkpoint(wid,"writer_hold").exists():
        return
    mirrors = {}
    for source in SOURCES[1:]:
        path = checkpoint(wid,source)
        if not path.is_file():
            return
        mirror = read_json(path)
        if mirror["status"]!="complete":
            return
        mirrors[source] = mirror
    return scoring_triplet(row,mirrors)

def score_work(wid, texts, statuses, dimensions, stop, scoring_pool):
    for source,body in texts.items():
        try:
            score_text(wid,source,body,dimensions,stop,scoring_pool)
        except InvalidWorkOutput as exc:
            rt.atomic(checkpoint(wid,"outcome"),{"matched":False,"writers":statuses,
                      "scoring":"invalid_score_output","source":source,"validation":exc.details})
            return
    rt.atomic(checkpoint(wid,"outcome"),{"matched":True,"writers":statuses})

def parse_pilot_events(raw):
    """Handle known transport notices only when the CLI completed the turn."""
    if FALLBACK_NOTICE not in raw and "Reconnecting..." not in raw:
        return frozen_parse_events(raw)
    lines = [line for line in raw.split("\n") if line.strip()]
    try:
        events = [json.loads(line) for line in lines]
    except ValueError:
        return frozen_parse_events(raw)
    if not events or not all(isinstance(event,dict) for event in events):
        return frozen_parse_events(raw)
    types = [event.get("type") for event in events]
    if types[-1]!="turn.completed" or types.count("turn.completed")!=1 or types.count("turn.started")!=1:
        return frozen_parse_events(raw)
    started = types.index("turn.started")
    # The socket can reconnect directly without an explicit HTTPS switch.
    # Only discard recognized transport notices from a completed turn.
    if FALLBACK_NOTICE not in raw:
        notices = events[started+1:-2]
        final = events[-2].get("item")
        usage = events[-1].get("usage")
        # A timeout after delivery can replay the final answer. Accept that
        # case only if the two texts are identical and a timeout separates them.
        if notices and notices[0].get("type")=="item.completed":
            first = notices[0].get("item")
            if not (isinstance(first,dict) and first.get("type")=="agent_message"
                    and first.get("phase")=="final_answer" and isinstance(final,dict)
                    and first.get("text")==final.get("text")
                    and any(TIMEOUT_RECONNECT.fullmatch(str(e.get("message"))) for e in notices[1:])):
                return frozen_parse_events(raw)
            notices = notices[1:]
        if (notices and types[-2]=="item.completed" and isinstance(final,dict)
                and final.get("type")=="agent_message" and final.get("phase")=="final_answer"
                and isinstance(final.get("text"),str) and final["text"].strip()
                and isinstance(usage,dict) and type(usage.get("output_tokens")) is int
                and usage["output_tokens"]>0
                and not any(isinstance(e.get("item"),dict) and e["item"].get("type")=="agent_message"
                            for e in events[:started+1])
                and all(set(e)=={"type","message"} and e["type"]=="error"
                        and (RECONNECT.fullmatch(str(e["message"])) or
                             TIMEOUT_RECONNECT.fullmatch(str(e["message"]))) for e in notices)):
            return frozen_parse_events("\n".join(lines[:started+1]+lines[-2:]))
        return frozen_parse_events(raw)
    for index in range(started+1,len(events)-2):
        event = events[index]
        item = event.get("item")
        if (event.get("type")!="item.completed" or not isinstance(item,dict) or item.get("type")!="error"
                or not HTTPS_SWITCH.fullmatch(str(item.get("message","")))):
            continue
        if not any(e.get("type")=="item.completed" and isinstance(e.get("item"),dict)
                   and e["item"].get("type")=="agent_message" for e in events[index+1:-1]):
            break
        # Remove only the CLI's adjacent handshake notices. All other events,
        # including terminal errors, real tool use and the final reply, stay.
        first = index
        while first>started+1:
            previous = events[first-1]
            if (set(previous)!={"type","message"} or previous["type"]!="error"
                    or not RECONNECT.fullmatch(str(previous["message"]))):
                break
            first -= 1
        return frozen_parse_events("\n".join(lines[:first]+lines[index+1:]))
    return frozen_parse_events(raw)

CATALOG_429 = re.compile(r"\S+ ERROR codex_models_manager::manager: failed to refresh available models: "
                         r"exceeded retry limit, last status: 429 Too Many Requests, request id: [\w-]+")

def catalog_throttled_before_turn(attempt):
    stderr = (attempt/"stderr.txt").read_text(encoding="utf-8",errors="replace").splitlines()
    if not stderr or not all(CATALOG_429.fullmatch(line) for line in stderr):
        return False
    try:
        events = [json.loads(line) for line in (attempt/"events.jsonl").read_text(encoding="utf-8").split("\n") if line.strip()]
    except ValueError:
        return False
    return len(events)==1 and isinstance(events[0],dict) and events[0].get("type")=="thread.started"

class CliLaunchPacer:
    """Space CLI starts and share a cooldown when the model catalog is busy."""
    def __init__(self, launch, interval=1.5):
        self.launch = launch
        self.interval = interval
        self.next_start = 0.
        self.lock = threading.Lock()

    def wait_for_slot(self, stop):
        while not stop.is_set():
            with self.lock:
                now = time.monotonic()
                delay = self.next_start-now
                if delay<=0:
                    self.next_start = now+self.interval
                    return
            stop.wait(delay)
        raise rt.WorkerInfrastructureError("Run stopped before CLI startup")

    def run(self, cmd, prompt, cwd, attempt, stop):
        for retry in range(3):
            self.wait_for_slot(stop)
            try:
                code = self.launch(cmd,prompt,cwd,attempt,stop)
            except rt.WorkerInfrastructureError as exc:
                if not str(exc).startswith("Allowance/auth error during worker") or not catalog_throttled_before_turn(attempt):
                    raise
            else:
                if not catalog_throttled_before_turn(attempt):
                    return code
            if retry==2:
                raise rt.WorkerInfrastructureError("Model catalog still returned HTTP 429 before turn start after two cooldowns")
            delay = 60*(retry+1)
            with self.lock:
                self.next_start = max(self.next_start,time.monotonic()+delay)
            saved = attempt/f"catalog_throttle_{retry+1}"
            saved.mkdir()
            for name in ("events.jsonl","stderr.txt"):
                (attempt/name).replace(saved/name)
            rt.atomic(saved/"cooldown.json",{"at":rt.now(),"seconds":delay,"turn_started":False})

@contextmanager
def pilot_runtime(workers, stop=None):
    # The shared API runtime defaults to one writer per provider. Scope the
    # pilot's combined cap to this coordinator and restore the original locks.
    previous = {provider:api.LOCKS[provider] for provider in SOURCES[1:]}
    previous_parser = rt.parse_events
    previous_launch = rt.run_process
    if workers:
        api.LOCKS.update(dict.fromkeys(previous,threading.BoundedSemaphore(workers)))
    rt.parse_events = parse_pilot_events
    rt.run_process = CliLaunchPacer(previous_launch).run
    try:
        yield
    except rt.WorkerInfrastructureError:
        # Pool shutdown has now joined the worker that set the stop event.
        if isinstance(stop, PilotStop) and stop.failure is not None:
            cause, stage, key = stop.failure
            raise rt.WorkerInfrastructureError(f"{stage} (job {key}): {cause}") from cause
        raise
    finally:
        api.LOCKS.update(previous)
        rt.parse_events = previous_parser
        rt.run_process = previous_launch

def run(rows, book, workers, scoring_workers):
    dimensions = {d["id"]:judge.scoring_features(book,d["id"]) for d in book["dimensions"]}
    stop = PilotStop()
    # Take one work from every author before taking their next work.
    by_author = defaultdict(list)
    for r in rows.values():
        by_author[r["author"],r["language"]].append(r)
    ordered = [r for band in zip(*(by_author[k] for k in sorted(by_author))) for r in band]
    prepare_work = generate_work if workers else load_ready_work
    work_slots = max(workers,1)  # One local checkpoint reader in scoring-only mode.
    # Work coordinators assemble score checkpoints. Only the dimension pool
    # issues scoring calls, so waiting on a score never occupies a writer slot.
    with (pilot_runtime(workers,stop),
          concurrent.futures.ThreadPoolExecutor(max_workers=scoring_workers) as scoring_pool,
          concurrent.futures.ThreadPoolExecutor(max_workers=scoring_workers) as score_coordinators,
          concurrent.futures.ThreadPoolExecutor(max_workers=work_slots) as work_pool):
        work = iter(ordered)
        generating = {work_pool.submit(prepare_work,r,stop) for r in itertools.islice(work,work_slots)}
        scoring = set()
        try:
            while generating or scoring:
                done,_ = concurrent.futures.wait(generating | scoring,return_when=concurrent.futures.FIRST_COMPLETED)
                for future in done & scoring:
                    future.result()
                scoring.difference_update(done)
                finished = done & generating
                for future in finished:
                    triplet = future.result()
                    if triplet is not None:
                        scoring.add(score_coordinators.submit(score_work,*triplet,dimensions,stop,scoring_pool))
                generating.difference_update(finished)
                generating.update(work_pool.submit(prepare_work,r,stop) for r in itertools.islice(work,len(finished)))
        finally:
            stop.set()
            for future in generating | scoring:
                future.cancel()

def evaluate(rows, book, policy):
    features = {f["id"]:f for f in book["features"]}
    grouped = defaultdict(list)
    attrition = []
    validity = defaultdict(Counter)
    for wid,row in rows.items():
        key = (row["language"],row["author"],"blog" if row["cohort"]=="blog_extension" else "literary")
        triplets = grouped[key]
        outcome = checkpoint(wid,"outcome")
        if not outcome.exists():
            raise ValueError("Analysis pending: the fixed panel has unresolved works")
        result = read_json(outcome)
        if not result["matched"]:
            attrition.append({"work_id":wid,"language":row["language"],"author":row["author"],**result})
            continue
        triplet = {}
        for s in SOURCES:
            stored = read_json(checkpoint(wid,s+"_scores"))
            body = row["text"] if s=="human" else read_json(checkpoint(wid,s))["text"]
            if stored["body_sha256"]!=rt.digest(body):
                raise ValueError("Score body checksum mismatch")
            outs = stored["dimensions"]
            if set(outs)!={d["id"] for d in book["dimensions"]}:
                raise ValueError("Score dimension coverage mismatch")
            for dim,out in outs.items():
                judge.validation("calibration_"+dim+"_0",out,{})
            triplet[s], inv, gaps = canonical_answers(outs.values(),features)
            validity[row["language"]+"/"+s].update(invalid=inv,menu_gaps=gaps,documents=1)
        triplets.append(triplet)
    results = analyze_groups(grouped,policy["primary_feature_ids"])
    results.update({"sample_sha256":policy["sample_sha256"],"target":len(rows),
                    "matched_triplets":len(rows)-len(attrition),"excluded_works":attrition,
                    "validity":dict(validity),"intervals":"pointwise exploratory; 12 comparisons"})
    rt.atomic(RUN/"breadth_results.json",results)
    print(json.dumps(results["language_results"],ensure_ascii=False,indent=2))
    return results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("prepare","preflight","run","score","analyze","status"),
                        help="score runs only the judge on works with both writer texts saved")
    parser.add_argument("--workers",type=int,choices=range(1,17),default=16,
                        help="Maximum concurrent generation workers across both providers (default 16)")
    parser.add_argument("--scoring-workers",type=int,choices=range(1,25),default=24,
                        help="Maximum simultaneous dimension scoring calls across all works (default 24)")
    args = parser.parse_args()
    if args.command=="status":
        from breadth_pilot_status import snapshot
        print(json.dumps(snapshot(RUN),ensure_ascii=False,indent=2))
        return
    generation.RUN = RUN
    with generation.RunLock():
        rows,book,policy = initialize()
        if args.command=="prepare":
            print(f"Frozen {len(rows)} works, protocol and full-text export.")
            return
        scoring_only = args.command=="score"
        if args.command in ("preflight","run","score"):
            preflight(scoring_only=scoring_only)
        if args.command in ("run","score"):
            workers = 0 if scoring_only else args.workers
            try:
                rt.atomic(RUN/"worker_counts.json",{"preflight_at":read_json(RUN/"preflight.json")["at"],
                          "pid":os.getpid(),"work_slots":workers,"scoring_slots":args.scoring_workers})
                print(f"Using {workers} generator workers and {args.scoring_workers} scoring workers.",flush=True)
                run(rows,book,workers,args.scoring_workers)
                if scoring_only:
                    print("Finished scoring the available matched texts.",flush=True)
            except Exception as exc:
                rt.atomic(RUN/"last_run_error.json",{"at":rt.now(),"type":type(exc).__name__,"error":str(exc)[:400]})
                raise
        if args.command in ("run","analyze"):
            remaining = [wid for wid in rows if not checkpoint(wid,"outcome").exists()]
            if remaining and all(checkpoint(wid,"writer_hold").exists() for wid in remaining):
                print(f"Analysis pending. All other works are resolved. Works on hold: {len(remaining)}.")
                return
            evaluate(rows,book,policy)

if __name__=="__main__":
    main()
