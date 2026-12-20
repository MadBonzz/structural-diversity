"""Summarize equally weighted projects and account-balanced sensitivity checks."""
import itertools
import math
import json
from analyze import *

KEYS = ["initial_paths","unique_paths","new_after_initial","revisit_pct","test_cochange_pct",
        "test_after_initial_pct","doc_cochange_pct","initial_edit_size","median_edit_size"]
FAMILIES=["Go","TypeScript"]


def phases(trajectories):
    result=[]
    for repo,seq in trajectories.items():
        coded=[c for c in seq if c["code_paths"]]
        if len(coded)<8 or seq[0]["language"] not in FAMILIES:
            continue
        for label,window in [("early",coded[:4]),("late",coded[4:8])]:
            result.append(dict(repo=repo, language=seq[0]["language"], group=seq[0]["group"],
                              phase=label,through_commit=window[-1]["step"],
                              cumulative_paths=window[-1]["cumulative_paths"],
                              new_paths=sum(r["first_touches"] for r in window),
                              test_cochanges=sum(r["test_paths"]>0 for r in window),
                              commits_revisiting=sum(r["repeat_touches"]>0 for r in window),
                              edit_volume=sum(r["additions"]+r["deletions"] for r in window),
                              end_url=window[-1]["url"]))
    write("phases.csv",result)


def compare(trajectories,metrics):
    phases(trajectories)
    main=[s for s in metrics if s["language"] in FAMILIES and s["group"]!="claim only"]
    write("comparison.csv",main)
    output=[]
    groups=[]
    for lang in FAMILIES:
        for group in ["historical","agent-linked"]:
            base=[s for s in main if s["language"]==lang and s["group"]==group]
            for k in (4,6,8):
                data=[summarize(trajectories[s["repo"]],k) for s in base]
                accounts=sorted(set(s["account"] for s in data))
                for measure in KEYS:
                    vals=[s[measure] for s in data]
                    per_account=[stat.mean(s[measure] for s in data if s["account"]==acct) for acct in accounts]
                    output.append(dict(language=lang,group=group,code_commits=k,projects=len(data),accounts=len(accounts),
                        measure=measure,median=stat.median(vals),mean=stat.mean(vals),min=min(vals),max=max(vals),
                        account_balanced_mean=stat.mean(per_account)))
            for acct in accounts:
                part=[s for s in base if s["account"]==acct]
                groups.append(dict(language=lang, group=group, account=acct, projects=len(part),
                                   **{key:stat.mean(s[key] for s in part) for key in KEYS}))
    write("summary.csv",output)
    write("by_account.csv",groups)
    limited=[]
    for lang in FAMILIES:
        for group in ["historical","agent-linked"]:
            subset=[s for s in main if s["language"]==lang and s["group"]==group
                    and s["initial_edit_size"]>=20 and s["focal_language_pct"]>=85 and "template" not in s["repo"]]
            if subset:
                limited.append(dict(language=lang,group=group,projects=len(subset),
                               mean_revisit_pct=stat.mean(s["revisit_pct"] for s in subset),
                               mean_test_cochange_pct=stat.mean(s["test_cochange_pct"] for s in subset),
                               included=" | ".join(s["repo"] for s in subset)))
    write("restricted_start.csv",limited)
    pairs=[]
    for lang in FAMILIES:
        agents=[s for s in main if s["language"]==lang and s["group"]=="agent-linked"]
        controls=[s for s in main if s["language"]==lang and s["group"]=="historical"]
        def distance(a,b):
            return sum(abs(math.log2((1+a[t])/(1+b[t]))) for t in ("initial_paths","initial_edit_size"))
        # Unique historical accounts prevent one developer providing every match.
        options=(combo for combo in itertools.permutations(controls,len(agents)) if len(set(s["account"] for s in combo))==len(agents))
        best=min(options,key=lambda combo:sum(distance(a,b) for a,b in zip(agents,combo)))
        for a,h in zip(agents,best):
            record=dict(language=lang, agent=a["repo"],human=h["repo"],distance=round(distance(a,h),3))
            for k in ("initial_edit_size","initial_paths","new_after_initial","revisit_pct","test_cochange_pct"):
                record["agent_"+k]=a[k]
                record["human_"+k]=h[k]
            pairs.append(record)
    write("size_pairs.csv",pairs)
    return main,output,pairs


if __name__=="__main__":
    main,output,pairs=compare(*assemble())
    print("Projects",Counter((m["language"],m["group"]) for m in main))
    for r in output:
        if r["measure"] in ("revisit_pct","test_cochange_pct"):
            print(r["language"][:2],r["group"][:3],r["code_commits"],r["measure"][:3],*(round(r[k],2) for k in ("median","mean","account_balanced_mean")))
    for p in pairs:
        print(p["agent"],p["human"],p["agent_initial_edit_size"],p["human_initial_edit_size"],round(p["agent_revisit_pct"]-p["human_revisit_pct"],1),p["agent_test_cochange_pct"]-p["human_test_cochange_pct"])
