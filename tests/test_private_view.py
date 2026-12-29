"""Private and shared projections of the same fictional, immutable receipts."""
import json
import sys
import unittest
import io
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch
import test_handoff as h

t, ONE, TWO = h.t, h.ONE, h.TWO


class PrivateView(unittest.TestCase):
    setUp, cli, vote, change = h.Handoff.setUp, h.Handoff.cli, h.Handoff.vote, h.Handoff.change
    refresh, ref, transition = h.Handoff.refresh, h.Handoff.ref, h.Handoff.transition
    entry, set_roles = h.Handoff.entry, h.Handoff.set_roles

    def fixture(self, reverse=False):
        pair = [self.entry("private blue", [0, 4], "bundle"), self.entry("secret exception", reach="exception")]
        self.set_roles({ONE: pair[::-1] if reverse else pair, TWO: [self.entry("private solo")]},
                       "reverse1" if reverse else "normal01")

    def view(self):
        return self.cli("handoff", "--private")

    def test_auto_pairing_and_one_item_kept(self):
        self.fixture()
        before = self.cli("handoff")
        local = self.view()
        self.assertEqual(local["visibility"], "private")
        self.assertEqual(local["roles"][TWO], before["roles"][TWO])
        self.assertNotIn("private solo", str(local))
        self.assertNotIn("secret exception", str(before))
        self.assertEqual(self.cli("handoff"), before)
        for row in local["roles"][ONE]["findings"]:
            expected = "private blue" if row["reach"] == "bundle" else "secret exception"
            self.assertEqual(row["part"], expected)
            safe = self.cli("roles", "--part", row["ref"])
            self.assertEqual(safe["finding"], {k:v for k,v in row.items() if k != "part"})
            self.assertNotIn(expected, str(safe))
            self.assertNotIn("part", safe["finding"])
        for secret in (str(self.base), ".jsonl", "Yes to the earlier idea.", "Keep blue."):
            self.assertNotIn(secret, str(local))

    def test_link_does_not_follow_delivery_order(self):
        self.fixture()
        v = self.cli("handoff")["roles"]
        b = t.book_for(self.root, t.load_config(self.root))
        v[ONE]["findings"].reverse()
        t.join_private_parts(b, v)
        self.assertEqual(v[ONE]["findings"], self.view()["roles"][ONE]["findings"][::-1])
        v[ONE]["findings"][0]["ref"] = v[ONE]["findings"][1]["ref"]
        with self.assertRaises(ValueError):
            t.join_private_parts(b, v)

    def test_plan_replacement_changes_refs_and_invalidates_old_lookup(self):
        self.fixture()
        f = self.view()["roles"][ONE]["findings"]
        self.fixture(reverse=True)
        new = self.view()["roles"][ONE]["findings"]
        for data in (f, new):
            self.assertEqual({x["part"]:x["reach"] for x in data},
                             {"private blue":"bundle", "secret exception":"exception"})
        for data in f:
            self.cli("roles", "--part", data["ref"], ok=False)
        self.assertEqual([x["part"] for x in new], [x["part"] for x in f][::-1])

    def test_compatibility_and_no_write_on_read(self):
        self.fixture()
        book = t.private_folder(self.root) / "book.json"
        before = book.read_bytes()
        v = self.cli("roles")
        names = v[ONE]["parts"]
        self.assertEqual([x["part"] for x in v[ONE]["findings"]], names)
        self.assertEqual([x["ref"] for x in v[ONE]["findings"]], v[ONE]["refs"])
        self.assertNotIn("part", v[TWO]["findings"][0])
        self.assertNotIn("part", self.cli("roles", "--event", "normal01")["plan"]["findings"][ONE][0])
        self.assertEqual(book.read_bytes(), before)

    def test_no_fallback_if_private_directory_or_file_is_open(self):
        self.fixture()
        folder = t.private_folder(self.root)
        for path in (folder, folder/"book.json"):
            mode = path.stat().st_mode & 0o777
            try:
                path.chmod(mode | 0o040)
                error = self.cli("handoff","--private",ok=False)
                self.assertNotIn("secret exception",error)
                self.assertNotIn(str(self.base),error)
                self.assertNotIn("secret exception",str(self.cli("handoff")))
            finally:
                path.chmod(mode)
        with patch.object(t.os,"geteuid",return_value=-1):
            self.cli("handoff","--private",ok=False)

    def test_switch_is_explicit(self):
        self.fixture()
        for command in (["handoff","--priv"], ["roles","--private"], ["check","--private"]):
            output = io.StringIO()
            with patch.object(sys,"argv",["tool",*command,"--root",str(self.root)]), \
                    redirect_stdout(output),redirect_stderr(output), self.assertRaises(SystemExit):
                t.main()
            self.assertNotIn("secret exception",output.getvalue())

    def test_hold_and_restore_preserve_associations_and_handover(self):
        self.fixture()
        before = self.view()["roles"][ONE]
        self.change("holdhere",1,"hold")
        during = self.view()["roles"][ONE]
        self.assertEqual(during["state"], "held")
        self.assertTrue(all(f["rule_excerpt"] is None for f in during["findings"]))
        self.assertEqual([x["part"] for x in before["findings"]],[x["part"] for x in during["findings"]])
        self.change("resuming",1,"restore",old="holdhere")
        self.transition()
        after = self.view()["roles"][ONE]
        self.assertEqual(before["findings"],after["findings"])
        self.assertEqual(after["state"],"active")
        self.assertFalse(after["head_unchanged"])

    def test_preview_is_excluded_and_private_failure_is_clean(self):
        self.fixture()
        previous = self.view()
        self.cli("roles-plan",data={ONE:[self.entry("unreviewed"),self.entry("discard")]})
        self.assertEqual(previous,self.view())
        with patch.object(t,"role_context",side_effect=OSError("private blue " + str(self.base))):
            for args in (("handoff",),("handoff","--private"),("roles","--part","0"*64)):
                error = self.cli(*args,ok=False)
                self.assertNotIn(str(self.base),error)
                self.assertNotIn("private blue",error)

    def test_missing_transcript_changes_no_display_authority(self):
        self.fixture()
        prior=self.view()
        self.src.rename(self.base/"gone.jsonl")
        self.assertEqual(self.view(),prior)
        for f in prior["roles"][ONE]["findings"]:
            detail=self.cli("roles","--part",f["ref"])
            self.assertEqual(detail["source_status"],"unavailable-or-changed")
            self.assertNotIn(f["part"],json.dumps(detail))


if __name__ == "__main__":
    unittest.main()
