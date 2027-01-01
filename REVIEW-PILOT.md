# Tabulex 2.1.1 · Review and upgrade guide

[한국어](REVIEW-PILOT.ko.md) · [Start here](README.md) · [Design](DESIGN.md)

2.1 retains the existing document format. Fresh installations have no ruling authority until appointment. Local observation can operate before appointment.

- **First look** — run `python3 demo/deploy.py` from the unpacked folder.
- **New project** — go to [start in a disposable project](#o05--start-in-a-disposable-git-project).
- **Existing 1.7 project** — use the upgrade section below. For an existing 2.0 ledger see [restoration](#o04--restore-a-private-ledger).
- **Teammate's clone** — see [what each check establishes](#what-each-check-establishes).

## Managed 2.1.0 installations

Pause all writers and back up the project, private ledger, observation store, local connections and original transcripts. Keep a copy of every member of a shared group. From each project root, run the new distribution's `tabulex setup --dry-run`. Expect `update_from` to show 2.1.0. Run `tabulex setup` and check the installed script, its connections and the existing authority. Use the [group instructions](AGENT-HOSTS.md) to reconnect a managed group once every member runs the same build. Check the complete private history before resuming work.

After an interruption, keep writers paused. Check the files together, including the runner and hook settings. Use the documented rollback only for a complete installation that passes the preview. For a partial update restore the matching pre-update files from your private backup, preserving any later work. See [observation and recovery](OBSERVATION.md).

## Upgrading MIT 2.0.0 to 2.1.1

Read [observation and recovery](OBSERVATION.md) and use a copy first. Back up current documents, private book and original conversations. Pause work. Run the new script with `setup --dry-run` in the project and look for the unmodified MIT 2.0.0 upgrade. Repeat without the preview flag. Check documents and the existing authority. Keep the original appointment. Manual migration instructions below apply to 1.7 and the earlier alpha only.

## Upgrading from 2.0.0-alpha.1

Leave `init` and `setup` for new installations. Check the existing project and back up the private ledger and original conversations as well. Review any customized files before replacing them. With work paused at the original project path, copy `tabulex.py` and `template/scripts/TABULEX-LICENSE.txt` together to `scripts/tabulex.py` and `scripts/TABULEX-LICENSE.txt`. Preserve the project’s own `LICENSE`, configuration, decisions, ledger and transcripts. The bundled alpha workflow still works.

Check for `2.1.1` with `python3 scripts/tabulex.py --version`, then run `doctor` and `check`. On a bound project also run `check --authority`. Keep the existing appointment. Before changing paths, see [ledger recovery](#o04--restore-a-private-ledger). If nothing else has changed, restore both previous files together to roll back.

## Tested environments

The 2.1.0 checks used PyYAML 6.0.3 and the same synthetic test suite across the twelve ARM64 configurations below.

| System | Git | CPython versions tested |
| --- | --- | --- |
| macOS 26.5.2 on Apple Silicon | 2.39.3 | 3.9.6, 3.10.20, 3.11.15, 3.12.10, 3.13.14, 3.14.6 |
| Linux ARM64 in a local VM with Ubuntu 24.04.3 user space and a Debian 6.12.117 kernel | 2.43.0 | 3.9.25, 3.10.20, 3.11.15, 3.12.13, 3.13.14, 3.14.6 |

Two [GitHub Actions jobs](https://github.com/juhyeonglee0409/tabulex/actions/workflows/ci.yml) also run on Ubuntu with Python 3.9 and 3.13. See each run for exact versions. Other combinations are unverified. The suite uses synthetic transcripts. It does not establish live account integration or the accuracy of a session’s interpretation.

## O06 · Upgrade an existing 1.7 project in a copy

For 1.7.0–1.7.6, upgrade an unbound copy manually. For an existing ledger see O04. Use the managed procedure above for MIT 2.0.0.

1. Save a complete private snapshot, including local edits, ignored evidence and empty folders named in `history`. Work on a separate copy with its Git history. Run the installed `python3 scripts/tabulex.py check`, note all warnings and record the starting commit as `BASE`. Keep hashes of the actual files too. Git alone cannot represent uncommitted work. Resolve baseline errors before comparing.
2. Compare the installed script against its original version. If it was customized, review those changes before replacing anything. In the copy put the reviewed `tabulex.py` at `scripts/tabulex.py`. Keep decisions, studies, releases, status, configuration, evidence and local instructions intact. Copy `template/scripts/TABULEX-LICENSE.txt` to `scripts/TABULEX-LICENSE.txt` alongside it. Stop if an existing notice differs from its original. Keep the project’s own `LICENSE`.
3. If a workflow checks shared documents, update it **with the script**. For the bundled 1.7.4–1.7.6 workflow use `python scripts/tabulex.py check --documents "$@"`. For earlier versions, port the final shell block in [the template](template/.github/workflows/decisions.yml), including base selection. Preserve local branches, dependency pins and checkout options. Check the names of the default branch and previous commit variables. Do not silently substitute HEAD for a missing revision. A project with no workflow needs no new one.
4. Run the following from the copy. Set `BASE` to the saved commit. Rebuilding alone can hide a changed rule. Compare again with the snapshot, including every inactive decision and any warnings. The intended changes are the script, its notice and the applicable workflow.

```sh
python3 scripts/tabulex.py --version
python3 scripts/tabulex.py check
python3 scripts/tabulex.py check --documents --base "$BASE" --exact
python3 scripts/tabulex.py doctor
python3 scripts/tabulex.py build
python3 scripts/tabulex.py check --documents --base "$BASE" --exact
```

Expect `documents` before appointment. An upgrade never appoints a session or approves old records. Existing agent guides do not acquire the optional O05 instructions automatically. For local review, use the appointment steps below separately. On a bound copy add `check --authority`. A clone without the ledger can run `check --documents` only for shared checks.

**Rollback.** Before appointment, restore the saved script, notice and workflow together (restore the absence of a notice on older installs) if no other data changed. Compare all files and rerun the old check. After appointment the old tool rejects `trust-project`. Preserve the newer copy, its private ledger, transcripts and all later work. Verify the complete pre-upgrade snapshot separately and reconcile later changes before any return. Do not strip the marker or discard a ledger to make a check pass.

## O05 · Start in a disposable Git project

Use the unpacked release, an existing Git checkout and Python with PyYAML from the [tested environments](#tested-environments). Setup works locally, adds the document templates, agent instructions, a workflow and a project copy of the script. It neither grants authority nor changes the Git index. Do not upload a test checkout.

New installations require **one exact phrase for the first appointment**. For document checks alone, skip appointment. Set `PROJECT` to the absolute path of your disposable project. From the tool directory, preview the changes before installing.

```sh
python3 tabulex.py setup --root "$PROJECT" --dry-run
python3 tabulex.py setup --root "$PROJECT"
cd "$PROJECT"
python3 scripts/tabulex.py check --documents
python3 scripts/tabulex.py doctor
```

For Korean output add `--lang ko` to both setup commands. For the extended form include `--extended` at installation. Existing local guides are extended. Conflicting files, a different installed script or an existing decision directory without settings need manual review. Repeating setup on this build reports its state and does not reinstall it. The original `init` command remains available. No upgrade is attempted.

### Choose a session only if you want local review

You can stop after the document check. Check the project status and edit the areas and owner in the configuration before appointing a reviewer. Binding pins the configuration. The starter status is deliberately unconfirmed. Run `doctor` again after editing. Its `phrase` depends on this path and configuration.

1. Open the chosen agent conversation for this project. Send the displayed phrase on its own, once. Do not send log paths, identifiers or private keys. A conversation outside the project may need to be told where to work first.
2. The assistant follows the installed agent instructions. It prepares the registration and records the native call. A request to install has no authority. The user never needs to compose the native call.
3. `doctor` should show `state` as `bound` and `this_session` as true when run from that same conversation. Run `check --authority` to verify local history, `trail --event EVENT` to verify a call, and `handoff` to see the current rules. A different reader can still inspect shared documents.

| Result from doctor | Next step |
| --- | --- |
| `not_installed` | Use setup in the intended project. |
| `documents` | Document checks are ready. There is no designated session. |
| `no_local_ledger` | The shared marker remains. A collaborator can use `check --documents`. An owner who lost the ledger should check the backup. |
| `bound` | A ledger exists and matches the files. `this_session` compares the runtime thread. |
| `source_unavailable` or `read_only` | Check `recovery-status` and follow O04. No new reviewer is appointed. |

### What the assistant does

After the direct owner message, run `python3 scripts/tabulex.py trust --prepare --phrase`. Use `first_line` in the host's completed action, then execute the returned command separately. See [agent hosts](AGENT-HOSTS.md) for the two steps, identifiers and limits.

For Codex the script looks under the Codex home sessions folder. If there is more than one candidate, pass `--session` with the matching absolute path at both steps. This cannot select a different thread. No other model is requested. A missing marker after an interrupted write can be completed by retrying the identical event from the same session with the original message still current. If the owner has since spoken, keep the private receipt and inspect the incomplete pair before proceeding.

Both `setup` and `init` set `initial-appointment: phrase` on new projects. The older `setup --phrase` spelling still works. The first appointment rejects manual `bind` and `trust --prepare --current` in those projects. Existing settings and designations are preserved. A previous configuration without that field retains its earlier options. Check `doctor` for the effective policy. Subsequent rulings require no repeated appointment. The phrase checks text, and cannot establish the identity of the person operating the computer.

## What each check establishes

The document workflow and the optional session review workflow operate independently. A checkout has one designated interpreter at a time. Cloning the project conveys no authority. The tool records attribution, scope and state separately. An unconfirmed historical approval leaves a rule in its existing state. Only an explicit hold suspends it.

Run these commands inside a disposable project created with this copy.

| Command | What it reads | What success establishes |
| --- | --- | --- |
| `python3 scripts/tabulex.py check --documents` | Shared files and optional Git base | Document structure, links and consistency of the displayed files. Authority and original events remain unchecked. |
| `python3 scripts/tabulex.py check --authority` | The bound checkout and its private ledger | Stored history can be replayed locally and matches the current files. The original conversation may be unavailable. |
| `python3 scripts/tabulex.py trail --event EVENT` | The local ledger and the selected source event | The stored event matches its original call. Check individual adoption sources separately with `roles --part REF` or `inspect`. |

In this experiment, plain `check` preserves the existing behavior. It checks ordinary documents on an unbound project. On a bound checkout, a missing or damaged ledger stops the command. There is no automatic fallback. Neither a successful check nor an original event match decides whether an interpretation was correct.

The new project workflow runs `check --documents`. Use the same flag with `--base main` for a branch or with `--base COMMIT --exact` for a specific revision. The template does not change workflows already installed elsewhere. Version 1.7.6 does not recognize the new flags. Keep each script paired with its own workflow.

### What goes in Git

Before the first ruling, ordinary pages are reproduced from the decision files. A reviewed project can hide one held rule while retaining the original file. The first ruling that projects records writes `docs/decisions/TABULEX-REVIEW.json` alongside the generated pages, in the same recoverable write. Keep it with those pages. It contains a format number and three SHA-256 values derived from shared configuration, decision files and displayed pages. It carries no names, source addresses or private ledger hashes. Project keys, decision text and rendered labels are still visible in the other documents. Use fictional data when demonstrating the tool.

For an earlier pilot with reviewed pages, run `build` only in an isolated copy that has its own valid ledger and a checked baseline. It creates the comparison file without accepting new decisions. A clone without that file may fail to match a private projection. Recover the complete set from the bound copy. Keep the private ledger and conversation logs outside Git.

The comparison file detects a stale set. Someone who edits the records, pages and comparison values together can produce another internally consistent set. A document check never grants authority to act, rebuild a reviewed project or take over its history. A local ledger check relies on the integrity of the machine and the files it reads.

## O04 · Restore a private ledger

Use the same version on both sides of this local rehearsal. Stop edits and finish any interrupted projection in the original checkout. Save the project files and original transcripts separately. Keep configured empty directories. A backup contains sensitive **plaintext** including private records, evidence references, pending drafts and local paths. It contains neither a checkout nor complete transcripts. Store it in a private location outside Git, with file mode `0600`.

Run from the unpacked tool directory. Set `OLD` to the bound checkout, `NEW` to a matching checkout without a ledger and `BACKUP` to an unused filename. Use absolute paths. Run the first command separately. Save its `sha256` apart from the backup, then set `DIGEST` to that value.

```sh
python3 tabulex.py backup --root "$OLD" --file "$BACKUP"
python3 tabulex.py restore --root "$NEW" --file "$BACKUP" --sha256 "$DIGEST" --dry-run
python3 tabulex.py restore --root "$NEW" --file "$BACKUP" --sha256 "$DIGEST"
python3 tabulex.py check --root "$NEW" --authority
python3 tabulex.py recovery-status --root "$NEW"
```

The trial checks project identity, replay, pinned records, generated pages and pending data before writing anything. The optional external digest helps detect a swapped file. An internal checksum alone cannot verify its origin. A different revision or an existing ledger blocks installation. A restore adds a placement entry and starts **read-only**, including on the original path after loss. `check --authority` can pass in this state. Inspect `read_only` before trying to act.

- `recovery-status` counts distinct files as `matched`, `missing`, `changed` or `header_only`. It checks referenced calls and evidence, not every unrelated message. Multiple historic addresses can refer to one file. Reconnect each moved file before resuming with `python3 tabulex.py relink --root "$NEW" --session "$LOG"`. Retain the original filename and session identity. The original evidence addresses stay intact.
- If the active log is lost, records can still be read. No substitute session is appointed. Without a matching prefix saved at backup time, this copy cannot resume. A missing ledger with no backup leaves `inventory` and `check --documents` available.
- To continue in the same designated thread, use a fresh completed native action with the actual project, canonical destination and restore ticket. An example first line follows.

```text
// TABULEX {"op":"resume","event":"resume01","project":"fictional-lab","root":"ABSOLUTE_NEW_ROOT","ticket":"TICKET_FROM_RESTORE"}
```

Run `python3 tabulex.py resume --root "$NEW" --event resume01` in that thread. Add `--session "$LOG"` for a moved active file. A fresh generation retains the pending items. Use `inbox` again before voting. A different reviewer requires the existing handover procedure.

**If both checkouts remain**, add `"transfer_from":"ABSOLUTE_OLD_ROOT"` to the action and `--transfer-from "$OLD"` to the command. This explicitly changes the old ledger to read-only before enabling the new one. It checks the previous ledger against the backup. If interrupted between those writes, retry the identical event and command. Check both locations with `recovery-status`. An ordinary restore leaves the original untouched. These local checks cannot revoke other machines, disconnected copies or older programs. Keep offline copies retired.

## Run the tests

Choose a combination of Git, Python and PyYAML from the [tested environments](#tested-environments). Run from a clean, unpacked copy. The suite creates temporary repositories, including file-only local remotes.

```sh
GIT_ALLOW_PROTOCOL=file python3 -B -m unittest discover -s tests -v
```

To run the original review subset, use `python3 -B -m unittest discover -s tests -p test_review.py -v`. Tests use fictional transcripts and temporary folders. They never send messages. See `tests/test_review.py` for complete input shapes, batch boundaries, replay, handover, source attribution and correction.

## Where authority comes from

The designated session is the sole interpreter. Its recorded decisions and self-decisions need no countersignature, score, reason, quote, witness or second model. Authority to interpret a ruling and the person it credits are recorded separately. A missing quote stays missing.

The examples below use Codex. For other hosts see [the adapter format](AGENT-HOSTS.md). The transport in 2.0 is the first line of an actual completed Codex Desktop `response_item` of type `custom_tool_call`, name `exec`. The line consists of `// TABULEX ` followed by a single JSON object. No prose, shell output, copied chat summary or command-line field is interpreted as an approval. The native call itself is the machine-readable ruling. Free-form conversation alone is not parsed. Recording the intended action is the designated session's job.

## Local workflow

Pass `--root` to point at the isolated copy. Resolve the full path first. Check it with the release script before binding. The script and a copy in a project's scripts directory must be the same build.

1. For manual binding on an installation without the phrase requirement, the designated thread receives a user message appointing it. Its first-line bind action includes `op`, `event`, `project`, `grant` (the user message ID) and `root` (the full checkout path). Run `bind --event EVENT --project KEY --grant MESSAGE --session ROLLOUT` in that thread. The ID from the header and filename must match the initial process thread. A project key and event name use 8–80 letters, digits, underscores or hyphens.
2. A worker runs `capture` with a JSON array on stdin. Each object has one independent `id`, `area`, `title`, `scope`, `rule`, and optional `source` reference. The ID uses the existing DL convention. References are worker-supplied hints, not authenticated quotes.
3. Run `inbox` to freeze pending revisions. Review the returned batch and IDs. A later edit cannot receive an earlier vote. Use `pending` for a read-only listing.
4. The designated session records a native action with `op` set to `decide`, the project, a fresh event, batch and a `votes` object keyed by exact decision IDs. Values are `operator` (owner decision attested by the session), `session`, `propose`, `reject` and `unknown`. It runs `decide --event EVENT`. The tool obtains the actual payload from the designated log. No alternate source or approval is accepted on that command. For a direct decision, use `direct` keyed by ID with an item and verdict. For a correction use `correct` keyed by the old ID with its previous event, a new same-topic item and a verdict.
5. Run `check --base HEAD`, `trail` and `trail --event EVENT`. The last one compares the original call at its saved byte offset. Calling `decide` again with a recorded ID is idempotent. If the native event has not been flushed, repeat with that same ID after it is visible. Run `build` to continue an interrupted projection. Plain `check` never repairs a projection.
6. For a normal handover, the incumbent records `op` set to `handover` with `project`, `event`, a fresh `grant` in its thread and `next` set to the next thread UUID. Run `handover --grant MESSAGE --event EVENT --session NEXT_ROLLOUT`. Previous rulings persist. Take a fresh inbox snapshot in the new generation. Calls already present in the new log do not gain authority retroactively.

## Storage and limits

A bound project has a trust-project marker in its decision configuration. A private book is stored outside the checkout under the parent's .tabulex-private directory indexed by the canonical checkout path. It contains local session references, snapshots, actions and digests. Keep it private and retain the paths. A standalone copy of a bound checkout is not a working copy of its review history.

The baseline decision files and config are pinned in 2.0. New governed items have one rule per file. The original files remain unchanged. A direct unreviewed file edit blocks rebuilding. A change to a pending candidate uses a new revision. Once projected, use a new ID for a new item. Same-topic corrections of accepted pilot items preserve the older file in inactive. The pilot keeps all existing legacy entries pinned. M05 transitions apply to entries decided through the review workflow.

The source association presumes honest local files, process identity and initial designation. This build cannot authenticate a machine owner or defeat someone able to alter the code, log and state together. The human designation reference is checked for source, order and role, not its meaning. An explicit stored verdict can be wrong. If the old log is lost, routine verification of projected records can continue but original call replay and normal handover require the log. Automatic interpretation of spoken instructions, reconstruction of lost originals and rollout to production remain outside this pilot.

## M04 · Linking earlier evidence

Use these commands with a bound local copy and JSON on standard input. Output from the source tools and inbox can contain private messages. Keep it outside the repository. The test suite in `tests/test_transcript.py` exercises complete examples using fictional messages.

1. `locate` takes a local JSONL `path` and optionally `first` and `last` (one-based physical lines), `process` (boolean), `targets` (native user message IDs), and `depth` (default 4). It returns `log` and addresses only. Each address contains a session ID, byte offset, message or call ID, timestamp, role and hash of the original row. For each target, `menu` shows earlier turns from newest to oldest. A turn has the earlier user message and its last assistant response, if present. Other messages are still available via the event index. Expand the scanned interval for older material.
2. `resolve` reads an array of requests. Each contains the returned `log`, one `reply` and optionally an ordered `prior` array of earlier user and assistant excerpts. An excerpt contains `address` and optional `lines`, for example `"3,7-9"`. Count from 1. Keep disjoint excerpts separate. The default is the entire message. A choice form uses `questions` with the original question call addresses and optional `select` containing exact question item IDs. Each pair retains its own question and answer.
3. Optionally include `process`, an array of objects with a `call` address and optional `result` address. The private record distinguishes each side of the user reply. It saves addresses, tool names, row digests and an explicit error flag where present. A result alone makes no claim of success. The tool never executes historical instructions.
4. `collect` takes the same requests and saves the selected text in the private book. The returned content IDs bind the source selection to a specific draft. Provide one ID as `evidence` in each relevant `capture` item. The inbox shows each distinct packet once. A missing source may be recorded as an `unavailable` explanation instead. Direct rulings still work without source links. `inspect` takes an array of evidence IDs to recheck or `{"item": "DL_COLOR_20250101_001"}` to read a decided item's private excerpts and current match status.
5. The existing one-active-decision-per-topic check still applies. `inbox` lists shared topics. For independent obligations in a pending batch, `capture` also accepts `{"batch":"SNAPSHOT","rekey":{"DL_COLOR_20250101_001":"DL_COVER_20250101_001"}}`. This changes only a pending topic, preserves the earlier draft and invalidates its old vote. Reopen the inbox and decide on the updated batch.

The readers support the tested local Codex and Claude transcript structures. Only the designated session can issue a ruling. Multi-block process messages, unpaired results without call IDs and other unrecognized formats may be absent from the index. The transcript format and machine are trusted. Real but irrelevant references also pass byte checks. Select the pertinent passages and give each independent proposal a separate verdict. Appending to the file is safe for existing addresses. Moving or rewriting it may prevent reinspection.

## M05 · One item at a time

Run `handoff` to see the current generation, last completion, source availability, active and held IDs, pending revisions, evidence IDs and paths to the current reading pages. The pages include the pinned baseline. The item arrays cover the reviewed records. The view omits excerpts, private paths and notes. The private command `lineage` takes JSON such as `{"item":"DL_COLOR_20250101_001"}` on standard input and returns the chain, events, generations and any private notes. `impact ID` includes the chain and action types alongside known dependencies.

### Record a change

Add one or more operations to a fresh native `decide` action in the designated thread. A hold on two siblings names both. There is no implicit expansion to siblings, dependencies or pending drafts. For an item decided by event `choose-01`, the following fields belong to two separate events.

```json
{"op":"decide","project":"fictional-lab","event":"pause-001","hold":{"DL_COLOR_20250101_001":"choose-01"}}
```

```json
{"op":"decide","project":"fictional-lab","event":"resume-01","restore":{"DL_COLOR_20250101_001":"pause-001"}}
```

- `hold` hides the item from current pages and preserves the file in `inactive` with status `suspended`. `restore` lifts that hold. `retire` ends an active or held item. Each requires the last event on that item. A proposal, an unknown verdict and a hold remain distinct.
- Use `replace` for a changed rule and `correct` to fix a recording error. The old ID maps to `{"previous":"resume-01","verdict":"session","item":{...}}`. Supply a complete item under a fresh ID for the same topic. A revision of a held item stays held until a separate restoration. Earlier versions never reactivate automatically.
- To return to an earlier rule, add `restore_from` with its ID inside the replacement. Copy the entire earlier item including evidence under a new ID. The new verdict records who made this new decision. The chain retains the intervening versions. A private top-level `note` is optional. Invalid targets or duplicate operations on one item block the entire action.

### Resume and transfer

A local lock serializes cooperating writers. The private book stores the receipt and file plan before publication. The tool stages and checks all outputs, saves displaced originals under `writes`, and installs files individually. Keep the checkout and its private folder on the same local filesystem with hard links. Other tools reading files directly can see intermediate states. Use `handoff` and `check` before relying on the pages.

1. If the event is missing from the private book, reread the original event with the same ID. If the book shows an unfinished write, run `build` or retry that ruling. A completed retry creates no event. Finish any interrupted M04 write with its original version first.
2. On a conflict, save the other writer’s bytes separately. Compare the working paths and the private originals in `writes`. Reconcile the affected paths to the recorded versions before resuming. The tool performs no automatic merge. An explicit `build` can regenerate missing reviewed files and replace edited generated pages while retaining displaced bytes. Manually altered decision files require reconciliation. Use a new ruling for a change in meaning.
3. After a normal `handover`, inspect `handoff` and take a new `inbox` snapshot. Keep the recorded boundaries even when a prior session returns. The log and private book remain local. The program reconstructs the recorded decisions in order and checks the result against stored state. This check does not judge interpretation.
4. On the original writable checkout with the active log unavailable, read the existing pages, queue candidates with `capture` and list them with `pending`. No automatic replacement is designated. If the private book is missing, `inventory` lists visible file statuses and identifies unverifiable information. Keep an independent private backup if recovery from loss of the book is required.

Run `python3 -B -m unittest discover -s tests -p test_lifecycle.py -v` for fictional examples and interruption tests.

## M06 · Checking inherited decisions in an isolated copy

The reference for a transfer is the exact historical snapshot chosen for that branch or worktree. Preserve that reference separately, including inactive files, the configuration, the reading pages and supporting documents. A different branch can use the same ID with a different status and different dependencies. Record it separately.

For the local comparison, use the repository and full decision ID together with the original rule position. Compare all file bytes, the parsed metadata, rule order, decision body and provenance. Compare the reading pages generated by the old tool against the ones rebuilt from scratch in a disposable bound copy. The trial adds a project binding to its own configuration. The original decisions remain pinned in the private book as inherited files. They generate no new review receipts. Existing quotes apply only to the passages they actually cover.

**A first binding can accept a previously altered starting point.** The basic bind command validates the supplied checkout and pins its contents. It has no independent knowledge of its history. In this rehearsal an external comparison against a separately preserved reference runs before binding and again after regeneration. The private corpus and its comparison records stay outside this source archive. Use a subsequent review to settle questions about earlier authority.

M06 fixes recovery when a rule links to an index that the same operation is about to generate. Only the exact pages in the output plan count during generation. Reading and checking the finished copy still require the files on disk. The checks also catch a planned removal that would break a rule's link. See `tests/test_migration.py` for fictional cases.

## Continuity for selected older rules

1. Preserve the baseline separately and bind a copy. Supply JSON on stdin to `inherit-plan` with `baseline` (every earlier decision path mapped to the SHA-256 of its file bytes) and `include` (distinct full IDs of active, textual decisions). The plan binds the project, session generation, inventory, selected files and ordered rule hashes. It has no effect until the designated session records an action with `inherit` set to the returned plan digest and runs `decide --event EVENT`.
2. Inspect `inheritance`, `handoff` and the rebuilt pages. The old file and attribution remain historical evidence. The new label preserves existing use within its original scope. The inheritance grants no new permission, veto or historical endorsement. The tool records these limits. Actual work still requires interpreting the scope.
3. For a later ruling use a separate action containing `authority`, a map from `FULL_ID#1` (original position, one-based) to `previous` (latest event for this rule) and `verdict`. Use `operator`, `session` or `inherited` for attribution and `hold`, `restore` or `retire` for effect. A change in attribution preserves a hold. A retired rule cannot be restored. Attach an optional evidence packet to an attribution when available. Quoted scope remains the interpreter's responsibility. A new sentence or a change within a single bullet calls for a separate decision.

See `tests/test_inheritance.py`. The private local book and the native session logs share the host's trust boundary. Preserve both for replay.

## Who proposed, carried and adopted an idea

These optional findings stay in the private book. Each part of a rule can have its own history. The designated session identifies the earliest proposal supported by the material it reviewed, the specific content adopted, and the reach of the answer. A missing link remains unknown. The reviewer recording the finding is a separate actor.

1. Run `locate` on bounded local logs. A source reference consists of the returned `log` and `address` and a single continuous selection in `lines` (for example `3-8`, default `*`). With `pastes: true`, a Claude human paste in a recognized envelope has a separate `pastes` list. Its lines start at the first line inside the wrapper. A paste is available only as a delivery.
2. To search for earlier drafts, pass `via` (the delivered passage) and `sources` (a list of windows with `path`, `first`, `last`) to `relay-search`. It returns all matching earlier assistant passages without assigning roles. Compare complete lines. A second comparison permits specific Markdown escapes on the receiving Codex side. Neither result establishes intent. Paraphrases and sources outside the supplied windows can be missed.
3. Send `roles-plan` a map from a governed ID or inherited `FULL_ID#1` to a nonempty list. Each entry has a private `part` label, a `proposal` reference or null, ordered `relays` and an `adoption` or null. Each leg pairs an assistant `draft` or null with the user's `via`. An empty list means no documented relay. A missing draft preserves the sender and leaves the writer unknown. The session checks that earlier proposals and later drafts concern the same idea.
4. Adoption has a `mode` and `reach`. For a direct user instruction use `direct` and `part`. For `reply`, select the user `reply` and, when needed, a separate assistant `target` (defaults to the proposal). For a `form`, use a question call with zero-based `item` and a reply with `questions` and one `select` ID. For `relay-reply`, supply a later reply or distinct user-authored lines outside the delivered passage. Classify reach as `part`, `bundle`, `implementation` or `exception`. For `session`, specify `part` and the `event` of an existing session verdict. A blanket answer needs a known target. Leave adoption null if its scope is unclear.
5. Review the returned findings in input order. A separate native decision with `roles` set to the plan digest and `decide --event EVENT` records only the finding. A new plan for the same unit replaces its entire displayed list and retains every prior snapshot. The rule, authority, status and pages stay unchanged.
6. `roles` shows current findings with private part labels. `roles --event EVENT` reopens the original rows and prints a private snapshot with addresses on success. `trail --event EVENT` checks the reviewer's own receipt. Ordinary replay and the compact `handoff` can continue without live sources. A changed rule head sets `head_unchanged` to false.

Line matching and ledger checks cannot prove authorship beyond the selected material. An unmarked quotation may look like a direct instruction. A later implementation approval may leave an individual clause unconfirmed. See `tests/test_roles.py` for complete fictional examples.

## Read a handoff one condition at a time

Read `roles[unit].state` for the present effect of the rule. Only `held` indicates a hold. `hold_event` identifies that decision even if a later entry changed attribution. A new unresolved decision has state `unknown`. An inherited rule may still be active with `adoption: unconfirmed`. This describes a gap in historical evidence. It grants no new permission and creates no hold.

Each finding pairs the recorded reach with a reference and, when available, a selected passage of the active rule. `part` covers the selected point, `bundle` a named proposal, `implementation` that work only, and `exception` the specific exception. A finding survives a status change as history. Check `head_unchanged` and current state before relying on it. A replacement decision needs its own findings.

- When preparing `roles-plan`, the trusted reviewer may set `rule_span` to [start, end] on a part. Count Unicode code points in the parsed rule from zero and exclude the end. For the rule "Blue today. Red tomorrow." the two spans are [0, 11] and [12, 25]. Review the selected words and the approval together. The tool checks positions and hashes. The reviewer checks meaning.
- `handoff` reads the selection from the pinned rule only when the rule is active and already in a generated guide. It suppresses passages containing a private part label. Omit a span when there is no matching passage. Earlier records remain readable without any conversion. A missing `rule_excerpt` means to look up the part if needed. Never infer scope from array order.
- Copy the full `ref` of one finding and run `python3 tabulex.py roles --part REF --root COPY`. This reads only that part's conversation evidence. It reports the service, time, byte offset, row hash and chosen lines or question number where applicable. It omits the conversation text, local paths, private labels and other findings. `matched` confirms the selected source records. `unavailable-or-changed` reports a failed live comparison. Neither result changes authority or state.
- A reference points to a specific reviewed part. It survives handover. Replacing the role plan for a unit invalidates its old references. Refresh the handoff. The separate local commands `roles` and `roles --event EVENT` include private information. Keep their output out of general handoffs.

See `tests/test_handoff.py` for examples covering reordered parts, independent holds, missing source records, replacements and corrections.

## M07 · Choose the audience once

For a local review on the owner's account, run `python3 tabulex.py handoff --private --root COPY`. The book and its own directory must belong to the effective user and have no group or other permission bits. The result carries `visibility: private`. Keep this output inside the private workspace. A process running as the same user can also read the book. A local flag cannot authenticate an individual reader.

Every rule with several findings automatically gets its actual `part` on each finding next to `ref`. The reference identifies the original reviewed plan, rule and part. Delivery order has no meaning. Single findings keep their previous structure. If the rule text has no corresponding passage, the private name can still identify the historical exception. It grants no extra permission. A held rule keeps its history and loses its active passage. During an interrupted update, follow `resume` before using the guide.

- For readers outside the private context, use `handoff` without the flag. The guide passage, when present, and reference distinguish conditions. A missing passage stays empty. Use `roles --part REF` to check one source connection without displaying the private name. Leave a connection unresolved if these fields are insufficient.
- In the existing private `roles` view, the same automatic association appears on multiple findings. Older readers can still use the parallel fields. For new readers, keep the finding and its reference together. The private `roles --event EVENT` preserves the original plan.
- Check the current state and scope separately from attribution. Read the current project and area guides for later assignments. A single unconfirmed adoption never suspends a rule. A part reference alone cannot place one clause of a legacy rule on hold.

Run `tests/test_private_view.py` with unittest discovery. For restoration, preserve the private book separately from the source archive. Retain the original session logs, project binding path and all required directories, including empty folders that the configuration names. Test the restored copy with `check` and compare generated files with the saved digests.

## Historical evidence for inherited rules

For a private review, pass a JSON object keyed by inherited rule ID and ordinal to `basis-plan`. Each value has the original rule's `sha256`, a private row digest `audit_sha256` and one `finding`. A designated session can link the plan in a separate native `decide` receipt using `basis`. The receipt cannot contain a vote or a state change. Keep the audited rows privately. Their digests bind the review to the files, and the reviewer checks the actual evidence and meaning.

The guide and handoff display the historical evidence separately from current authority and state. `matched` covers the reviewed content, `scoped` the named work or bundle, and `partial` leaves the rest unconfirmed. `documented`, `relayed` and `unconfirmed` all leave adoption unconfirmed. Read part references for finer distinctions. Only an explicit hold suspends an active rule. No finding grants new rights, revives a rule or rewrites its source.

If historical labels take a page over its character budget, use `handoff` for the per-rule findings. All active rules remain on the page.
