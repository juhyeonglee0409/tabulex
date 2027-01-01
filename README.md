# Tabulex 2.1.1

[한국어](README.ko.md) · [Quick start](#quick-start) · [The Roman legion](#1-change-of-shift) · [How it works](#6-how-tabulex-works) · [What it checks](#8-what-the-checker-can-tell-you) · [Using Tabulex](#10-using-tabulex) · [License](#12-license)

A developer changes a limit from 5 to 50 and forgets to update the decision. Who notices? **Tabulex 2.1 keeps a local history of the changes it observes, even when the person or agent doing the work writes no report.**

Tabulex reads the decisions you keep in Git and **gives the next AI agent just the rules still in force**. A new session starts with the work left to do and the rules that apply. When a rule changes, `impact` shows which other decisions to revisit.

## Quick start

Install **[tabulex-ai](https://pypi.org/project/tabulex-ai/2.1.1/)** from PyPI. Run it as **`tabulex`**. The package named `tabulex` on PyPI is a PDF table extractor.

You’ll need Git and Python 3.9 or later. On macOS or Linux, activate a [virtual environment](#set-it-up) you plan to keep. pip installs PyYAML for you.

```sh
python -m pip install tabulex-ai==2.1.1
tabulex --version
```

Expect `tabulex 2.1.1`. Installing the command leaves your project untouched.

**Set up a project.** From the root of a Git repository that’s new to Tabulex, preview the changes first. Already using Tabulex? Read the [upgrade guide](REVIEW-PILOT.md) before changing the project.

```sh
tabulex setup --dry-run
```

If the preview looks right, apply it and check the result.

```sh
tabulex setup
tabulex check --documents
tabulex doctor
```

For Korean records, add `--lang ko` to both `setup` commands. To manage documents only, skip `setup` and run `tabulex init`.

**What to expect.** On a fresh project, `doctor` reports `documents`. A warning about an unconfirmed project status is expected until you update `docs/STATUS.md`. [Set the status and check the decision makers](#in-every-new-repository). For private review, choose one trusted session per project and send it the phrase from `doctor` once.

| File | What goes in it |
| --- | --- |
| `docs/STATUS.md` | Whoever did the work, human or AI, records where they stopped and what remains. |
| `docs/decisions/CURRENT.md` | `build` collects the current rules, their scope and links to the decisions behind them. |
| `docs/decisions/DL_*.md` | One file per decision records who made it, why and which earlier decisions it replaces. |
| Optional private ledger | Keep proposals, relays, the scope of the user’s approval and the evidence for that judgment separate. |

In a standalone Git repository, `setup` can install a local Git hook and agent settings. Review any prompts from the app. In `doctor`, `connections` shows what’s configured and `delivery` shows evidence of events received.

A trusted session reads the full observed history. Flags set the reading order. The session can close a review without a new decision, and it can misjudge the evidence. If a bound project loses access to its ledger, ordinary `tabulex check` stops. `tabulex check --documents` checks shared files only.

[Connections and recovery](OBSERVATION.md) · [Codex, Claude Code and other agents](AGENT-HOSTS.md) · [Design](DESIGN.md) · [Upgrade](REVIEW-PILOT.md)

[MIT License](LICENSE)

---

## 1. Change of shift

A Roman legion was in the third year of a campaign.

At supper the men lined up for bread by unit. The soldier handing it out had just finished serving Century IV when his relief arrived. The new man had joined the legion that morning.

The user is the general. The AI is the soldier. Something much like this happens every time the user opens a new chat and says, “Pick up where we left off.”

The soldier going off duty had left a note.

> Evening bread ration issued to Centuries I–IV.

The new man could start with Century V. How many loaves was he to give each man?

Fortunately, the legion kept remarkably good records. For the past three years the clerks had written down every order the general had given and everything his officers had discussed at their meetings.

A search for “bread ration” turned up the following.

> Give each soldier one loaf of bread.

> Give each soldier two loaves of bread.

> On days when the legion marches, it might be a good idea to give each soldier three loaves of bread.

As it happened, they’d been on the march since dawn.

By any reasonable measure, the search had gone rather well. All three entries concerned the bread ration.

The soldier, however, had only one order to follow.

He went to see the general.

> “How many loaves per man, sir?”
>
> “Two.”

The general found himself wondering how many times he’d given that order. In three years on campaign, he’d changed the bread ration exactly once.

## 2. The general has an idea

The order to issue one loaf had ceased to apply the day the general decided on two. He had yet to reply to the officer who’d suggested three.

The general knew this. So did the officers who’d been at the meeting, and so did the clerk who’d taken the minutes.

The man who had to work it out was the one who’d joined that morning.

The general had an idea.

Since the clerk was writing down every order anyway, why not have him note which order it replaced while he was at it?

They could mark proposals he hadn’t decided on yet and orders he’d withdrawn, and give the men on duty a list of just the orders still in force.

He sent for the clerk, explained what he had in mind, and the two of them set to work.

## 3. Two wooden tablets

The following evening the general assembled the men.

In front of them lay two wooden tablets.

He called forward the soldier who’d asked about the bread.

> “Let’s go back to yesterday evening, just as you came on duty. From now on, the first thing you’ll do when you take over a shift is read these two tablets.”

On the first tablet the soldier read a familiar line.

**Work in progress**

> Evening bread ration issued to Centuries I–IV.

The second supplied the missing information.

**Orders in force**

> Give each soldier two loaves of bread.

> “What do you do now?” asked the general.
>
> “Start with Century V, sir. Two loaves per man.”
>
> “And if you’ve finished serving Century VI by the time your relief arrives?”
>
> “I’d change the IV to a VI on the first tablet.”
>
> “And if you’ve served the whole legion?”
>
> “I’d rub the line about bread off the first tablet.”

Once the bread had gone round, the first sentence had served its purpose. The second would be needed again the next evening, and a month later when somebody else was handing out the bread.

The general went on.

> “You’ll keep the first tablet up to date yourselves. Put down how far you’ve got, what’s left to do and anything you’ve learned that the next man ought to know. When the job’s done, take it off the tablet.”
>
> “Who looks after the second one, sir?”
>
> “I’ve arranged for the second tablet to be drawn up from the clerk’s records.”

The general produced one of the clerk’s records.

| Field | Entry |
| --- | --- |
| Number | 37 |
| Status | Accepted |
| Decided by | The general |
| Scope | Supper |
| Order | Give each soldier two loaves of bread. |
| Supersedes | Order 12 |
| Reason | A loaf now weighs half as much as it used to. Each soldier is to receive the same amount of bread as before. |

> “There’ll be one of these for every order I give. For each order still in force, the second tablet will show the order itself, when it applies and the number of the record.”
>
> “So the clerk has to write the same order in two places?”
>
> “You can read it in two places. He writes it once.”

A soldier raised his hand.

> “What became of the suggestion that we get three loaves on days when we march?”
>
> “I’m still thinking about it.”
>
> “Do we keep a record of that too?”
>
> “Of course.”

The general asked the clerk to bring him Order 12 and the officer’s proposal.

| Record | Ration | Status |
| --- | --- | --- |
| 12 | One loaf per man | Superseded by 37 |
| 37 | Two loaves per man | Accepted |
| 48 | Three loaves per man on marching days | Proposed |

> “You’ll find neither 12 nor 48 among the orders you’re to follow today. The difference is that one of them used to be an order. The other has never been one.”

## 4. One loaf or two?

The officer in charge of supplies had a question.

> “We’re running short of provisions, sir. What if we went back to one loaf per man for a while?”

The general asked the soldier still standing in front of him to look up the bread ration on the second tablet.

> “Order 37, sir.”
>
> “Fetch the record and read out the reason.”

The soldier read aloud.

> A loaf now weighs half as much as it used to. Each soldier is to receive the same amount of bread as before.

Going back to one loaf per man would give each man half the bread he used to get.

The reason for the order was of little use to the man handing out the bread. It was of considerable interest to the man proposing to cut the ration.

> “If we’re short of provisions,” said the general, “we may well have to cut the ration. If you had the impression we’ve been feeding the men twice as much bread, you might like to give it some more thought.”

The general laid a few more records beside Order 37.

> “If we change the ration, we’ll also have to work out how many loaves to bake each day. And if the time we light the ovens depends on how many loaves we have to bake, we’d better look at that too.”
>
> “How do we find the orders we need among all those records?”
>
> “When we settled on the number of loaves to bake, we wrote down the number of the order we based it on. We did the same when we decided what time to light the ovens.”

Follow the numbers and you get this.

```text
Evening bread ration
  Loaves to bake each day
    When to light the ovens
```

It would probably occur to someone revising the bread ration to search for “bread.” It might not occur to them to search for “ovens.”

> “Before you change an order, look at the orders we based on it. You may not need to change them all. But you ought to know which ones to look at, wouldn’t you say?”

When the general had finished, a soldier asked him one last question.

> “What do we call it, sir?”

The general thought for a moment.

> “How about Tabulex?”

The clerk recorded this as a proposal.

The general rephrased it.

> “Call it Tabulex.”

## 5. Tonight

Tabulex worked remarkably well. At least until the legion won a battle.

The men ordinarily received a cup of wine with their bread at supper.

On the day of the victory, the general gave the soldier on duty an order.

> Give each soldier two cups of wine tonight.

If the shift changed halfway through supper, this order would have to be passed on. Otherwise, how much wine a man got to celebrate the victory would depend on where he’d stood in line.

The clerk, anxious to preserve the general’s meaning, copied his words exactly. He filed the order under the rules for evening rations.

The following evening, the soldier coming on duty read the second tablet.

> Give each soldier two cups of wine tonight.

He too gave each man two cups.

There was no need to add the words “every night” to the general’s order. It was enough to put the order where somebody would read it every night.

The general, who’d been watching the proceedings, called the soldier over.

> “The two cups were for last night.”
>
> “Then you’re rescinding the order to issue two cups every evening, sir?”
>
> “Yes.”

The general had to rescind an order he had never given.

## 6. How Tabulex works

Here’s what the legion’s system of keeping records looks like in a Git project.

| In the legion | In Tabulex | What each does |
| --- | --- | --- |
| General | User | Sets project policy and decides who can do what. |
| Soldiers and clerk | AI agents | Do the work, record decisions and keep track of progress. |
| First tablet | `STATUS.md` | Shows where things stand and what remains to be done. |
| Second tablet | `CURRENT.md` | Lists the rules in force. |
| Individual orders | `docs/decisions/DL_*.md` | Preserve each decision and the reasons behind it. |
| A suggestion under consideration | `proposed` | Marks a proposal awaiting a decision. |
| An order in force | `accepted` | Marks a decision that applies now. |
| An order replacing another | `supersedes` | Identifies the earlier decision it replaces. |
| Orders cited as grounds for another | `depends-on` | Lists the decisions the new one rests on. |
| Archive | `inactive/` | Keeps records that are no longer in force. |

The main files in an installed project are laid out like this.

```text
project/
├── AGENTS.md
├── CLAUDE.md
├── scripts/
│   ├── tabulex.py
│   └── TABULEX-LICENSE.txt
└── docs/
    ├── STATUS.md
    ├── decisions/
    │   ├── CURRENT.md
    │   ├── README.md
    │   ├── config.yml
    │   ├── DL_TOPIC_YYYYMMDD_001.md
    │   ├── areas/
    │   └── inactive/
    └── evidence/
```

Use `areas/` to group rules by subject and `evidence/` to keep supporting material separately.

An agent starting a new session reads `STATUS.md` and `CURRENT.md` first, then any pages for the area it’s working on. When it needs to change a decision or find out why an earlier approach was abandoned, it follows the links to the individual records and their evidence.

### As the records accumulate

A legion that’s been on campaign for three years has three years’ worth of records. It doesn’t have three years’ worth of bread to hand out tonight.

- Take finished work off `STATUS.md`.
- Superseded and withdrawn decisions drop out of `CURRENT.md`.
- Proposals stay out of the current rules until someone adopts them.
- The original decisions and the reasoning behind them stay in their own files.
- As the list grows, group rules by subject so an agent can read just the pages it needs.
- If a script or test checks a rule in full, you can leave that rule to the check.

The amount of history grows with the age of the project. How much a new session has to read at the outset depends on how many rules still apply and how much work is in progress.

## 7. Why not just write “two loaves” in `AGENTS.md`?

By all means. If you have half a dozen rules and they hardly ever change, Tabulex is probably more trouble than it’s worth.

Suppose you also want to keep a record of why the ration changed. Now you have two places to write down an order the general gave once. The decision record explains why each man gets two loaves. The instructions for the soldier say to give each man two loaves.

Suppose you’ve brought the decision record up to date and haven’t quite got round to the instructions.

The general can now produce documentary evidence that each man was to receive two loaves. The soldier can produce documentary evidence that he was quite right to issue one.

In Tabulex, you write “Give each soldier two loaves of bread” in the same record as the reason. The sentence in the instructions comes straight from that record. That spares each new agent the trouble of reading the explanation and deducing the ration.

### How this fits with other tools

| What you may already do | What Tabulex adds |
| --- | --- |
| Write instructions in [AGENTS.md](https://agents.md/) and [CLAUDE.md](https://code.claude.com/docs/en/memory). | Both files point to the same status page and current rules. Different agents can pick up the same work. |
| Let an agent save what it learns in [auto memory](https://code.claude.com/docs/en/memory). | Git keeps a record of project policy, distinguishing proposals from decisions the user has adopted. |
| Use [MADR](https://adr.github.io/madr/) to record decisions and their rationale, and [adr-tools](https://github.com/npryce/adr-tools/blob/master/src/adr-new) to link them. | Tabulex builds current instructions from the records and checks registered guides for references to decisions that have lapsed. |
| Use vector search to find records close in meaning to a question. | Each record states whether the decision is in force and which decisions it replaces. Those entries determine which rules appear in the instructions. |

Tabulex borrows the format and status conventions of architecture decision records (ADRs). It also builds and checks the pages agents read when they start work, keeps track of unfinished work and traces the effects of changing a decision.

### A word about search

One loaf, two loaves and three loaves are quite close in meaning.

The better the search, the likelier it is to find all three. You still have to establish which one the men are entitled to tonight.

Tabulex asks you to record that distinction when you make the decision. Once it’s recorded, compiling the current rules requires no judgment from a language model.

The shared documents need Git, Python and PyYAML. Observation keeps a private SQLite file under Git's local directory. The rules and the source can travel together in a commit. The observation history stays on the machine.

[What we left out on purpose, and why](RULES.md#left-out-on-purpose)

## 8. What the checker can tell you

Back to the wine.

By the following evening, the order for two loaves still stood. The order for two cups had expired.

The order for two cups mattered right up until the last man had been served on the day of the victory. A dated entry in `STATUS.md` would have done the job. Once the wine had gone round, the entry could come off the list. In a Git project, the commit message is a good place to record a one-off choice.

But suppose the clerk has already made it a standing order. Can Tabulex tell?

To find out, we kept the general’s exact words in the body of the decision and tried two values for `scope`, “Tonight” and “Every evening.” Here’s the second version.

```yaml
scope: "Every evening"
rule:
  - "Give each soldier two cups of wine."
```

Each time, we ran `build` and checked the result against the last Git commit.

| What went into the record | `check --base HEAD --exact` |
| --- | --- |
| Entered as “Tonight” from the outset | Pass |
| Entered as “Every evening” from the outset | Pass |
| Committed as “Tonight,” then overwritten with “Every evening” | Blocked |
| Committed as “Every evening,” then overwritten with “Tonight” | Blocked |

At the time of the check, the decision files in the second and third cases are identical down to the last character. Only in the third case does Git have a copy that says “Tonight.” With that copy to compare against, 1.7.6 can tell that someone has overwritten the scope of an accepted decision. For exactly the same reason, it blocks the correction in the fourth case.

If the clerk wrote “Every evening” in the first place, it passes.

**Version 1.7.6 can’t tell whether the rule on file means what the user said.**

### We tried the bread ration too

| What we did | Result |
| --- | --- |
| Changed the decision and left `CURRENT.md` out of date | Blocked |
| Left the superseded decision’s ID in a registered guide | Blocked |
| Left the old instruction in the guide without a decision ID | Pass |
| Updated the ID and left the old instruction in place | Pass |
| Updated both the ID and the instruction | Pass |

This is one reason Tabulex takes the wording of the instructions straight from the decision records. Every extra copy of a rule gives you another place where a check can miss a mistake.

### Try it yourself

Suppose the user gives an agent the following instruction.

> For this release, deploy as soon as the tests pass.

When the user said it, “this release” was 0.8.2. To an agent starting work a month later, “this release” is 0.8.3.

The agent can quote the user word for word and deploy a release the user never authorized.

Run this command from the [Tabulex source directory](#set-it-up) to reproduce the first three cases in the wine example, this time with “This release” and “Every release.”

```sh
python3 demo/scope.py
```

The [demo](demo/scope.py) runs the actual checker in a temporary Git repository. It makes no network requests and deploys nothing.

[Full list of checks and their limits](RULES.md)

## 9. Tabulex 2.0

Suppose the clerk wrote the following account of what happened the second evening.

> The general rescinded the order to issue two cups of wine every evening.

Now change one word.

> The general rescinded **his** order to issue two cups of wine every evening.

The general’s “Yes” is enough to justify the first sentence. To justify the second, you’d have to find out what he said the night before.

Suppose the first agent puts the second sentence in a decision record. The next copies it into a handover note. A third uses the note to write the changelog.

No amount of cross-checking the three documents will tell you that “his” slipped in by mistake.

In fact, the three documents agree perfectly.

An agent sent to investigate the origin of the order will now find three accounts that corroborate one another. A word supplied by the first agent appears to have acquired three sources.

Tabulex 1.7 preserves a mistaken decision with considerable fidelity.

That’s why we started work on 2.0.

### The principle

**As a rule, trust the AI and let it get on with the work. Don’t let it cite its own judgment as proof that it was right.**

If the user adopts an agent’s proposal, it can carry the force of a user decision. The agent is still the one who proposed it.

The user’s consent to rescind an order is no evidence that the user ever approved it.

In 2.0, the record distinguishes who proposed a measure, who passed it on, who adopted it, how much of it they adopted and which exchange the judgment rests on. It also keeps two questions separate. Is an existing rule still in force? Can we establish that the user approved it at the time?

### Where things stand

| Capability | Status |
| --- | --- |
| Link a decision to the original conversation | Implemented in 2.0 |
| Distinguish the person or agent who proposed an item from those who relayed and adopted it | Implemented in 2.0 |
| Match a blanket approval to proposals made several turns earlier | Implemented in 2.0 |
| Adopt part of a proposal or put part of a decision on hold | Implemented in 2.0 |
| Carry a rule forward and track the evidence of its original approval separately | Implemented in 2.0 |
| Supersede or restore decisions and hand work over to a new session | Implemented in 2.0 |
| Independently check whether a decision preserves the meaning of the original exchange | Under study |

For now, the user designates a single trusted session to read the original conversation and judge what it meant. Tabulex preserves that judgment, the evidence for it and the history of any changes.

The trusted session is a temporary stand-in for an independent checker. This avoids calling another model for every decision or asking the user the same questions over and over. If the trusted session itself gets the meaning wrong, there’s still no independent check on its judgment.

### When did this release become every release?

“For this release, deploy as soon as the tests pass.” The agent had proposed two rules. Both made it into the instructions. One covered 0.8.2. The other covered every release thereafter.

Run the [exercise](demo/deploy.py) from the [Tabulex source directory](#set-it-up) and follow the second rule. It uses a temporary repository and deploys nothing.

```sh
python3 demo/deploy.py
```

| What the designated session did | Evidence of adoption | Current effect |
| --- | --- | --- |
| Attached the reply to both rules | Recorded in error | Active |
| Corrected the scope of the reply | Unconfirmed | Active |
| Put the rule for later releases on hold | Unconfirmed | Held |
| Restored that rule | Unconfirmed | Active |

The user spoke once. The rule for 0.8.2 stayed in force throughout. What changed was the reading of that reply and the instruction for later releases.

Both readings pass the source checks. The quotation is impeccable.

### What changed in 2.1

The soldier forgot to file a report. The register still says five attempts. Out in the field, the men are making fifty. Before the general can ask who changed the number, someone has to notice that it changed.

Tabulex compares the revisions it can observe. The designated session receives the flagged entries and the rest of the history together. Did the general change the limit? Did the soldier miscopy it? Did someone merely change an example? In the last case, the session closes the review. The general is spared the trouble of issuing another order.

Edits that disappear between observations and research never supplied to the tool leave no entry here either.

## 10. Using Tabulex

### Set it up

Install [from PyPI](#quick-start) once per environment. Run `setup` once per project. If you need a virtual environment, create one outside your repositories and activate it before following the quick start.

```sh
python3 -m venv "$HOME/.venvs/tabulex"
. "$HOME/.venvs/tabulex/bin/activate"
```

In a new shell, repeat only the second line. Local observation uses the Python path saved during setup, so keep that environment in place. If the shell can’t find `tabulex`, try `python -m tabulex_ai --version` with the same Python.

**Existing projects.** Updating the Python package leaves the project’s copy of `scripts/tabulex.py` in place. Back up the project and private history, then [rehearse the upgrade and rollback](REVIEW-PILOT.md) on a copy. Start with `tabulex setup --dry-run`.

**From source.** For the demos and the photography club example, use the [2.1.1 source archive](https://github.com/juhyeonglee0409/tabulex/releases/tag/v2.1.1) or the checkout below. The wheel omits those examples. If you only want to run the demos, stop after the version check and change into the source directory.

```sh
tabulex_dir="$(mktemp -d)"
git clone --depth 1 --branch v2.1.1 https://github.com/juhyeonglee0409/tabulex "$tabulex_dir"
python3 -m pip install PyYAML
python3 "$tabulex_dir/tabulex.py" --version
```

To install from source instead of PyPI, stay at the root of the target Git project. For a ZIP download, point `tabulex_dir` at the unpacked folder and make sure PyYAML is installed.

```sh
python3 "$tabulex_dir/tabulex.py" setup --dry-run
python3 "$tabulex_dir/tabulex.py" setup
python3 scripts/tabulex.py check --documents
python3 scripts/tabulex.py doctor
```

If you need **the earlier 1.7.6 release**, run the commands below at the root of a fresh Git project. If you downloaded the 1.7.6 archive, set `dir` to the unpacked folder and run the last line.

```sh
dir="$(mktemp -d)"
git clone --depth 1 --branch v1.7.6 https://github.com/juhyeonglee0409/tabulex "$dir"
python3 "$dir/tabulex.py" init
```

In a fresh project, `setup` and `init` copy the script, terms, templates and a GitHub Actions workflow. They append reading instructions to existing `AGENTS.md` and `CLAUDE.md` files. Review the changes before committing.

### In every new repository

1. In `docs/STATUS.md`, replace `State: not confirmed` with the actual state and the date you confirmed it.
2. Check the decision makers and subject areas in `docs/decisions/config.yml`. List any guides containing rules under `guides`.
3. If you’ve already made decisions, enter them using the [recording guide](template/docs/decisions/README.md). If you haven’t, the first record can wait.

For example, if you confirmed the project was active on June 12, 2026, the status line would look like this.

```text
State: active (confirmed 2026-06-12)
```

### A sample decision

Keep one decision per Markdown file. In this example, the user authorized deployment of 0.8.2 alone. The body preserves the user’s exact words. The scope gives the version number those words referred to at the time.

`docs/decisions/DL_DEPLOY_20260612_001.md`

```markdown
---
id: DL_DEPLOY_20260612_001
status: accepted
date: 2026-06-12
decision-makers: Owner
area: Workflow
scope: "Release 0.8.2"
rule:
  - "Deploy as soon as the tests pass."
---

# Deploying 0.8.2

## Context and Problem Statement

The team needed to know when to deploy 0.8.2.

Owner's words: "For this release, deploy as soon as the tests pass."
```

If you can’t tell which release the user meant, ask first.

Mark a policy suggested by an agent as `proposed`. Mark it `accepted` when the user adopts it.

### Building and checking the instructions

Run these commands from the root of your project. To use the project’s own copy, replace `tabulex` with `python3 scripts/tabulex.py` in the table below.

| Task | Command |
| --- | --- |
| Rebuild the current rules and archive inactive records | `tabulex build` |
| Check the current files for inconsistencies and invalid references | `tabulex check` |
| Compare the working tree with the last commit | `tabulex check --base HEAD --exact` |
| Review changes since the feature branch diverged from `main` | `tabulex check --base main` |

### Checking the impact of a change

Try the [photography club example](example/README.md#checking-the-impact-of-a-change) from the Tabulex source directory.

```sh
python3 tabulex.py impact DL_ALBUM_SCHEDULE_20260410_003 --root example
```

In a project where you’ve installed Tabulex, run `tabulex impact <decision-id>`, substituting the actual ID. List the IDs of the decisions each record relies on under `depends-on`. The `impact` command follows those links to find the records worth reviewing.

Here’s what we got when we tried the legion’s bread ration in a separate, temporary Git repository.

```text
Evening bread ration (DL_BREAD_20261225_002)
  Loaves to bake each day (DL_BAKERY_20261226_003)
    When to light the ovens (DL_OVEN_20261227_004)
```

Tabulex can follow only the links you record. It tells you which decisions to reread. You decide what to change.

### Replacing a decision

Leave the text of the accepted decision intact.

1. Check the impact of changing it.
2. Write a new decision record.
3. Put the old decision’s ID in the new record’s `supersedes` field.
4. Once the new decision is accepted, change the old decision’s status to `superseded by <new ID>`.
5. Update the relevant guides and the status page.
6. Run `build` and `check`. Supply a base commit to compare against earlier records.
7. Commit the changes together.

When you retire or replace a decision, the original record and the reasons for it stay on file.

## 11. Documentation

| Document | Contents |
| --- | --- |
| [Rules](RULES.md) | Design principles, responsibilities, limits and checks |
| [Recording guide](template/docs/decisions/README.md) | Writing and changing decisions |
| [Example project](example/README.md) | A working set of files and dependencies |
| [Extended form](template-extended/EXTENDED.md) | Linking research to releases |
| [Changelog](CHANGELOG.md) | Changes by version |
| [한국어 README](README.ko.md) | Korean edition |

## 12. License

[MIT](LICENSE). Keep the copyright and license notices with copies or substantial portions of Tabulex. Your project keeps its own license.
