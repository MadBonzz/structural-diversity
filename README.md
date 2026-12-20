# Structural diversity

Can you tell human and AI writing apart more reliably with ten texts than with one? Does the way a codebase changes over time carry a similar signal?

This project compares human work with matched outputs from GPT-OSS via Groq and Cohere Aya. The writing study groups texts by author. The code study follows repositories through historical changes. Each study has its own calibration and evaluation data.

## Writing across multiple texts

The matched analysis includes **523 briefs, 1,569 texts and 30 authors** across three languages. Each brief has a human original and one text from each model. The judge scored all three sources on 12 dimensions. That gives 18,828 dimension ratings. The analysis uses matched sets so that sources are compared on the same briefs.

| Question | Result in this sample |
| --- | --- |
| RQ1 · Do people use a wider range of structures across works? | Human structural breadth exceeded GPT-OSS by 5.70 percentage points and Aya by 7.10 points. The structural differences survived multiple-comparison correction in all three languages. The style comparisons did not. |
| RQ2 · Does observing more texts improve detection? | Pooled balanced accuracy on held-out authors rose from 92.63% with one text to 98.71% with ten. |
| RQ3 · What does structure add to feature frequencies? | At ten texts, the frequency baseline reached 98.46% balanced accuracy. The combined model gained 0.25 percentage points, with uncertainty too large to establish an independent improvement. |

The classifier sees the judge's features. Length can still influence those features, even when the classifier receives no word count. These results describe the sampled authors, matched prompts and model settings. They do not establish how well a detector would perform on arbitrary writing.

## Code across milestones

The expanded study follows **29 repositories through 87 milestones**. Each model receives requirements in chronological order. The historical implementation and future requirements are withheld. Functional checks determine which trajectories qualify for structural comparison.

| Question | Result in this sample |
| --- | --- |
| RQ4 · Do human and AI implementations evolve differently? | The estimated structural gap for GPT-OSS was −0.98 percentage points. The evidence was inconclusive. |
| RQ5 · Can structural measurements identify the developer type on held-out repositories? | GPT-OSS classification reached 60.71%. The estimate did not establish above-chance generalization. |

Only three repositories supplied qualifying Cohere trajectories. Functional attrition limits the comparisons, and the structural judge did not transfer reliably to the expanded sample. The code results remain exploratory.

## Research data

The public repository excludes credentials, original texts, raw model responses, private run logs, third-party source checkouts and model weights. Reproducing the complete experiments requires the corresponding local data and provider access.

## Files

- [Writing analysis protocol](docs/breadth_rq1_rq3.md)
- [Matched writing results](breadth_pilot/research/analyze_2026-12-20T02-05-48/report.md)
- [Writing judge calibration](analysis_exploration_360/calibration_author30_v2/calibration_report.md)
- [Code study design](code_study/design.md)
- [Initial code study](code_repos/estimates/code_study/REPORT.md)
- [Expanded repository study](code_repos/estimates/code_repos/REPORT.md)
- [RQ1–RQ3 analysis](scripts/breadth_rqs.py)
- [Repository study runner](code_repos/study.py)
