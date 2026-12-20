# Human breadth corpus — English, French and Chinese

Collected 11 October 2026. French replaces Hindi in this release. Every row in the main CSV contains actual text. The main cohort contains only authors with at least 30 collected, chronology-screened full texts. Catalogue entries and empty text rows are not included.

## Coverage

| Language | Authors with ≥30 full texts | Authors with ≥40 full texts | Actual full-text rows |
|---|---:|---:|---:|
| English | 20 | 14 | 1,405 |
| French | 20 | 19 | 1,240 |
| Chinese | 20 | 20 | 4,607 |

These are acquisition counts for complete source-defined pieces, not a claim that each piece has received independent scholarly review. Genre, contextual independence and transcription quality still require an item-level review before the experiment.

## Start here

- `french_texts.csv`: the French cohort, one work per row, with the complete body in `text`.
- `human_texts.csv`: the combined English/French/Chinese main cohort.
- `french_author_coverage.csv` and `author_coverage.csv`: counts, source URLs, register and length statistics.
- `additional_full_texts.csv`: actual collected texts from authors who do not meet the 30-work threshold; excluded from the main cohort.
- `dated_records.csv` and `full_texts.csv`: compatibility copies of the main cohort. All main rows already have text and admitted pre-2022 evidence.
- `programmer_repositories.csv` and `programmer_coverage.csv`: the previously collected repository inventory, retained unchanged.
- `duplicate_audit.csv`: normalized-title and complete-body duplicate removals.
- `corpus_overview.xlsx`: compact participant tables. Full prose stays in CSV because some works exceed spreadsheet cell limits.
- `collection_sources_and_scripts.zip`: extraction code, provenance JSON and historical source HTML. The package omits all Hindi files, metadata-only tables, private helper files and unrelated page caches.

CSV is UTF-8 with a BOM and correctly quoted multiline text. Read it with a CSV parser; line count is not row count. Python users should set `csv.field_size_limit(20_000_000)`.

## French authors

| Author | Full texts | Genre / source domain | Main collections |
|---|---:|---|---|
| Alphonse Allais | 77 | independent prose story, sketch or essay | Contes humoristiques - Tome I; À se tordre: Histoires chatnoiresques |
| Alphonse Daudet | 64 | short story or literary sketch | Contes de lundi; Lettres de mon moulin |
| Anatole France | 127 | literary criticism essay | La vie littéraire. Deuxième série; La vie littéraire. Première série; La vie littéraire. Quatrième série; La vie littéraire. Troisième série |
| Armand Silvestre | 52 | short story or literary sketch | Contes irrévérencieux; Contes à la brune |
| Auguste de Villiers de l’Isle-Adam | 71 | short story or literary sketch | Contes cruels; Histoires insolites; Histoires souveraines; Nouveaux contes cruels et propos d'au delà |
| Bathild Bouniol | 84 | historical biographical portrait | Les Rues de Paris, tome deuxième Biographies, portraits, récits et légendes; Les Rues de Paris, tome troisième Biographies, portraits, récits et légendes; Les rues de Paris, tome premier Biographies, portraits, récits et légendes |
| Catulle Mendès | 50 | short story or literary sketch | Jupe courte; Les oiseaux bleus |
| Ferdinand Brunetière | 46 | literary criticism essay | Revue des Deux Mondes |
| Guy de Maupassant | 73 | short story or literary sketch | Contes de la Becasse; Contes du jour et de la nuit; Mlle Fifi: Nouveaux Contes; Monsieur Parent, et autres histoires courtes |
| Jean Lorrain | 49 | independent prose story, sketch or essay | Le crime des riches; Pelléastres. Le poison de la littérature. Crimes de Montmartre et d'ailleurs. Une aventure.; Âmes d'automne |
| Jules Lemaître | 81 | literary criticism essay | Les Contemporains, 3ème Série Études et Portraits Littéraires; Les Contemporains, 5ème Série Études et Portraits Littéraires,; Les Contemporains, 6ème Série Études et Portraits Littéraires; Les Contemporains, 7ème Série Études et Portraits Littéraires; Les contemporains, première série Études et portraits littéraires |
| Jules Renard | 63 | independent nature prose vignette; independent prose story, sketch or essay | Coquecigrues; Histoires naturelles; Nos frères farouches |
| Léon Bloy | 62 | short story or independent prose sketch | Histoires désobligeantes; Sueur de Sang |
| Marcel Schwob | 63 | independent prose story, sketch or essay | La porte des rêves; Le Roi au Masque d'Or; Spicilège; Vies imaginaires |
| Paul Arène | 49 | short story or literary sketch | Au bon soleil; Nouveaux contes de Noël |
| Remy de Gourmont | 48 | independent prose story, sketch or essay | Couleurs. Contes nouveaux; suivis de Choses anciennes; Histoires magiques |
| René Doumic | 54 | literary criticism essay | Revue des Deux Mondes |
| Zulma Carraud | 42 | children’s moral short story | Contes et historiettes à l'usage des jeunes enfants Qui commencent à savoir lire |
| Édouard Corbière | 51 | independent prose story, sketch or essay | Contes de bord; La mer et les marins Scènes maritimes |
| Émile Bergerat | 34 | short story or literary sketch | Contes de Caliban |

