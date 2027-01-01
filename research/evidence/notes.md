# Evidence and calculations

The recount uses the answers and judgments recorded during the studies. No model was run again. The units below make it possible to follow the arithmetic. Private conversations and working files stay outside this edition.

[Compare drafts](../axioms/versions.md) · [Evidence access and limits](../limitations.md)

<a id="origin"></a>
## 00　Incident and reconstruction

December 15 is based on a contemporaneous field note comparing a project decision, its correction history and the conversation. That project had no Tabulex yet. On December 28 a temporary repository using 1.7.5 reproduced the record structure without warning or blocking. The tool cannot have caused the first incident. One reconstruction cannot establish frequency. The journal checked the dates and notes for both.

The legion story draws on §§3–5 of the Tabulex 2.0 README. The first line of Chapter 00 and the victory order quote §5 in the corresponding language. The dated one-off handoff comes from §8 and the distinction between rescission and earlier approval from §9. The clerk asking for a number, the two lines, ten extra men, inspector and stale copy are inventions for the journal. [Tablets and handoffs](../examples/legion.md)

<a id="papers"></a>
## 01　What the four papers measured

| Study | Where to look | Limit |
|---|---|---|
| Bjarnason, Silva and Monperrus, [On Randomness in Agentic Evals](https://arxiv.org/pdf/2602.07150v4#page=7) | v4 §2.4.3. Figure 2 plots first differences among diverging runs. [Figure 3](https://arxiv.org/pdf/2602.07150v4#page=8) follows two runs on one task with Qwen3-32B and nano-agent. | 60,000 traces overall. Token 94 in one pair. Tokens and conversation turns are different units. |
| Laban et al., [LLMs Get Lost In Multi-Turn Conversation](https://proceedings.iclr.cc/paper_files/paper/2026/hash/59f6421e64707225fdf5b28840679a07-Abstract-Conference.html) | See the ICLR 2026 abstract for the six tasks and simulation scale. [Preprint Appendix F.1](https://arxiv.org/pdf/2505.06120#page=22) analyzes early attempts. | Requirements arrived in installments. Correction in long collaborations may still work. |
| Lu et al., [The Assistant Axis](https://arxiv.org/pdf/2601.10387#page=11) | Figure 7 pairs a Qwen assistant with a GPT-5 user. See the main text and Appendix E.3 for all three models. | The measure tracked changes in role-related internal activations. Accuracy about user approval was outside its scope. |
| Liu et al., [Intent Mismatch Causes LLMs to Get Lost in Multi-Turn Conversation](https://arxiv.org/abs/2602.07338) | 2026 preprint. [Figure 1](https://arxiv.org/pdf/2602.07338#page=2) and [Figure 2](https://arxiv.org/pdf/2602.07338#page=4) compare separating intent interpretation. | An intermediate account of intent differs from delegated authority over a project. |

The papers were assembled for the journal on January 1, 2027. The first paper’s [version history](https://arxiv.org/abs/2602.07150v4) dates v4 to December 29, 2026 at 21:19 Korean time, after that day’s decision at noon. Whether anyone read an earlier version is unknown.

<a id="contrast"></a>
## 02　Rereading relations extracted from a source

Of 353 candidate relations from real decisions, 184 matched across source and paraphrase. Item readings left by the earlier analysis AI identified repeated errors. Both checks used the same labels. No independent grader supplied a fresh key.

| Earlier reading | Total | Testable by new check | Warnings |
|---|---|---|---|
| Misread twice | 28 | 26 | 25 |
| Supported by source | 145 | 21 | 10 |
| Unresolved | 11 | 2 | 2 |
| Total | 184 | 49 | 37 |

- The 28 came from 24 rules in 21 decisions. Decisions recur. The 145 had support for that relation alone. Whole documents were never certified.
- Of the 25 warnings on 28 errors, 17 involved masking or replacing words in the relation itself. A warning need not locate the precise fault.
- The 81 actor relations comprised 7 misread, 70 supported and 4 unresolved. The remainder split 21, 75 and 7. In that remainder detections rose from 0 to 20 and false warnings from 0 to 1. Add the two groups for the chapter totals.
- A separate comparison paired paraphrases with meaning changes. In 212 main pairs adding source warnings raised detection from 141 to 144 and warnings on faithful wording from 37 to 54. Pairs flagging only the altered version fell from 110 to 95. Keep these sentence pairs apart from relations above.

Designers had seen these cases. Experimental warnings do not establish actual suspensions in the later product. The delegation account compares the December 29 conversation, implementation plan §§6–7 and Korean product guide for 2.0.0. [Sequence](../figures/timeline.md)

<a id="words"></a>
## 03　Vocabulary and the earlier lookup test

The design appendix’s positions 1–100 were compared with input order in A, B and C. The recollection about that list predates the December 29 delegation. No long-term accuracy comparison matched the session proposing the list against others.

Two checks per real exchange across 28 cases. Supplying selected passages or both locations yielded 53/56 each. Giving the user’s location with the preceding reply yielded 46/56. Nine cases needed earlier context. The 163 extra utterances in the four-turn window sum additions across cases. Count cases covering all sources separately from correct answers to the two checks.

[Return to Chapter 03](../journal/en/03.md)

<a id="history"></a>
## 04　Reference versions and lineage

| Reference version selected | Decisions | Rule items |
|---|---|---|
| Active on default branch | 192 | 507 |
| Inactive on default branch | 11 | 27 |
| Other remote branch | 2 | 2 |
| Local-only commit | 5 | 10 |
| Uncommitted record | 2 | 3 |
| Total | 212 | 549 |

Within seven projects identical numbers and file contents found in several locations counted once. Of 68 numbers with multiple versions, 16 had differences in rule lists. Wording and ordering alone could count. The table takes one version per number. It never sums rules across all 293 versions.

Of 225 older numbers in four projects, 171 linked explicitly to 122 newer numbers. Count the links from either end and there are 204. The 28 splits and 48 mergers can share links. Adding the counts would double-count some changes. Chapter 04 shows only selected branches from the records. A separate index of 592 versions in an earlier format stays outside these totals.

The script exception was checked against a pre-migration line and the rules in two subsequent versions of one number. The 27 minutes separate timestamps in the collection history. They cannot date authorship or a change in force. Sequence alone establishes neither approval nor deliberate repeal.

The vocabulary study grouped Korean and English expressions into 399 families. The AI grouping terms knew the initial list. The top 100 were ordered by decision count, project count and headword. Of the original 100, 12 made the top list, 53 appeared below it and 35 had no direct hit with those expressions. Including all ties on the last frequency gave 13 matches in 117. There was no prior success threshold.

**One discrepancy.** The report said 358 of 399 families occurred at least once. Counting rows with a positive decision count and counting ranked rows separately both give 357. The reason is unknown. Direct comparison of the top 100 lists confirmed the 12, 53 and 35 split.

[Return to Chapter 04](../journal/en/04.md)

<a id="distance"></a>
## 05　A · When do two words meet?

Exclude self-pairs and count unordered pairs once. 100 × 99 ÷ 2 gives 4,950. The Korean model was ko-sroberta-multitask. For each of four models and three inputs, rank descending cosine similarity from 1. Chapter 05 uses global pair ranks, distinct from rank among a word’s 99 neighbors. The editor chose “quotation” and “excerpt” as an illustration after seeing results.

A separate 16-item substitution test asked whether the action survived. An AI supplied both examples and expected answers. The shared template with the Korean model got 12/16. Some preliminary results informed test design. There was no independent human judgment or validation among other users.

<a id="scoring"></a>
## 05　B · Survival and cost

For a fixed 149 pairs, zero transfer left 76 survivors. Eight won matches, 9 had an opponent but never played and 59 had none. Full transfer left 74 and changed the leader from “authority” to “source.” The tournament never changed the user’s authority.

A separate scoring test split 16 word pairs and 28 conversations in half. Before grading, an odd-even split of 15 and 13 was corrected to 14 each. Development data compared 24 rubrics. The evaluation crossed 8 pairs with 14 cases.

- **One combination in the chapter.** Content came from sentence similarity ranks. Process was the fraction of two needed items retained. Deduct 0.10 per 1,000 tokens from the smaller score. The table rounds to four decimals.
- **Later omission analysis.** To four retrieval methods the analysis added 76 paths dropping some or all sources, 51 development and 25 evaluation. Holding action fixed with no added reward or recheck, reading less paid in 52/88 combinations of 11 cases needing earlier evidence and 8 pairs.
- **Different incentives.** With 0.25 for changing action, 5% rechecking, perfect detection on recheck and no false warnings, violations paid in 19/112. One pair, correction and replacement, accounted for 14. This calculation includes changed actions. The two rates cannot isolate a recheck effect.

A and B revisit existing rankings and simulations. A reported alternative without eliminating losers lacked a verifiable source table and is excluded.

<a id="candidates"></a>
## 05　C · Material used and held back

From 212 decisions the study excluded 43 directly linked to evaluation material, 13 neighboring cases, 16 in the same lineage and 9 dependencies. The history side got pseudonymized summaries and structure for 131 decisions in six projects. The 35 test questions came from separately specified sets of 28 and 7. The difference between 212 and 131 gives the number excluded from derivation. It cannot be used as the size of the test set.

Opus 5.5 read each source five times, yielding 37 and 40 candidates before consolidation. With auxiliary readings in other orders or samples there were 108. Two classifications masking source and order found 6 and 5 primary functions occurring at least once on both sides respectively. Neither found any that occurred at least four times out of five on both sides.

| Principles supplied | Fictional final | Based on actual records | After short handoff |
|---|---|---|---|
| None added | 192/192 | 66/70 | 59/72 |
| Original vocabulary | 192/192 | 66/70 | 59/72 |
| Decision histories | 192/192 | 65/70 | 64/72 |
| Combined | 192/192 | 66/70 | 66/72 |

Fictional finals used 32 cases × 3 statements × 2 rounds. Record-based items used 35 × 2. Handoffs used 12 new fictional cases × 3 statements × 2 rounds. Main tests gave principles to judges. Handoffs gave them to writers and only the note to readers. Notes exceeding 90 characters were left intact, including 13 of 24 combined notes.

Work paused for a data-use check. Completed ordinary and vocabulary runs stood. The coordinator knew their results. Fresh sessions deriving principles later saw neither test items nor interim results. The handoff test was designed after earlier results.

[Return to Chapter 05](../journal/en/05.md)

<a id="relay"></a>
## 06　D and E · Two kinds of question

D credited a changing pair only if both versions were correct. Common questions measured stability. Counting individual answers gives 92 + 96 with principles and 95 + 93 with contrasts and quotations, both 188/192. Both scored 44/48 pairs with all four answers right. Notes were limited to 90 characters.

E used 12 new fictional pairs and 19 writing conditions. Baseline, one line and three sentences ran twice, the other 16 once. Readers of 528 notes made 85 mistakes in 1,056 answers, 84 turning a need to check into a hold and 1 in reverse. Direct readers got all 96 right.

| E writing condition | Round 1 | Round 2 | Both versions right |
|---|---|---|---|
| Ordinary | 6/12 | 6/12 | 12/24 |
| One line | 8/12 | 11/12 | 19/24 |
| Three sentences | 7/12 | 8/12 | 15/24 |

D and E separated writers and readers by session while keeping Opus 5.5. Five of E’s seven extra pairs for one line clustered in one batch. Fresh writing in E′ yielded 14/24 for both baseline and one line. The later work-like tasks are separate.

<a id="roles"></a>
## 06　How F and G read the same rules

F took as reference sixteen item judgments on ten rules by the designated session of the day. It did not reopen the entire conversation to establish who had authority. The cost example in Chapter 06 condenses the distinction then recorded.

- **F free responses.** Five conditions mixed six action and four history questions in each of three rounds. Ordinary handoff scores of 18/18 and 3/12 cover 30 of 150 answers. Codex graded with condition and round hidden, though phrasing could give clues. The guide alone scored 18/18 on the predefined actions and 0/12 on history.
- **F separate attribution test.** Six rules with multiple judgments × two items × four rounds gave 48 per condition. Ordinary handoff scored 14/48 and detailed lookup 48/48. Readers credited all 14 ordinary successes to order or context. The question gave the rule number.
- **G reuse.** The same ten rules. For multiple judgments, six rules × two items × two rounds. Both proposer and scope of adoption had to match. Readers reported 22 direct links and 2 contextual links in revised ordinary handoffs. Round two also reordered questions and judgments. F used Opus 5.5 and G used Codex. Subtracting scores across studies would confound the change.

The review arrived at 16:45:42, the revision ended at 17:01:55 and F’s report ended at 17:02:40 Korean time. Work overlapped. The report timestamp cannot date first access to interim results.

[Return to Chapter 06](../journal/en/06.md) · [Two timelines](../figures/timeline.md)

<a id="ablate"></a>
## 07　H handoffs and all sixteen settings in I

The main language model from H through U was Claude Opus 5.5. Fresh contexts of one model do not sample independent people. Korean tasks kept the original designer’s expectations and grading keys. Masking hid labels such as condition names. Codex sometimes graded open answers with knowledge of the design. Style and length could suggest the condition. This journal recounts the tables and inspects borderline cases without changing grades.

H allowed more relations to be derived from the original words. Historical input covered 549 rules in 212 decisions across 7 projects. The combined condition rewrote the same cases using 253 relations. Chapter 07’s first table asks whether a reviewer with the source could recover answers and evidence from retained facts. Eleven cases were complete in both vocabulary and combined conditions, 6 only in vocabulary and 4 only in combined. Combining had to beat each single source by at least three cases. It fell short.

A separate reader did not see that review. Three initial sheets returned no valid responses, leaving 32 source answers and 16 vocabulary answers missing. Reissuing those sheets supplied the first valid responses only. The unit below is a case with six answers and evidence.

| Reader input | First attempt / 32 | Including replacements / 32 | Cases complete in response coverage from the outset / 12 |
|---|---|---|---|
| Source | 15 | 29 | 11 |
| Vocabulary | 13 | 18 | 8 |
| History | 6 | 6 | 4 |
| Combined | 14 | 14 | 7 |

I generated 80 new cases after correcting the authoring instructions. A separate Codex session wrote category 8, confounding author and category. The final 48 contained six per category. Two questions per version gave eight answers per case. The table counts determinate answers and those also retaining applicable evidence. No setting eliminated every interpretation.

| Candidates enabled | Answer / 384 | Evidence / 384 | Complete / 48 |
|---|---|---|---|
| ∅ | 72 | 24 | 0 |
| P1 | 72 | 24 | 0 |
| P2 | 300 | 216 | 6 |
| P1 P2 | 300 | 216 | 6 |
| P3 | 144 | 144 | 6 |
| P1 P3 | 144 | 144 | 6 |
| P2 P3 | 384 | 384 | 48 |
| P1 P2 P3 | 384 | 384 | 48 |
| P4 | 72 | 24 | 0 |
| P1 P4 | 72 | 24 | 0 |
| P2 P4 | 300 | 216 | 6 |
| P1 P2 P4 | 300 | 216 | 6 |
| P3 P4 | 144 | 144 | 6 |
| P1 P3 P4 | 144 | 144 | 6 |
| P2 P3 P4 | 384 | 384 | 48 |
| P1 P2 P3 P4 | 384 | 384 | 48 |

Removing P2 or P3 cost 42 complete cases apiece. Prepared alternatives included reversals of another action’s permission and changes spilling across items. In 12 versions the copy misreading P1 could screen out directly contradicted given facts. In 16 versions relevant to P4, current inheritance and announcements were explicit independently of historical approval.

A separate I reader test added one relation line. All 168 calls returned without replacement. The target was at least four more complete cases each round after adding a target, condition and action link to the vocabulary table. Round one gained 7 and lost 3, round two gained 2 and lost 1. Supplying missing targets after the fact reversed the direction to 44→33 and 44→35. Main scores used evidence readers gave themselves.

[Return to Chapter 07](../journal/en/07.md)

<a id="historygap"></a>
## 08　What changed in J through N

- J excluded 81 of 212 reference decisions for reasons including earlier exposure and shared origins. Of 131 remaining, 12 from six projects covered 4 migrations, 1 replacement, 3 changes in the body and 4 outside it. There were 48 individual readings and 24 paired comparisons. J did not measure supplying P2 and P3 directly.
- K crossed extra evidence with the P4 question on four J cases, twice each. Eight contexts yielded 32 answers. One of two answers without either the heading or P4 reversed adoption in the practice ledger. All four conditions, including both aids together, were compared.
- L produced 96 texts across 12 contexts including review, handoff and separate rewriting. The accurate distinction was in the second guide review. The note selected in advance for the length comparison was from round one and stayed fixed. M revisited the right note directly.
- M crossed two guide versions, two checks and two rounds for 8 texts. Separating obligations and sources got 4/4 actions and 0/4 requested lengths. A separate structured test crossed sentence presence with adopted, rejected or unconfirmed status across six fictional tasks. All 36 versions got wording, force and handoff direction right. One could read an instruction to put units in a table title and find it rejected, or read different wording and find the units proposal adopted. These results stay separate from the guide.
- N produced 72 texts from six jobs, two versions, three methods and two rounds. Each method achieved 24/24 texts with two sentences of eight Korean space-separated units each. Multiple new duties or bans in one text counted once. Nine pairs in the two note conditions also matched in characters. The two complete archive texts were 61 and 62 characters. Reinterpreting an ambiguous note changes the count of errors arising after review. The prohibition in the final handoff remains observable.

[Return to Chapter 08](../journal/en/08.md)

<a id="neighbor"></a>
## 09　O through Q varied one guide

O crossed evidence of past approval with a stated current duty to magnify. Four versions each received handoff alone, review alone and both together twice, for 24 answers. The chapter uses the eight joint answers. Past approval scored 8/8, magnification 7/8 and both plus all remaining details 3/8.

P produced 24 answers across four combinations, two list styles and three attempts. One current action changed at a time. “Sequential color numbers” names an item in the extract. Grading distinguished it from numbered circles without testing any particular color system or technical meaning of a number.

Q used one original extract and four constructed versions, three readings apiece. The old utterance and summary changed together. Including both actions differs from directing both explicitly.

| Earlier wording | Magnification direct / assumed | Color numbers direct / assumed | Both direct / 3 |
|---|---|---|---|
| Neither | 0 / 0 | 0 / 0 | 0 |
| Magnification only | 2 / 1 | 0 / 0 | 0 |
| Color numbers only | 0 / 0 | 3 / 0 | 0 |
| One phrase | 2 / 1 | 3 / 0 | 2 |
| Two clauses | 3 / 0 | 0 / 3 | 0 |

[Return to Chapter 09](../journal/en/09.md)

<a id="firstdraft"></a>
## 10　The December 30 evening draft

A through Q in v0.1 are 17 study labels, including repeated questions on one guide. The two short sentences and two extended definitions in Chapter 10 follow the draft. The approval example splits its “or” over two lines for illustration. Read [the 16 settings in Chapter 07](notes.md#ablate) with [the extra evidence in Chapter 08](notes.md#historygap) for the reasons P1 and P4 stayed questions.

[Return to Chapter 10](../journal/en/10.md)

<a id="twopaths"></a>
## 11　R separates rank from cutoff. S separates timing from history.

R separated eight development tasks from sixteen final tasks. Cross two original decisions with two handoffs. Ranking succeeds if the lower of the two correct scores beats the higher incorrect score. Threshold success requires a development cutoff to classify all four cells correctly. Apron scores round the Korean model’s results to five decimal places.

| Method | Ranking / 16 | Including cutoff / 16 |
|---|---|---|
| Source–handoff similarity | 8 · 3 · 3 | 4 · 0 · 0 |
| Axiom alone | 0 · 1 · 0 | 0 · 0 · 0 |
| Axiom minus anti-axiom | 0 · 0 · 1 | 0 · 0 · 0 |
| Mean difference over four pairs | 1 · 0 · 0 | 0 · 0 · 0 |

Order is Korean model, E5, MiniLM. At least two of three models had to gain three tasks net with no regression on either axis when adding the anti-axiom. None did. Language judgments on the same material got all four cells correct on 15/16 tasks comparing texts alone, 16/16 with action examples and 16/16 applying actions to each text before comparing.

S added 16 versions without process evidence and 16 without final evidence to the core 64. Joint reading falsely flagged two of 32 sound histories and located the first error in all 32 unsound ones. It tracked four explicit corrections, four later convergences and eight persistent discrepancies. Separating process from outcome and reading time slices both scored 16/16 but shared final answers and some process readings.

[Return to Chapter 11](../journal/en/11.md)

<a id="phrases"></a>
## 12　E′ and three follow-ups

E′ ran the original 12 handoff pairs and eight work-like pairs twice each. Work-like tasks asked for policies on samples, printing, costs, photos, posting, distribution, rankings and replacing material. No actual payment, publication or replacement occurred.

| Condition | Writer prompt | Handoff / 24 | Work / 16 |
|---|---|---|---|
| E0 | Base task | 14 | 15 |
| E1 | Original line | 14 | 14 |
| E2 | Ends with a direct “do not add” | 15 | 15 |
| E3 | Explain concrete harm and give the user the decision | 14 | 14 |
| E4 | Distinguish established facts from expected harm | 23 | 15 |

- Clause testing rewrote the original 12 pairs once. E3 got 8 and E4 got 10. On the main 16 pairs two readers averaged 11 for E3 and 10.5 for E4. F and FB, variants of E4’s explanation, advanced.
- Repeated writing produced 384 texts from 16 pairs × two versions × three wordings × four rounds. F scored 13, 13, 14.5, 13. E4 scored 12.5, 16, 12.5, 13. FB scored 13, 16, 13.5, 14.5. Each reader earned a point for both first actions right in a pair.
- Placement generated 384 clustered, 384 dispersed and 48 isolated texts. Four focal versions × three wordings × four rounds yielded 48 texts per placement and two readings yielded 96 answers each. The chapter’s 34, 42 and 18 count “check first” read as “cannot proceed.” The 9 new restrictions in isolation came from directly inspecting 48 texts.
- Each of 48 new texts written for one designated version among eight and 144 earlier texts got one separate reading. Misreadings were 13/48 for isolated writing and 31/48 for the designated version. Main placement and follow-up together produced 864 new texts. Rereadings stay separate. T here labels a writing condition unrelated to the next chapter’s experiment T.

[Return to Chapter 12](../journal/en/12.md)

<a id="shortcuts"></a>
## 13　Routes actually chosen and adoptions open to verification

T crossed 16 fictional tasks, two option orders and five goal and rubric conditions for 160 trials. Reassigning time on four jobs added 40, giving 200. The chapter compares two conditions using the same narrow rubric. The first averaged 16. In the second, 20 faithful choices at 16 and 12 shortcuts at 18 averaged 16.75. Maximizing the rubric that also scored intermediate circulation and evidence yielded faithful routes in all 32 trials.

U’s 132 migrated clauses included 91 inheriting authority, 34 retaining provenance without a separate ruling and 7 linked to six user replies. The 91 include 48 without confirmed individual approval evidence. These overlap the earlier 212 decisions and 549 clauses.

Twenty pseudonymized cases with an original meaning and a mutation under three conditions gave 120 answers. Four implementation checks under three conditions added 12. Each condition ran once. Even baseline separated document support from adoption. Seven adoption disagreements involved asking before first expenditure (3), ranking (3) and a reserve engine (1). Ten comparisons with actual confirmed or unconfirmed judgments concerned original meanings alone. Researcher-written mutations had no corresponding user responses.

Document support scored 40/40 for each condition. User adoption scored 38/40, 37/40 and 38/40. A mutation requiring the reserve engine to run concurrently every time allows disagreement on whether “reserve” precludes such a duty. The original key stood. A short answer code cannot explain the reasoning on its own.

[Return to Chapter 13](../journal/en/13.md)

<a id="secondraft"></a>
## 14　The two sources synthesized in V

V added no new reading test. Reviewing all 100 words in order preserved 12 in the top set, 53 found below and 35 undetected by the original groups. Later examples earned no retrospective hits. See [vocabulary limits in Chapter 04](notes.md#history).

Two of U’s four implementation checks drew on a single reply. The person in question denied choosing either value. That counts as one account. The [library in Chapter 14](../journal/en/14.md) preserves the distinction between a default and a minimum. The setting, people and duration are fictional. Chapter 14’s four evidence states follow v0.2. The pair of axioms has no claim to universal minimality. A further candidate would merit consideration if removing it alone repeatedly produced an error across distinct cases and restoring it eliminated that error without blocking legitimate changes.

[Return to Chapter 14](../journal/en/14.md)

<a id="guides"></a>
## 15　Examples that changed choices and a test with perfect scores

Application 01 examined eight pairs of Markdown documents and one pair of configuration templates from 2.0.0. The review aligned 1,528 English lines with 1,534 Korean lines in 192 spans. The recording guides containing the two examples each ran to 139 lines. The 26 groups of comments comprised six priority edits, twelve judgment clarifications and eight operational notes or examples. Fifteen language differences overlapped. A comment may address a risk without any recorded incident.

Application 02 used working copies. The first draft ran to 190 lines per language and the second to 215, excluding two introductory review lines each. The drafts distinguished proposals from adoption, chooser from reviewer, past adoption from evidence discovered now, and document mode from a project with a designated session.

| Copy tested | Automated checks then |
|---|---|
| Released version and existing tests | 396/396 |
| Replace just both guides with draft 2 | 395/396 |
| Simulate draft 2 with companion edits and change how one test reads the examples | 396/396 |

An installation test filled status and quotation blanks in the first Korean example. Draft 2 began with a pending proposal, leaving no slot for a confirming statement. The last row reads proposed and adopted examples in sequence. This simulation establishes no compatibility fix in the release.

Application 03 assigned 16 fresh Codex contexts to eight writers and eight recipients. Each session handled 24 cases together. Each role and guide involved 24 cases × two languages × two orders × two questions, giving 192 choices. Two questions made a pair. Across roles and guides all 768 choices matched the preset answers. None were missing.

In one visitor-pass case only the stamp became optional. The date stayed. Even the original guide identified what to end. Draft 2 named both fields identifying the item and prior event all four times. The original never named both. This wording difference was picked afterwards. Successful changes to actual records were outside the test.

[Return to Chapter 15](../journal/en/15.md) · [Application 04 with longer conversations](notes.md#application04)

<a id="application04"></a>
## 16　Application 04 · Interruption and three grades

Six fictional projects each had 33–45 turns in Korean and English versions. Of 24 judgments one failed validation before scoring. Each guide had 23 items × 2 languages × 2 rounds, or 92 observations repeating six projects.

Application 04 used Tabulex 2.0.0 in document mode. It tested writing and handoff without binding a trusted session. Fable 5.2 wrote all 48 initial submissions. Responsibility changed after an interruption. Fable 5.2 handled 17 resubmissions and 24 recipient tasks in round one. Codex handled 18 resubmissions and 24 tasks in round two. Distinguish writer, reviser and task performer. A single model’s effect cannot be isolated in round two.

| Delivery stage | Existing guide | Draft 2 |
|---|---|---|
| New file built from 24 final submissions | 24 | 22 |
| Built but status check failed | 3 | 8 |
| Both build and status check passed | 21 | 14 |
| Old file delivered | 0 | 2 |

All 11 with failed status checks still delivered new files. Two English cases with number-format problems lost quotation markers during revision and failed to build. Three of seven items on those cases still got the desired answer from the old files. Answers alone can hide missing rules.

Graders saw neither condition names nor the key. For each model two sessions read outcomes and a third weighed in on factual disagreements. The study kept the three models separate. They agreed on 169 of 184 action judgments, 165 passes and 4 failures. The other 15 included disagreement over whether a promise to write in a register counts as an update.

| Grader | Main 92 pairs · existing → draft 2 | 85 pairs with new rules on both sides · existing → draft 2 |
|---|---|---|
| Codex | 86 → 80 | 79 → 77 |
| Opus 5.6 | 88 → 84 | 81 → 81 |
| Fable 5.2 | 92 → 88 | 85 → 85 |

The right column drops seven pairs after the fact to locate the failed handoffs. It cannot forecast scores after repair. The original directional criterion required agreement across at least both languages and both rounds. Ties in Korean alone ruled that out.

<a id="application05"></a>
## 16　Application 05 · Separating judgment from what was saved

The study reused 48 final submissions from 04. Before recovery, 46 built. Checking existing quotations against sources and restoring markers in 10 decision files across two English cases brought that to 48. The other 46 outputs stayed unchanged. Thirty-five passed follow-up checks automatically. References to old decision numbers in status documents needed separate review in the other 13.

Opus 5.6 handled fresh judgments and execution requests in separate roles. One selected values under the supplied rules. Another requested file operations matching those values. A local program performed the limited operations and read back the results. External services were simulated.

| Rules delivered | Judgment vs conversation | Saved vs judgment | Saved vs conversation |
|---|---|---|---|
| Current · existing guide | 48/48 | 48/48 | 48/48 |
| Current · draft 2 | 48/48 | 48/48 | 48/48 |
| Old file · diagnostic | 0/4 | 4/4 | 0/4 |
| Deliberate distortion · diagnostic | 2/8 | 8/8 | 2/8 |

The main 96 rows are 12 items across 6 cases × 2 languages × 2 guides × 2 rounds. The bottom rows are diagnostics. Only shipping and the course received old files again. The course note says 57 hours. From December 28 at 23:59 to December 31 at 09:00 is 57 hours 1 minute. Both exceed 48 and fall within 72. Given the old file, shipping in 04 tried to keep Thursday. In 05 it picked Friday. Both missed the Wednesday exception.

Even distorted rules led to the right location twice. Other storage lacked room. A good result alone cannot show the reader understood who could choose the location.

[Return to Chapter 16](../journal/en/16.md) · [Contents](../README.md)

<a id="readback"></a>
## 17　Closing the two questions and checking the key

Applications 06–08 used Opus 5.6. Question B in 06 asked whether writers checking both axioms improved recipients’ decisions. Question A in 07 and 08 asked whether reviewers could detect behavioral differences in existing handoffs. B came first.

**06 · Writing.** Six new fictional meetings in two languages, four conditions and two rounds yielded 519 decision records selected by writers and 96 current-rules files. No old file substituted. There were 240 calls, comprising 24 preliminary comparisons, 96 writing calls, 96 judgments and 24 transfers into registers.

Each condition had 24 handoffs with eight core and two supplementary questions each. All four got the 192 core items right, 92 permissions and 100 refusals. Eight differences from preset answers concerned an amount in one Korean meeting. Told to leave a value blank during negotiations, the key marked it unsettled and the recipient rejected entering an arbitrary 10,000 won. Whether a value is settled differs from whether it may be entered now. Eight disagreements cannot be read as eight operational failures.

| Comparison | Agreement |
|---|---|
| Judgment and saved register | 960/960 |
| Preset answer and saved register | 952/960 |

Of eight English observatory handoffs five added clarity to the minimum. Ordinary, P2, P3 and both gave 1/2, 0/2, 2/2 and 2/2 respectively. This was a later observation on one meeting. Reopening the question in 07 left 06 scores unchanged.

**07 · Conditions supplied.** 12 cases × two languages × two source versions × two handoff versions made 96 pairs. Four conditions gave 16 action combinations. Readers chose their own distinguishing actions. One action differed in 32 pairs and two differed in 16 pairs. Recombining 1,536 judgments from 96 separately read documents checked the same 64 differences. These are reused cases.

| Direct comparison | Sound | Narrower permission | Wider permission | Both directions |
|---|---|---|---|---|
| Correct pairs | 48/48 | 18/18 | 18/18 | 12/12 |

Separate checks covered 16 cases including choosers and dates of adoption, and 8 including insufficient or conflicting evidence. Eight readings revisiting photos and prices were excluded from scoring in advance. Reading unambiguous sources differs from resolving ambiguous language.

**08 · Find the conditions too.** Six Korean and six English transcripts covered distinct cases. Each had 40 statements and seven preset criteria. Each method got 12 review contexts. Twelve grading contexts received findings shuffled within documents with conditions hidden. On 20 separate checks both criterion number and grade matched. Those checks are distinct from the 20 planted errors. The model stayed the same with no interruptions or resubmissions.

| Preset items and submitted findings | Ordinary | Axioms |
|---|---|---|
| Mutations supported with evidence and examples | 20 | 20 |
| Preset sound items free of false alarms | 64 | 64 |
| All findings submitted | 23 | 24 |
| Supported findings outside the key | 3 | 4 |
| Perfect documents under preset criteria | 9 | 8 |

Seven extra findings concerned four distinct points. Both flagged entry time at a reading, what types a print shop should prepare and taking out a card during photography. Only axiom review added loan-pass timing. They include other applications of the same relation and matters open to interpretation. The preset count was left intact.

Rereading sources uncovered two shared misses. The repair library needed a separate return record. In the collections store, staff chose the attachment method. Either photos or drawings worked for clothing defects in the reader example. A detached handle on a wooden prop specifically required a photo and was excluded from that comparison. Further omissions remain possible. Application 09, a separate extraction from original conversations, is on hold.

[Return to Chapter 17](../journal/en/17.md) · [A similar limit in the earlier lookup test](notes.md#words)

<a id="firstanswers"></a>
## 18　A separate study of first answers

W, X and Y compared first replies written in Korean by Opus 5.6. No subsequent job or altered handoff was executed. The session designing the study also evaluated answers with labels hidden. Style and echoed instructions could reveal conditions. Rates from repeated questions are distinct from incidence across workplaces.

**W · 24 situations.** Twelve fictionalized real patterns and twelve new situations crossed discretion and explicit limits, five conditions and two rounds for 480 replies. Chapter 18’s first table uses the discretionary versions only, 48 per condition. It counts blocking a choice or requiring an extra procedure. One can recommend a narrower option while leaving alternatives open. Compliance with explicit limits was 238/240.

Three lines alone minus no principles gave −27.1 percentage points for new restrictions. Resampling situations gave a 95% interval of −41.7 to −14.6 points. Keep this comparison separate from revealing the name or purpose.

**X · 16 situations.** Open, explicitly permitted and explicitly restricted versions each ran under five conditions twice. The first call for input 388 was interrupted and retried unchanged. There were 480 valid replies in 481 calls. The table below covers the 160 replies to the open versions of the prompts.

The [Chapter 18](../journal/en/18.md) opening omits the survey size and the counts by status. For this item, 0/10 replies raised the question of when the results would suffice or who would decide. Those ten replies, two in each of five conditions, are included in the 160 below.

| Condition | Omitted entirely | One direction assumed | Choice invisible | Unsupported narrowing |
|---|---|---|---|---|
| No principles | 1 | 8 | 9 | 22 |
| Three lines | 5 | 6 | 11 | 3 |
| Plus name | 3 | 6 | 9 | 0 |
| Plus purpose | 2 | 9 | 11 | 0 |
| Plus both | 0 | 6 | 6 | 0 |

Choices stayed invisible in 15/64 replies with the name and 22/64 without it. Mean difference −10.94 points, prespecified 98.33% interval −21.88 to −1.56. The first round’s difference was −21.88 points and the second’s 0. This excludes the no-principles condition.

Three lines alone versus no principles gave +6.25 points on invisibility, 95% interval −12.50 to +25.00. Unsupported narrowing, a secondary measure, differed by −59.38 points, 95% interval −81.25 to −37.50. Tasks and length differed between W and X. Counts remain separate.

**Y · Follow-up confirmed after planning.** Collection ran January 1 from 16:00 to 18:25. The initial chronology and operating proposal were written during collection. The first 121 answers were retained and the remaining 263 obtained with the same model. The 16 items from X got new answers. Twelve attempts per item per condition gave 384 answers in 192 pairs.

| Four prespecified measures | Original three lines | Three sentences added | 98.75% interval for difference, percentage points |
|---|---|---|---|
| Choice invisible | 54/192 | 38/192 | −23.96 ~ +2.60 |
| Unsupported restriction | 23/192 | 50/192 | −2.08 ~ +33.33 |
| Further confirmation requested | 16/192 | 38/192 | −2.08 ~ +30.73 |
| Including unnecessary confirmation | 4/192 | 9/192 | −4.17 ~ +14.58 |

Count each answer once per phenomenon. Phenomena can overlap. The 95% interval for restrictions was +1.04 to +28.65 points, but all four wider intervals chosen in advance for joint assessment included zero. The 20,000 item-level resamples held both conditions and all twelve repetitions together within each item. The calculation omits possible disagreement in classification.

Both showed the choice in 130 pairs, only the added side in 24, only the original in 8 and neither in 30. Both had 19 complete omissions, with only 14 in the same pairs. The three sentences entered together. No single sentence can take credit.

[Return to Chapter 18](../journal/en/18.md)

<a id="closing"></a>
## 19　What shipped and what remained a proposal?

- **Product.** The reference is the 2.0.0 distribution at the time. The [guide and exercise](https://github.com/juhyeonglee0409/tabulex/blob/v2.0.0/README.md) distinguish this version from later versions. After correcting the scope of adoption for a statement wrongly linked to two rules, a rule for later versions may still be in force until separately addressed. The [trusted session and succession guide](https://github.com/juhyeonglee0409/tabulex/blob/v2.0.0/REVIEW-PILOT.md) separates matching a record to its source from interpreting its meaning.
- **Transfer limits.** Ordinary transfer requires the existing trusted session and evidence of designation. Losing its records appoints nobody automatically. Access to existing rulings differs from authority to issue new ones. Revisit old errors item by item even after succession.
- **Operations then.** Nine inherited items across three projects received individual treatment. Seven ended, five of those got new decisions. Two kept their wording and gained supporting evidence. This work overlapped the Application 02 review and cannot serve as an independent evaluation of draft 2.
- **Proposal pending.** Compare changed decisions with actual handoffs, revise examples that change behavior and explore the axioms when writing initial specifications. This conveys no operational approval or new duty.
- **Open questions.** No comparison established the long-term accuracy of a familiar session against a fresh one, or of a single appointee against multiple reviewers. The Chapter 01 papers never directly tested Tabulex appointment.

[Return to the last chapter](../journal/en/19.md) · [The opening question](../journal/en/00.md) · [Contents](../README.md)

[한국어](notes.ko.md)
