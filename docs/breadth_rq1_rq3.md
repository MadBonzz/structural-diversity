# Human and model writing across multiple works

This pilot tests the [three text hypotheses in the proposal](../individual-human-vs-llm-breadth-research-report.md#3-hypotheses-and-their-interpretation). The detector choices below are exploratory. They were specified after seeing interim breadth estimates. The length diagnostics were added after observing large differences in output length. The pilot cannot serve as an independent confirmation of these choices.

## Running the study

Run commands from the project root in PowerShell. If generation and scoring are already active, leave that process running. To resume an interrupted pilot, use the directly installed interpreter to bypass the old embedding environment.

```powershell
& "$env:APPDATA\uv\python\cpython-3.15-windows-x86_64-none\python.exe" -X utf8 scripts\breadth_pilot.py run --workers 16 --scoring-workers 24
```

The analysis environment is separate. It uses Python 3.12 and NumPy 2.5.5. On a new machine, create it once with the following commands.

```powershell
uv venv --python 3.12 .venv-breadth
uv pip install --python .venv-breadth\Scripts\python.exe numpy==2.5.5
```

For an interim report, run the following command. It checks the frozen protocol, sample, calibrated rubric, text checksums, dimension coverage and judge outputs. It computes RQ1 and reports data coverage without fitting classifiers.

```powershell
& .\.venv-breadth\Scripts\python.exe -X utf8 scripts\breadth_rqs.py check
```

To run all three questions on the currently completed matches while scoring is paused, use the interim mode. This records pending, held and excluded work IDs separately. It leaves the pilot stopped. A later invocation uses the matches available at that time.

```powershell
& .\.venv-breadth\Scripts\python.exe -X utf8 scripts\breadth_rqs.py interim
```

For RQ1–RQ3 on a resolved pilot, use the following command instead. It can run in a second PowerShell window while the pilot runs. The optional wait flag polls the local pilot once a minute. If the coordinator stops with ordinary work pending, the analysis exits without fitting. After resuming the pilot, restart the analysis command. It also works after the coordinator finishes.

```powershell
& .\.venv-breadth\Scripts\python.exe -X utf8 scripts\breadth_rqs.py analyze --wait
```

The original pilot defers analysis while the O. Henry request is held. The separate analysis counts that hold explicitly and leaves the original checkpoints untouched. All three modes run locally without sending prompts. Each successful invocation writes a timestamped directory under [breadth_pilot/research](../breadth_pilot/research). A completed report ends in `report.md`. Check the time and mode before comparing runs.

## RQ1 · Does breadth differ within author?

Use every complete triplet. Each consists of one original and the two responses to the same brief. Separate strict structural and dedicated style panels use the original per-language calibration lists. For each pair of works, restrict to features available on all six documents. Compare canonical categorical tuples by exact mismatch. Average over features, then over distinct pairs within author, then over authors in each language. A positive gap favors greater human breadth.

The existing pilot estimator supplies 2,000 hierarchical bootstrap draws stratified by genre within language and resampling matched works within author. The 12 intervals are pointwise and exploratory. The primary analysis keeps responses outside requested length bounds. It does not establish effects at equal length.

The secondary check counts English and French words and Chinese characters using the runner’s rule. For each provider separately it repeats the descriptive comparison on the subset meeting that provider’s rounded ±15% request. Retain the six-document availability rule. Report the number of authors with at least one usable pair. Changing selection and sparse coverage limit comparisons across models.

## RQ2 · Can a collection reveal its source?

Use the same fixed models throughout a collection. Evaluate human vs GPT-OSS, human vs Aya, human vs either generator, and both directions of transfer to the other generator. AI is positive. The pooled model assigns equal total weight to each class and half of the AI weight to each generator. Transfer uses the classifier fitted on one generator and evaluates it on the other, with the same held-out human authors.

* Group by original author before constructing collections. Five deterministic folds distribute authors across language and genre. All their works, both counterpart sets and every derived subset stay together. Folds hold out authors from classifier fitting. Earlier rubric development included the wider corpus.
* Use N of 1, 2, 5, 10 and 20 where at least three authors in every language-by-genre stratum have enough matched works. Use a common set of authors eligible at the largest supported N for the whole curve. Report coverage at every size. Never duplicate a work to reach N.
* Draw 20 seeded ordered subsets per author. Cycle through shuffled starting works and sample remaining positions without replacement. Use nested prefixes for each N, with identical work IDs for the three sources. Each bag contains only one source. Repeated draws share authors and works.
* Use the intersection of language-specific panels for multilingual detection, currently 104 structural and 28 style questions. Keep each canonical multiselect as an unordered joint answer. Omit gaps and invalid answers. Use only the collection itself. No author name, title, source identifier, paired difference or counterpart answers enter the predictors.
* Use regularized binary logistic regression. Minimize weighted mean log loss plus 0.01 times half the squared coefficient norm, excluding the intercept. Fit imputation, active category columns, centering and scaling inside each training fold. Missing features receive training means. Frequency blocks have unit average squared norm. Continuous blocks standardize varying columns, then divide by the square root of their count. Use a fixed probability threshold of 0.5.
* Evaluate AUROC, balanced accuracy and the human false-positive rate on held-out scores. Average metrics across draws. Bootstrap the source authors 2,000 times within language and genre, using the same draws for all methods. Intervals condition on fitted folds, omit retraining uncertainty and do not correct for multiple comparisons. The pilot has at most 30 independent source-author groups.

## RQ3 · What does breadth add?

| Method | Predictors |
|---|---|
| Single | One complete text, encoded as one-hot rubric answers. Fit on all training texts with equal author weight. |
| Average | Mean of the single-text classifier probabilities across N texts. |
| Frequencies | Per-question frequencies among valid responses in a collection. |
| Breadth | Mean within-collection pairwise mismatch for structure and style separately, plus the population standard deviation of distances when N exceeds two. Use available features for each pair within that source only. |
| Combined | Frequencies and breadth together. |

Compare combined versus frequencies and versus averaged predictions using paired differences on the same held-out collections. A difference against frequencies estimates the utility of explicitly representing variation for this classifier. For a categorical item, pairwise mismatch can be derived from its frequency counts. A gain need not represent new information. Accuracy alone cannot prove a directional breadth gap.

As an exploratory sensitivity check, fit a length-only model using the mean and population standard deviation of log(1 + length) within the collection. Repeat the combined-versus-frequencies comparison with this block added to both sides. No original length or brief is supplied for an AI response. Length adjustment cannot correct for all effects of having shorter texts.

## Reading the exports

* `manifest.json`, `works.json` and `authors.csv` record the sample, code hashes, exclusions, holds, quality checks, folds and author counts. These local ledgers include identifiers.
* `rq1.json` contains paired author and language estimates. The complete run adds `detection.svg`, `metrics.csv` and `comparisons.csv`. The latter uses method minus baseline, so a negative difference in false-positive rate is favorable.
* `predictions.csv` contains held-out scores. Join `author_index` and `draw` to `collections.json` and take the first N work IDs. Use `authors.csv` for the fold assignment. Cross-generator evaluations share predictions with the corresponding same-generator experiment.

Run the offline tests with the following command.

```powershell
& .\.venv-breadth\Scripts\python.exe -X utf8 -m unittest discover -s scripts -p "test_breadth*.py"
```