French bodies were acquired from original French collections and periodical articles on Project Gutenberg and French Wikisource. Translations were not selected. Gutenberg’s catalogue supplies creator attribution and digital release metadata; each row links to its collection record. Wikisource rows link to the individual transcribed work and its scanned historical edition. For the two periodical critics, the individual article’s source header was required to name the requested author and identify a dated issue of the Revue des Deux Mondes. An author-page listing alone did not qualify an article.

### Work boundaries

Gutenberg extraction uses explicit per-book heading rules. Numbered sections remain inside their parent work. Allais’s Black Christmas and Esthetic are whole stories, not separately counted chapters. Renard’s Coquecigrues groups were handled individually: linked episodes such as M. et Mme Bornet, Histoire d’Eugénie and Daphnis, Lycénion et Chloé each remain one work. Lorrain’s two sections of Chambres d’octobre were joined into one piece. Bouniol’s dictionary-style street alphabet was omitted; the retained entries are whole biographical portraits. Lemaître’s mixed-heading fourth-series edition was omitted rather than risk counting its subsections. Embedded translated narratives in France’s reviews remain within their reviews rather than separate attributed works.

French pieces below 500 characters or above 15,000 whitespace-separated words were excluded from this acquisition pass. This is a practical screen, not a universal definition of a short story. Renard’s nature vignettes can still be short; use the length columns when defining your experimental cohort. Dialogue, quoted verse and other heterogeneous elements inside an otherwise complete prose piece can remain and should be considered in feature extraction. Explicitly identified standalone plays, monologues, novel fragments and editorial bibliographical notes were omitted.

Paragraph boundaries and explicit line breaks were preserved. HTML source wrapping was joined rather than treated as a stylistic line break. Page numbers, navigation, Gutenberg boilerplate, numbered note calls, return-to-contents labels and isolated critic signatures were removed. Linguistic superscripts such as Mme and ordinal suffixes were retained. Raw historical HTML is available in the source package for checking the cleaning.

### Dates and attribution

`publication_date` stays blank when an original per-work publication date was not verified. `collection_publication_year` is a printed edition/collection year, or the issue year for a periodical article; it is not automatically the first publication year. A standalone year block on a Gutenberg title page was used only when it was unambiguous. `digital_release_date` is the ebook date.

The French main cohort uses three evidence states: a pre-2022 Gutenberg digital release; a dated historical scanned collection or periodical; or historical creator attribution with a pre-2022 author death bound. The last establishes that the attributed original is historical, but does not establish an exact publication date. Some current transcriptions were released after 2022; they are transcriptions of historical human originals. These distinctions are explicit in each row’s `date_evidence_type`, `date_evidence` and `pre2022_status`. Current editorial punctuation and transcription errors may affect structural measures even where the original is indisputably historical.

### Topics and experimental use

French `topic` gives a coarse collection/genre domain, such as literary criticism, maritime life or historical biography. `topic_keywords` gives transparent frequency/IDF hints from the actual body. These are not validated per-work semantic annotations and should not be treated as the anonymized generation briefs. English/Chinese semantic topics remain unannotated; their keyword hints are retained from the earlier collection.

