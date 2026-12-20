# Calibration v2: 30 authors, 60 texts, three repeats

Authorized by the user on 28 October 2026: reduce to 10 authors per language, aiming for five bloggers and five novel/story authors, and three repeats. This supersedes the 180-text/five-repeat run. Parent artifacts remain preserved.

## Sample

Exactly five bloggers and five screened narrative authors per language. Each contributes the same human text and existing mirror already selected in the parent calibration panel. Thus each language has 20 texts: 10 human, 5 GPT-OSS, 5 Aya. Total 60 texts / 30 authors. No new briefs or mirrors.

Selection uses the fixed seed in selection_audit.json, source metadata and narrative inspection only. It does not use completion status, scorer answers, reliability or human/AI separation. Seeded first-feasible subsets satisfy the author/type/provider quotas, with a 2/3 provider split within each type. Source-text narrative screening excludes historical essays and ambiguous non-narrative selections. Stories include literary sketches, supernatural tales and autobiographical narrative; these are not all novels or necessarily fictional. The selected Chinese stories are classical/literary Chinese, so modern Chinese fiction is not represented; Chinese blogs provide modern prose.

| Language | Bloggers | Story authors |
|---|---|---|
| English | Scott Alexander, John D. Cook, Paul Graham, Ben Kuhn, Seth Godin | Katherine Mansfield, Saki, Ambrose Bierce, Rudyard Kipling, Kate Chopin |
| French | Gilles Dubus, Denis Colombi, Victoria Arias, Astrid (Histoires de tongs), Julien Venesson | Paul Arène, Alphonse Allais, Émile Bergerat, Remy de Gourmont, Léon Bloy |
| Chinese | 洪士灝, Huli, 蔡依橙, 张鑫旭, 阮一峰 | 袁枚, 樂鈞, 蒲松齡, 宣鼎, 沈起鳳 |

## Scoring and reuse

60 texts x 12 dimensions x 3 independent passes = **2,160 scored calls**. Same 570-feature rubric, menus, prompt, GPT-6.1 Sol model, medium reasoning and isolated sessions as v1. One dimension per call; 16 workers. Workers see only the text and relevant feature definitions, never identities, source labels, briefs, counterpart texts or other scores. All three repeats of each text are queued consecutively before the next text; language and blog/story groups alternate. This is scheduling only, not reuse of conversational context.

168 completed calls are reused after exact matching of text, dimension, repeat, prompt, model and schema. New keys identify v2; reuse_ledger.json links every reused step to its original file, key and SHA-256. Original raw requests/responses remain in v1. Scores are never counted as more than one repeat. The remaining target at migration is 1,992 calls. No sampling or reliability-based regeneration.

## Analysis

Same declared thresholds as v1: nominal Krippendorff alpha per feature/language and pooled, released-code approximation, exact agreement, pairwise Cohen kappa and multiselect indicator diagnostics. Three repeats give three possible repeat pairs (instead of ten). Invalid/menu-gap rate denominators use 20 texts x 3 repeats = 60 answers per feature/language. Off-menu, cardinality and exclusivity errors are recorded, not retried to improve agreement. Invalid answers are missing in agreement, not imputed as absence. Valid empty multiselect is substantive.

Provisional review/exclusion flags: invalid rate >2%, menu-gap rate >2%, defined alpha <0.8, or undefined alpha requiring review. Flag first-repeat modal share >=98%; do not finalize degeneracy exclusion on this sample. Keep all original features and responses. Filtering does not use human/AI labels. These per-feature/language rules are project adaptations. Three repeats are a user-approved reduction from the original five-repeat calibration, with less precision. No assertion of equivalence to five-repeat reliability. Human annotation and format-sensitivity validation remain separate.

## Execution and preservation

Resume: `uv --cache-dir .uv-cache run --no-project python -X utf8 scripts/rubric_calibration_balanced.py launch --workers 16`, with existing user CODEX_HOME. Use existing allowance only; stop on allowance/auth failure, never switch billing/model. Successful calls checkpoint. New run stop marker is calibration_author30_v2/pause.request; parent analysis_exploration_360/pause.request also stops it. Old calibration_author90_v1/pause.request prevents accidentally resuming the superseded large run.

Model requests only start after freezing sample, prompt, policy, rubric, job manifest, implementation hashes and this protocol. All original 360 works/near duplicates remain excluded from confirmatory evaluation; all authors were discovery-exposed. At completion automatically export the calibration reliability report and provisional eligibility lists only. No full-corpus scoring or generation.
