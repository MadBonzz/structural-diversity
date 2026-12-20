"""RQ4 and RQ5. Analyze pinned public file changes without executing any third-party code."""
from histories import *

W = 8
LANGS = ["TypeScript","TypeScript","Go","Go","Go","Go","Go","Rust","Python","Go"]
EVIDENCE = ["claim + trailers","agent Git author phase","claim + trailers","claim + partial trailers",
            "claim + trailers","claim only","partial trailers","agent Git author sample","claim + trailers sample","Claude Git author and committer"]
SUFFIX = {"Go":(".go",), "TypeScript":(".ts",".tsx",".js",".jsx",".mjs",".cjs"),"JavaScript":(".ts",".tsx",".js",".jsx",".mjs",".cjs"),
          "Python":(".py",),"Rust":(".rs",)}
def only_language(path,lang):
    return role(path)=="code" and path.lower().endswith(SUFFIX.get(lang,(".",)))


def profile(repo, lang, commits, group, account):
    sequence=[]
    seen=set()
    for i,c in enumerate(commits):
        assert c["parents"]==([commits[i-1]["sha"]] if i else [])
        files=c["files"]
        assert len(set(files))==len(files)
        codes={f for f in files if role(f)=="code"}
        tests={f for f in files if role(f)=="test"}
        stats=c["file_stats"]
        assert codes.issubset(stats)
        k=sum(bool(x["code_paths"]) for x in sequence)+1 if codes else ""
        row=dict(repo=repo,group=group,language=lang,account=account,step=i+1,code_step=k,
                 sha=c["sha"],date=c["committer_date"],code_paths=len(codes),
                 first_touches=len(codes-seen),repeat_touches=len(codes&seen),
                 primary_paths=sum(only_language(p,lang) for p in codes),
                 cumulative_paths=len(seen|codes),test_paths=len(tests),
                 documentation=sum(role(f)=="docs" for f in files),build=sum(role(f)=="build" for f in files),
                 additions=sum(stats[f]["additions"] or 0 for f in codes),
                 deletions=sum(stats[f]["deletions"] or 0 for f in codes),
                 url=f"https://github.com/{repo}/commit/{c['sha']}")
        seen.update(codes)
        sequence.append(row)
    return sequence


def summarize(seq,k=W):
    coded=[r for r in seq if r["code_paths"]][:k]
    if len(coded)<k:
        return None
    first,end=coded[0],coded[-1]
    post=coded[1:]
    distinct=end["cumulative_paths"]
    touches=sum(r["code_paths"] for r in post)
    test_at=next((r["step"] for r in seq[:end["step"]] if r["test_paths"]),None)
    scope=dict(repo=first["repo"],group=first["group"],language=first["language"],account=first["account"],
               code_commits=k,commits_to_window=end["step"],first_code_sha=first["sha"],last_code_sha=end["sha"],
               start=first["date"],end=end["date"])
    sizes=[r["additions"]+r["deletions"] for r in coded]
    return dict(**scope,initial_paths=first["code_paths"],unique_paths=distinct,
                new_after_initial=distinct-first["code_paths"],
                revisit_pct=100*sum(r["repeat_touches"] for r in post)/touches,
                multi_path_pct=100*stat.mean(r["code_paths"]>1 for r in post),
                median_edit_size=stat.median(sizes[1:]),initial_edit_size=sizes[0],
                initial_share_pct=100*sizes[0]/max(sum(sizes),1),
                test_cochange_pct=100*stat.mean(r["test_paths"]>0 for r in coded),
                test_after_initial_pct=100*stat.mean(r["test_paths"]>0 for r in post),
                test_commits=sum(r["test_paths"]>0 for r in coded),
                first_test_at_commit=test_at or "",tests_by_end=int(test_at is not None),
                doc_cochange_pct=100*stat.mean(r["documentation"]>0 for r in coded),
                infra_by_end=int(any(r["build"] for r in seq[:end["step"]])),
                focal_language_pct=100*sum(r["primary_paths"] for r in coded)/sum(r["code_paths"] for r in coded),
                first_url=first["url"],last_url=end["url"])


def assemble():
    selected,records=screen()
    allseq=[]
    history={}
    for r in records:
        if r["repo"] in selected:
            repo=r["repo"]
            seq=profile(repo,r["language"],selected[repo],"historical",r["account"])
            allseq+=seq
            history[repo]=seq
    evidence=[]
    candidates=json.loads((HERE/"provenance.json").read_text(encoding="utf8"))
    candidates.append(json.loads((HERE/"short_agent_history.json").read_text(encoding="utf8")))
    for i,candidate in enumerate(candidates):
        repo=candidate["repo"]
        log=candidate["commits"]
        ids=Counter(c["git_author"] for c in log)
        file=HERE/"evidence"/(repo.replace("/","__")+".json")
        seq=[]
        checked=[]
        if file.exists():
            payload=json.loads(file.read_text(encoding="utf8"))
            assert repo==payload["repo"] and payload["observed_tip"]==log[-1]["sha"]
            prefix=payload["commits"]
            checked=list(prefix)
            followup=HERE/"followup"/file.name
            if followup.exists():
                tail=json.loads(followup.read_text(encoding="utf8"))
                assert tail["repo"]==repo
                checked+=tail["commits"]
                if i!=1:
                    prefix=checked
            assert [c["sha"] for c in checked]==[c["sha"] for c in log]
            assert all(a["sha"]==b["sha"] for a,b in zip(prefix,log,strict=False)) and len(prefix)<=len(log)
            group="claim only" if i==5 else "agent-linked"
            seq=profile(repo,LANGS[i],prefix,group,repo.split("/")[0])
            allseq+=seq
            history[repo]=seq
        evidence.append(dict(repo=repo,scope=candidate["scope"],readme=candidate["readme"],
                    newest_sha=log[-1]["sha"],oldest_sha=log[0]["sha"],git_commits=len(log),
                    git_authors=json.dumps(ids,ensure_ascii=False),claude_message_signals=sum(c["claude"] for c in log),
                    explicit_agent_author=sum(c["git_author"] in ("Titan Agent","Claude Opus 4.6","Claude") for c in log),
                    evidence=EVIDENCE[i],file_diffs_inspected=len(checked),linear_prefix=len(seq),
                    prefix_with_code=sum(bool(r["code_paths"]) for r in seq) if seq else "",
                    author_credit_on_code=json.dumps(Counter(c["git_author"] for c in checked if any(role(f)=="code" for f in c["files"])),ensure_ascii=False) if checked else "",
                    note=candidate["note"]))
    write("agent_provenance.csv",evidence)
    write("commit_trajectory.csv",allseq)
    repo_results=[item for seq in history.values() if (item:=summarize(seq))]
    write("project_metrics.csv",repo_results)
    write("window_sensitivity.csv",[item for seq in history.values() for k in (4,6,8,10,12) if (item:=summarize(seq,k))])
    return history,repo_results

if __name__=="__main__":
    history,metrics=assemble()
    for r in metrics:
        if r["language"]=="Go" or r["group"]!="historical":
            print(r["repo"],*(round(r[k],1) for k in ["initial_paths","unique_paths","revisit_pct","test_commits","doc_cochange_pct","initial_edit_size","focal_language_pct"]))
    for r,s in history.items():
        if s and s[0]["group"]!="historical":
            print(r,Counter(x["code_paths"]>0 for x in s))
