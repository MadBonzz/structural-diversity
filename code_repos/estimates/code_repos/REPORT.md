# Repository-level replay results

Exploratory analysis of 29 evaluation repositories from `code_repos`. Each measured history follows one module. Calibration cases are excluded. The original transfer check failed. This cohort’s transfer check failed.

Each repository contributes one pair per writer that completed at least one run. The model’s completed repeats are averaged. Repositories linked by owner or recorded contributor remain together during training, testing, bootstrap draws and label swaps.

| Writer | Matched repos | Blocks | Completed runs | Human distance | Replay distance | RQ4 difference (95% interval) | RQ5 balanced accuracy (95% interval) |
|---|---:|---:|---:|---:|---:|---:|---:|
| groq | 28 | 25 | 49 | 15.0% | 15.9% | -1.0% (-5.3% to 3.8%) | 60.7% (50.0% to 73.2%) |
| cohere | 3 | 3 | 6 | 19.8% | 10.5% | 9.4% (2.2% to 17.6%) | 50.0% (50.0% to 50.0%) |

### groq

RQ4 used 378 repository pairs. Two-sided swap p = 0.7060, Holm-adjusted p = 1.0000.

RQ5 paired ranking reached 62.5%. The one-sided refit swap p was 0.0785, Holm-adjusted p = 0.3140. Accuracy was 73.2% using size alone, 58.9% using final syntax and 67.9% using syntax changes.

### cohere

RQ4 used 3 repository pairs. Two-sided swap p = 0.5000, Holm-adjusted p = 1.0000.

RQ5 paired ranking reached 33.3%. The one-sided refit swap p was 0.7500, Holm-adjusted p = 1.0000. Accuracy was 50.0% using size alone, 50.0% using final syntax and 0.0% using syntax changes.

Positive distance differences mean more varied human histories. RQ5 intervals resample held-out predictions with the predictions fixed. Uncertainty from retraining is excluded from those intervals. The two writer samples can differ. Missing comparisons are unavailable.

[Repository and block assignments](repositories.csv) · [All estimates and sensitivity subsets](inference.json)
