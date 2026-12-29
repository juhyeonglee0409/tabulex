"""Replay a fictional release decision with the real local CLI and disposable inputs."""
import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

SOURCE = Path(__file__).resolve().parents[1] / "tabulex.py"
KEY = "DL_DEPLOY_20260501_001"
THIS, LATER = KEY + "#1", KEY + "#2"


def verify(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def append(path, payload, kind="response_item"):
    row = dict(type=kind, timestamp="2026-05-01T09:00:00Z", payload=payload)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row) + "\n")


def message(path, role, key, text):
    kind = "input_text" if role == "user" else "output_text"
    append(path, dict(type="message", role=role, id=key, content=[dict(type=kind, text=text)]))


def call(path, key, line):
    # A fixture for the reader. No model runs and no recorded code is executed.
    append(path, dict(type="custom_tool_call", status="completed", name="exec",
                      call_id=key, input=line + "\n// fictional replay"))


def rehearse(base, lang):
    def tr(en, ko):
        return ko if lang == "ko" else en

    project, home = base / "project", base / "home"
    project.mkdir()
    home.mkdir()
    thread = str(uuid.uuid4())
    log = home / "sessions" / "day" / ("rollout-demo-" + thread + ".jsonl")
    log.parent.mkdir(parents=True)
    env = {k: os.environ[k] for k in ("PATH", "PYTHONPATH", "LANG", "LC_ALL") if k in os.environ}
    env.update(HOME=str(home), CODEX_HOME=str(home), CODEX_THREAD_ID=thread, TMPDIR=str(base),
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
               PYTHONUTF8="1")
    subprocess.run(["git", "init", "-q"], cwd=project, env=env, check=True)

    def cli(*args, data=None):
        script = SOURCE if args[0] == "setup" else project / "scripts/tabulex.py"
        result = subprocess.run([sys.executable, "-B", str(script), *args], cwd=project, env=env,
                                input=json.dumps(data) if data is not None else "", capture_output=True,
                                encoding="utf-8", timeout=30)
        verify(result.returncode == 0, args[0] + " failed: " + (result.stdout + result.stderr)[:300])
        return json.loads(result.stdout) if result.stdout.startswith("{") else result.stdout

    # An old project has both rules on file, even though we have only one reply.
    this_rule = tr("Deploy 0.8.2 as soon as the tests pass.", "테스트가 통과하면 0.8.2를 바로 배포한다.")
    later_rule = tr("Deploy every later release as soon as the tests pass.", "이후 모든 버전도 테스트가 통과하면 바로 배포한다.")
    reply = tr("For this release, deploy as soon as the tests pass.", "이번 버전은 테스트가 통과하면 바로 배포해 줘.")
    print(tr("Fictional project · nothing is deployed", "가상 프로젝트 · 실제 배포 없음"))
    print(tr("Agent proposed", "AI 제안"), "·", this_rule, later_rule)
    print(tr("Owner replied", "담당자 답변"), "·", reply)
    print(tr("The old record contains both rules.", "과거 결정문에는 두 규칙이 모두 남아 있어요."))
    cli("setup", "--lang", lang, "--phrase")
    folder = project / "docs/decisions"
    page = folder / "CURRENT.md"
    file = folder / (KEY + ".md")
    today = date.today().isoformat()
    (project / "docs/STATUS.md").write_text(tr(f"State: active (confirmed {today})\n",
                                               f"상태: 진행 중 ({today} 확인)\n"), encoding="utf-8")
    original = f"""---
id: {KEY}
status: accepted
date: 2026-05-01
decision-makers: {tr('Owner', '사용자')}
area: {tr('Workflow', '작업 방식')}
scope: {tr('Release automation', '배포 자동화')}
rule:
  - {this_rule}
  - {later_rule}
---

# {tr('Deployment after tests', '테스트 통과 후 배포')}

## Context and Problem Statement

{tr('The project kept two deployment rules.', '프로젝트에 두 가지 배포 규칙이 남았다.')}

{tr('No quote on record.', '원문 없음')}
""".encode()
    file.write_bytes(original)
    baseline = {file.relative_to(project).as_posix(): hashlib.sha256(original).hexdigest()}
    cli("build")
    cli("check", "--documents")

    # All paths and identities belong to this run. There is no input path option.
    append(log, {"id": thread}, "session_meta")
    message(log, "user", "appointment", cli("doctor")["phrase"])
    plan = cli("trust", "--prepare", "--phrase")
    call(log, "fictional-setup", plan["first_line"])
    bound = cli("trust", "--event", plan["event"])

    def decide(event, **changes):
        action = dict(op="decide", project=bound["project"], event=event, **changes)
        call(log, event, "// TABULEX " + json.dumps(action))
        cli("decide", "--event", event)
        verify(cli("trail", "--event", event)["verified"], "event replay failed")

    selected = cli("inherit-plan", data=dict(baseline=baseline, include=[KEY]))
    decide("inherit-policy", inherit=selected["plan"])
    source = home / (str(uuid.uuid4()) + ".jsonl")
    append(source, {"id": source.stem}, "session_meta")
    message(source, "assistant", "offer", this_rule + "\n" + later_rule)
    message(source, "user", "answer", reply)
    located = cli("locate", data={"path": str(source)})
    addresses = {row["address"]["id"]: row["address"] for row in located["events"]}

    def ref(key, lines):
        return dict(log=located["log"], address=addresses[key], lines=lines)

    def review(event, credit_later):
        vote = dict(mode="reply", reply=ref("answer", "*"), reach="part")
        items = {}
        for i, (unit, rule) in enumerate(((THIS, this_rule), (LATER, later_rule)), 1):
            items[unit] = [dict(part="local-detail-" + str(i), proposal=ref("offer", str(i)),
                                relays=[], rule_span=[0, len(rule)],
                                adoption=vote if i == 1 or credit_later else None)]
        label = cli("roles-plan", data=items)
        before = page.read_bytes()
        decide(event, roles=label["plan"])
        verify(before == page.read_bytes(), "attribution changed the guide")

    def observe(label, adoption, state):
        view = cli("handoff")
        records = view["roles"]
        text = page.read_text(encoding="utf-8")
        verify("local-detail-" not in str(view) and str(base) not in str(view), "private detail")
        verify(file.read_bytes() == original, "the original record changed")
        for unit, rule in ((THIS, this_rule), (LATER, later_rule)):
            row = records[unit]
            finding, = row["findings"]
            expected = "active" if unit == THIS else state
            verify(row["authority"] == "inherited" and row["state"] == expected, "wrong state")
            verify(finding["adoption"] == ("recorded" if unit == THIS else adoption), "wrong attribution")
            verify(finding["proposer"] == "Codex", "wrong proposer")
            verify((rule in text) == (expected == "active"), "wrong guide")
            detail = cli("roles", "--part", finding["ref"])
            verify(detail["unit"] == unit and detail["source_status"] == "matched", "unmatched source")
        cli("check", "--documents")
        cli("check", "--authority")
        fact = records[LATER]["findings"][0]["adoption"]
        effect = records[LATER]["state"]
        if lang == "ko":
            fact = {"recorded": "채택으로 기록", "unconfirmed": "미확인"}[fact]
            effect = {"active": "유효", "held": "보류"}[effect]
        print(label, "·", fact, "·", effect)

    print(tr("\nLater releases · adoption · current state", "\n이후 버전 · 채택 기록 · 현재 효력"))
    # The same authentic reply can be attached to the wrong part. Fix the attribution first.
    review("wrong-scope", True)
    observe(tr("1  Misreading", "1  잘못 연결"), "recorded", "active")
    review("right-scope", False)
    observe(tr("2  Correction", "2  근거 정정"), "unconfirmed", "active")
    decide("pause-later", authority={LATER: dict(previous="inherit-policy", verdict="hold")})
    observe(tr("3  Hold", "3  이후 버전 보류"), "unconfirmed", "held")
    decide("restore-later", authority={LATER: dict(previous="pause-later", verdict="restore")})
    observe(tr("4  Restore", "4  이후 버전 복구"), "unconfirmed", "active")
    verify(cli("trail", "--event", "wrong-scope")["verified"], "lost earlier action")
    verify(cli("roles", "--event", "wrong-scope")["matched"], "lost earlier evidence")
    print(tr("\nThe rule for 0.8.2 stayed active. The original file is unchanged.",
             "\n0.8.2 규칙은 계속 유효했고 원본 결정 파일도 그대로예요."))
    print(tr("Both readings passed the source checks. The reply covers only this release.",
             "두 해석 모두 원문 대조를 통과했어요. 답변으로 확인되는 건 이번 버전뿐이에요."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=("en", "ko"), default="en")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tabulex-album-") as temp:
        rehearse(Path(temp).resolve(), args.lang)


if __name__ == "__main__":
    main()
