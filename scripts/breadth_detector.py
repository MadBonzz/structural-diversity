"""Author-disjoint detection and paired ablations on frozen rubric answers."""
import itertools
import os
import random
from collections import defaultdict

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np

from breadth_pilot_analysis import FAMILIES, SOURCES

SEED = 19261218
SIZES = (1, 2, 5, 10, 20)
REPEATS = 20
FOLDS = 5
RIDGE = 0.01
TRAINING = {"groq": (0, 1), "cohere": (0, 2), "both": (0, 1, 2)}
TESTS = {"groq": ("groq", "cohere"), "cohere": ("cohere", "groq"), "both": ("both",)}


def common_panel(panels):
    """Use exactly the same rubric questions for every language in the detector."""
    return {f: sorted(set.intersection(*(set(p[f]) for p in panels.values()))) for f in FAMILIES}


def layout(groups, sizes=SIZES, min_per_stratum=3):
    strata = defaultdict(list)
    for key in sorted(groups):
        strata[key[0], key[2]].append(key)
    coverage = {}
    for n in sizes:
        counts = {"/".join(k): sum(len(groups[a]) >= n for a in authors)
                  for k, authors in strata.items()}
        coverage[n] = {"authors": sum(counts.values()), "by_stratum": counts,
                       "supported": bool(counts) and min(counts.values()) >= min_per_stratum}
    supported = [n for n in sizes if coverage[n]["supported"]]
    if not supported:
        return coverage, {}
    # One common author set across the whole curve. Rotate the starting fold
    # so that short strata do not systematically leave the last fold empty.
    folds = {}
    rng = random.Random(SEED)
    for authors in strata.values():
        eligible = [a for a in authors if len(groups[a]) >= max(supported)]
        rng.shuffle(eligible)
        for a in eligible:
            folds[a] = len(folds) % FOLDS
    return coverage, folds


def collections(groups, authors, n_max, repeats):
    """Return whole-document indices [author, source, draw, position] and a ledger."""
    docs, bags = [], []
    indices = np.empty((len(authors), len(SOURCES), repeats, n_max), dtype=int)
    for i, key in enumerate(authors):
        entries = sorted(groups[key], key=lambda e: e[0])
        start = len(docs)
        docs.extend(t[s] for _, t in entries for s in SOURCES)
        rng = random.Random(f"{SEED}/{key}")
        anchors = list(range(len(entries)))
        rng.shuffle(anchors)
        for r in range(repeats):
            first = anchors[r % len(anchors)]
            rest = [v for v in anchors if v != first]
            chosen = [first] + rng.sample(rest, n_max - 1)
            bags.append({"author_index": i, "draw": r, "ordered_work_ids": [entries[j][0] for j in chosen]})
            indices[i, :, r] = start + len(SOURCES) * np.array(chosen) + np.arange(len(SOURCES))[:, None]
    return docs, indices, bags


def encode(docs, panel):
    # Lossless integer IDs, never ordinal values. No statistics are fitted here.
    # Test-only categories are removed inside each training fold in transform().
    columns = []
    for family in FAMILIES:
        for fid in panel[family]:
            tokens = {}
            columns.append([tokens.setdefault(d[fid], len(tokens)) if fid in d else -1 for d in docs])
    return np.array(columns, dtype=np.int32).T


def frequencies(codes, bags):
    """Within-collection categorical frequencies. One answer = one canonical tuple."""
    rows = np.arange(len(bags))
    blocks = []
    for answers in codes.T:
        k = int(answers.max()) + 1
        if not k:
            continue
        counts = np.zeros((len(bags), k))
        for col in bags.T:
            values = answers[col]
            ok = values >= 0
            np.add.at(counts, (rows[ok], values[ok]), 1)
        denom = counts.sum(axis=1, keepdims=True)
        blocks.append(counts / np.where(denom > 0, denom, np.nan))
    if not blocks:
        raise ValueError("No valid categorical answers")
    return np.column_stack(blocks)


