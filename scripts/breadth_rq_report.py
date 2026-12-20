"""Compact offline reports for the pilot. The CSV exports retain all estimates."""
LABELS = {"groq": "GPT-OSS", "cohere": "Aya", "both": "Both generators"}
METHODS = {"average": ("Average prediction", "#4263af"),
           "frequencies": ("Frequencies", "#b05915"),
           "breadth": ("Breadth", "#20786a"),
           "combined": ("Frequencies + breadth", "#7d439f")}


def plot(path, scores, sizes, authors):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 448" width="1100" height="448">',
           '<title>Detection AUROC by collection size and generator</title>',
           '<rect width="1100" height="448" fill="#fafbfc"/>',
           '<g font-family="Segoe UI, sans-serif" font-size="14" fill="#23344a">',
           '<text x="36" y="38" font-size="23" font-weight="bold">Can a collection reveal its source?</text>',
           f'<text x="36" y="64">Held-out AUROC across {authors} authors · AI is the positive class · One text sets the baseline</text>']
    for i, (label, color) in enumerate(METHODS.values()):
        x = 40 + i * 242
        svg.append(f'<path d="M{x} 92h24" stroke="{color}" stroke-width="3"/>')
        svg.append(f'<text x="{x+34}" y="97">{label}</text>')
    for col, (task, label) in enumerate(LABELS.items()):
        left = 69 + col * 351
        def x(n):
            return left + 276 * sizes.index(n) / (len(sizes) - 1)
        def y(v):
            return 373 - 216 * v
        data = {(r["method"], r["n"]): r["auroc"] for r in scores if r["train"] == r["test"] == task}
        svg.append(f'<text x="{left}" y="135" font-weight="bold" font-size="17">{label}</text>')
        for v in (0, .25, .5, .75, 1):
            color = "#7b8c9e" if v == .5 else "#d9e1eb"
            svg.append(f'<path d="M{left} {y(v)}h276" stroke="{color}" stroke-dasharray="4 3"/>')
            svg.append(f'<text x="{left-9}" y="{y(v)+5}" text-anchor="end" fill="#506178">{v:.2f}</text>')
        for n in sizes:
            svg.append(f'<text x="{x(n)}" y="396" text-anchor="middle">{n}</text>')
        base = data["single", 1]
        svg.append(f'<path d="M{left} {y(base)}h276" stroke="#344457" stroke-dasharray="2 3"/>')
        svg.append(f'<circle cx="{left}" cy="{y(base)}" r="4" fill="#344457"/>')
        for method, (name, color) in METHODS.items():
            points = [(x(n), y(data[method, n])) for n in sizes[1:]]
            coords = " ".join(f"{a},{b}" for a, b in points)
            svg.append(f'<polyline points="{coords}" stroke="{color}" stroke-width="2.5" fill="none"/>')
            for (a, b), n in zip(points, sizes[1:]):
                svg.append(f'<circle cx="{a}" cy="{b}" r="4" fill="{color}"><title>{name}, N={n}, AUROC {data[method,n]:.3f}</title></circle>')
    svg.append('<text x="550" y="430" text-anchor="middle">Texts per collection · Dotted line shows single-text performance</text></g></svg>')
    path.write_text("\n".join(svg), encoding="utf8")


def estimate(row, k="auroc"):
    return f"{row[k]:.3f} [{row[k+'_low']:.3f}, {row[k+'_high']:.3f}]"


