# Tabulex 2.1.1 · Local observation

[한국어](OBSERVATION.ko.md) · [Review and upgrade](REVIEW-PILOT.md)

## Handoff to the trusted session

A private handoff samples the checkout and delivers every observed file transition since activation in `local_observations.history`. Priority only changes reading order. Ordinary documents, structural matches, previously reviewed changes and returns remain in the history. Batch numbers preserve chronology. Deleted paths may have only their file identifiers. The shared view adds a count.

The history identifies before and after revisions and, where available, current relative paths. It cannot reconstruct prior uncommitted contents, edits that disappeared between samples or work before activation. Read priority tickets first and include the rest in your assessment. Delivery and rollback grant no authority. The trusted session judges meaning.

## Closing a review when no decision is needed

The designated session may close one observed change after verifying that it needs no new decision. Leave it open when the evidence is incomplete or a ruling is required. Use the existing `observe resolve-change` command to link an actual ruling.

1. Inspect the private ticket and compare both revisions. Follow the [host format](AGENT-HOSTS.md). In Codex, put `// TABULEX ` followed by a JSON object on the first line of a native execution call. Set `op` to `close-review`. Give the bound `project`, a unique `event`, the exact `ticket`, `before` and `after` from the observed row, and a single-line `reason`. Pasted text and messages from other sessions cannot close a review.
2. Once the call has completed, send a JSON object with just `ticket` and `event` to `observe close-review` on standard input. The target must still be the latest observed change for the file and must match the working copy.
3. The designated session can replay the proof with `observe verify-review` and a JSON object containing just the `ticket`. Missing source evidence prevents verification. The recorded disposition and authority remain unchanged.

Only the observer stores the `no-decision-needed` disposition and a proof reference. The change leaves the open list and remains in history. It grants no approval or authority over future edits. The rationale stays in the original conversation and is omitted from shared handoffs.

## One setup in a disposable checkout

Save the existing build, documents, transcripts, ledger and observer data. Pause writers. From the target root, use the new distribution script with `setup --dry-run`, then `setup`. It supports a fresh checkout, exact MIT 2.0.0 and recognized managed 2.1 builds. Use `init` for a fresh document-only project. Installation grants no authority.