def dispersion(codes, bags, split):
    """Per family, mean and population SD of within-source pair distances."""
    if bags.shape[1] < 2:
        raise ValueError("Pairwise breadth needs two distinct works")
    features = []
    for block in (codes[:, :split], codes[:, split:]):
        pairs = []
        for a, b in itertools.combinations(bags.T, 2):
            x, y = block[a], block[b]
            ok = (x >= 0) & (y >= 0)
            count = ok.sum(axis=1)
            pairs.append(((x != y) & ok).sum(axis=1) / np.where(count, count, np.nan))
        values = np.array(pairs)
        n = np.isfinite(values).sum(axis=0)
        mean = np.nansum(values, axis=0) / np.where(n, n, np.nan)
        features.append(mean)
        if len(pairs) > 1:
            var = np.nansum((values - mean) ** 2, axis=0) / np.where(n > 1, n, np.nan)
            features.append(np.sqrt(var))
    return np.column_stack(features)


def transform(raw, train, weights, *, categorical):
    """Train-only imputation and scaling. Give each feature block unit mean squared norm."""
    x = raw[train]
    valid = np.isfinite(x)
    keep = ((valid & (x > 0)).any(axis=0) if categorical else valid.any(axis=0))
    x = x[:, keep]
    mean = (weights @ np.nan_to_num(x)) / (weights @ valid[:, keep].astype(float))
    centered = np.nan_to_num(raw[:, keep] - mean)
    var = weights @ (centered[train] ** 2)
    variable = var > 1e-14
    if not variable.any():
        return np.zeros((len(raw), 0))
    scale = np.sqrt(var[variable].sum() if categorical else var[variable] * variable.sum())
    return centered[:, variable] / scale


def sigmoid(z):
    return 0.5 + 0.5 * np.tanh(z / 2)


def logistic(x, y, weights, ridge=RIDGE):
    """L2 logistic regression on weighted mean loss, with unpenalized intercept."""
    # Trace bounds the largest eigenvalue of the weighted Gram matrix.
    x = np.column_stack((np.ones(len(x)), x))
    step = 1 / (ridge + 0.25 * (weights @ (x * x).sum(axis=1)))
    beta = look = np.zeros(x.shape[1])
    for i in range(1, 2001):
        grad = x.T @ (weights * (sigmoid(x @ look) - y))
        grad[1:] += ridge * look[1:]
        if np.linalg.norm(grad) < 1e-7:
            return look
        new = look - step * grad
        look = new + ((i - 1) / (i + 2)) * (new - beta)
        beta = new
    raise ArithmeticError("Logistic regression failed to converge")


def predict_blocks(freq, spread, shape, folds, length=None):
    """Fit once per training task and fold. Transfer reuses the exact same fit."""
    author, source, _ = np.indices(shape).reshape(3, -1)
    labels = (source != 0).astype(float)
    outputs = {}
    for task, sources in TRAINING.items():
        for fold in sorted(set(folds)):
            test = folds[author] == fold
            train = ~test & np.isin(source, sources)
            if not train.any() or not test.any():
                raise ValueError("Empty training or test fold")
            y = labels[train]
            w = np.where(y, 1 / (2 * y.sum()), 1 / (2 * (1 - y).sum()))
            features = {}
            if freq is not None:
                features["frequencies"] = transform(freq, train, w, categorical=True)
            if spread is not None:
                features["breadth"] = transform(spread, train, w, categorical=False)
                features["combined"] = np.column_stack(list(features.values()))
            if length is not None:
                features["length"] = transform(length, train, w, categorical=False)
                for method in ("frequencies", "combined"):
                    if method in features:
                        features["length_" + method] = np.column_stack((features["length"], features[method]))
            for method, block in features.items():
                beta = logistic(block[train], y, w)
                dest = outputs.setdefault((task, method), np.full(len(labels), np.nan))
                dest[test] = sigmoid(beta[0] + block[test] @ beta[1:])
    if not all(np.isfinite(x).all() for x in outputs.values()):
        raise ValueError("Missing out-of-fold predictions")
    return {k: v.reshape(shape) for k, v in outputs.items()}


