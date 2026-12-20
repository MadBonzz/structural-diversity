"""Offline analysis of RQ1–RQ3. No generation, scoring or changes to pilot checkpoints."""
import argparse
import csv
import hashlib
import json
import platform
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

import breadth_detector as det
import breadth_pilot as pilot
from breadth_pilot_analysis import SOURCES, analyze_groups, breadth, canonical_answers, pair_distances
from breadth_pilot_sample import RUN, digest_file, read_json
from breadth_pilot_status import coordinator

OUTPUT = RUN / "research"


def inventory(rows):
    states = {}
    for wid in rows:
        outcome = pilot.checkpoint(wid, "outcome")
        hold = pilot.checkpoint(wid, "writer_hold")
        if outcome.is_file():
            result = read_json(outcome)
            if type(result.get("matched")) is not bool:
                raise ValueError(f"Invalid outcome for {wid}")
            state = "matched" if result["matched"] else "excluded"
        elif hold.is_file():
            result = read_json(hold)
            if result.get("work_id") != wid or result.get("provider") not in SOURCES[1:]:
                raise ValueError(f"Invalid writer hold for {wid}")
            state = "held"
        else:
            state, result = "pending", {}
        states[wid] = (state, result)
    return states


def ready(rows, wait):
    while True:
        states = inventory(rows)
        counts = Counter(s for s, _ in states.values())
        running = coordinator(RUN) == "running"
        if not counts["pending"] and not running:
            return states
        msg = f"{counts['matched']} matched, {counts['excluded']} excluded, {counts['held']} held, {counts['pending']} pending"
        if not running or not wait:
            raise SystemExit(f"Analysis deferred ({msg}). Use check for RQ1 or interim for all three RQs on completed matches.")
        print(f"Waiting for the pilot coordinator. {msg}", flush=True)
        time.sleep(60)


def validate_score(stored, body, dimensions, features):
    if stored["body_sha256"] != pilot.rt.digest(body):
        raise ValueError("Score body checksum mismatch")
    outputs = stored["dimensions"]
    if set(outputs) != dimensions:
        raise ValueError("Score dimension coverage mismatch")
    for dim, out in outputs.items():
        pilot.judge.validation("calibration_" + dim + "_0", out, {})
    return canonical_answers(outputs.values(), features)