def render(path, manifest, rq1, scores, comparisons):
    m = manifest
    totals = m["counts"]
    label = "Pilot analysis" if scores else "Interim check"
    if m.get("mode") == "interim":
        label = "Interim RQ1–RQ3 analysis"
    lines = [f"# {label} of human and model writing", "", m["snapshot_utc"], "",
             f'Of {sum(totals.values())} works, {totals.get("matched", 0)} have all three texts scored. '
             f'The remaining counts are {totals.get("excluded", 0)} excluded, {totals.get("held", 0)} on hold '
             f'and {totals.get("pending", 0)} pending. See [work dispositions](works.json) and [author coverage](authors.csv).',
             "", "## RQ1 · How much does writing vary within author?", "",
             "A positive gap means that the human works differ more from one another on average. "
             "Values are percentage points with pointwise 95% hierarchical bootstrap intervals. "
             "Each author has equal weight within a language.", "",
             "| Language | Family | Generator | Gap | 95% interval | Positive authors |",
             "|---|---|---|---:|---:|---:|"]
    for r in rq1["language_results"]:
        ci = r["hierarchical_95pct_interval"]
        bounds = f"{100*ci[0]:+.2f} to {100*ci[1]:+.2f}" if ci else "Unavailable"
        lines.append(f'| {r["language"]} | {r["family"]} | {LABELS[r["model"]]} | '
                     f'{100*r["mean_human_minus_model"]:+.2f} | {bounds} | {r["authors_with_positive_delta"]}/{r["authors"]} |')
    lines.extend(["", "These 12 comparisons are exploratory. [Author estimates](rq1.json) use the original language-specific panels. "
                  "An author with greater breadth than both generators contributes one positive comparison per generator. "
                  "These counts do not measure classification accuracy.", "",
                  "## Coverage for RQ2 and RQ3", "", "| Texts | Eligible authors | Used on curve |", "|---:|---:|---:|"])
    for n, v in m["coverage"].items():
        lines.append(f'| {n} | {v["authors"]} | {m["detector_authors"] if v["supported"] else "Insufficient coverage"} |')
    panel = m["detector_panel"]
    lines.extend(["", f'The classifier uses {len(panel["structure"])} structural and {len(panel["style"])} style questions '
                  "eligible in all three languages. The curve uses the same authors at every supported size. "
                  "Every author and their two sets of model outputs stay in one fold.", "",
                  "## Length diagnostic", "",
                  f'Both responses met the requested ±15% length limits for {m["length_checks"]["both_in_range"]} '
                  f'of {totals.get("matched", 0)} matched works. The median is the model length divided by original length, '
                  'calculated per work. Counts use words for English and French and Chinese characters for Chinese.', "",
                  "| Language | Generator | Short | Within | Long | Median |",
                  "|---|---|---:|---:|---:|---:|"])
    for row in m["length_checks"]["by_model"]:
        ratio = f'{row["median_ratio"]:.1%}' if row["total"] else "Unavailable"
        lines.append(f'| {row["language"]} | {LABELS[row["source"]]} | {row["short"]} | {row["in_range"]} | {row["long"]} | {ratio} |')
    lines.extend(["", "Out-of-range outputs remain in the frozen analysis. Differences in length can affect rubric answers "
                  "and detection. The descriptive check below uses only works meeting the indicated generator’s length bounds, "
                  "with at least two such works per author. The eligible authors and tasks change. "
                  "Gaps are human minus model in percentage points. Each cell includes its author count.", "",
                  "| Language | Generator | Structure | Style |", "|---|---|---:|---:|"])
    for row in m["length_checks"]["by_model"]:
        cells = []
        for family in ("structure", "style"):
            value = row[family]
            cells.append(f'{value["gap"]*100:+.2f} ({value["authors"]})' if value["authors"] else "No pairs")
        lines.append(f'| {row["language"]} | {LABELS[row["source"]]} | {cells[0]} | {cells[1]} |')
    lines.extend(["", "[Manifest and diagnostics](manifest.json)"])
    if scores:
        n = max(m["sizes"])
        lines.extend(["", "## RQ2 · Can a classifier distinguish sources?", "",
                      "![Detection performance by collection size](detection.svg)", "",
                      f"At {n} texts per collection, the combined classifier produced these estimates. "
                      "AI is the positive class. A false positive means a human was labeled AI.", "",
                      "| Trained on | Tested on | AUROC | Balanced accuracy | Human false-positive rate |",
                      "|---|---|---:|---:|---:|"])
        for r in scores:
            if r["method"] == "combined" and r["n"] == n:
                lines.append(f'| {LABELS[r["train"]]} | {LABELS[r["test"]]} | {estimate(r)} | '
                             f'{estimate(r,"balanced_accuracy")} | {estimate(r,"human_fpr")} |')
        lines.extend(["", "## RQ3 · Does adding breadth improve detection?", "",
                      "Paired changes in AUROC compare frequencies plus breadth against each baseline. "
                      "Positive values favor the combined model. Intervals crossing zero leave the direction uncertain.", "",
                      "| Generator | Texts | Compared with frequencies | Compared with average prediction |",
                      "|---|---:|---:|---:|"])
        diffs = {(r["train"], r["n"], r["baseline"]): estimate(r) for r in comparisons
                 if r["train"] == r["test"] and r["method"] == "combined"}
        for task, name in LABELS.items():
            for size in m["sizes"][1:]:
                lines.append(f'| {name} | {size} | {diffs[task,size,"frequencies"]} | {diffs[task,size,"average"]} |')
        lines.extend(["", "### Sensitivity to length", "",
                      "The length-only classifier uses the mean and standard deviation of log-transformed text lengths. "
                      "The last column shows the AUROC change from adding breadth to frequencies and length together. "
                      "These exploratory comparisons cannot remove all effects of unequal lengths.", "",
                      "| Generator | Texts | Length alone | Gain from adding breadth |", "|---|---:|---:|---:|"])
        lengths = {(r["train"], r["n"]): estimate(r) for r in scores if r["train"] == r["test"] and r["method"] == "length"}
        gains = {(r["train"], r["n"]): estimate(r) for r in comparisons if r["train"] == r["test"]
                 and r["method"] == "length_combined" and r["baseline"] == "length_frequencies"}
        for task, name in LABELS.items():
            for size in m["sizes"]:
                lines.append(f'| {name} | {size} | {lengths[task,size]} | {gains.get((task,size), "—")} |')
        lines.extend(["", 'Intervals resample source authors within language and genre, conditional on the fitted folds. '
                      f'The {m["repeats"]} draws per author are repeated subsets. They add no independent authors. '
                      "A gain can reflect easier access to nonlinear transformations of category frequencies. "
                      "The pilot cannot establish universal AI detection or human validity of the judge.", "",
                      "[All metrics](metrics.csv) · [Paired differences](comparisons.csv) · "
                      "[Held-out predictions](predictions.csv) · [Sampled collections](collections.json)"])
    else:
        lines.extend(["", "No classifiers were fitted in this interim check. Eligibility will be recalculated when scoring finishes."])
    path.write_text("\n".join(lines) + "\n", encoding="utf8")
