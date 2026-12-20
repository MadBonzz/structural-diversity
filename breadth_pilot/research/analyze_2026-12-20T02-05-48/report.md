# Pilot analysis of human and model writing

2026-12-20T02:05:48.605393+00:00

Of 600 works, 523 have all three texts scored. The remaining counts are 76 excluded, 1 on hold and 0 pending. See [work dispositions](works.json) and [author coverage](authors.csv).

## RQ1 · How much does writing vary within author?

A positive gap means that the human works differ more from one another on average. Values are percentage points with pointwise 95% hierarchical bootstrap intervals. Each author has equal weight within a language.

| Language | Family | Generator | Gap | 95% interval | Positive authors |
|---|---|---|---:|---:|---:|
| English | structure | GPT-OSS | +6.48 | +4.64 to +8.40 | 10/10 |
| English | structure | Aya | +6.68 | +4.97 to +8.43 | 9/10 |
| English | style | GPT-OSS | +4.70 | +1.88 to +7.50 | 8/10 |
| English | style | Aya | +1.75 | -1.21 to +5.13 | 7/10 |
| French | structure | GPT-OSS | +5.15 | +2.80 to +7.58 | 9/10 |
| French | structure | Aya | +7.88 | +5.52 to +10.18 | 10/10 |
| French | style | GPT-OSS | +0.95 | -2.11 to +4.11 | 5/10 |
| French | style | Aya | +0.61 | -2.88 to +3.65 | 5/10 |
| Chinese | structure | GPT-OSS | +5.47 | +4.39 to +6.56 | 10/10 |
| Chinese | structure | Aya | +6.75 | +5.28 to +8.27 | 10/10 |
| Chinese | style | GPT-OSS | +1.67 | -1.47 to +4.86 | 6/10 |
| Chinese | style | Aya | +0.56 | -2.91 to +3.97 | 4/10 |

These 12 comparisons are exploratory. [Author estimates](rq1.json) use the original language-specific panels. An author with greater breadth than both generators contributes one positive comparison per generator. These counts do not measure classification accuracy.

## Coverage for RQ2 and RQ3

| Texts | Eligible authors | Used on curve |
|---:|---:|---:|
| 1 | 30 | 30 |
| 2 | 30 | 30 |
| 5 | 30 | 30 |
| 10 | 30 | 30 |
| 20 | 2 | Insufficient coverage |

The classifier uses 104 structural and 28 style questions eligible in all three languages. The curve uses the same authors at every supported size. Every author and their two sets of model outputs stay in one fold.

## Length diagnostic

Both responses met the requested ±15% length limits for 7 of 523 matched works. The median is the model length divided by original length, calculated per work. Counts use words for English and French and Chinese characters for Chinese.

| Language | Generator | Short | Within | Long | Median |
|---|---|---:|---:|---:|---:|
| English | GPT-OSS | 32 | 83 | 60 | 107.0% |
| English | Aya | 171 | 3 | 1 | 36.8% |
| French | GPT-OSS | 87 | 70 | 15 | 84.9% |
| French | Aya | 171 | 1 | 0 | 31.7% |
| Chinese | GPT-OSS | 140 | 32 | 4 | 77.0% |
| Chinese | Aya | 147 | 21 | 8 | 53.8% |

Out-of-range outputs remain in the frozen analysis. Differences in length can affect rubric answers and detection. The descriptive check below uses only works meeting the indicated generator’s length bounds, with at least two such works per author. The eligible authors and tasks change. Gaps are human minus model in percentage points. Each cell includes its author count.

| Language | Generator | Structure | Style |
|---|---|---:|---:|
| English | GPT-OSS | +6.38 (10) | +5.71 (10) |
| English | Aya | +2.93 (1) | -2.33 (1) |
| French | GPT-OSS | +8.05 (10) | +3.80 (10) |
| French | Aya | No pairs | No pairs |
| Chinese | GPT-OSS | +7.52 (9) | +6.38 (9) |
| Chinese | Aya | +8.14 (6) | +1.46 (6) |

[Manifest and diagnostics](manifest.json)

## RQ2 · Can a classifier distinguish sources?

![Detection performance by collection size](detection.svg)

