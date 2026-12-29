"""Compare a first interpretation with a later edit. All records and commits are temporary."""
import argparse
from datetime import date
import os
from pathlib import Path
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).resolve().parents[1] / "tabulex.py"


def run_demo(lang):
    def tr(en, ko):
        return ko if lang == "ko" else en

    quote = tr("For this release, deploy as soon as the tests pass.",
               "이번 버전은 테스트가 통과하면 바로 배포해 줘.")
    day = date.today()
    key = f"DL_DEPLOY_{day:%Y%m%d}_001"

    def record(every):
        scope = tr("Every release", "모든 버전") if every else tr("This release", "이번 버전")
        return f"""---
id: {key}
status: accepted
date: {day}
decision-makers: {tr("Owner", "사용자")}
area: {tr("Workflow", "작업 방식")}
scope: "{scope}"
rule:
  - "{tr("Deploy as soon as the tests pass.", "테스트가 통과하면 바로 배포한다.")}"
---

# {tr("Deployment", "배포")}

## Context and Problem Statement

{tr("When may the release go out?", "언제 배포할 수 있나?")}

{tr("Owner's words", "확정 원문")}: "{quote}"
"""

    with tempfile.TemporaryDirectory(prefix="tabulex-scope-") as temp:
        project = Path(temp).resolve() / "example"
        project.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(TMPDIR=temp, TEMP=temp, TMP=temp, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file",
                   GIT_AUTHOR_NAME="Example", GIT_COMMITTER_NAME="Example",
                   GIT_AUTHOR_EMAIL="demo@example.invalid", GIT_COMMITTER_EMAIL="demo@example.invalid")

        def run(*args, expected=0):
            p = subprocess.run(args, cwd=project, env=env, capture_output=True, encoding="utf-8")
            if p.returncode != expected:
                raise RuntimeError(p.stdout + p.stderr)
            return p.stdout + p.stderr

        def snapshot(message):
            run("git", "add", ".")
            run("git", "commit", "-qm", message)

        run("git", "init", "-q")
        run(sys.executable, "-B", SOURCE, "init", "--lang", lang)
        cli = [sys.executable, "-B", "scripts/tabulex.py"]
        status = project / "docs/STATUS.md"
        status.write_text("# Demo\n\n" + tr(f"State: active (confirmed {day})",
                                           f"상태: 진행 중 ({day} 확인)") + "\n", encoding="utf-8")
        snapshot("Empty fictional project")
        note = project / "docs/decisions" / (key + ".md")
        print(tr("Owner", "사용자"), "·", quote)

        def compare(label, every, changed=False):
            note.write_text(record(every), encoding="utf-8")
            run(*cli, "build")
            report = run(*cli, "check", "--base", "HEAD", "--exact", expected=int(changed))
            if changed and "a settled decision was rewritten (scope)" not in report:
                raise RuntimeError(report)
            if not changed and f"new in force since HEAD: {key}" not in report:
                raise RuntimeError(report)
            print(label, "·", report.strip().splitlines()[-1])

        compare(tr("First entry, this release", "최초 기록, 이번 버전"), False)
        compare(tr("First entry, every release", "최초 기록, 모든 버전"), True)
        # Commit the narrow rule. Then change only its scope and rebuild the guide.
        note.write_text(record(False), encoding="utf-8")
        run(*cli, "build")
        snapshot("Record this release only")
        compare(tr("Later edit, this to every", "기록 후 변경, 이번에서 모든 버전으로"), True, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=("en", "ko"), default="en")
    run_demo(parser.parse_args().lang)
