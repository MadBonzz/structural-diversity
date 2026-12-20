"""Within-author matched structural and stylistic breadth. No model calls."""
import itertools
import random
from collections import Counter, defaultdict
from statistics import fmean

from rubric_calibration_balanced_analysis import assess_answer

SOURCES = ("human", "groq", "cohere")
FAMILIES = ("structure", "style")
BOOTSTRAPS = 2000

def feature_sets(book, eligible):
    return {language: {
        "structure": [f["id"] for f in book["features"] if f["id"] in ids and f["strict_structural_eligible"]],
        "style": [f["id"] for f in book["features"] if f["id"] in ids and f["explicit_style_dimension"]]
    } for language, ids in eligible.items() if language != "pooled"}

def canonical_answers(outputs, features):
    answers = {}
    invalid = gaps = 0
    for output in outputs:
        missing = set(output["menu_gaps"])
        for fid, values in output["answers"].items():
            val, issues = assess_answer(features[fid], values)
            invalid += bool(issues)
            gaps += fid in missing
            if not issues and fid not in missing:
                answers[fid] = val
    return answers, invalid, gaps

def pair_distances(triplets, feature_ids):
    pairs = {}
    compared = []
    for i, j in itertools.combinations(range(len(triplets)), 2):
        left, right = triplets[i], triplets[j]
        shared = set(feature_ids)
        for source in SOURCES:
            shared.intersection_update(left[source], right[source])
        compared.append(len(shared))
        if shared:
            pairs[i,j] = tuple(sum(left[s][fid] != right[s][fid] for fid in shared)/len(shared)
                               for s in SOURCES)
    return pairs, compared

def breadth(pairs, weights=None):
    totals = [0.0] * len(SOURCES)
    count = 0
    for (i,j), distances in pairs.items():
        weight = 1 if weights is None else weights[i] * weights[j]
        count += weight
        for k, d in enumerate(distances):
            totals[k] += weight*d
    # Distinct original works are the unit of comparison. Bootstrap multiplicity
    # supplies weights to original pairs; copies of a single work add no new pair.
    if not count:
        return None
    return [v/count for v in totals]

def interval(draws):
    ordered = sorted(draws)
    return [ordered[round(q*(len(ordered)-1))] for q in (.025, .975)] if ordered else None

def analyze_groups(grouped, panels, draws=BOOTSTRAPS):
    rows = []
    summaries = []
    rng = random.Random("breadth-30x20-hierarchical-v1")
    for language in panels:
        for family in FAMILIES:
            ids = panels[language][family]
            strata = defaultdict(list)
            point = []
            for (lang, author, cohort), triplets in sorted(grouped.items()):
                if lang != language:
                    continue
                n = len(triplets)
                pairs, compared = pair_distances(triplets, ids)
                values = breadth(pairs)
                row = {"language":lang,"author":author,"cohort":cohort,"family":family,"matched_works":n,
                       "candidate_features":len(ids),"valid_work_pairs":len(pairs),
                       "mean_shared_features_per_pair":fmean(compared) if compared else None}
                if values:
                    row["breadth"] = dict(zip(SOURCES,values))
                    row["human_minus_model"] = {s:values[0]-v for s,v in zip(SOURCES[1:],values[1:])}
                    point.append(row["human_minus_model"])
                    # Bootstrap matched work IDs together for both models and the human.
                    sampled = []
                    for _ in range(draws):
                        weights = Counter(rng.choices(range(n), k=n))
                        b = breadth(pairs,weights)
                        if b:
                            sampled.append((b[0]-b[1], b[0]-b[2]))
                    if sampled:
                        strata[cohort].append(sampled)
                        row["within_author_95pct_interval"] = {
                            s:interval([v[k] for v in sampled]) for k,s in enumerate(SOURCES[1:])}
                rows.append(row)
            if not point:
                continue
            sims = [[],[]]
            for _ in range(draws):
                # Keep the actual blog/literary composition and weight authors equally.
                sample = [rng.choice(a) for authors in strata.values() for a in rng.choices(authors,k=len(authors))]
                if sample:
                    for k in range(2):
                        sims[k].append(fmean(v[k] for v in sample))
            for k,s in enumerate(SOURCES[1:]):
                delta = fmean(a[s] for a in point)
                ci = interval(sims[k])
                summaries.append({"language":language,"family":family,"model":s,"authors":len(point),
                    "authors_with_positive_delta":sum(a[s]>0 for a in point),
                    "mean_human_minus_model":delta,"hierarchical_95pct_interval":ci,
                    "direction":"unresolved" if not ci or ci[0]<=0<=ci[1] else
                                ("greater human breadth" if ci[0]>0 else "greater model breadth")})
    return {"author_results":rows,"language_results":summaries}
