"""Freeze held-out works using metadata and source text only."""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "breadth_pilot"
CAL = ROOT / "analysis_exploration_360/calibration_author30_v2"
LANGUAGES = ("English", "French", "Chinese")
SEED = "heldout-breadth-30x20-20261126-v1"
OLD_RUNS = ("analysis_run", "analysis_api_run", "analysis_v2_run", "analysis_exploration_360")

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def read_rows(path):
    csv.field_size_limit(20_000_000)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

def digest_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def ranked(*parts):
    return hashlib.sha256(json.dumps([SEED, *parts], ensure_ascii=False).encode()).digest()

def grams(body, language):
    lower = body.casefold()
    if language == "Chinese":
        text = "".join(lower.split())
        return {text[i:i+13] for i in range(len(text)-12)}
    words = re.findall(r"\w+", lower)
    return {" ".join(words[i:i+13]) for i in range(len(words)-12)}

def work_title(row):
    return (row["author"].casefold(), " ".join(row["title"].casefold().split()))

def collisions(candidates, history, lang):
    # Exact 13-unit shingles. Build the inverted index only for candidate works.
    postings = defaultdict(list)
    sizes = {}
    for row in candidates:
        features = grams(row["text"], lang)
        sizes[row["work_id"]] = len(features)
        for feature in features:
            postings[feature].append(row["work_id"])

    def matching(body):
        features = grams(body, lang)
        hits = Counter(wid for g in features for wid in postings.get(g, ()))
        return {wid for wid, overlap in hits.items()
                if 5*overlap >= 4*min(len(features), sizes[wid])}

    prior_matches = {}
    for row in history:
        for wid in matching(row["text"]):
            prior_matches.setdefault(wid, row["work_id"])
    neighbors = {row["work_id"]: matching(row["text"]) - {row["work_id"]}
                 for row in candidates if row["work_id"] not in prior_matches}
    return prior_matches, neighbors

def prepare():
    from worker_runtime import atomic
    full = ROOT / "corpus_v2/human_texts.csv"
    corpus_hash = digest_file(full)
    if corpus_hash != read_json(ROOT / "corpus_v2/checksums.json")["human_texts.csv"]:
        raise ValueError("Corpus checksum differs from the v2 release")
    frozen = RUN / "sample.json"
    if frozen.exists():
        sample = read_json(frozen)
        if sample["canonical_sha256"] != corpus_hash or sample["seed"] != SEED:
            raise ValueError("Saved sample belongs to another corpus or protocol")
        return sample
    corpus = list(read_rows(full))
    excluded = set(read_json(CAL / "future_exclusions.json")["work_ids"])
    exclusions_by_run = {}
    for name in OLD_RUNS:
        old = ROOT / name
        ids = set(read_json(old / "corpus/generation_sample.json")["work_ids"])
        ids.update(p.name for p in (old / "works").iterdir() if p.is_dir())
        exclusions_by_run[name] = len(ids)
        excluded.update(ids)
    excluded.update(row["work_id"] for row in read_rows(ROOT / "planning/rubric_exploration/exposure.csv"))
    archive = ROOT / "analysis_run/corpus/expanded_human_texts.csv"
    history = {}
    known_ids = set()
    for rows in (read_rows(archive), corpus):
        for row in rows:
            if row["work_id"] in excluded:
                known_ids.add(row["work_id"])
                history[row["language"],row["text_sha256"]] = {
                    k:row[k] for k in ("work_id","author","title","language","text","text_sha256")}
    if excluded - known_ids:
        raise ValueError(f"Historical work IDs could not be resolved: {sorted(excluded-known_ids)}")
    selected = []
    audit = {}
    for lang in LANGUAGES:
        old = [r for r in history.values() if r["language"] == lang]
        titles = {work_title(row) for row in old}
        hashes = {r["text_sha256"] for r in old}
        pool = [row for row in corpus if row["language"] == lang and row["work_id"] not in excluded
                and row["text_sha256"] not in hashes and work_title(row) not in titles]
        prior, neighbors = collisions(pool, old, lang)
        authors = defaultdict(list)
        for row in pool:
            if row["work_id"] not in prior:
                group = "blog" if row["cohort"] == "blog_extension" else "historical literary prose"
                authors[group,row["author"]].append(row)
        taken = set()
        for cohort in ("blog", "historical literary prose"):
            picked = 0
            for _, author in sorted((k for k in authors if k[0] == cohort), key=lambda k:ranked(lang,*k)):
                works = []
                ids = set()
                for row in sorted(authors[cohort,author], key=lambda r:ranked(r["work_id"])):
                    wid = row["work_id"]
                    if not (neighbors[wid] & (taken | ids)):
                        ids.add(wid)
                        works.append({k:row[k] for k in ("language","author","cohort","work_id","title","text_sha256","length_count")})
                    if len(works) == 20:
                        break
                if len(works) == 20:
                    taken.update(ids)
                    selected.extend(works)
                    picked += 1
                if picked == 5:
                    break
            if picked != 5:
                raise ValueError(f"Insufficient eligible authors in {lang}/{cohort}")
        audit[lang] = {"prior_unique_bodies":len(old), "remaining_after_id_hash_title":len(pool),
                       "additional_shingle_exclusions":prior, "selected":len(taken)}
    sample = {"seed":SEED, "canonical_sha256":corpus_hash,
              "rule":"5 blog and 5 literary authors per language, 20 works each, deterministic hash order. Exclude all earlier frozen samples, prior work folders, initial probe/excerpt ledger, matching IDs, body hashes, same-author titles, and >=80% containment of the smaller set of same-language 13-unit shingles. Apply shingle rule within selected panel too.",
              "prior_ids_by_run":exclusions_by_run, "union_prior_ids":len(excluded), "audit":audit, "works":selected}
    RUN.mkdir(exist_ok=True)
    atomic(frozen, sample)
    return sample

if __name__ == "__main__":
    panel = prepare()
    print(f"Frozen {len(panel['works'])} held-out works in {RUN}")
