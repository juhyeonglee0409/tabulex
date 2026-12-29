"""Isolated, fictional fixtures for the legacy transition."""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
import test_review as r
from test_review import K1, K2, act, t


class Inheritance(unittest.TestCase):
    cli, transition, direct = r.Review.cli, r.Review.transition, r.Review.direct

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "demo"
        self.d = self.root / t.FOLDER
        self.d.mkdir(parents=True)
        (self.d / "config.yml").write_text("areas:\n  - Work\nowner: Owner\nlanguage: en\n")
        (self.d.parent / "STATUS.md").write_text("# Status\n\nState: active (confirmed " + date.today().isoformat() + ")\n")
        self.page = self.d / "CURRENT.md"
        self.f = self.d / (K1 + ".md")
        self.f.write_text("---\nid: " + K1 + "\nstatus: accepted\ndate: 2025-01-01\n"
                          "decision-makers: Owner\narea: Work\nscope: Demo only\nrule:\n"
                          "  - Keep blue.\n  - Keep green.\n---\n\n# Palette\n\n"
                          "## Context and Problem Statement\n\nA readable poster.\n\nNo quote on record.\n")
        self.a, self.b = (self.base / ("rollout-date-" + k + ".jsonl") for k in (r.A, r.B))
        for ident, path in [(r.A, self.a), (r.B, self.b)]:
            r.append(path, {"id": ident}, "session_meta")
        self.cli("build")
        self.old = self.f.read_bytes()
        self.request = dict(baseline=t.record_map(self.root), include=[K1])
        r.user(self.a, "msg_user")
        act(self.a, "register1", "bind", root=str(self.root), grant="msg_user")
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            self.cli("bind", "--session", str(self.a), "--grant", "msg_user",
                     "--project", r.PROJECT, "--event", "register1")
        self.plan = self.cli("inherit-plan", data=self.request)["plan"]

    def vote(self, name="inherit-01", path=None, ok=True, **kw):
        act(path or self.a, name, **(kw or dict(inherit=self.plan)))
        return self.cli("decide", "--event", name, ok=ok)

    def change(self, name, n, verdict, old="inherit-01", **kw):
        return self.vote(name, authority={f"{K1}#{n}": dict(previous=old, verdict=verdict)}, **kw)

    def units(self):
        return self.cli("inheritance")["rules"][K1]

    def test_no_implicit_authority_and_idempotent_replay(self):
        self.assertEqual(self.cli("inheritance")["rules"], {})
        self.vote()
        self.assertEqual(self.cli("trail")["rulings"], {})
        self.assertTrue(self.cli("decide", "--event", "inherit-01")["already_applied"])
        self.assertEqual(self.f.read_bytes(), self.old)
        self.assertEqual([x["authority"] for x in self.units()], ["inherited"]*2)
        self.assertIn("existing scope", self.page.read_text())
        self.assertIn("Inherited: [", self.page.read_text())
        self.cli("check")

    def test_altered_or_incomplete_reference(self):
        for bad in ({}, {self.f.relative_to(self.root).as_posix(): "a"*64}):
            self.cli("inherit-plan", data=dict(self.request, baseline=bad), ok=False)
        for ids in ([], [K1, K1], [K2], [K1, K2]):
            self.cli("inherit-plan", data=dict(self.request, include=ids), ok=False)
        self.vote(inherit="a"*64, ok=False)
        self.assertEqual(self.cli("inheritance")["rules"], {})

    def test_neither_expand_nor_mix(self):
        self.vote(inherit=self.plan, direct={K2: {"item": r.item(K2), "verdict": "session"}}, ok=False)
        self.assertEqual(self.cli("inheritance")["rules"], {})
        self.vote("new-start")
        self.vote("again-001", ok=False)
        self.cli("inherit-plan", data=self.request, ok=False)

    def test_partial_authority_and_explicit_correction(self):
        self.vote()
        self.change("attest-01", 1, "operator")
        self.assertIn("#1 · Operator decision", self.page.read_text())
        self.assertIn("original unavailable", self.page.read_text())
        self.assertIn("#2 · Inherited", self.page.read_text())
        self.change("correct-01", 1, "session", old="attest-01")
        self.assertEqual([x["authority"] for x in self.units()], ["session", "inherited"])
        self.change("correct-02", 1, "inherited", old="correct-01")
        self.assertEqual(len(self.cli("inheritance")["changes"]), 4)
        self.assertEqual(self.f.read_bytes(), self.old)
        self.cli("check")

    def test_atomicity_and_no_free_text(self):
        self.vote()
        self.vote("fail-test", authority={K1+"#1": dict(previous="inherit-01", verdict="session"),
                   K1+"#2": dict(previous="wrong-version", verdict="operator")}, ok=False)
        self.vote("bad-text", authority={K1+"#1": dict(previous="inherit-01", verdict="session", rule="Other.")}, ok=False)
        for n in ("01", 0, 3):
            self.change("bad-num-"+str(n), n, "hold", ok=False)
        self.assertEqual([x["authority"] for x in self.units()], ["inherited"]*2)

    def test_suspension_separate_from_authority(self):
        self.vote()
        self.change("hold-blue", 1, "hold")
        self.assertNotIn("Keep blue", self.page.read_text())
        self.assertIn("Keep green", self.page.read_text())
        self.change("stop-green", 2, "retire")
        self.assertNotIn("Palette", self.page.read_text())
        self.change("take-blue", 1, "session", old="hold-blue")
        self.assertNotIn("Keep blue", self.page.read_text())
        self.change("old-blue1", 1, "restore", old="hold-blue", ok=False)
        self.change("now-blue1", 1, "restore", old="take-blue")
        self.change("now-green", 2, "restore", old="stop-green", ok=False)
        self.assertIn("Keep blue", self.page.read_text())
        self.assertNotIn("Keep green", self.page.read_text())
        self.cli("check")

    def test_rebinding_and_handoff(self):
        self.vote()
        self.transition()
        self.change("wrong-001", 1, "session", ok=False)
        self.change("right-001", 1, "session", path=self.b)
        self.assertEqual(self.cli("handoff")["inheritance"][K1], self.units())

    def test_old_plan_cannot_cross_handover(self):
        self.transition()
        self.vote(path=self.b, ok=False)

    def test_original_and_cached_authority_are_checked(self):
        self.vote()
        self.f.write_bytes(self.old+b"extra\n")
        self.cli("check", ok=False)
        self.f.write_bytes(self.old)
        b = t.book_for(self.root, t.load_config(self.root))
        b["inheritance"][K1][0]["verdict"] = "operator"
        t.store_book(self.root, b)
        self.cli("handoff", ok=False)

    def test_interrupted_projection(self):
        with patch.object(t, "unpublish", side_effect=OSError("interrupted")):
            self.vote(ok=False)
        self.assertTrue(self.cli("handoff")["pending"])
        self.cli("build")
        self.page.unlink()
        self.cli("build")
        self.assertEqual(len(self.cli("inheritance")["changes"]), 1)
        self.assertIn("Inherited: [", self.page.read_text())
        self.cli("check")
