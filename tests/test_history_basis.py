"""Historical notes on the fictional palette do not vote on today's rules."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import test_inheritance as old
from test_review import K1, t


class HistoryBasis(unittest.TestCase):
    cli, vote = old.Inheritance.cli, old.Inheritance.vote
    change, units = old.Inheritance.change, old.Inheritance.units
    transition = old.Inheritance.transition

    def setUp(self):
        old.Inheritance.setUp(self)
        self.vote()
        self.initial = self.units()
        self.a1, self.a2 = [u["unit"] for u in self.initial]
        self.findings = {u["unit"]: dict(finding=f, sha256=u["sha256"], audit_sha256="a" * 64)
                         for u, f in zip(self.initial, ("relayed", "partial"))}

    def plan_for(self, entries=None):
        result = self.cli("basis-plan", data=self.findings if entries is None else entries)
        self.assertEqual(result["authority_changes"], 0)
        return result["plan"]

    def test_comparison_changes_no_rule(self):
        before = self.page.read_bytes()
        plan = self.plan_for(dict(reversed(list(self.findings.items()))))
        self.assertEqual(self.page.read_bytes(), before)
        self.assertEqual(self.units(), self.initial)
        self.assertEqual(self.vote("compare-01", basis=plan)["authority_changes"], 0)
        self.assertTrue(self.cli("decide", "--event", "compare-01")["already_applied"])
        rows = self.cli("handoff")["inheritance"][K1]
        self.assertEqual(rows, self.units())
        self.assertEqual([x.pop("history_basis")["approval_evidence"] for x in rows], ["unconfirmed", "partial"])
        self.assertEqual(rows, self.initial)
        self.assertEqual(self.old, self.f.read_bytes())
        self.assertIn("#1 relayed, approval unconfirmed / #2 partial", self.page.read_text())
        self.assertNotIn("a" * 64, self.page.read_text())
        self.cli("check")

    def test_no_free_text_or_invented_rule(self):
        for payload in [{}, {K1: self.findings[self.a1]}, {K1+"#3": self.findings[self.a1]}]:
            self.cli("basis-plan", data=payload, ok=False)
        for args in [dict(sha256=self.initial[1]["sha256"]), dict(finding="operator"),
                     dict(audit_sha256="bad"), dict(finding="hold"), dict(private_name="hidden")]:
            self.cli("basis-plan", data={self.a1: dict(self.findings[self.a1], **args)}, ok=False)
        self.assertEqual(self.initial, self.units())

    def test_unconfirmed_active_explicit_hold_and_restore(self):
        self.vote("compare-01", basis=self.plan_for())
        self.assertIn("Keep blue.", self.page.read_text())
        self.change("hold-blue", 1, "hold")
        self.assertEqual(self.units()[0]["state"], "held")
        self.assertNotIn("Keep blue.", self.page.read_text())
        self.assertNotIn("relayed", self.page.read_text())
        self.assertIn("#2 partial", self.page.read_text())
        self.change("restore-blue", 1, "restore", old="hold-blue")
        self.assertIn("Keep blue.", self.page.read_text())
        self.assertIn("#1 relayed", self.page.read_text())
        self.assertEqual(self.units()[0]["history_basis"]["approval_evidence"], "unconfirmed")
        self.cli("check")

    def test_review_never_combines_with_vote_or_stale_plan(self):
        plan = self.plan_for()
        self.vote("mix-roles", basis=plan, roles=plan, ok=False)
        self.vote("mix-change", basis=plan, authority={self.a1:dict(verdict="operator", previous="inherit-01")}, ok=False)
        self.vote("compare-01", basis=plan)
        self.vote("dup-event", basis=plan, ok=False)
        other = deepcopy(self.findings)
        other[self.a1]["finding"] = "documented"
        self.vote("compare-02", basis=self.plan_for(other))
        self.assertEqual(self.units()[0]["history_basis"]["finding"], "documented")
        self.assertEqual(self.units()[0]["authority"], "inherited")

    def test_new_authority_takes_precedence_over_old_text(self):
        self.vote("compare-01", basis=self.plan_for())
        plan = self.plan_for()
        self.change("approve-blue", 1, "operator")
        self.vote("stale-note", basis=plan, ok=False)
        self.assertIn("Operator decision", self.page.read_text())
        self.assertNotIn("relayed", self.page.read_text())
        self.assertEqual(self.units()[0]["history_basis"]["approval_evidence"], "unconfirmed")
        self.cli("basis-plan", data=self.findings, ok=False)

    def test_handover_keeps_findings_and_invalidates_pending_plan(self):
        self.vote("compare-01", basis=self.plan_for())
        plan = self.plan_for()
        self.transition()
        self.vote("other-turn", path=self.b, basis=plan, ok=False)
        self.assertEqual(self.cli("handoff")["inheritance"][K1], self.units())

    def test_cache_and_plan_edits_are_detected(self):
        plan = self.plan_for()
        self.vote("compare-01", basis=plan)
        clean = t.book_for(self.root, t.load_config(self.root))
        for edit in ("basis", "basis_plans"):
            b = deepcopy(clean)
            changed = b["basis"] if edit == "basis" else b["basis_plans"][plan]["entries"]
            changed[self.a1]["finding"] = "matched"
            t.store_book(self.root, b)
            self.cli("handoff", ok=False)
        t.store_book(self.root, clean)
        self.cli("check")

    def test_interrupted_review(self):
        plan = self.plan_for()
        with patch.object(t, "unpublish", side_effect=OSError("interrupted")):
            self.vote("compare-01", basis=plan, ok=False)
        self.assertTrue(self.cli("handoff")["pending"])
        self.cli("build")
        self.assertFalse(self.cli("handoff")["pending"])
        self.assertEqual(self.units()[1]["history_basis"]["approval_evidence"], "partial")
        self.cli("check")

    def test_long_pages_keep_rules_and_point_to_the_handoff(self):
        with patch.object(t, "PAGE_LIMIT", 120):
            self.vote("compact-01", basis=self.plan_for())
            text = self.page.read_text()
            self.assertIn("See handoff", text)
            self.assertIn("Keep blue.", text)
            self.assertIn("Keep green.", text)
            self.assertNotIn("relayed", text)
            self.assertEqual(self.cli("handoff")["inheritance"][K1][0]["history_basis"]["finding"], "relayed")
            self.cli("check")
