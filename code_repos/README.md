# RQ4 and RQ5 · repository replay

The new cohort lives entirely in this directory. The earlier pilot and ten-project expansion retain their original inputs, results, request markers and analysis. The new runner never retries requests from those studies.

## Start or resume

Run from the project root in the PowerShell session with your normal CLI login. The first command completes task selection, independent review, generation, scoring, verification and analysis. The second command is an optional read-only monitor for another terminal.

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_repos\study.py run --workers 12
~~~

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_repos\study.py watch
~~~

Use `status` for one reading. The worker count controls CLI concurrency. Model generation runs one worker per provider. To stop before opening the writer APIs, use `prepare` instead of `run`. Use `finish` after both writers have terminal decisions to score the remaining changes and calculate the report. The `verify` and `analyze` actions work offline.

The monitor tracks completed specification decisions, saved CLI answers, model histories, matched repository counts, and scoring progress. Close the monitor with Ctrl+C. Creating `code_repos/runs/pause` pauses new requests. Preserve all dispatch records. A send without a response is held for inspection. Empty logs accompanied by a confirmed CLI startup failure consume no model turn. The next run uses a fresh attempt directory.

## Sample before independent review

| What was checked | Repositories |
|---|---:|
| Local Git histories and earlier archived JavaScript histories | 476 |
| Previously rejected tasks with edited specifications | 14 |
| Previously infeasible histories with additional snapshots or a different module | 10 |
| Other candidate repositories | 74 |
| Total queued for review or drafting | 98 |
| Candidates with multiple contributors somewhere in the candidate sequence | 48 |
| Already checked against three historical versions | 22 |
| Of those 22, multi-contributor at the selected third version | 9 |

The 22 prechecked tasks cover 66 milestones. All 264 cumulative public and concealed checks passed, and all 88 checks for new behavior failed on the preceding versions. These tasks include the 14 repairs, seven new repositories and one re-screened history. The remaining 76 candidates require task selection and drafting. All 22 prechecked tasks also need independent review. Counts at this stage cannot be used as completed model comparisons.

Of the 18 previously identified additional candidates, 17 are in this queue. The remaining candidate, `sindresorhus/got`, offered a request timeout module that depends on network timing. The wider rescreen used 230 locally available Git histories, including two additional archives beyond the earlier collection summary, plus 246 historical JavaScript archives. See the [candidate ledger](selection.csv) and the [validated milestones](validated_milestones.csv).

Each prechecked task can use one independent review. A remaining candidate can use one selector, three incremental drafts, one correction and one review. Each admitted repository has two runs per provider, with three milestones and up to three replies per milestone. This allows up to 36 writer replies per approved repository across the two providers. Each scored transition uses six judge calls with two extra sets on the fixed transfer sample. Early exclusions and failed trajectories reduce the actual totals.

## Interpretation and reproduction

The [design](design.md) defines a repository by the evolution of one historical module. Shared contributor and owner links determine validation and resampling blocks. The primary unit of weight is one repository, independent of the number of successful repeats. Do not interpret this experiment as a comparison of entire repository architectures or individual developers.

[Repository-weighted pilot estimates](estimates/code_study/REPORT.md) are separate from new results. The new analysis will appear at `code_repos/estimates/code_repos/REPORT.md`. The earlier transfer failure makes all estimates exploratory. The original 10-project expansion can be analyzed once its scores are complete.

Offline commands for checking inputs, testing the pipeline with disposable fixtures, and regenerating separate estimates for every fully scored wave follow.

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_repos\study.py check
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_repos\test_repos.py
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_repos\estimate.py
~~~

The local extraction script `screen.py` reads Git objects and the archived patch logs. It never checks out or installs upstream projects. The manifest in `frozen/screen.json` binds the agenda, starter drafts, design and supporting code. After review, `frozen/plan.json` binds inclusion decisions, human references, writer prompts and schedules. No new selection occurs on restart.
