# Publishing the recovered study

## From the existing workspace

Run the published `tools/export_study.py` with `--in-place` from the recovered project root. It initializes Git if needed, attaches the public origin, preserves the GitHub history, backs up the original README under `archives/`, and installs the repository settings. The importer accepts only the initial five files on the remote and refuses to replace unrelated history or staged work.

It screens the selected source files and named aggregate results, shows omissions, checks the staged bytes, commits the import, pushes to main and compares the result with GitHub. No additional Git commands are required. Repeating the command after an interrupted push rechecks the staged snapshot.

The original research files stay in place. The default import omits the PDF, private run data, credentials, nested checkouts, retired tools and caches. The script checks local credential values without printing them. Automated checks are limited. Use the preview workflow below for manual inspection before publication.

## Optional preview in a separate directory

The exporter reads the original project and stages a selection in a separate HTTPS clone. It leaves the recovered files in place. The clone is the working copy to use for Git going forward.

In PowerShell, start in the directory containing `scripts\breadth_pilot.py` and `.venv-breadth`. Git and Python 3.10 or newer are required. The export uses the Python standard library.

```powershell
git clone https://github.com/MadBonzz/structural-diversity.git .\archives\structural-diversity
$python = ".\.venv-breadth\Scripts\python.exe"
$exporter = ".\archives\structural-diversity\tools\export_study.py"
& $python -B -X utf8 $exporter
```

The preview lists the staged changes and any files held back. The exporter selects study source, calibration, tests and named summary files. It excludes retired patchers, one-off diagnostics, raw text collections, model responses, job folders, credentials and environment directories. It checks candidate contents against credential patterns and local secret values without printing those values. It also checks structured results for raw data fields. These checks can miss sensitive content. Inspect the staged diff before publishing to a public repository.

```powershell
git -C .\archives\structural-diversity diff --cached
```

Press `q` to leave the Git pager. To include the writing report, review `output\pdf\Writing_breadth_RQ1-RQ3.pdf` locally and add `--include-pdf` to the initial preview command. The exporter cannot check the full text of a PDF.

When the preview is ready, publish the verified files from the same shell.

```powershell
& $python -B -X utf8 $exporter --push
```

The publish step checks the staged tree against the preview, commits the reviewed files, pushes to main without force and compares the new commit with GitHub. If authentication interrupts the push, sign in to GitHub and repeat the last command. If the preview needs changes, use a fresh clone in a different empty directory and adjust the exporter path. Tracked files can be edited normally after import. The repository ignores new top-level paths by default to prevent accidental data imports.