def predictions(groups, authors, folds, panel, sizes, repeats=REPEATS, lengths=None):
    docs, indices, bags = collections(groups, authors, max(sizes), repeats)
    codes = encode(docs, panel)
    fold = np.array([folds[a] for a in authors])
    # Each document appears in its own author's partition. For the single-work
    # baseline train once, using all training documents with equal author weight.
    single_indices = []
    pos = 0
    for a in authors:
        count = len(groups[a])
        single_indices.append(pos + np.arange(count * len(SOURCES)).reshape(count, len(SOURCES)).T)
        pos += count * len(SOURCES)
    single = predict_single(frequencies(codes, np.arange(len(docs))[:, None]), single_indices, fold)
    if lengths is not None:
        log_length = np.log1p([lengths[wid][s] for a in authors
                               for wid, _ in sorted(groups[a], key=lambda e: e[0]) for s in SOURCES])
    result = {}
    for n in sizes:
        samples = indices[..., :n]
        for task, probabilities in single.items():
            result[task, n, "single" if n == 1 else "average"] = probabilities[samples].mean(axis=-1)
        flat = samples.reshape(-1, n)
        length = None
        if lengths is not None:
            values = log_length[flat]
            length = np.column_stack((values.mean(axis=1), values.std(axis=1)))
        if n == 1 and length is None:
            continue
        freq = frequencies(codes, flat) if n > 1 else None
        spread = dispersion(codes, flat, len(panel["structure"])) if n > 1 else None
        for (task, method), values in predict_blocks(freq, spread, samples.shape[:-1], fold, length).items():
            result[task, n, method] = values
    return result, bags


def predict_single(freq, doc_ids, folds):
    result = {}
    for task, sources in TRAINING.items():
        out = np.full(len(freq), np.nan)
        for fold in sorted(set(folds)):
            weights = np.zeros(len(freq))
            labels = np.zeros(len(freq))
            test = np.zeros(len(freq), dtype=bool)
            for i, ids in enumerate(doc_ids):
                if folds[i] == fold:
                    test[ids] = True
                    continue
                for s in sources:
                    weights[ids[s]] = 1 / (len(ids[s]) * (len(sources) - 1 if s else 1))
                    labels[ids[s]] = float(s != 0)
            train = weights > 0
            w = weights[train] / weights.sum()
            x = transform(freq, train, w, categorical=True)
            beta = logistic(x[train], labels[train], w)
            out[test] = sigmoid(beta[0] + x[test] @ beta[1:])
        if not np.isfinite(out).all():
            raise ValueError("Missing single-work predictions")
        result[task] = out
    return result


def cluster_weights(authors, draws):
    """Row zero is the point estimate. All methods share bootstrap author draws."""
    rng = np.random.default_rng(SEED)
    weights = np.ones((draws + 1, len(authors)))
    strata = defaultdict(list)
    for i, (language, _, cohort) in enumerate(authors):
        strata[language, cohort].append(i)
    for group in strata.values():
        k = len(group)
        weights[1:, group] = rng.multinomial(k, [1 / k] * k, size=draws)
    return weights / len(authors)


def metrics(values, test, w):
    # Each draw has one collection per author and source. Average draw-level
    # AUROCs via pairwise win rates, without pooling overlapping bags as people.
    human = values[:, 0]
    ai = values[:, TRAINING[test][1:], :]
    difference = ai[:, :, None, :] - human[None, None, :, :]
    wins = ((difference > 0) + 0.5 * (difference == 0)).mean(axis=(1, 3))
    auc = ((w @ wins) * w).sum(axis=1)
    fpr = w @ (human >= 0.5).mean(axis=1)
    tpr = w @ (ai >= 0.5).mean(axis=(1, 2))
    return {"auroc": auc, "balanced_accuracy": (1 - fpr + tpr) / 2, "human_fpr": fpr}


def summarize(values):
    lo, hi = np.quantile(values[1:], [0.025, 0.975])
    return float(values[0]), float(lo), float(hi)


def evaluate(predicted, authors, draws=2000):
    weights = cluster_weights(authors, draws)
    rows, comparisons = [], []
    estimates = {}
    for (train, n, method), values in predicted.items():
        for test in TESTS[train]:
            scores = metrics(values, test, weights)
            estimates[train, test, n, method] = scores
            row = dict(train=train, test=test, n=n, method=method, authors=len(authors))
            for name, vector in scores.items():
                row[name], row[name+"_low"], row[name+"_high"] = summarize(vector)
            rows.append(row)
    for (train, test, n, method), scores in estimates.items():
        if n == 1 and method == "single":
            continue
        comparators = [(1, "single")]
        if method == "combined":
            comparators.extend([(n, "frequencies"), (n, "average")])
        if method == "length_combined":
            comparators.extend([(n, "length_frequencies"), (n, "length")])
        for base_n, base in comparators:
            other = estimates[train, test, base_n, base]
            row = dict(train=train, test=test, n=n, method=method, baseline=base, baseline_n=base_n)
            for name, vector in scores.items():
                row[name], row[name+"_low"], row[name+"_high"] = summarize(vector - other[name])
            comparisons.append(row)
    return rows, comparisons