Select a genre/register stratum before comparing authors or languages: stories, biographical portraits, criticism and short nature vignettes are different tasks. Sample equal numbers of works per author, make each generation independently from its own author-blind premise brief, and keep author identifiers out of prompts and classifier inputs. Historical canonical texts carry a memorization risk even with author names withheld. Source typography and genre distributions are potential confounders.

## English and Chinese retained cohorts

English uses whole independent short-fiction elements from author-attributed Standard Ebooks editions and additional Gutenberg collections. Standard Ebooks source revisions and earlier original/source links are retained per row. Its editorial typography is contemporary even when the originals are historical. The 15,000-word practical screen remains in force; story series sharing a detective or setting can contain independent cases, while connected novel chapters were excluded.

Chinese combines five modern authors (魯迅, 李大釗, 梁啟超, 陳獨秀 and 胡適) with fifteen classical prose authors. **This is not a cohort of twenty modern Mandarin authors.** Classical and modern registers must be evaluated separately. Original simplified/traditional forms were retained. Named essays, stories and notebook entries were collected; many classical entries are short. Use the character-length and register fields when defining the final cohort. Source-defined notebook entries may require stricter genre/contextual independence review than standalone short stories.

The combined main table now omits all lower-count authors and all metadata-only records. Changes in the English/Chinese headline totals reflect this cohort filter and complete-body deduplication, not lost text. Lower-count actual texts are in the supplementary CSV.

## Programmers

The retained inventory has 29 public accounts and 706 repositories; 703 have inspected pre-2022 nonmerge git history and 344 pass the initial dominant-author screen.

A priority candidate has at least five non-bot commits, at least 80% attributed to one non-bot git name, and a normalized dominant name matching the account or current public profile. This is a screening signal, not proof of sole authorship: git names can be aliases, ownership can change, and third-party or vendored code can remain. Repository ownership alone does not establish code authorship.

**No working feature milestones have been certified.** The inventory includes source-language counts, commit hashes/dates, snapshot links and feature-message candidates. Your proposed sequence of first validated working feature sets still requires building/testing historical snapshots and consolidating repair commits. Commit-message screening does not establish that a snapshot is bug-free. No repository code was executed during collection.

## Rights and reproducibility

French historical originals are supplied from sources that identify a public-domain basis. Gutenberg reuse terms and notices remain in the bundled raw HTML; Wikisource licensing/source URLs are retained per row. English and Chinese source-specific rights fields remain available. A generic website footer was not treated as permission for a protected original. Jurisdiction and source-edition rights should be checked for downstream distribution.

For a reproducible rebuild, use the supplied acquisition checkpoints (`data/*.json`) and scripts. `extract_french.py` implements the book-specific rules; `collect_french_wiki.py` and `collect_french_critics.py` acquire individual prose sources; `build_fulltext_release.py` builds the actual-text-only main cohort. `base_en_zh_release.json` preserves the previous chronology-screened English/Chinese acquisition as input. Network acquisition and local rebuild are separate. No LLM generation, training or provider credits were used.

Validation checks include CSV round-trip parsing, all main text cells nonempty, unique work IDs and body hashes, author thresholds, admitted chronology states, paragraph/length/hash consistency and archive-member integrity. Every delivered French body is at least 500 characters. Sampling source boundaries and implementing explicit heading rules does not replace a final manual review of every chosen experimental item.

## Local rebuild layout

Extract the sources archive into a working directory, then create its `output/` folder and copy `programmer_repositories.csv`, `programmer_coverage.csv` and `chinese_collection_sources.csv` from the main archive into that folder. Run `extract_french.py`, then `build_fulltext_release.py` with Python 3 and lxml. The optional `build_overview.mjs` requires the artifact-tool runtime. `package_fulltext_release.py` assembles the download package, and `validate_fulltext_release.py` verifies it. Existing saved French source HTML is reused locally.

Some Lemaître editions use a return-to-contents marker to end an article before another portrait at a different heading level. The local build uses that marker as the article end, preventing unrelated portraits from being appended to one row.
