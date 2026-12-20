"""Render the local comparison and verify that each selected step has pinned history."""
from compare import *
import html

def graphdata():
    history,metrics=assemble()
    main,summary,pairs=compare(history,metrics)
    agents={r["repo"]:r for r in rows(HERE/"agent_provenance.csv")}
    # Renamed paths are treated as different file paths, without attributing a refactor.
    projects={}
    for r in main:
        repo=r["repo"]
        log=history[repo]
        data=[c for c in log if c["code_paths"]]
        assert r["unique_paths"] == sum(c["first_touches"] for c in data[:8])
        assert r["test_commits"] == sum(c["test_paths"]>0 for c in data[:8])
        assert len(data)>=8
        if repo in agents:
            filename=repo.replace("/","__")+".json"
            full=json.loads((HERE/"evidence"/filename).read_text(encoding="utf8"))["commits"]
            if (HERE/"followup"/filename).exists():
                full+=json.loads((HERE/"followup"/filename).read_text(encoding="utf8"))["commits"]
            note=agents[repo]["note"]
        else:
            full=[c for c in json.loads((AUDIT/"repositories"/(repo.replace("/","__")+".json")).read_text(encoding="utf8"))["commits"] if c["on_default_first_parent"]]
            note="Historical comparison. One Git author name on a continuous mainline through the archived cutoff. Tool use is unknown."
        by_sha={c["sha"]:c for c in full}
        steps=[]
        for c in data:
            item=by_sha[c["sha"]]
            info=item.get("subject") or item.get("message","").split("\n")[0]
            steps.append([c["sha"],c["date"][:10],c["cumulative_paths"],c["first_touches"],c["repeat_touches"],
                          c["test_paths"],c["documentation"],c["additions"],c["deletions"],info[:100],c["step"]])
        projects[repo]=dict(lang=r["language"],kind=r["group"],note=note,steps=steps)
    assert len(projects)==32
    return projects,summary

def build():
    data,stats=graphdata()
    table=[]
    for lang in ["Go","TypeScript"]:
        for group in ["historical","agent-linked"]:
            d={r["measure"]:r for r in stats if r["language"]==lang and r["group"]==group and r["code_commits"]==8}
            table.append("<tr><td>"+lang+"</td><td>"+group+"</td><td>"+str(d["revisit_pct"]["projects"])+"</td>"+
                         "".join("<td>"+format(d[k]["median"],".1f")+"%</td>" for k in ["revisit_pct","test_cochange_pct"])+"</tr>")
    template=(HERE/"viewer.template").read_text(encoding="utf8")
    page=template.replace("{{ROWS}}","\n".join(table)).replace("{{PROJECTS}}",json.dumps(data,ensure_ascii=True).replace("<",r"\u003c"))
    (HERE/"explore.html").write_text(page,encoding="utf8")
    print("Rendered",len(data),"projects and",sum(len(p["steps"]) for p in data.values()),"code changes")

if __name__=="__main__":
    build()
