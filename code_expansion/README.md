# Historical code replay · second cohort

The same new histories feed RQ4 and RQ5. This directory has its own selection, generation and rating caches. No scores or historical control cases from the pilot enter this cohort. The original protocol, judge and model IDs are read from [code_study](../code_study/README.md).

## Commands

Use PowerShell at the project root. If a collector is already running, keep it open. Start the second command in another window.

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_expansion\harvest.py collect
~~~

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_expansion\study.py run --workers 12
~~~

The second command waits for the collector, then prepares contracts, verifies them on the historical versions, locks the cohort, runs both writers, audits the saved submissions, scores successive versions and produces the report. Run the same command after a normal interruption. It reuses all saved checkpoints. A request marked as sent with no response is held for inspection. Never delete dispatch markers to get past a hold.

Check progress without sending any requests. Use `watch` for a fresh reading every 15 seconds or `status` for a single snapshot. Ctrl+C in the monitor stops only the monitor.

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_expansion\study.py status
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_expansion\study.py watch
~~~

- The collector uses anonymous HTTPS and local Git objects. Four workers draw from a shared queue. Active downloads show the number of megabytes received. A fetch that exceeds 120 seconds is stopped together with its children and recorded as unavailable. The collector reuses saved results and recorded failures when restarted. Network outages remain retryable. No remote project package is installed.
- The prepare phase may use up to five isolated CLI calls per candidate module. Only tasks passing cumulative behavior and predecessor checks can enter generation. Prewritten tasks in [manual.py](manual.py) have no drafting calls.
- Each accepted project adds two runs at three milestones per model. At most two development repairs are allowed per milestone. There are up to 36 writer replies per project across both models. A hidden failure immediately ends that history.
- Scoring uses six CLI calls per change, repeated twice more on the deterministic transfer subset. The maximum number of distinct changes per project is ten, including two from the original human project. Worker count controls the CLI pool. Writers use one worker per provider.
- The original judge retained 22 criteria but failed the previous transfer check. New outcomes remain exploratory. A repository name, collected module, validated history, and matched developer are different counts.

## Reproduction

[Design](design.md) · [Candidate names](candidates.txt) · [Collection and attribution](harvest.py) · [Contract checks](contracts.py) · [Inference](inference.py).

Use the same interpreter with study.py prepare to stop before writer calls, study.py finish to score after generation, study.py verify to audit saved data offline, and study.py analyze to regenerate an analysis from complete ratings. The file runs/pause blocks new requests. A frozen agenda is never enlarged on restart.

The isolated test below exercises two simulated writers, checkpoint reuse, valid and predecessor-breaking historical cases, masked scoring, label swaps and analysis. It uses a temporary directory. It makes no model calls and writes no simulated results to the study.

~~~powershell
& .\.venv-breadth\Scripts\python.exe -B -X utf8 .\code_expansion\test_expansion.py
~~~
