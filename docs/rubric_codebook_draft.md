# Multilingual breadth rubric: detailed candidate codebook

Version: candidate-0.2. Date: 2026-10-11.

**Status: unvalidated draft, not a final rubric.** This expands the earlier 24 structural and 4 interpretive-style feature slots. No new scoring, repeated annotation, human validation, or statistical feature selection was performed while writing this document. The 13 dimensions below are organizational headings created for readability; they are not 13 empirically discovered dimensions or the paper's 11 dimensions.

## What was actually done

Six GPT-6.1 Sol agents independently read six complete human texts in fresh contexts and suggested observable properties. The coordinator combined those observations with literature-informed constructs. Selection was purposive and small, not a representative validation sample. The probes supplied discovery observations, not rubric scores, agreement estimates, or author-breadth results. See [the exploration record](rubric_exploration.md) for provenance.

SlopShape instead derived a schema through repeated sampled discovery, extracted structured templates, compared matched human/AI versions, repeated dimension-specific feature discovery, and screened and deduplicated candidates before reliability filtering and human validation. Its 457 initial candidates became 203 retained features. We have not replicated that procedure. [SlopShape, sections 4 and 7](https://arxiv.org/pdf/2609.15369v3).

Our current human-only scope lacks the matched AI versions needed for its cross-source discovery stage. Human-only development can identify variation within this corpus, but must be reported as a methodological adaptation. Neither a small feature count nor theory references establish validity. No feature may be selected because it increases an eventual human–AI difference.

## How to read the rubric

- A **dimension** groups related questions.
- A **feature** is one observable question about a text.
- A **value** is the answer for that feature. It is not a quality grade.
- **Breadth** concerns variation across an author's works after accounting for reliability, missingness, sample size and corpus composition. A single text cannot establish an author's breadth.
- Categorical features select one value; multi-select features can select several; ordinal features have a proposed order. Higher ordinal codes do not mean better writing.
- These are original proposed questions and answer menus. Literature motivates constructs; it does not supply validation for these exact operational definitions.

A narrative work can activate the shared, narrative and style modules (up to 20 feature slots). An expository work can activate the shared, expository and style modules (up to 20). A mixed work can activate both specialized modules (up to 28). Route by the actual discourse, not by language, author, file label, or an assumption that every story is purely narrative. Meaningful applicability still varies feature by feature.

## Common annotation rules

- **statuses:** observed, not_applicable, uncertain, unscorable
- **value rule:** Only observed has a coded value; all other statuses have null. Observed absence or empty set is a substantive result, not missingness.
- **routing:** U features: shared layer where applicable; N: narrative stretches; E: expository/argumentative stretches; S: original prose. Mixed texts can activate both N and E. No language-based routing.
- **ordinal rule:** The listed order defines the proposed ordering only. Numeric distances and equal spacing must be explicitly frozen during development; no ordinal code measures writing quality.
- **evidence:** Exact source-language spans with paragraph IDs, including both spans for relations/repetitions; no invented negative quote for absence.
- **other rule:** Other is an observed out-of-menu pattern with explanation, not uncertainty. Inspect its frequency before freeze.
- **style distribution rule:** For S01-S04, separated parts means different beginning/middle/ending thirds of the original text, using code-computed character positions. Two hits in one phrase are not distributed. These proposed anchors are length-sensitive and unvalidated.

Interpret status as follows: `observed` means the question applies and evidence permits a value; `not_applicable` means its presupposed discourse situation is absent; `uncertain` means it applies but cannot be decided; `unscorable` means input or comprehension limitations prevent assessment. Record a reason for every non-observed status.

Judge the original language. Do not translate first or use whitespace-based word counts across all three languages. Identify an attribution or mental state from grammatical and discourse evidence, including in classical Chinese. Do not infer missing syntax, restore absent passages, or assume quoted characters are the historical author's voice. Report uncertainty rather than silently imposing English prose conventions.

Boundaries and distribution anchors below are **proposed rules needing calibration**, not established linguistic thresholds. Quotations must remain exact; any explanatory translation belongs in a separate field.

## Dimension index

| Dimension | Module | Features |
|---|---|---|
| D01: Overall organization | Shared | U01 Dominant organizing principle; U02 Recurring multi-unit pattern |
| D02: Opening and closing functions | Shared | U03 Opening functions; U04 Closing functions |
| D03: Embedded discourse | Shared | U05 Embedded discourse forms; U06 Depth of discourse embedding |
| D04: Information attribution | Shared | U07 Explicit attribution forms; U08 Dominant presented information basis |
| D05: Narrating voice | Narrative | N01 Narrator participation; N02 Arrangement of narrating voices |
| D06: Access to knowledge | Narrative | N03 Direct access to inner states; N04 Reader–participant knowledge relation |
| D07: Time and narrative pace | Narrative | N05 Temporal presentation devices; N06 Scene–summary balance |
| D08: Revelation and event closure | Narrative | N07 Retrospective reinterpretation; N08 Event closure |
| D09: Claims and their arrangement | Expository | E01 Main-position placement; E02 Relations among major propositions |
| D10: Support and examples | Expository | E03 Forms of support supplied; E04 Example–generalization placement |
| D11: Alternatives and limitations | Expository | E05 Treatment of competing positions; E06 Consequences of admitted limitations |
| D12: Abstraction and unresolved questions | Expository | E07 Movement between levels of abstraction; E08 Separation of commitments and open questions |
| D13: Local prose style | Style | S01 Figurative expression; S02 Syntactic parallelism; S03 Explicit evaluative diction; S04 Epistemic qualification |

## Complete feature definitions

All illustrations below are coordinator-proposed readings for explaining the draft, not fresh independent annotations against this rubric. Probe references P01–P06 refer to the exploration record. A worked example is not evidence that a feature is reliable.

### D01. Overall organization — Shared

Construct motivation: RST-inspired organization; P02–P04. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### U01. Dominant organizing principle

**Question:** What principally determines the order of the text's major units?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `event_sequence` | Units principally follow events through time. |
| `category_series` | Units successively describe classes, types, or cases. |
| `causal_explanation` | Units develop causes, mechanisms, or consequences. |
| `argument_progression` | Units build a position through premises, objections, or inferences. |
| `problem_response` | Units move from a problem to possible or actual responses. |
| `spatial_description` | Units follow spatial locations or parts of a described object. |
| `exchange` | Turns of an exchange principally organize the text. |
| `association` | Units are linked mainly through thematic or associative transitions. |
| `hybrid` | Two or more principles substantially organize different major portions, without one predominating. |
| `other` | A clear principle outside this menu; describe it. |

**Coding rule:** Identify meaningful units by function, not automatically by paragraphs. Choose the principle organizing most major units; use hybrid for a substantial combination, not one brief digression. A single undivided statement may be not_applicable.

**Illustration:** P02 mainly describes successive types of surviving relatives: category_series.

**Common confusion:** A numbered passage within a story does not make its whole organization category_series.

#### U02. Recurring multi-unit pattern

**Question:** Does the text repeat a recognizable sequence of functions across major units?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `none` | No recurring multi-unit sequence. |
| `episode_cycle` | Comparable event cycles recur, such as attempt, consequence, renewed attempt. |
| `category_profile` | Successive cases receive a recurring type of description or assessment. |
| `claim_support` | Several claims are each followed by supporting material. |
| `question_response` | Questions and responses recur as a organizing cycle. |
| `multiple_patterns` | More than one distinct sequence recurs. |
| `other` | Another recurring sequence; specify its functions. |

**Coding rule:** A pattern must occur at least twice in the main text. Describe the repeated functional sequence and cite two occurrences.

**Illustration:** P04 repeats capture and release with different fishing methods: episode_cycle.

**Common confusion:** Repeated words alone are style (S02), not sufficient evidence of a structural cycle.

### D02. Opening and closing functions — Shared

Construct motivation: Discourse organization; P01–P03/P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### U03. Opening functions

**Question:** What functions does the initial rhetorical unit perform?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `orientation` | Introduces participants, situation, topic, or context. |
| `event_entry` | Begins an unfolding event. |
| `position` | States a position or general claim. |
| `question_problem` | Poses a question or problem. |
| `illustration` | Introduces a case, anecdote, or example. |
| `attributed_passage` | Presents another voice or text as an opening frame. |
| `instruction` | Directs an action. |
| `other` | A different identifiable function. |

**Coding rule:** Use the first functional unit, which may span several sentences. Select every clearly evidenced opening function and mark its span.

**Illustration:** P06 opens with an attributed discussion of death: position and attributed_passage.

**Common confusion:** Do not equate opening with the first printed paragraph or require a persuasive hook.

#### U04. Closing functions

**Question:** What functions does the final rhetorical unit perform?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `event_resolution` | Settles a narrated event or practical problem. |
| `summary` | Restates or condenses preceding material. |
| `interpretation` | Explains the significance or mechanism of what preceded. |
| `evaluation` | Expresses a judgment about preceding material. |
| `recommendation` | Proposes action or gives advice. |
| `open_question` | Explicitly leaves a question for consideration. |
| `further_development` | Introduces a further development rather than settling the preceding material. |
| `attribution_frame` | Identifies a speaker, source, or transmission frame for the account. |
| `other` | Another identifiable closing function. |

**Coding rule:** Annotate the final functional unit, not the ending of an earlier plot episode. Coexisting functions can both be selected.

**Illustration:** P03 resolves the chase before ending with an explanation; its final unit is interpretation.

**Common confusion:** A general explanation is not automatically a moral instruction; plot closure is separately N08.

### D03. Embedded discourse — Shared

Construct motivation: Narration/discourse distinction; P03/P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### U05. Embedded discourse forms

**Question:** What distinct forms of represented discourse occur inside the main text?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `direct_speech` | A participant's spoken words are directly represented. |
| `reported_speech` | Another person's statement is paraphrased or reported. |
| `inner_speech` | Thought is presented as a participant's internal utterance. |
| `embedded_account` | A speaker or quoted source tells a subsidiary sequence of events. |
| `cited_text` | A distinct passage from another text or document is represented. |
| `inserted_commentary` | A separately attributed explanatory or evaluative voice intervenes. |
| `other` | Another distinct represented-discourse form. |

**Coding rule:** An observed empty set means no embedded discourse. A label requires an identifiable voice or text relation, not typography alone.

**Illustration:** P03 includes direct speech and a separately introduced closing commentary.

**Common confusion:** Scare quotes around an expression are not dialogue; an epigraph integral to the work is not necessarily removable metadata.

#### U06. Depth of discourse embedding

**Question:** What is the deepest clearly identifiable nesting of represented discourse?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `0` | Only the main discourse level. |
| `1` | The main discourse contains another voice, text, or account. |
| `2_plus` | An already embedded voice/text contains a further represented voice, text, or account. |

**Coding rule:** Main discourse is level 0. Cite the outer and inner boundaries supporting the maximum. This is capped depth, not a count of speakers.

**Illustration:** A narrator recounts a traveller's story, in which a letter is quoted: 2_plus.

**Common confusion:** A three-item request inside dialogue is not three embedding levels.

### D04. Information attribution — Shared

Construct motivation: Perspective and reported information; P01/P02. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### U07. Explicit attribution forms

**Question:** How does the text explicitly identify where information comes from?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `named_person_group` | Names a person or group as an information source. |
| `unnamed_person_group` | Attributes information to unnamed people, rumours, or a collective. |
| `document_text` | Attributes information to a document, inscription, publication, or text. |
| `speaker_observation` | The speaker explicitly presents direct observation or participation as the source. |
| `speaker_inference` | The speaker explicitly marks a conclusion as their own inference. |
| `other` | Another explicit attribution form. |

**Coding rule:** Score attribution as presented, not whether the source is true or reliable. An empty set is valid when no attribution appears.

**Illustration:** P01 combines personal encounters with community reports: speaker_observation and unnamed_person_group.

**Common confusion:** A named character or place is not automatically a cited source.

#### U08. Dominant presented information basis

**Question:** What basis is predominantly presented for the account's substantive statements?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `firsthand_account` | Statements are mainly grounded in the speaker's presented encounters or observations. |
| `reported_account` | Statements mainly relay what other people said or reported. |
| `text_document` | Statements mainly derive from a represented text or documentary record. |
| `explicit_inference` | Statements mainly proceed through explicitly presented inference or explanation. |
| `unattributed_assertion` | Statements are mainly supplied without an explicitly presented source or derivation. |
| `mixed` | More than one basis is substantial and none predominates. |
| `other` | Another identifiable basis. |

**Coding rule:** Assess the whole account's presented basis, not evidential truth. In fiction, an unframed third-person narrative may count as unattributed_assertion without implying poor writing.

**Illustration:** P01's combination of witnessing and hearsay makes mixed a plausible candidate label to test.

**Common confusion:** This overlaps with U07 and E03; calibration must determine whether it contributes a distinct construct.

### D05. Narrating voice — Narrative

Construct motivation: NarraBench perspective; P01/P04/P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### N01. Narrator participation

**Question:** What roles do the narrating voices occupy in the events they recount?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `outside_events` | A narrating voice is not presented as a participant in the recounted events. |
| `witness` | A narrating voice observes events without centrally driving them. |
| `central_participant` | A narrating voice is a central actor in the recounted events. |
| `secondary_participant` | A narrating voice acts in the events but is not their central actor. |
| `other` | A distinct participation relation outside these options. |

**Coding rule:** Applicable to narrative stretches. Multiple narrating voices may have different roles; cite each selected role. Do not identify the narrator with the real author.

**Illustration:** P01's principal voice recounts encounters and sightings: witness. P06's principal voice experiences the discoveries: central_participant.

**Common confusion:** A character saying 'I' in ordinary dialogue is not thereby a narrator.

#### N02. Arrangement of narrating voices

**Question:** How are distinct narrating voices arranged?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `single` | One narrating voice throughout the relevant narrative. |
| `frame_and_embedded` | An outer narrator or transmission frame surrounds or introduces another account. |
| `alternating` | Distinct narrators alternate without one consistently framing the others. |
| `complex_combination` | Both framing and alternation organize substantial portions. |
| `other` | Another arrangement of distinct narrating voices. |

**Coding rule:** A voice change requires a change of teller of an account, not just an ordinary dialogue turn or focalized character. Brief external attribution frames count when integral to the work.

**Illustration:** P06's final transmission sentence frames the preceding first-person account: frame_and_embedded.

**Common confusion:** Third-person description of a fish followed by a fisher's 'I' need not create two narrators.

### D06. Access to knowledge — Narrative

Construct motivation: NarraBench perspective/revelation; P01/P03/P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### N03. Direct access to inner states

**Question:** For how many participants does narration directly present thoughts, feelings, or motives beyond externally visible behaviour?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `none` | No directly presented inner states. |
| `one` | Direct inner-state access is restricted to one participant. |
| `multiple` | Direct inner-state access is supplied for two or more participants. |

**Coding rule:** Count access presented by narration, including quoted thought; ordinary self-report in spoken dialogue alone does not count. Explicit speculation such as 'perhaps she feared' is not direct access. Cite participants without using their identities as features.

**Illustration:** A narrative supplies only a detective's private thoughts, while others are externally described: one.

**Common confusion:** This measures presented access, not whether a narrator is truly omniscient or psychologically correct.

#### N04. Reader–participant knowledge relation

**Question:** How is crucial information distributed between the reader and a sustained focal participant?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `aligned` | The relevant discoveries are presented as becoming available to both together. |
| `reader_ahead` | The text gives readers crucial information the participant lacks. |
| `reader_behind` | The participant is explicitly shown to possess crucial information withheld from the reader. |
| `shifting` | The relationship changes between these states across the narrative. |
| `other` | Another observable relationship. |

**Coding rule:** Identify a sustained focal participant and a crucial information item. If none can be identified, use not_applicable. Judge textual disclosure, not what a genre-savvy reader might guess.

**Illustration:** P03 tells the reader of the older man's death while the younger man is still unaware: reader_ahead at that stage; the whole-text label requires tracking subsequent disclosure.

**Common confusion:** An ambiguous ending or clever reader inference alone does not establish reader_ahead.

### D07. Time and narrative pace — Narrative

Construct motivation: NarraBench time; P01/P03/P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### N05. Temporal presentation devices

**Question:** Which relations between presentation order and event time appear?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `forward_sequence` | Events are presented in forward temporal sequence. |
| `retrospection` | A passage returns to an earlier event or period. |
| `anticipation` | A passage explicitly presents a later event before reaching it in the main sequence. |
| `iterative_summary` | A recurring class of events is summarized rather than individually narrated. |
| `undetermined_order` | Substantial events are presented without a recoverable temporal ordering. |
| `other` | Another temporal device. |

**Coding rule:** Track the main sequence and embedded retrospective/anticipatory accounts separately in evidence. Multiple devices can coexist. Predicted possibilities do not automatically count as narrated future events.

**Illustration:** P01 combines forward movement, accounts of an intervening period, and habitual activities.

**Common confusion:** Past tense alone is not retrospection; a story written entirely in past tense may be linear.

#### N06. Scene–summary balance

**Question:** How are event passages distributed between scenes and compressed summaries?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `summary_only` | Event material is entirely compressed account. |
| `summary_dominant` | Most event material is compressed, with some scene enactment. |
| `balanced` | Neither scenes nor summary clearly predominates. |
| `scene_dominant` | Most event material is enacted in scenes, with some summary. |
| `scene_only` | Event material is entirely or almost entirely scene enactment. |

**Coding rule:** A scene follows an unfolding interaction/action with local temporal continuity; summary compresses events or periods. Exclude purely descriptive or expository stretches when judging this balance. No narrated events means not_applicable. These qualitative anchors need calibration.

**Illustration:** P01 primarily summarizes a person's circumstances and reported developments, while including brief sightings.

**Common confusion:** Dialogue can be summarized and description can supply narrative evidence; paragraph length is not a scene detector.

### D08. Revelation and event closure — Narrative

Construct motivation: NarraBench revelation/plot; P03/P04/P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### N07. Retrospective reinterpretation

**Question:** Does later information change the interpretation of earlier presented material?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `none` | Later information adds events without materially changing earlier interpretation. |
| `local` | Later information changes the meaning of a limited earlier detail or episode. |
| `global` | Later information changes the understanding of the central situation or account. |

**Coding rule:** Require an earlier interpretation supported by the text and later evidence that revises it. Cite both. Do not count every unexpected event as reinterpretation.

**Illustration:** P06's discovery about the narrator's condition changes the meaning of earlier encounters: global.

**Common confusion:** A surprise appearance that merely starts a new episode may not reinterpret anything earlier.

#### N08. Event closure

**Question:** How fully are the narrative's principal ongoing event or practical conflict settled?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `resolved` | The principal event/conflict reaches an explicit outcome. |
| `partly_resolved` | Some central strands settle while others remain open. |
| `unresolved` | The main event/conflict remains unsettled. |
| `continuing_cycle` | The text deliberately ends with recurrence or continuation rather than a terminal outcome. |
| `other` | Another identifiable closure pattern. |

**Coding rule:** Consider the main narrative across the whole work, even if commentary follows its event ending. If there is no event/conflict to settle, use not_applicable.

**Illustration:** P04 ends with another bite and an unanswered question about who will tire first: continuing_cycle.

**Common confusion:** A final explanatory paragraph may coexist with a resolved plot; U04 and N08 answer different questions.

### D09. Claims and their arrangement — Expository

Construct motivation: RST-inspired relations; P02/P05. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### E01. Main-position placement

**Question:** Where is the text's principal explicit position first stated?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `opening` | Its first statement starts in the first 20% of the body. |
| `middle` | Its first statement starts after 20% and before the last 20%. |
| `ending` | Its first statement starts in the final 20%. |
| `distributed_positions` | Several independent central positions are presented without one governing position. |
| `no_explicit_position` | The text contains relevant exposition but no explicit governing position. |

**Coding rule:** The judge locates the proposition; code computes its relative character offset. Ignore headings/bylines removed from the analysis view. Repetition at the end does not change the location of its first statement.

**Illustration:** A review presents examples first and states its judgment in the last paragraph: ending.

**Common confusion:** Not every expository text argues a thesis. Distributed positions are not evidence of incoherence.

#### E02. Relations among major propositions

**Question:** What relations connect the text's major expository propositions?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `parallel` | Propositions contribute separate points at a comparable level. |
| `serial_inference` | A proposition supplies a premise for a subsequent conclusion. |
| `contrast` | Propositions compare or oppose alternatives. |
| `cause_effect` | Propositions explain causes, mechanisms, or consequences. |
| `problem_response` | Propositions connect a problem with a response. |
| `classification` | Propositions organize categories and their members or properties. |
| `other` | Another supported relation. |

**Coding rule:** Annotate functional relations, not only connectives. Require at least two propositions and cite the spans connected. This is a coarse description, not a full RST parse.

**Illustration:** P05's numbered commitments offer parallel positions, often with local reason-to-proposal relations.

**Common confusion:** The presence of 'therefore' is not proof that a valid inference was supplied.

### D10. Support and examples — Expository

Construct motivation: RST evidence/elaboration; P02/P05. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### E03. Forms of support supplied

**Question:** What material is actually supplied to support or explain assertions?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `reasoning` | An explicit inferential or explanatory chain. |
| `concrete_case` | A specific case or example. |
| `experience` | Presented first-person experience or observation. |
| `quantitative_material` | Numerical observations or comparisons. |
| `external_testimony` | Another person's statement used in support. |
| `textual_evidence` | Passages or details of a text/document analyzed as support. |
| `analogy_comparison` | A comparison used to support understanding or acceptance. |
| `other` | Another support form. |

**Coding rule:** Record presented support without judging correctness. Empty set means no support is actually supplied. A reference or number counts only if it has a supporting role.

**Illustration:** P02 uses generalized cases and a hypothetical name/signature example; the exact selection needs span-level justification.

**Common confusion:** A citation used as decoration or closing imagery is not automatically textual_evidence.

#### E04. Example–generalization placement

**Question:** Where do examples appear relative to the general statements they illustrate?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `generalization_first` | Relevant general statements principally precede their examples. |
| `example_first` | Examples principally precede the generalizations they motivate. |
| `alternating` | The text repeatedly moves between general statements and examples. |
| `separated` | Examples and related generalizations are separated into distinct blocks without a consistent local order. |
| `other` | Another placement relationship. |

**Coding rule:** Identify explicit example/generalization pairs. If none occur, use not_applicable. Quote both members of a pair and explain their relation.

**Illustration:** A discussion describes three particular cases and then derives a general observation: example_first.

**Common confusion:** Any named person is not automatically an example; the text must use the case to instantiate a general point.

### D11. Alternatives and limitations — Expository

Construct motivation: RST contrast/concession; requires additional development examples. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### E05. Treatment of competing positions

**Question:** How does the text treat a relevant alternative to its position?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `none_presented` | No relevant competing position is represented. |
| `mentioned_only` | An alternative is named without substantive explanation. |
| `explained_without_response` | An alternative is explained but not answered or incorporated. |
| `answered` | The text substantively replies to or rejects an alternative. |
| `integrated` | The text incorporates an alternative into a revised or qualified position. |
| `multiple_treatments` | Different alternatives receive materially different treatments. |

**Coding rule:** An alternative must conflict with, challenge, or offer a relevant substitute for a position; a second subject is not enough. Describe presentation and response, not fairness or argumentative quality.

**Illustration:** A proposal describes an objection about access and revises its eligibility rule in response: integrated.

**Common confusion:** This feature may be not_applicable for purely descriptive exposition with no position or competing explanation.

#### E06. Consequences of admitted limitations

**Question:** What changes, if any, follow an explicitly acknowledged limitation of a claim?

**Answer type:** multiselect.

| Allowed value | Definition |
|---|---|
| `acknowledged_only` | The limitation is stated without changing the claim. |
| `scope_narrowed` | The text reduces the claim's domain or generality. |
| `conditions_added` | The text makes the claim conditional. |
| `claim_revised` | The claim is modified in content. |
| `judgment_suspended` | The text withholds or withdraws a conclusion. |
| `other` | Another explicit consequence. |

**Coding rule:** If no limitation is admitted, return an observed empty set where the expository module applies. Trace the limitation to the affected claim. Multiple limitations may have different consequences.

**Illustration:** A critic states that an interpretation applies only to the early works after recognizing a later exception: scope_narrowed.

**Common confusion:** A vaguely cautious word alone is not an admitted limitation; word-level uncertainty belongs to S04.

### D12. Abstraction and unresolved questions — Expository

Construct motivation: RST-inspired organization and exploratory P02/P05. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### E07. Movement between levels of abstraction

**Question:** How does exposition move between general principles and particular cases or details?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `general_level` | It mainly remains at a general or abstract level. |
| `particular_level` | It mainly remains with individual cases or concrete details. |
| `general_to_particular` | The main movement is from broader statements to particular material. |
| `particular_to_general` | The main movement is from particular material to broader statements. |
| `alternating` | It makes substantial repeated movements between the two levels. |
| `other` | Another observable trajectory. |

**Coding rule:** Assess the main expository progression, including details that are not formal examples. Do not equate technical vocabulary with abstraction. These boundaries need calibration.

**Illustration:** Descriptions of several social types culminate in a broad reflection about life after bereavement: a candidate particular-to-general movement.

**Common confusion:** E04 is the placement of identifiable examples; E07 concerns the whole exposition. Merge them if the distinction proves unreliable.

#### E08. Separation of commitments and open questions

**Question:** How does the text explicitly distinguish settled commitments from issues it leaves open?

**Answer type:** categorical.

| Allowed value | Definition |
|---|---|
| `no_explicit_separation` | No such distinction is explicitly made. |
| `local_contrast` | The distinction occurs within individual passages. |
| `separate_blocks` | Different sections or blocks present commitments and open questions. |
| `both` | Both local contrasts and separate blocks are used. |
| `other` | Another explicit arrangement. |

**Coding rule:** Code the represented boundary, not the author's true certainty. Identify at least one commitment and one explicitly unresolved matter for a nonzero label.

**Illustration:** P05 lists commitments and later identifies unresolved implementation questions: separate_blocks is a plausible illustration.

**Common confusion:** A text may state firm goals and uncertain implementation without contradicting itself.

### D13. Local prose style — Style

Construct motivation: Separate prose-level operationalizations; P01–P06. This is a conceptual link, not a claim that the literature endorses the exact feature definitions.

#### S01. Figurative expression

**Question:** How distributed are clearly figurative expressions in the prose?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `absent` | No clear instance found. |
| `localized` | Clear instances are confined to one local stretch. |
| `distributed` | Clear instances occur in at least two separated parts of the work. |

**Coding rule:** Count observable metaphor, simile, or figurative attribution, not an evaluator's impression of beauty. Supply representative spans. Borderline conventional expressions are excluded or flagged uncertain.

**Illustration:** P06 attributes watchfulness or intention to landscape elements in separated descriptive passages.

**Common confusion:** Supernatural events treated literally within a story are not automatically figurative expression.

#### S02. Syntactic parallelism

**Question:** How distributed are repeated clause or sentence constructions?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `absent` | No clear parallel construction. |
| `localized` | A parallel construction occurs in one local stretch. |
| `distributed` | Parallel constructions occur in at least two separated parts of the work. |

**Coding rule:** A parallel construction requires at least two clauses sharing a recognizable grammatical pattern. Count syntax, not simply the same topic. Repeated equivalent events are separately U02.

**Illustration:** P02 repeatedly introduces categories with parallel constructions; P05 repeatedly links a belief with a proposal.

**Common confusion:** The source edition's line breaks do not establish syntactic parallelism.

#### S03. Explicit evaluative diction

**Question:** How distributed is wording that explicitly approves, disapproves, praises, or disparages?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `absent` | No clearly evaluative wording. |
| `localized` | Explicit evaluation is confined to one local stretch. |
| `distributed` | Explicit evaluation occurs in at least two separated parts. |

**Coding rule:** Record lexical evaluation, regardless of whose voice uses it. Supply evidence and note whether it is narrator or quoted speech. Do not score overall sentiment or endorsement by the real author.

**Illustration:** P02 uses both critical and approving descriptions of different cases.

**Common confusion:** Reporting that someone died or lost money is not itself evaluative diction.

#### S04. Epistemic qualification

**Question:** How distributed is wording that explicitly reduces commitment to the truth of a proposition?

**Answer type:** ordinal.

| Allowed value | Definition |
|---|---|
| `absent` | No clear expression of reduced certainty. |
| `localized` | Clear qualification occurs in one local stretch. |
| `distributed` | It occurs in at least two separated parts. |

**Coding rule:** Include language equivalent to perhaps, apparently, I suppose, or it seems when it qualifies truth commitment. Exclude politeness, a purely conditional rule, and a speaker's preference for one descriptive word. This narrows the earlier generic qualification slot.

**Illustration:** A narrator repeatedly marks accounts as apparent or possible rather than certain.

**Common confusion:** A detailed limitation changes a claim's scope (E06); an uncertainty marker can occur without any such argument.

## What these features would tell us

Suppose an author uses chronological organization in every sampled work. That author has little observed variation on U01, even if the stories have different characters and topics. Another author might use chronology, typologies and associative organization. That suggests greater variation on U01, but does not establish greater overall breadth or writing quality. Compare distributions and distances across reliable features; do not simply count the number of positive answers.

Keep structural and interpretive-style results separate. Do not compare raw narrative and expository scores as though all features applied equally. Distinguish observed absence from missingness, and report feature coverage alongside breadth. Language, register, genre and length can explain variation; raw English/French/Chinese totals are not evidence of cross-language equivalence.

## Gaps and decisions still required

- Not all NarraBench dimensions are represented: agent relationships, setting organization, event causality, plot branching, and some rhetorical/linguistic constructs need explicit coverage review.
- Direct single-text probes do not replicate template-based, matched cross-source comparison or repeated dimension discovery.
- U01/U02/E02, U07/U08/E03, U03/E01, and E04/E07 may duplicate related information; judge semantic distinctions and reliability before assigning equal composite weight.
- The six probes do not estimate reliability, corpus coverage, or cross-language measurement equivalence.
- Definitions and example menus were authored now; the six earlier probes were not scored against this codebook.
- Classical Chinese and modern-cohort literary Chinese need targeted calibration; modern-language tokenization assumptions do not automatically transfer.

Before freezing, broaden discovery across authors, languages, registers, lengths and discourse types; check conceptual coverage and redundant features; score repeated independent annotations; revise ambiguous menus; and validate against qualified human judgments when available. A single-model agreement study establishes repeatability, not correctness. If qualified human validation is unavailable, state that explicitly. Never label an entirely automated instrument human-validated.

The 28-slot size is not a target or a cap. Keep, split, merge, replace or add features according to evidence before freezing. In particular, agent relationships, event causality, setting organization and other omitted narrative constructs may warrant additional features. Conversely, near-duplicate features can overweight one construct if simply averaged.

Deterministic style measurements such as sentence/unit length, paragraph length, punctuation rates and lexical variation remain a separate planned supplement. They are not among these 28 judge features. Their tokenization, short-text rules and language-specific definitions must be frozen separately; character diversity in Chinese is not automatically equivalent to word diversity in English or French.

## Revision transparency

This version adds operational definitions, answer menus, applicability rules and examples to the earlier feature-slot list. The old probes did not use these menus. N04 now explicitly concerns the relationship between reader and focal-participant knowledge. S04 narrows general “verbal qualification” to epistemic qualification: expressions of uncertainty, likelihood or limits on a claim's truth. These are coordinator proposals needing development checks, not discoveries confirmed by new runs.

The document preserves the original division of 8 shared, 8 narrative, 8 expository and 4 style candidates, while grouping them into 13 readable dimensions. The grouping itself must not be mistaken for a validated weighting scheme.

## Literature and provenance

- [SlopShape](https://arxiv.org/pdf/2609.15369v3): method comparator. Its discovery and validation pipeline has not been reproduced here.
- [StoryScope, section 2.1](https://arxiv.org/html/2604.03136v6#S2.SS1): precedent for theory-informed dimensions and data-driven concrete feature discovery.
- [NarraBench](https://aclanthology.org/2026.eacl-long.176.pdf): narrative-theory motivation for constructs such as voice, perspective and temporal presentation; not validation of this codebook.
- [RST relation definitions](https://www.sfu.ca/rst/01intro/definitions.html): motivation for discourse relations such as evidence, contrast and concession; the proposed document-level features are not full RST annotation.
- [GCDT](https://aclanthology.org/2022.aacl-short.47/) and [DISRPT](https://aclanthology.org/2024.lrec-main.447/): multilingual discourse-annotation precedents; neither establishes classical-Chinese validity or invariance of these scores across languages.
- [Exploration record](rubric_exploration.md): actual probe design, corpus observations and limitations.
- [Machine-readable candidate codebook](../planning/rubric_exploration/codebook_candidate_v0_2.json): the same 28 proposed feature definitions for later development.
- [Execution goal](../goal.md): development, validation and bulk-run requirements.

End of candidate codebook. Do not promote it to a frozen instrument without a separately recorded development decision and versioned validation evidence.