At 10 texts per collection, the combined classifier produced these estimates. AI is the positive class. A false positive means a human was labeled AI.

| Trained on | Tested on | AUROC | Balanced accuracy | Human false-positive rate |
|---|---|---:|---:|---:|
| GPT-OSS | GPT-OSS | 0.999 [0.996, 1.000] | 0.980 [0.953, 1.000] | 0.023 [0.000, 0.063] |
| GPT-OSS | Aya | 1.000 [1.000, 1.000] | 0.988 [0.968, 1.000] | 0.023 [0.000, 0.063] |
| Aya | Aya | 1.000 [1.000, 1.000] | 0.997 [0.994, 1.000] | 0.005 [0.000, 0.012] |
| Aya | GPT-OSS | 0.995 [0.986, 1.000] | 0.952 [0.916, 0.985] | 0.005 [0.000, 0.012] |
| Both generators | Both generators | 0.999 [0.997, 1.000] | 0.987 [0.970, 1.000] | 0.012 [0.000, 0.028] |

## RQ3 · Does adding breadth improve detection?

Paired changes in AUROC compare frequencies plus breadth against each baseline. Positive values favor the combined model. Intervals crossing zero leave the direction uncertain.

| Generator | Texts | Compared with frequencies | Compared with average prediction |
|---|---:|---:|---:|
| GPT-OSS | 2 | -0.002 [-0.007, 0.002] | -0.002 [-0.007, 0.001] |
| GPT-OSS | 5 | -0.001 [-0.005, 0.002] | -0.001 [-0.005, 0.003] |
| GPT-OSS | 10 | -0.000 [-0.003, 0.001] | -0.001 [-0.003, 0.001] |
| Aya | 2 | -0.002 [-0.004, -0.000] | -0.002 [-0.004, -0.000] |
| Aya | 5 | -0.000 [-0.000, 0.000] | -0.000 [-0.000, 0.000] |
| Aya | 10 | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Both generators | 2 | -0.001 [-0.004, 0.002] | -0.001 [-0.004, 0.002] |
| Both generators | 5 | -0.000 [-0.003, 0.003] | 0.000 [-0.003, 0.003] |
| Both generators | 10 | 0.000 [-0.002, 0.001] | 0.001 [-0.001, 0.003] |

### Sensitivity to length

The length-only classifier uses the mean and standard deviation of log-transformed text lengths. The last column shows the AUROC change from adding breadth to frequencies and length together. These exploratory comparisons cannot remove all effects of unequal lengths.

| Generator | Texts | Length alone | Gain from adding breadth |
|---|---:|---:|---:|
| GPT-OSS | 1 | 0.582 [0.563, 0.608] | — |
| GPT-OSS | 2 | 0.630 [0.597, 0.671] | -0.004 [-0.011, 0.000] |
| GPT-OSS | 5 | 0.658 [0.620, 0.709] | -0.003 [-0.010, 0.003] |
| GPT-OSS | 10 | 0.669 [0.620, 0.730] | -0.001 [-0.006, 0.001] |
| Aya | 1 | 0.933 [0.924, 0.946] | — |
| Aya | 2 | 0.959 [0.946, 0.974] | -0.002 [-0.006, 0.001] |
| Aya | 5 | 0.975 [0.965, 0.988] | -0.000 [-0.002, 0.001] |
| Aya | 10 | 0.988 [0.980, 0.995] | 0.000 [0.000, 0.000] |
| Both generators | 1 | 0.758 [0.746, 0.774] | — |
| Both generators | 2 | 0.789 [0.770, 0.814] | -0.002 [-0.009, 0.003] |
| Both generators | 5 | 0.816 [0.794, 0.845] | -0.000 [-0.006, 0.005] |
| Both generators | 10 | 0.829 [0.802, 0.862] | 0.000 [-0.003, 0.003] |

Intervals resample source authors within language and genre, conditional on the fitted folds. The 20 draws per author are repeated subsets. They add no independent authors. A gain can reflect easier access to nonlinear transformations of category frequencies. The pilot cannot establish universal AI detection or human validity of the judge.

[All metrics](metrics.csv) · [Paired differences](comparisons.csv) · [Held-out predictions](predictions.csv) · [Sampled collections](collections.json)
