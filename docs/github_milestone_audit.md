# GitHub commit and milestone audit

## What was completed

All 706 inventoried repositories were screened using complete available pre-2022 git histories and file diffs. This covers 101,503 commits, including 92,531 nonmerge commits. Independent metadata enumeration verifies that every eligible commit has a diff record. Both author and committer timestamps must fall before 2022-01-01 00:00 UTC.

The audit found 10,451 **history-inferred feature/repair milestones** on the current default branch's first-parent history. This is an automated screening estimate. It is not a count of test-certified working or bug-free versions. The main counts are in `repository_versions.csv`, one row per repository, including repositories with zero candidates or no eligible history. `feature_milestones.csv` contains the candidate snapshot SHA and URL for every inferred version. `commit_classifications.csv` contains each commit's complete message, file stats, evidence, label and classification method. `repositories/` contains the same structured detail per project, while `raw_diffs/` contains the full original git diff streams, compressed with XZ (or gzip in intermediate checkpoints).

## Classification

The classifier considers the subject and description, changed-file roles, added/removed source lines, declarations, and integrated branch history. Labels distinguish feature candidates, bug fixes, mixed changes, refactoring/performance, removals, documentation/examples, tests, dependency/build changes, source header compatibility, formatting/comments/version constants, and ambiguous source edits. Source declarations are corroboration rather than proof of user-visible functionality. Generic merge commits are also checked against the commits introduced by their non-first-parent branches. Net source changes still need to be present. This is deterministic static screening, not an LLM semantic review of every commit. 5 Kilo commit labels received explicit manual diff-review overrides; the remaining labels are marked `not_manually_reviewed`.

## Version grouping

Versions are counted on a single first-parent mainline, not by adding branch and merge counts together. A source-bearing initial commit or a feature/mixed integration starts a candidate version. Following repair commits are folded into that candidate, and its selected snapshot is the last detected repair, or the feature commit when no subsequent repair is detected. Documentation, tests and build metadata alone do not start new feature versions. A subsequent detected feature starts the next candidate. An ambiguous source change, refactor/performance change or removal ends the interval rather than assuming it preserves the feature set. This deliberately leaves gaps requiring review. Features introduced through several consecutive feature commits can therefore be over-split until their shared feature set is reviewed. Unrecognized feature descriptions can also be missed. Repair grouping follows adjacency on the mainline and does not prove that every following fix repairs the immediately preceding feature. Detailed SHA lists permit regrouping.

The default branch is the branch recorded in the existing bare clone's HEAD at audit time. Historical default-branch changes and unreachable/deleted branches are not reconstructed. All fetched refs are included in the commit table, but side branches do not receive independent version counts. Source-role rules exclude tests, examples, generated/vendor files and known metadata paths; unusual layouts can still be misclassified. The original human-attribution/collaboration screening remains in the updated repository inventory.

## Working status and test evidence

`working_version_count` is blank and explicitly `unknown`, rather than zero. `inferred_version_count` is the estimate produced by the requested message/description/diff analysis. Zero test-certified working versions means none were certified, not that the repositories do not work. No repository source was executed in this audit. Build success, test-suite success and feature acceptance tests were not established.

Historical GitHub Actions queries were made for all 706 repositories, using the before-2022 creation filter; 0 matching runs were returned. Their raw responses are preserved in `ci_runs/`. This does not imply that historical CI never ran, and it does not cover legacy Travis/status checks or independent test records. The API query was separately checked against an active repository's current run query to confirm that the date filter—not the absence of all Actions activity—produced the empty historical result.

To call a candidate a validated working version, define feature acceptance criteria for its cumulative feature set, restore its historical toolchain/dependencies, and run those criteria plus the relevant regression tests. Passing those tests supports an operational definition of working; message/diff inspection alone does not establish it.

## Use and reproducibility

Start with `repository_versions.csv`, filter by the existing individual-attribution recommendation, then use `feature_milestones.csv` to inspect the selected code snapshots and repair chains. Do not train or report a benchmark using these as certified working milestones without validation. CSVs use UTF-8 with BOM and quoted multiline fields. With Python, raise `csv.field_size_limit(20_000_000)` before reading the commit table.

`audit_histories.py` collects/checks full git diffs and screens commits; `finish_audit.py` regenerates tables and this package from cached evidence. To regenerate CSVs from the packaged screened records without network access, run `python finish_audit.py --reuse-screened --export-only`. Re-running classification requires local git histories or cloning the repositories. ZIP rebuilding also requires the prior base ZIP at the script's configured path. The input repository list and manually reviewed overrides are included. The audit date is 2026-10-11 UTC. Full repository clones are not included; diff evidence and pinned snapshot URLs are included.
