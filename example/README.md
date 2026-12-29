# Example: a photo club website

A made-up project with four decisions: one that limits something, one that was replaced, the one that replaced it, and a proposal that is still waiting.

Start where an agent would: [AGENTS.md](AGENTS.md), then [STATUS.md](docs/STATUS.md) and [CURRENT.md](docs/decisions/CURRENT.md). The replaced decision and the proposal are in `docs/decisions/inactive/` and not in `CURRENT.md`, because neither is in force. [CLAUDE.md](CLAUDE.md) loads the same pages without being asked.

To see how a question such as "why don't we just compress the videos?" is answered, open [DL_ORIGINALS_20260302_001](docs/decisions/DL_ORIGINALS_20260302_001.md). It says what was ruled out and when that holds, and points to the [raw output](docs/evidence/DL_ORIGINALS_20260302_001/compress-and-push.txt).

Check it from the root of this repository:

```bash
python3 tabulex.py check --root example
```

It warns that the owner last confirmed the state of the project long ago, because the dates here stay as they are. In a real project, that is the moment to ask.

## Checking the impact of a change

Run this command at the root of the Tabulex source tree.

```sh
python3 tabulex.py impact DL_ALBUM_SCHEDULE_20260410_003 --root example
```

An installed project with the same records prints the following result.

```text
$ python3 scripts/tabulex.py impact DL_ALBUM_SCHEDULE_20260410_003
When albums are published (DL_ALBUM_SCHEDULE_20260410_003)
  When photos are due (DL_PHOTO_DEADLINE_20260412_005)
    How photos are chosen (DL_PHOTO_CHOICE_20260412_006)
NOTE   to review if it changes: 1 that rest on it directly, 1 through another
NOTE   also cited in: README.md, docs/publishing.md
impact: 0 blocked, 0 warnings
```

The deadline depends on the schedule, and the choice of photos depends
on the deadline. Read both before changing the schedule. The command
follows recorded links. The owner decides which dates to move.
