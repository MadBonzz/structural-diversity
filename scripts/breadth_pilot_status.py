"""Read progress from the coordinator lock and durable checkpoints."""
import errno
import json
import os
from collections import Counter
from datetime import datetime, timezone


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def coordinator(root):
    path = root / "coordinator.lock"
    if not path.exists():
        return "not started"
    with path.open("rb") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBRLCK, 1)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                fcntl.flock(lock, fcntl.LOCK_UN)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                return "running"
            raise
    return "stopped"


def snapshot(root):
    works = root / "works"
    counts = {}
    for stage in ("brief", "groq", "cohere"):
        counts[stage] = Counter(read(p)["status"] for p in works.glob(f"*/{stage}.json"))
    outcomes = Counter("matched" if read(p)["matched"] else "excluded"
                       for p in works.glob("*/outcome.json"))
    stages = Counter()
    for request in (root / "j/jobs").glob("*/request.json"):
        if (request.parent / "result.json").is_file():
            stage = read(request)["stage"]
            stages["scoring_dimension" if stage.startswith("calibration_") else stage] += 1
    results = root / "breadth_results.json"
    status = {"checked_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "coordinator":coordinator(root), "target_works":600, "work_checkpoints":counts,
              "completed_worker_calls":stages, "work_outcomes":outcomes, "analysis_saved":results.is_file()}
    status["works_on_hold"] = sum(not (p.parent/"outcome.json").exists() for p in works.glob("*/writer_hold.json"))
    for name in ("preflight", "last_run_error"):
        path = root / (name+".json")
        if path.is_file():
            status[name] = read(path)
    config = root / "worker_counts.json"
    if status["coordinator"] == "running" and config.is_file():
        counts = read(config)
        if counts["preflight_at"] == status.get("preflight", {}).get("at"):
            status["worker_limits"] = {"work":counts["work_slots"],"scoring":counts["scoring_slots"]}
    return status
