"""Recreate pooled RQ1 interval estimates and author sign-flip tests for this frozen pilot snapshot.
Run with the project's .venv-breadth Python. No judge or writer calls.
"""
from pathlib import Path
import itertools
import json
import math
import os
import sys

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "scripts"))
from breadth_rqs import pilot, read_groups, pair_distances

LANGS = ("English", "French", "Chinese")
MODELS = ("groq", "cohere")
FAMILIES = ("structure", "style")
RNG = np.random.default_rng(20261219)
load = lambda name: json.loads((HERE / name).read_text(encoding="utf-8"))


def validated_groups():
    rows, book, policy = pilot.initialize()
    records = load("works.json")
    states = {r["work_id"]: (r["state"], pilot.read_json(pilot.checkpoint(r["work_id"], "outcome")))
              for r in records if r["state"] == "matched"}
    assert all(outcome["matched"] is True for _, outcome in states.values())
    groups, _, _, checked = read_groups({i: rows[i] for i in states}, book, states)
    expected = {r["work_id"]: r for r in records}
    assert len(checked) == len(states) == load('manifest.json')['counts']['matched']
    assert all(r[s]["score_sha256"] == expected[r["work_id"]][s]["score_sha256"]
               for r in checked for s in ("human", *MODELS))
    return groups, policy


def matrices(groups, policy, family):
    saved = {(r["language"], r["author"]): r for r in load("rq1.json")["author_results"] if r["family"]==family}
    pairs = {}
    for key, entries in sorted(groups.items()):
        lang, author, cohort = key
        n = len(entries)
        ids = policy["primary_feature_ids"][lang][family]
        distances, _ = pair_distances([t for _, t in entries], ids)
        assert len(distances) == math.comb(n, 2)
        a = np.zeros((n, n, 2))
        for (i,j), (human, g, c) in distances.items():
            a[i,j] = a[j,i] = 100 * np.array([human-g, human-c])
        observed = [100 * saved[lang,author]["human_minus_model"][s] for s in MODELS]
        assert np.allclose(a.sum(axis=(0,1))/(n*(n-1)), observed)
        pairs[key] = a
    return pairs


def all_sums(x):
    sums = np.zeros(1)
    for val in x:
        sums = np.concatenate((sums + val, sums - val))
    return sums


def exact(x):
    # Count both tails by symmetry, splitting the 30-author sum in two.
    k = len(x)//2
    left, right = all_sums(x[:k]), np.sort(all_sums(x[k:]))
    wins = np.searchsorted(right, -abs(sum(x)) - left + 1e-10, side="right").sum()
    return min(1., 2*int(wins)/2**len(x))


def holm(p):
    ix = np.argsort(p)
    adjusted = np.zeros(len(p))
    adjusted[ix] = np.minimum(1., np.maximum.accumulate(np.array(p)[ix] * np.arange(len(p),0,-1)))
    return adjusted


def estimates():
    result = []
    rows = load("rq1.json")["author_results"]
    for family, lang, model in itertools.product(FAMILIES, ("Pooled", *LANGS), MODELS):
        selected = [r for r in rows if r["family"] == family and lang in ("Pooled",r["language"])]
        x = np.array([100*r["human_minus_model"][model] for r in selected])
        assert len(x) == (30 if lang=="Pooled" else 10)
        result.append(dict(family=family, language=lang, model=model, authors=len(x),
                           positive=int((x>0).sum()), works=sum(r["matched_works"] for r in selected),
                           mean_pp=float(x.mean()), sd_pp=float(x.std(ddof=1)), p=exact(x)))
    families = {"holm_8_structure": [r for r in result if r["family"]=="structure"],
                "holm_12_language": [r for r in result if r["language"]!="Pooled"],
                "holm_16_all": result}
    for title, subset in families.items():
        for row, value in zip(subset, holm([r["p"] for r in subset])):
            row[title] = float(value)
    return result


def pooled_ci(pairs, repeats=10000):
    # Match the sampling structure of the pilot with further draws for pooled gaps.
    weights = {k:np.zeros((repeats,2)) for k in pairs}
    for k,a in pairs.items():
        n = len(a)
        w = RNG.multinomial(n,[1/n]*n,size=repeats)
        divisor = n**2 - np.sum(w*w, axis=1)
        assert np.all(divisor>0)
        weights[k] = np.einsum("bi,ijm,bj->bm",w,a,w) / divisor[:,None]
    sample = np.zeros((repeats,2))
    for lang,cohort in sorted({(k[0],k[2]) for k in pairs}):
        eligible = [k for k in pairs if (k[0],k[2])==(lang,cohort)]
        assert len(eligible)==5
        bank = np.stack([weights[k] for k in eligible])
        a = RNG.integers(0,len(eligible),size=(repeats,len(eligible)))
        b = RNG.integers(0,repeats,size=a.shape)
        sample += bank[a,b].sum(axis=1)
    return dict(zip(MODELS, np.quantile(sample/len(pairs),[.025,.975],axis=0).T.tolist()))


if __name__ == "__main__":
    groups, policy = validated_groups()
    intervals = {f: pooled_ci(matrices(groups, policy, f)) for f in FAMILIES}
    rows = estimates()
    for row in rows:
        authors = [a for a in load("rq1.json")["author_results"]
                   if a["family"] == row["family"] and row["language"] in ("Pooled",a["language"])]
        row["human_mean_pct"] = float(np.mean([100*a["breadth"]["human"] for a in authors]))
        row["model_mean_pct"] = float(np.mean([100*a["breadth"][row["model"]] for a in authors]))
        if row["language"] == "Pooled":
            row["ci95_pp"] = intervals[row["family"]][row["model"]]
        else:
            detailed = next(r for r in load("rq1.json")["language_results"]
                            if all(r[k]==row[k] for k in ("language","model","family")))
            row["ci95_pp"] = [100*v for v in detailed["hierarchical_95pct_interval"]]
    (HERE / "rq1_inference.json").write_text(json.dumps(rows, indent=2)+"\n", encoding="utf8")
    print("Verified",len(groups),"author groups and",len(rows),"comparisons")