def read_groups(rows, book, states):
    features = {f["id"]: f for f in book["features"]}
    dimensions = {d["id"] for d in book["dimensions"]}
    groups, counts, validity = defaultdict(list), defaultdict(Counter), defaultdict(Counter)
    records = []
    for wid, row in rows.items():
        lang = row["language"]
        key = (lang, row["author"], "blog" if row["cohort"] == "blog_extension" else "literary")
        groups.setdefault(key, [])
        state, outcome = states[wid]
        counts[key][state] += 1
        record = dict(language=lang, author=key[1], cohort=key[2], work_id=wid, state=state)
        records.append(record)
        if state != "matched":
            if outcome:
                record["detail"] = outcome
            continue
        triplet = {}
        wc = pilot.generation.conditions(row)
        saved = read_json(pilot.checkpoint(wid, "brief"))["commission"]["writing_conditions"]
        if any(saved[k] != wc[k] for k in ("length_unit", "approximate_length_min", "approximate_length_max")):
            raise ValueError(f"Requested length differs from source for {wid}")
        if outcome.get("writers") != {s: "complete" for s in SOURCES[1:]}:
            raise ValueError(f"Incomplete matched outcome for {wid}")
        for s in SOURCES:
            if s == "human":
                body = row["text"]
            else:
                doc = read_json(pilot.checkpoint(wid, s))
                if doc["status"] != "complete":
                    raise ValueError(f"Invalid matched writer checkpoint for {wid}/{s}")
                body = doc["text"]
            raw = pilot.checkpoint(wid, s + "_scores").read_bytes()
            triplet[s], invalid, gaps = validate_score(json.loads(raw), body, dimensions, features)
            length = (sum("\u3400" <= c <= "\u9fff" for c in body) if lang == "Chinese"
                      else len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", body)))
            in_range = wc["approximate_length_min"] <= length <= wc["approximate_length_max"]
            validity[lang + "/" + s].update(documents=1, invalid=invalid, menu_gaps=gaps,
                                             outside_length_range=int(not in_range))
            record[s] = dict(score_sha256=hashlib.sha256(raw).hexdigest(), length=length, in_range=in_range,
                             short=length < wc["approximate_length_min"], long=length > wc["approximate_length_max"])
        groups[key].append((wid, triplet))
    if len(set(a[1].casefold() for a in groups)) != len(groups):
        raise ValueError("Author crosses strata, check fold assignments")
    return groups, counts, validity, records


def length_checks(groups, panels, records):
    """Descriptive sensitivity, retaining the original six-document availability rule."""
    matched = {r["work_id"]: r for r in records if r["state"] == "matched"}
    both = sum(all(r[s]["in_range"] for s in SOURCES[1:]) for r in matched.values())
    rows = []
    for lang, panel in panels.items():
        for i, s in enumerate(SOURCES[1:], 1):
            selected = [r for r in matched.values() if r["language"] == lang]
            ratios = [r[s]["length"] / r["human"]["length"] for r in selected]
            subset = [[t for wid, t in docs if matched[wid][s]["in_range"]]
                      for a, docs in groups.items() if a[0] == lang]
            row = dict(language=lang, source=s, total=len(ratios), in_range=sum(map(len, subset)),
                       short=sum(r[s]["short"] for r in selected), long=sum(r[s]["long"] for r in selected),
                       median_ratio=statistics.median(ratios) if ratios else None)
            for family, ids in panel.items():
                values = [breadth(pair_distances(docs, ids)[0]) for docs in subset if len(docs) >= 2]
                gaps = [v[0]-v[i] for v in values if v is not None]
                row[family] = dict(authors=len(gaps), gap=statistics.fmean(gaps) if gaps else None)
            rows.append(row)
    return dict(both_in_range=both, by_model=rows)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def export_predictions(out, predicted, bags, authors, folds):
    write_json(out / "collections.json", bags)
    with (out / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["train", "n", "method", "author_index", "fold", "source", "draw", "p_ai"])
        for (train, n, method), values in predicted.items():
            for i, key in enumerate(authors):
                for j, source in enumerate(SOURCES):
                    for r, p in enumerate(values[i, j]):
                        writer.writerow([train, n, method, i, folds[key], source, r, float(p)])


def run_analysis(mode, wait):
    import breadth_rq_report as report
    for name in ("sample.json", "protocol.json", "human_sample.csv"):
        if not (RUN / name).is_file():
            raise SystemExit(f"Missing frozen pilot input {name}")
    rows, book, policy = pilot.initialize()
    fit_detector = mode in ("interim", "analyze")
    states = ready(rows, wait) if mode == "analyze" else inventory(rows)
    checked = pilot.rt.now()
    totals = Counter(s for s, _ in states.values())
    print(f"Validating {totals['matched']} matched triplets from {len(rows)} works.", flush=True)
    groups, counts, validity, records = read_groups(rows, book, states)
    panels = policy["primary_feature_ids"]
    panel = det.common_panel(panels)
    coverage, folds = det.layout(groups)
    authors = sorted(folds)
    sizes = [n for n, entry in coverage.items() if entry["supported"]]
    if fit_detector and (len(sizes) < 2 or len(set(folds.values())) != det.FOLDS):
        raise SystemExit("Insufficient author coverage for the planned detector.")
    scripts = {p.name: digest_file(p) for p in (Path(__file__), Path(det.__file__), Path(report.__file__))}
    manifest = dict(mode=mode, snapshot_utc=checked, counts=dict(totals), protocol_sha256=digest_file(RUN/"protocol.json"),
                    sample_sha256=policy["sample_sha256"], models=policy["models"], scripts=scripts,
                    python=platform.python_version(), numpy=det.np.__version__, coverage=coverage,
                    detector_panel=panel, detector_authors=len(authors), sizes=sizes, folds=det.FOLDS,
                    repeats=det.REPEATS, seed=det.SEED, ridge=det.RIDGE, validity=dict(validity),
                    length_checks=length_checks(groups, panels, records),
                    records_sha256=pilot.rt.digest(json.dumps(records, sort_keys=True)))
    out = OUTPUT / (mode + "_" + checked[:19].replace(":", "-"))
    out.mkdir(exist_ok=False, parents=True)
    write_json(out / "works.json", records)
    write_json(out / "manifest.json", manifest)
    author_rows = []
    for a in sorted(groups):
        author_rows.append(dict(language=a[0], author=a[1], cohort=a[2],
                                **{k: counts[a][k] for k in ("matched", "held", "excluded", "pending")},
                                author_index=authors.index(a) if a in folds else "", fold=folds.get(a, "")))
    write_csv(out / "authors.csv", author_rows)
    print("Estimating paired breadth with the frozen pilot analysis.", flush=True)
    rq1 = analyze_groups({k: [t for _, t in v] for k, v in groups.items()}, panels)
    write_json(out / "rq1.json", rq1)
    scores, contrasts = [], []
    if fit_detector:
        print(f"Fitting author-held-out classifiers on {len(authors)} groups at N = {sizes}.", flush=True)
        lengths = {r["work_id"]: {s: r[s]["length"] for s in SOURCES} for r in records if r["state"] == "matched"}
        predicted, bags = det.predictions(groups, authors, folds, panel, sizes, lengths=lengths)
        scores, contrasts = det.evaluate(predicted, authors)
        export_predictions(out, predicted, bags, authors, folds)
        write_csv(out / "metrics.csv", scores)
        write_csv(out / "comparisons.csv", contrasts)
        report.plot(out / "detection.svg", scores, sizes, len(authors))
    report.render(out / "report.md", manifest, rq1, scores, contrasts)
    print(out / "report.md", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "interim", "analyze"],
                        help="check runs RQ1 only. interim runs RQ1–RQ3 on current matches. analyze requires a resolved pilot apart from holds.")
    parser.add_argument("--wait", action="store_true", help="Wait for an active pilot, exiting if it stops prematurely.")
    args = parser.parse_args()
    if args.wait and args.mode != "analyze":
        parser.error("--wait is for analyze only")
    run_analysis(args.mode, args.wait)


if __name__ == "__main__":
    main()
