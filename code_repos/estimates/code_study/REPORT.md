# Repository-level replay results

Exploratory analysis of 20 evaluation repositories from `code_study`. Each measured history follows one module. Calibration cases are excluded. The original transfer check failed. This cohort’s transfer check failed.

Each repository contributes one pair per writer that completed at least one run. The model’s completed repeats are averaged. Repositories linked by owner or recorded contributor remain together during training, testing, bootstrap draws and label swaps.

| Writer | Matched repos | Blocks | Completed runs | Human distance | Replay distance | RQ4 difference (95% interval) | RQ5 balanced accuracy (95% interval) |
|---|---:|---:|---:|---:|---:|---:|---:|
| groq | 13 | 9 | 19 | 21.6% | 18.2% | 3.4% (-0.8% to 8.7%) | 57.7% (50.0% to 66.7%) |
| cohere | 0 | 0 | 0 | — | — | Unavailable | Unavailable |

### groq

RQ4 used 78 repository pairs. Two-sided swap p = 0.1367, Holm-adjusted p = 0.5469.

RQ5 paired ranking reached 53.8%. The one-sided refit swap p was 0.2656, Holm-adjusted p = 0.7969. Accuracy was 46.2% using size alone, 57.7% using final syntax and 57.7% using syntax changes.

Positive distance differences mean more varied human histories. RQ5 intervals resample held-out predictions with the predictions fixed. Uncertainty from retraining is excluded from those intervals. The two writer samples can differ. Missing comparisons are unavailable.

[Repository and block assignments](repositories.csv) · [All estimates and sensitivity subsets](inference.json)
