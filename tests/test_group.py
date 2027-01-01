"""Private routing and native delivery checks, with disposable Codex and Git fixtures."""
import json
import os
import shlex
import subprocess
from unittest.mock import patch
import test_onboarding as onboarding
import test_review as r

t = r.t


class Group(onboarding.Project):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, HOME=str(self.base))
        env.start()
        self.addCleanup(env.stop)
        self.roots = [self.root, self.new("other project")]
        self.config = self.home / "hooks.json"
        self.config.write_bytes(b'{"hooks": {"SessionStart": [{"hooks": []}]}, "keep": true}\n')
        self.original = self.config.read_bytes()
        self.folder = self.home / "tabulex-group"
        self.books = {}
        for i, root in enumerate(self.roots):
            self.root = root
            self.cli("setup")
            self.say(self.cli("doctor")["phrase"], "message%d" % i)
            plan = self.cli("trust", "--prepare", "--phrase")
            self.marker(plan)
            self.finish(plan)
            book = t.private_folder(root) / "book.json"
            self.books[book] = book.read_bytes()
            (root / "private-name.md").write_text("Private fixture content")
        self.addCleanup(self.unchanged)

    def unchanged(self):
        for book, before in self.books.items():
            self.assertEqual(book.read_bytes(), before)

    def call(self, who=r.A, event="UserPromptSubmit", transcript=None):
        hooks = json.loads(self.config.read_bytes())["hooks"]
        cmd = hooks[event][-1]["hooks"][0]["command"]
        payload = dict(session_id=who, hook_event_name=event, transcript_path=str(transcript or self.path))
        p = subprocess.run(shlex.split(cmd), input=json.dumps(payload), text=True, capture_output=True,
                           cwd=self.base, env=dict(os.environ, CODEX_THREAD_ID=who))
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout else ""

    def test_scope_receipt_and_silent_repeats(self):
        t.group_manage("connect", self.roots, True)
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertFalse(self.folder.exists())
        t.group_manage("connect", self.roots)
        self.assertEqual(t.group_manage("status")["state"], "configured-unverified")
        self.assertEqual(self.call(r.B), "")
        self.assertFalse((self.folder / "current.json").exists())
        text = self.call()
        self.assertNotIn("private-name", text)
        self.assertNotIn(r.A, text)
        self.assertNotIn(str(self.base), text)
        snapshot = (self.folder / "current.json").read_bytes()
        self.assertIn(t.digest(snapshot), text)
        self.assertNotIn(b"Private fixture content", snapshot)
        for item in json.loads(snapshot)["projects"].values():
            self.assertEqual(item["coverage"], "observed")
            self.assertIn("private-name.md", [x["path"] for x in item["history"]])
        self.assertFalse(self.call())
        r.append(self.path, dict(type="message", role="user", content=[dict(type="input_text", text=text)]))
        self.assertEqual(t.group_manage("status")["state"], "emitted-unconfirmed")
        r.append(self.path, dict(type="message", role="developer", content=[dict(type="input_text", text=text)]))
        self.assertEqual(t.group_manage("status")["state"], "seen-in-transcript")
        (self.root / "private-name.md").write_text("Change")
        self.assertNotEqual(self.call(), text)
        self.assertTrue(self.call(event="SessionStart"))
        t.group_manage("disconnect", preview=True)
        self.assertTrue(self.folder.exists())
        t.group_manage("disconnect")
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertFalse(self.folder.exists())

    def test_unavailable_member_and_different_thread(self):
        with patch.dict(os.environ, CODEX_THREAD_ID=r.B), self.assertRaises(t.SetupError):
            t.group_manage("connect", self.roots)
        with self.assertRaises(t.SetupError):
            t.group_manage("connect", [self.root, self.root])
        self.config.unlink()
        t.group_manage("connect", self.roots)
        self.assertIn("P0002 unavailable", self.call(transcript=self.base / "wrong"))
        (self.root / t.TARGET_SCRIPT).write_bytes(b"edited")
        msg = self.call()
        self.assertIn("P0002 unavailable", msg)
        self.assertIn("P0001 rows", msg)
        self.assertEqual(t.group_manage("status")["state"], "check-projects")
        t.group_manage("disconnect")
        self.assertFalse(self.config.exists())

    def test_keep_unrelated_changes_and_block_damaged_settings(self):
        t.group_manage("connect", self.roots)
        cfg = json.loads(self.config.read_bytes())
        cfg["hooks"]["Other"] = []
        self.config.write_text(json.dumps(cfg))
        t.group_manage("disconnect")
        self.assertIn("Other", json.loads(self.config.read_bytes())["hooks"])
        t.group_manage("connect", self.roots)
        self.config.write_text("{}")
        with self.assertRaises(t.SetupError):
            t.group_manage("disconnect")
        self.assertEqual(self.config.read_text(), "{}")

    def test_single_project_notice_uses_own_session(self):
        self.cli("observe", "scan")
        data = dict(session_id=r.A, hook_event_name="SessionStart", cwd=str(self.root))
        with patch("sys.stdin", __import__("io").StringIO(json.dumps(data))):
            result = self.cli("observe", "codex")
        text = result["hookSpecificOutput"]["additionalContext"]
        status = self.cli("doctor")["delivery"]
        self.assertEqual(status["handoff"], "emitted-unconfirmed")
        self.assertEqual(status["codex"], "event-observed")
        r.append(self.path, dict(type="message", role="developer", content=[dict(type="input_text", text=text)]))
        self.assertEqual(self.cli("doctor")["delivery"]["handoff"], "seen-in-transcript")

    def test_installation_asks_every_time_until_explicitly_added(self):
        t.group_manage("connect", self.roots[:1])
        for _ in range(2):
            prompt = self.cli("setup")["group"]
            self.assertFalse(prompt["default"])
            self.assertIn("question", prompt)
            self.assertEqual(t.group_manage("status")["projects"], 1)
        with patch.dict(os.environ, CODEX_THREAD_ID=r.B), self.assertRaises(t.SetupError):
            t.group_manage("add", [self.root])
        self.assertEqual(t.group_manage("add", [self.root], True)["state"], "add-preview")
        self.assertEqual(t.group_manage("status")["projects"], 1)
        self.assertEqual(t.group_manage("add", [self.root])["state"], "added")
        self.assertEqual(self.cli("setup")["group"], "already-connected")
        self.assertEqual(t.group_manage("status")["projects"], 2)
