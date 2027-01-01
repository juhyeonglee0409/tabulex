# What gives a rule its force?

[한국어](DESIGN.ko.md) · [Tabulex](README.md) · [1.7 recording rules](RULES.md) · [Review guide](REVIEW-PILOT.md)

**A suggestion repeated a hundred times still has one source.**

An agent proposes deploying every release as soon as the tests pass. A second agent puts that in the checklist. A third writes a test that fails if a release has to wait. By now the project has a policy, a checklist and a passing test. Who agreed to the policy?

That gap is the reason for Tabulex.

## Write for the next decision

A new agent has limited context. Every old instruction on its first page competes with the rule it needs today. The first page says when to deploy the release. The linked decision keeps the previous schedule, the reason for changing it and the alternatives the team tried.

The [current page](example/docs/decisions/CURRENT.md) can be generated again because the decision files keep that history. The [status page](example/docs/STATUS.md) is written by hand because the project owner knows whether the work is still going ahead. A new agent can read both, open the relevant area and start. When it questions a rule, it has a path back to the evidence.

## Keep three questions separate

| Question | In the deployment exercise |
| --- | --- |
| What should the next agent do? | An inherited instruction still applies within its existing scope until a ruling changes it. |
| Who said what? | An agent proposed immediate deployment for 0.8.2 and all later releases. The owner answered about this release. Forwarding that exchange adds a messenger. |
| Who interpreted the exchange? | The designated session recorded an interpretation. Its own judgment can be identified separately from an owner's decision. |

A reply can accept a whole proposal, one condition, an implementation step or an exception. The reviewer links the reply to the proposal it actually addresses, even when several turns intervene. If the target is unclear, leave that adoption unconfirmed. A fresh proposal still needs a decision. An inherited rule already has a history. Inheriting it preserves the previous scope and adds no new approval.

In the [exercise](demo/deploy.py), this release and later releases occupy separate rule lines. Each can be held on its own. Two findings on **one** line can describe different histories, but a finding reference cannot suspend half that line. Look up the reference when the shared description leaves room for doubt. Array order carries no meaning.

## Trust one interpreter and keep the evidence

Tabulex 2.0 gives one owner-designated session at a time the authority to interpret a project. Workers can submit proposals. The designated session can record a judgment of its own or attest to an owner decision. The tool accepts that judgment without a second model or a vote. This keeps the number of approvals small and makes the cost of a mistaken interpretation visible.

Correcting the evidence changes what we can say about the owner’s approval. Holding the rule for later releases takes it off the current page. Restoring it brings it back with the same gap in its history. The original decision remains available throughout.

## Read a successful check narrowly

| Evidence | What it tells you |
| --- | --- |
| `check --documents` | The shared records and pages agree under the document checks. Supply a Git base to test for changes against earlier records. |
| `check --authority` | The local ledger and project agree when the recorded actions are replayed. |
| `trail --event EVENT` | A particular ruling matches its saved call in the original session log. |
| `roles --part REF` | The selected source records for that finding still match, or their availability or contents have changed. |

The reply about this release exists in the fictional conversation. Attaching it to all later releases is still a mistake. **A perfect match can support a bad interpretation.** The exercise runs the checks on both readings.

The same limit applies at first appointment. A free-form appointment depends on the agent understanding the owner's message. New installations require one exact phrase at the first appointment to reduce that ambiguity. Existing designations stay in place. It cannot authenticate the person at the keyboard or guarantee a later interpretation. See [the appointment procedure](REVIEW-PILOT.md#choose-a-session-only-if-you-want-local-review).

## Share the rule and protect its history

A teammate can inspect shared Markdown and check a clone without taking ownership of the project. Keep the private ledger, its plaintext backups and original conversations separate. General handoffs omit private part names and raw conversations. Public rule text and project identifiers can still identify a project. Review them before sharing.

Tabulex relies on the integrity of the local machine. A missing ledger calls for recovery. An absent source leaves a gap. A person or process able to rewrite the originals and all local evidence can defeat these comparisons. The [recovery guide](REVIEW-PILOT.md) describes what survives a move.

The aim is simple. When the next agent asks “Why every release?”, it should find what we know, what remains open and who last made the call.

## Observation and judgment

Ask the person who might forget a report to count the missing reports, and a quiet day looks perfect. Version 2.1 compares the file revisions it can see. The machine orders the review. One designated session per project judges meaning. Across hosts, a session’s authority and the evidence of the owner’s consent remain separate. [Coverage and limits](AGENT-HOSTS.md)