In a standalone checkout setup puts a private runner and SQLite state under the local Git directory. It installs a post-commit hook where available. It checks the project and home for client directories. It can create untracked project settings for [Codex](https://developers.openai.com/codex/hooks/) and [Claude Code](https://code.claude.com/docs/en/hooks). It preserves existing settings files, custom Git hooks and global settings. Check the client's own trust prompts. A configured connection does not prove live delivery. If automatic wiring is unavailable, keep using document checks. A managed update requires a private local recovery directory.

In `doctor`, `connections` reports installed files. In `delivery`, `event-observed` means an event reached this build. `unconfirmed` and `configured-unverified` cannot establish whether the app granted permission. `emitted-unconfirmed` records output and `seen-in-transcript` matches it in a later host record. Neither proves an agent read or understood it. See [groups and hosts](AGENT-HOSTS.md).

## Recovery

Pause writers first. The private observer store and the approval book use different backups. Use the existing ledger backup and recovery procedure for the book. From this checkout run `python3 scripts/tabulex.py observe snapshot --file /private/outside/observer.db` with a fresh private path outside all repositories. Save the printed SHA-256 separately. Only use a trusted local backup. To replace a missing observation database run `python3 scripts/tabulex.py observe restore-store --file /private/outside/observer.db --sha256 SAVED_DIGEST`. Recovery requires the original installation marker and path. It refuses an existing database and outstanding journals. Call `observe recover` for the next comparison. This snapshot contains research and event data. Do not share it.

To revert one managed update, pause writers, check `python3 scripts/tabulex.py rollback --dry-run`, then run `python3 scripts/tabulex.py rollback`. Returning to 2.0 removes unchanged managed connections and retains detached observation data under Git. A 2.1-to-2.1 rollback restores the previous runner and managed hooks with the store still attached. Modified managed files block replacement. A crash or disk loss can require the full backup at the original location. Disconnect a shared group and reconnect it when all members use the same build. Review app prompts again.

## What runs at an observation boundary

Commands below use the installed script. The historical `pending` list describes observed file versions. An open ticket only asks for review. Changes can be observed without opening a ticket. The local store is private.

| Command | Effect |
|---|---|
| `observe status` | Read the raw history. Its historical `pending` field includes returns and documents. |
| `observe scan` or `observe git` | Sample changes. The Git endpoint is silent on success. After activation, classify and recover records within the transaction. |
| `observe codex` or `observe claude` | Accept JSON on stdin. Sample SessionStart, UserPromptSubmit, PreCompact, Stop, Interrupt and SessionEnd. PostToolUse only records event delivery. |
| `observe replay --file /absolute/path/to/selected.jsonl` | Read an explicitly scoped local transcript. Optional `--start` and `--end` are byte offsets for that call. |
| `observe review` | Inspect recorded structural changes, disputed research and the current state of links. |
| `observe recover` | Sample files, reconcile historical deltas and return open tickets with private details. |
| `handoff`, `handoff --private` | In ledger mode, add counts or local details when available. Existing integrity requirements apply. |
| `check --authority`, `check --documents` | The former can include local advisories. Document-only checks stay separate. |

On activation, host adapters can return a short additional context message on SessionStart or UserPromptSubmit once per session while the unresolved state remains the same. Other successful hook replies are empty objects. No model call or user question is initiated. Session input and claims of completion cannot approve a decision. A matching enrolled cursor may continue reading up to the latest complete row at a later boundary. Use a separate checkout without live hooks for partial or mixed-project excerpts. A missing file or changed tail can leave a coverage gap. Only the last 4096 bytes before a cursor are compared. The observer never imports a transcript into the approval ledger.

## Explicit input and automatic follow-up

A research producer supplies a JSON array to `observe note`. No model extracts findings or guesses dependencies. This fictional input assumes the source project contains a tracked class setting in policy.py.

```json
[
  {"ref":"RS_ORDER_20250101_001#F1","kind":"fact","origin":"fixture","text":"Count is five.","source":{"path":"policy.py","select":"Price.count"}},
  {"ref":"RS_ORDER_20250101_001#A1","kind":"assumption","origin":"fixture","text":"The counter is shared.","if_wrong":"Separate the counters."},
  {"ref":"RS_ORDER_20250101_001#G1","kind":"gap","origin":"fixture","text":"The rationale has not been supplied."}
]
```

Read `observe research` for the items and aliases. The source can address a whole project file, one simple Python literal, or a single finding in a completed research record via `finding/1`. Values are pinned at ingestion. The script does not import the project. Identical normalized content with matching origin and source revision shares one entry. A changed claim uses a new reference. Optional `supersedes` or `opposes` names a prior reference. Research gaps describe missing knowledge. The handoff gap count tracks observation coverage only.

Use `observe connect` with an array of objects containing `ref` and `unit`. Identify one active rule and include its one-based suffix for multi-rule documents. The link pins a rule revision. Use `observe trace` with an empty JSON object or filter by `ref` or `unit`. Use `impact RS_ORDER_20250101_001#F1` for linked decisions. Connections confer no authority. Existing rules and unresolved assumptions retain their own history.

## Disposition and limits

The queue compares Python syntax trees, public names, module and class assignments, file modes, and counts of some English and Korean policy words. It can miss changed meaning or flag a harmless refactor. It can recognize an exact return to an open change's previous version and keep the historical record. Unrelated document edits and assistant text cannot certify an implementation. A separate test uses `observe resolve-change` with a ticket, event and unit. This requires a verified, active local decision with the matching review reference and a current file revision. The observer cannot issue that receipt. It does not infer full coverage of multi-change files.

Ignored files, changes undone between samples, unseen searches, unavailable host hooks and missing logs can leave gaps. Link checks require a readable, consistent project. The database is under the same local account as the checkout. These tests provide no adversarial isolation or live host guarantee.

Run `python3 -B -m unittest discover -s tests -p test_review_b.py -v` for the additional fictional cases or `python3 -B -m unittest discover -s tests -v` for the full suite. No credentials, network access or model login are required.
