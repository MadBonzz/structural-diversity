# Rubric exploration for the multilingual human-breadth study

Date: 2026-10-11. Status: preliminary exploration, not a validated instrument.

Expanded definitions are now in [the detailed candidate codebook](rubric_codebook_draft.md), with [machine-readable version 0.2](../planning/rubric_exploration/codebook_candidate_v0_2.json). Its 13 headings organize 28 proposed features; they are not empirically discovered dimensions. The answer menus were authored after the six probes and have not been tested. This was a small human-only, literature-informed exploration, not a replication of SlopShape's template-comparison and feature-validation procedure.

## Decision and scientific basis

Develop a literature-informed, corpus-tested instrument before large-scale scoring. Neither a 10–15-feature panel nor the commercial paper's 203 features is automatically sufficient. Final questions, answer menus, and reliability filters must be tested and frozen in the development phase of goal.md.

Use a shared descriptive layer plus narrative and expository modules, with style separate. Language, register, length, genre, subject matter, edition, and source integrity are controls or eligibility information. Ghosts, fishing, political beliefs, and commercial products describe content, not structural breadth.

- **NarraBench** connects narrative events, narration, discourse, and situatedness to literary scholarship including Genette and Herman. This supports dimensions such as temporal order, perspective, and revelation; it does not validate a numerical breadth score or an LLM judge for this corpus. [Sections 3–4](https://aclanthology.org/2026.eacl-long.176.pdf).
- **StoryScope** uses theory-informed dimensions but discovers concrete questions through LLM comparisons of matched source versions. Theory, data-driven question construction, and annotation validation are distinct. Its source-discrimination objective differs from within-person breadth. [Section 2.1](https://arxiv.org/html/2604.03136v6#S2.SS1).
- **SlopShape** develops a commercial-domain schema, then discovers, screens, deduplicates, scores, and checks features. Transferring this process is more defensible than imposing commercial categories unchanged. Human-only work cannot reproduce its matched human/AI discovery stage. [Section 4](https://arxiv.org/pdf/2609.15369v3).
- **Rhetorical Structure Theory** supplies relations between spans, such as elaboration, evidence, contrast, concession, interpretation, and sequence. Our document-level questions will be coarse operationalizations, not full or validated RST trees. [RST relation definitions](https://www.sfu.ca/rst/01intro/definitions.html).
- **Multilingual precedent:** GCDT provides Mandarin RST annotation across genres, while DISRPT covers multiple languages and frameworks. Neither establishes validity for historical/classical Chinese or equivalence of breadth scores across languages. [GCDT](https://aclanthology.org/2022.aacl-short.47/), [DISRPT](https://aclanthology.org/2024.lrec-main.447/).
- **Reuse:** SlopShape distinguishes its noncommercial code license from instrument/prompt/data reuse, for which it requests a research agreement. Proceed using original questions and prompts; do not copy its restricted instrument. [Release README](https://github.com/pulse-energy-eu/slopshape).

## Locally verified corpus facts

The combined table exactly matches the union of the language tables. All 7,252 work IDs and body hashes are unique; every body is nonempty and matches its stored SHA-256. This verifies storage integrity, not completeness or authorship.

| Cohort | Texts | Authors | Composition |
|---|---:|---:|---|
| English | 1,405 | 20 | 1,261 labelled short stories; 144 stories/sketches |
| French | 1,240 | 20 | Includes 308 criticism essays, 84 biographies, 35 nature vignettes, and stories/mixed prose |
| Chinese | 4,607 | 20 | 4,345 labelled classical; 262 labelled modern; 15 classical and 5 modern-author cohorts |

Main bodies contain 48,348,306 Unicode code points. Median body lengths: English 15,743; French 9,718.5; Chinese 311 characters. These are not comparable word counts. Author counts range from 32–413, 34–127, and 40–1,019 works respectively. The supplementary table adds 681 texts from 47 other authors, excluded from the main cohort by default.

English row 7b13cbfc890dd9f74c62 contains only a 35-character stage-setting line. Other short rows are cast lists/stage directions. Flag them for source-boundary review; never interpret incomplete extraction as low breadth. Historical provenance also does not certify editorial punctuation.

## Six isolated probes actually performed

Six fresh subagents were requested with model gpt-6.1-sol, medium reasoning, and fork_turns="none". Each received one complete body inline and a neutral rubric-exploration prompt, without title/author metadata, hypothesis, other works, or prior results. They were told not to use tools or identify provenance. All returned final observations; no tool calls were observed in their displayed runs. Runtime system/developer instructions still exist. This tests the fresh-agent workflow at small scale, not thousands-of-agent capacity or remaining allowance.

Selection was deterministic and purposive: closest lengths to 4,200 characters for English narrative, 4,500 for French criticism, 600 for classical Chinese narrative, 1,200 for French vignette, 1,500 for a modern Chinese cohort, and 8,000 for a second English narrative excluding O. Henry. Ties use work ID. It is not a representative random sample. Full source records are in planning/rubric_exploration/samples.json. The following are researcher summaries, not archived verbatim replies; full replies remain in the conversation.

| Probe / task | Work ID | Finding to test further |
|---|---|---|
| P01 / rubric_probe_01 | 18329ab2570d6144a5fa | Witness narration alternates with hearsay. Participation, information attribution, and certainty are distinct. |
| P02 / rubric_probe_02 | bd83aa81e0b6953f24f3 | Typological organization need not follow a conventional argument. Quotations have different functions. |
| P03 / rubric_probe_03 | 1ed2d2e0a7156ccfaade | Numbered requests sit inside dialogue inside a story. An explanatory coda differs from a moral. A missing quote mark does not prove missing prose. |
| P04 / rubric_probe_04 | 2579b76f34d1938e9fc5 | Repeated episodes end unresolved. Fish-centred description is not automatically a narrator change; paragraphs are not scenes. |
| P05 / rubric_probe_05 | 138c079d23fb7f58f46f | Editorial arrangements, commitments, and discussion invitations coexist. Stated reasons are not independent evidence. Described publication format is not this text's format. |
| P06 / rubric_probe_06 | a1363a3835fc148d47d3 | Opening attribution, recollection, discovery, and a closing transmission frame distinguish time order, revelation, and narrative levels. |

The coordinator additionally noted literary-language construction in P05 despite its "modern Chinese" cohort label. Preserve acquisition metadata and add text-level register flags. Collective wording merits an attribution-review flag, not an automatic claim of multiple authors.

Reject unsuitable agent proposals as primary structure: supernatural subject matter and participant identity are content; repeated clause wording is primarily style. Several suggestions also need splitting into single-construct questions.

The six authors are development-exposed: Kate Chopin, Jules Lemaître, 袁枚, Jules Renard, 梁啟超, Ambrose Bierce. Initial integrity inspection also exposed bodies by O. Henry, Saki, J. Sheridan Le Fanu, and Guy de Maupassant (verified against inspected IDs). Record all exposure conservatively and keep these authors outside untouched future evaluation.

## Candidate coverage map

These are candidate constructs, not a frozen codebook. Define units, answer options, applicability, original examples, evidence requirements, and structure/style/content classification before calibration. Split constructs when components vary independently; merge genuine duplicates.

| IDs / layer | Candidate constructs | Foundation and probe motivation |
|---|---|---|
| U01–U02 organization | Dominant organization; recurring multi-span pattern | RST and NarraBench structure; P02–P04 |
| U03–U04 boundaries | Opening function; closing function, separating coda from event resolution | Discourse organization; P01–P03/P06 |
| U05–U06 embedded material | Embedded discourse forms; their level relative to the main text | Narration/discourse distinction; P03/P06 |
| U07–U08 information sources | Explicit information attribution; presented basis of claims | Perspective and evidential organization; P01/P02/P05 |
| N01–N02 narration | Narrator participation; changes of narrating voice | NarraBench perspective; P01/P04/P06 |
| N03–N04 knowledge | Inner-state access; restriction/expansion of presented knowledge | Perspective/revelation; P01/P06 |
| N05–N06 time | Presentation order versus event chronology; scene/summary distribution | NarraBench time; P01/P03/P06 |
| N07–N08 development | Later reinterpretation of earlier information; event closure | Revelation/plot; P03/P04/P06 |
| E01–E02 propositions | Main-position placement where applicable; relations among major claims | RST; P02/P05 |
| E03–E04 support | Support actually supplied; examples relative to generalizations | RST evidence/elaboration; P02/P05 |
| E05–E06 alternatives | Competing positions; admitted limitations | RST contrast/concession; test absence versus inapplicability |
| E07–E08 generalization | General/particular movement; commitments versus unresolved questions | RST and P02/P05 |
| S01–S04 interpretive style | Figurative expression; syntactic parallelism; evaluative diction; explicit verbal qualification | Separate prose-level layer; needs anchored scales |

The 24 structural and four style slots are a starting scaffold, not an established optimal count. Mixed texts may activate both modules. Routing must reflect observable discourse, not language stereotypes. Keep topics/entities out of structural vectors.

Deterministic style complements interpretive style: sentence/paragraph length distributions, punctuation rates, quote/dialogue diagnostics, and length-aware lexical diversity. Use language/register-specific definitions. Chinese whitespace word counts and unvalidated modern tokenization of classical prose are unacceptable defaults. Separate typography-sensitive analyses by edition.

## Required next steps

1. Expand development coverage across genres, registers, lengths, and source formats; reserve authors before outcome inspection.
2. Define explicit original codebooks and prompts. Distinguish observed absence, not applicable, uncertain, and unscorable. Score original-language bodies.
3. Compare whole-panel and module-wise scoring on development texts; choose using coverage, consistency, and measured cost.
4. Repeat fresh-agent scoring; inspect feature/stratum disagreements. Clarify and retest on disjoint development works within a bounded revision budget.
5. Freeze features, preprocessing, and analysis before evaluation-author scoring. Preserve rejected candidates and reasons.
6. Prepare human-review packets. LLM repeatability does not establish construct validity, multilingual equivalence, or independent human validation.

Do not select features because they make humans appear broader. This run can establish a provisional descriptive instrument and prepare future matched comparisons; it cannot test the human–LLM breadth gap without model works.

The exact inspected work/author lookup is saved in planning/rubric_exploration/exposure.csv; probe configuration and source hashes are in planning/rubric_exploration/manifest.json.
