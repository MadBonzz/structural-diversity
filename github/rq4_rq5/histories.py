"""Screen local human histories and derive first-parent file trajectories. Standard library only."""
import csv
import datetime as dt
import json
import re
import statistics as stat
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
GITHUB = HERE.parent
AUDIT = GITHUB/"milestone_audit"
LIMIT = dt.datetime(2022, 1, 1, tzinfo=dt.timezone.utc)


def rows(file):
    with file.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def write(file, seq):
    assert seq
    with (HERE/file).open("w", encoding="utf-8-sig", newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(seq[0]))
        w.writeheader()
        w.writerows(seq)


def role(name):
    p = name.lower().split("/")
    f = p[-1]
    dirs=set(p[:-1])
    if dirs & {"node_modules","vendor","third_party","third-party","dist","build","out","target","generated","deps","external","coverage","testdata","fixtures","__snapshots__",".venv"} or re.search(r"\.(min|bundle|generated|pb)\.(js|ts|go|css)$", f):
        return "ignored"
    if f.endswith((".md",".rst",".adoc",".mdx")) or f in ("readme","changelog","changes","authors"):
        return "docs"
    if f.endswith((".go",".py",".js",".cjs",".mjs",".jsx",".ts",".mts",".tsx",".rs",".c",".cc",".cpp",".h",".java",".rb",".vue",".svelte")):
        if dirs & {"test","tests","__tests__","spec","specs","testing","e2e"} or re.search(r"(^test_|[._-](test|spec)s?\.|_test\.|^tests?\.)",f):
            return "test"
        if dirs & {"examples","example","demos","demo","docs","samples"} or f.endswith(".d.ts"):
            return "ignored"
        return "code"
    if ".github" in dirs or f in {".travis.yml","makefile","dockerfile","go.mod","go.sum","requirements.txt","package.json","pyproject.toml","cargo.toml"}:
        return "build"
    return "other"


def screen():
    record=[]
    eligible={}
    for r in rows(GITHUB/"repository_versions.csv"):
        repo=r["repo"]
        reason=""
        n=int(r["mainline_commits_examined"] or 0)
        if r["screening_recommendation"]!="priority_candidate":
            reason="attribution unresolved"
        elif float(r["dominant_nonbot_fraction"] or 0)!=1:
            reason="dominant nonbot share below one or unavailable"
        elif n<8:
            reason="fewer than eight mainline commits"
        elif r["diff_coverage_verified"]!="True":
            reason="unverified diff coverage"
        main=[]
        if not reason:
            data=json.loads((AUDIT/"repositories"/(repo.replace("/","__")+".json")).read_text(encoding="utf-8-sig"))
            main=[c for c in data["commits"] if c["on_default_first_parent"]]
            assert len(main)==n
            if len({c["git_author"].strip().casefold() for c in main})!=1 or not main[0]["git_author"].strip():
                reason="multiple or missing mainline Git names"
            elif any(re.search(r"(?im)^co-authored-by\s*:", c["message"]) for c in main):
                reason="explicit coauthor"
            elif any(c["parents"]!=([main[i-1]["sha"]] if i else []) for i,c in enumerate(main)):
                reason="nonlinear or incomplete chain"
            elif any(dt.datetime.fromisoformat(c[k])>=LIMIT for c in main for k in ("author_date","committer_date")):
                reason="date outside window"
        coded=[c for c in main if any(role(f)=="code" for f in c["files"])]
        if not reason and len(coded)<8:
            reason="fewer than eight code changes"
        if not reason:
            eligible[repo]=main
        record.append(dict(repo=repo,account=r["account"],language=r["primary_source_language"],
                           nonbot_share=r["dominant_nonbot_fraction"],mainline=n,code_changes=len(coded) if main else "",
                           screening=reason or "candidate",first_sha=main[0]["sha"] if main else "",
                           last_sha=main[-1]["sha"] if main else "",url=r["repository_url"]))
    assert len(record)==706
    write("human_screen.csv",record)
    write("human_candidates.csv",[r for r in record if r["screening"]=="candidate"])
    return eligible,record


if __name__=="__main__":
    pool,records=screen()
    print(Counter(r["screening"] for r in records))
    print(Counter(r["language"] for r in records if r["repo"] in pool))
    for r in records:
        if r["repo"] in pool and r["language"]=="Go":
            print(r["repo"],r["code_changes"],pool[r["repo"]][0]["author_date"][:10])
