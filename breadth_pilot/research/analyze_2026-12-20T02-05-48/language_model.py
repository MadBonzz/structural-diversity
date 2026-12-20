"""Offline language- and generator-specific models on this frozen interim panel."""
import csv
import json
from collections import Counter
from unittest.mock import patch

from rq1_inference import HERE, LANGS, MODELS, load, validated_groups
import breadth_detector as det
from breadth_rqs import write_csv, write_json

def run():
    groups,policy = validated_groups()
    meta = load("manifest.json")
    panel = det.common_panel(policy["primary_feature_ids"])
    assert panel == meta["detector_panel"]
    records={w["work_id"]:w for w in load("works.json") if w["state"]=="matched"}
    lengths={wid:{k:w[k]["length"] for k in det.SOURCES} for wid,w in records.items()}
    with (HERE/"authors.csv").open(encoding="utf-8-sig") as inp:
        info={(a["language"],a["author"],a["cohort"]):a for a in csv.DictReader(inp)}
    results, contrasts, ledger, predictions = [], [], [], []
    for language in LANGS:
        authors=sorted(a for a in groups if a[0]==language)
        folds={a:int(info[a]["fold"]) for a in authors}
        assert len(authors)==10 and Counter(folds.values())==Counter({f:2 for f in range(5)})
        assert len(set((folds[a],a[2]) for a in authors))==10
        for restricted in ([False,True] if language=="English" else [False]):
            subset="within_15pct" if restricted else "all_matched"
            chosen={a:[(wid,t) for wid,t in groups[a] if not restricted or records[wid]["groq"]["in_range"]]
                    for a in authors}
            sizes=[1,2,5] if restricted else meta["sizes"]
            assert min(map(len,chosen.values()))>=max(sizes)
            tasks = ["groq"] if restricted else MODELS
            training={k:det.TRAINING[k] for k in tasks}
            selected={wid for entries in chosen.values() for wid,_ in entries}
            print(language,subset,len(selected),flush=True)
            with patch.dict(det.TRAINING,training,clear=True), patch.dict(det.TESTS,{k:(k,) for k in tasks},clear=True):
                scores,bags=det.predictions(chosen,authors,folds,panel,sizes,lengths=lengths)
                metrics,diffs=det.evaluate(scores,authors)
            assert {i for b in bags for i in b["ordered_work_ids"]} == selected
            for b in bags:
                a=authors[b["author_index"]]
                assert all(records[i]["author"]==a[1] for i in b["ordered_work_ids"])
                ledger.append(dict(language=language,subset=subset,draw=b["draw"],
                                   author_index=int(info[a]["author_index"]),work_ids=b["ordered_work_ids"]))
            for (task,n,method),values in scores.items():
                for i,a in enumerate(authors):
                    for s in training[task]:
                        for draw,p in enumerate(values[i,s]):
                            predictions.append([language,subset,task,n,method,info[a]["author_index"],
                                                folds[a],det.SOURCES[s],draw,float(p)])
            for rows,out in ((metrics,results),(diffs,contrasts)):
                for r in rows:
                    assert r["train"]==r["test"]
                    out.append(dict(language=language,subset=subset,works=len(selected),**r))
    write_csv(HERE/"language_model_metrics.csv",results)
    write_csv(HERE/"language_model_contrasts.csv",contrasts)
    write_json(HERE/"language_model_draws.json",ledger)
    with (HERE/"language_model_predictions.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["language","subset","model","n","method","author_index","fold","source","draw","p_ai"])
        w.writerows(predictions)

if __name__=="__main__":
    run()
