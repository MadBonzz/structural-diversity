"""Read-only terminal monitor for the matched breadth pilot."""
import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta

import breadth_pilot as pilot
from breadth_pilot_sample import CAL, RUN, read_json, read_rows
from breadth_pilot_status import coordinator

NAMES = {"human": "Human", "groq": "GPT-OSS", "cohere": "Aya"}


class Monitor:
    def __init__(self):
        self.works = {w["work_id"]: w["language"] for w in read_json(RUN/"sample.json")["works"]}
        book = read_json(CAL/"rubric.json")
        self.dims = {d["id"]: pilot.judge.scoring_features(book, d["id"]) for d in book["dimensions"]}
        self.originals = {r["work_id"]: r["text"] for r in read_rows(RUN/"human_sample.csv")}
        self.results = {}
        self.keys = {}
        self.history = deque()

    def pending_keys(self, wid, source, body):
        # Reconstruct the exact dimension cache keys once per unfinished text.
        # Never call initialize(), execute_job() or any provider from this view.
        if (wid, source) not in self.keys:
            version = f"{pilot.VERSION}-{wid}-{source}"
            keys = []
            for dim, features in self.dims.items():
                data = json.dumps({"text": body, "features": features}, ensure_ascii=False)
                keys.append(pilot.rt.cache_key("calibration_"+dim+"_0", pilot.judge.PROMPT+"\nDATA:\n"+data,
                                              pilot.judge.POLICY["model"], version))
            self.keys[wid, source] = keys
        return self.keys[wid, source]

    def snapshot(self):
        counts, sources, languages = Counter(), Counter(), defaultdict(Counter)
        needed = set()
        for wid, language in self.works.items():
            row = languages[language]
            folder = RUN/"works"/wid
            if wid not in self.results and (folder/"outcome.json").is_file():
                self.results[wid] = read_json(folder/"outcome.json")["matched"]
            if wid in self.results:
                if self.results[wid]:
                    counts["matched"] += 1
                    row["matched"] += 1
                    row["eligible"] += 1
                    sources.update(pilot.SOURCES)
                else:
                    counts["excluded"] += 1
                continue
            if (folder/"writer_hold.json").is_file():
                counts["held"] += 1
                continue
            texts = {"human": self.originals[wid]}
            for source in pilot.SOURCES[1:]:
                path = folder/(source+".json")
                if path.is_file():
                    doc = read_json(path)
                    if doc["status"] == "complete":
                        texts[source] = doc["text"]
            if len(texts) != len(pilot.SOURCES):
                counts["waiting"] += 1
                continue
            counts["pending"] += 1
            row["eligible"] += 1
            for source, body in texts.items():
                if (folder/(source+"_scores.json")).is_file():
                    sources[source] += 1
                else:
                    needed.update(self.pending_keys(wid, source, body))

        # A job folder may exist before its result. Count only committed files.
        jobs = RUN/"j/jobs"
        if needed and jobs.is_dir():
            with os.scandir(jobs) as entries:
                for entry in entries:
                    if entry.name in needed and (jobs/entry.name/"result.json").is_file():
                        needed.remove(entry.name)
        counts["eligible"] = counts["matched"] + counts["pending"]
        counts["total"] = counts["eligible"] * len(pilot.SOURCES) * len(self.dims)
        counts["remaining"] = len(needed)
        return counts, sources, languages

    def display(self, interval):
        c, sources, languages = self.snapshot()
        state = coordinator(RUN)
        config = read_json(RUN/"worker_counts.json") if (RUN/"worker_counts.json").is_file() else {}
        running = state == "running"
        now = datetime.now().astimezone()
        eligible = c["eligible"]
        done = c["total"] - c["remaining"]
        fraction = done / c["total"] if c["total"] else 0
        filled = int(32 * fraction)
        lines = [f"BREADTH PILOT     {state.upper()}     {now:%b %d  %I:%M:%S %p %Z}"]
        if running and config:
            lines.append(f"Worker limits     {config['scoring_slots']} scoring   {config['work_slots']} generation")
        lines += ["", f"Judge calls       {done:,} / {c['total']:,}   ({fraction:.1%})",
                  "                  [" + "#"*filled + "-"*(32-filled) + f"]   {c['remaining']:,} left"]
        stamp = time.monotonic()
        session = (config.get("preflight_at"), state, c["total"])
        if self.history and self.history[-1][0] != session:
            self.history.clear()
        self.history.append((session, stamp, done))
        while len(self.history) > 2 and stamp - self.history[1][1] >= 300:
            self.history.popleft()
        _, start, first = self.history[0]
        elapsed = stamp - start
        if interval and running and c["remaining"]:
            speed = (done - first) * 60 / elapsed if elapsed >= 30 else None
            if speed and speed > 0:
                end = now + timedelta(minutes=c["remaining"]/speed)
                lines.append(f"Recent rate       {speed:.1f} calls/min   Estimated finish {end:%b %d %I:%M %p}")
            else:
                lines.append("Recent rate       Measuring..." if speed is None else "Recent rate       No new scores in this window")
        lines += ["", f"Complete texts    {sum(sources.values()):,} / {eligible*len(pilot.SOURCES):,}",
                  "                  " + "   ".join(f"{NAMES[s]} {sources[s]}" for s in pilot.SOURCES),
                  f"Matched works     {c['matched']} / {eligible}   ({c['pending']} pending)"]
        for language, row in sorted(languages.items()):
            lines.append(f"  {language:<16}{row['matched']} / {row['eligible']}")
        lines += ["", f"Excluded {c['excluded']}   Held {c['held']}   Waiting for writers {c['waiting']}",
                  "A match requires all three texts. Each text needs " + str(len(self.dims)) + " judge calls."]
        if not running and c["pending"]:
            lines.append("Scoring is stopped with unfinished works.")
            if (RUN/"last_run_error.json").is_file():
                err = read_json(RUN/"last_run_error.json")
                if err["at"] >= config.get("preflight_at", ""):
                    lines.append("Last error: " + err["error"])
        if interval:
            lines += ["", f"Refresh every {interval}s   Ctrl+C closes this monitor only."]
        return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Print a single snapshot and exit.")
    parser.add_argument("--interval", type=int, default=10, help="Seconds between refreshes (default 10).")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("Use a positive refresh interval.")
    try:
        if not args.once:
            print("Reading local score checkpoints...", flush=True)
        monitor = Monitor()
        while True:
            view = monitor.display(0 if args.once else args.interval)
            if not args.once and sys.stdout.isatty():
                if os.name == "nt":
                    os.system("cls")
                else:
                    print("\033[2J\033[H", end="")
            print(view, flush=True)
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nMonitor closed.")


if __name__ == "__main__":
    main()
