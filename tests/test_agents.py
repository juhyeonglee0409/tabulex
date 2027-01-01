"""Synthetic host logs only. No account, host application or model required."""
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
from unittest.mock import patch
import test_onboarding as onboarding
import test_review as r

t = r.t
WHEN = "2026-03-01T12:00:00Z"


class Hosts(onboarding.Project):
    def use(self, kind):
        self.claude = kind == "claude"
        self.host = self.base / kind
        self.host.mkdir()
        self.session = r.A if self.claude else "fixture-123"
        self.env = {"HOME": str(self.base), "CODEX_THREAD_ID": "", "CLAUDE_CODE_SESSION_ID": "",
                    "TABULEX_AGENT": "", "TABULEX_SESSION_ID": ""}
        if self.claude:
            self.path = self.host / "projects" / "sample" / (r.A+".jsonl")
            self.path.parent.mkdir(parents=True)
            self.env.update(CLAUDE_CODE_SESSION_ID=r.A, CLAUDE_CONFIG_DIR=str(self.host))
            self.emit(dict(sessionId=r.A, type="system"))
        else:
            self.path = self.host / "log.jsonl"
            self.env.update(TABULEX_AGENT="demo", TABULEX_SESSION_ID=self.session,
                            TABULEX_TRANSCRIPT=str(self.path), TABULEX_HOME=str(self.base))
            self.emit(dict(type="tabulex_session", version=1, agent="demo", session=self.session))
        context = patch.dict(os.environ, self.env)
        context.start()
        self.addCleanup(context.stop)
        self.cli("setup")
        self.phrase = self.cli("doctor")["phrase"]

    def emit(self, row):
        with self.path.open("a", encoding="utf-8") as f:
            f.write(t.canonical(row)+"\n")

    def human(self, who="human", text=None, address="owner1"):
        text = text or self.phrase
        if self.claude:
            self.emit(dict(type="user", timestamp=WHEN, sessionId=r.A, uuid=address,
                           origin={"kind":who}, message=dict(role="user",content=text)))
        else:
            self.emit(dict(type="user", timestamp=WHEN, session=self.session, agent="demo",
                           id=address, origin=who, text=text))

    def tool(self, line, call, success=True):
        if self.claude:
            item = dict(type="tool_use", id=call, name="Bash", input={"command": line+"\n:"})
            self.emit(dict(type="assistant", timestamp=WHEN, sessionId=r.A, uuid="request-"+call,
                           message=dict(role="assistant",content=[item])))
            result = dict(type="tool_result", tool_use_id=call, is_error=not success, content="")
            self.emit(dict(type="user", timestamp=WHEN, sessionId=r.A, uuid="result-"+call,
                           message=dict(role="user",content=[result])))
        else:
            self.emit(dict(type="tool_completed", timestamp=WHEN, session=self.session, agent="demo",
                           name="tabulex", id=call, origin="host", input=line, status="completed" if success else "error"))

    def marker_line(self, **kw):
        return ("# TABULEX " if self.claude else "// TABULEX ") + t.canonical(dict(project=self.project, **kw))

    def enroll(self):
        self.human()
        setup = self.cli("trust", "--prepare", "--phrase")
        self.tool(setup["first_line"], "bind-call")
        self.finish(setup)
        self.assertTrue(self.cli("doctor")["this_session"])
        b = t.reference_book(self.root)
        self.project = b["project"]
        self.assertTrue(t.receipt_check(b, setup["event"])["verified"])
        return b

    def lifecycle(self):
        b = self.enroll()
        self.tool(self.marker_line(event="decision1",op="decide",direct={
            r.K1:dict(item=r.item(r.K1,area="Product"),verdict="session")}), "decide-call")
        self.cli("decide", "--event", "decision1")
        b = t.reference_book(self.root)
        self.assertTrue(t.receipt_check(b, "decision1")["verified"])
        self.assertTrue(t.check_source(b, t.source_catalog(b)[str(self.path)]))
        self.cli("check", "--authority")
        t.group_manage("connect", [self.root])
        p = self.host / ("settings.json" if self.claude else "hooks.json")
        cmd = json.loads(p.read_bytes())["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        data = dict(session_id=self.session, hook_event_name="SessionStart", transcript_path=str(self.path))
        result = subprocess.run(shlex.split(cmd), text=True, input=t.canonical(data), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        msg = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("P0001 rows", msg)
        if not self.claude:
            self.emit(dict(type="notice",timestamp=WHEN,session=self.session,agent="demo",origin="host",id="n",text=msg))
            self.assertEqual(t.group_manage("status")["state"],"seen-in-transcript")
        t.group_manage("disconnect")
        self.assertFalse(p.exists())
        (self.root/"code.py").write_text("price=3")
        item = next(x for x in self.cli("handoff", "--private")["local_observations"]["history"]
                    if x["path"] == "code.py")
        self.tool(self.marker_line(event="close001",op="close-review",ticket=item["ticket"],before=item["before"],
                                   after=item["after"],reason="Only a test"), "close-call")
        for mode in ("close-review", "verify-review"):
            request = dict(ticket=item["ticket"])
            if mode == "close-review":
                request.update(event="close001")
            with patch("sys.stdin", io.StringIO(t.canonical(request))):
                self.cli("observe", mode)
        self.assertEqual(t.reference_book(self.root), b)
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A, CLAUDE_CODE_SESSION_ID="",TABULEX_AGENT=""):
            self.assertFalse(self.cli("doctor")["this_session"])
        self.path.write_bytes(self.path.read_bytes().replace(b"Choose the blue", b"Choose the grey"))
        with self.assertRaises(ValueError):
            t.receipt_check(b, "decision1")

    def test_claude_appointment_decision_group_closure_and_tamper(self):
        self.use("claude")
        self.lifecycle()

    def test_portable_appointment_decision_group_closure_and_tamper(self):
        self.use("demo")
        self.lifecycle()

    def reject(self, kind):
        self.use(kind)
        self.human("agent")
        self.cli("trust", "--prepare", "--phrase", code=1)
        self.human(address="owner2")
        setup = self.cli("trust", "--prepare", "--phrase")
        self.tool(setup["first_line"], "bad", False)
        self.finish(setup, code=1)
        self.human(text=setup["first_line"], address="owner3")
        self.finish(setup, code=1)
        self.assertFalse(self.cli("doctor")["bound"])

    def test_failed_or_quoted_calls_claude(self):
        self.reject("claude")

    def test_failed_or_quoted_calls_portable(self):
        self.reject("demo")

    def test_host_change_and_missing_backup_grant(self):
        self.use("demo")
        b = self.enroll()
        self.human(text="Hand over to the other reviewer.", address="owner4")
        self.tool(self.marker_line(op="handover",event="transfer1",grant="owner4",next=r.A),"transfer-call")
        path = self.home / "sessions" / "year" / "day" / ("rollout-sample-" + r.A + ".jsonl")
        self.cli("handover","--event","transfer1","--grant","owner4","--session",path)
        self.assertFalse(self.cli("doctor")["this_session"])
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A, TABULEX_AGENT=""):
            self.assertTrue(self.cli("doctor")["this_session"])
        self.path.write_bytes(self.path.read_bytes().replace(b"owner1", b"owner9"))
        with self.assertRaises(ValueError):
            t.receipt_check(b, b["history"][0]["action"]["event"])
