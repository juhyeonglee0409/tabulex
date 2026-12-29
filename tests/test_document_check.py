"""Offline separation of a public document set, private receipts and source replay."""
from contextlib import redirect_stderr
from io import StringIO
import json
import shutil
import sys
import unittest
from unittest.mock import patch

import test_history_basis as hist
import test_inheritance as inherited
import test_private_view as names
import test_review as r

t = r.t


class Documents(unittest.TestCase):
    cli, direct, vote = r.Review.cli, r.Review.direct, inherited.Inheritance.vote
    change, units = inherited.Inheritance.change, inherited.Inheritance.units
    setUp, plan_for = hist.HistoryBasis.setUp, hist.HistoryBasis.plan_for

    def docs(self, ok=True):
        return self.cli("check", "--documents", ok=ok)

    def copy_project(self):
        self.root = shutil.copytree(self.root, self.base / "reader")
        self.d = self.root / t.FOLDER
        self.page = self.d / "CURRENT.md"
        self.f = self.d / (r.K1 + ".md")

    def test_clone_has_no_authority_and_cannot_rewrite(self):
        self.copy_project()
        self.assertIn("DOCUMENTS ONLY", self.docs())
        self.assertIn("Authority NOT checked", self.docs())
        self.assertIn("Original events NOT checked", self.docs())
        for args in [("check",), ("check", "--authority"), ("build",), ("handoff",),
                     ("decide", "--event", "inherit-01"), ("trail", "--event", "inherit-01")]:
            self.cli(*args, ok=False)
        self.assertFalse(t.private_folder(self.root).exists())
        self.assertFalse(self.cli("inventory")["verified"])

    def test_no_private_probe_or_lock(self):
        with patch.object(t, "private_folder", side_effect=AssertionError), \
             patch.object(t, "book_for", side_effect=AssertionError), \
             patch.object(t, "identify", side_effect=AssertionError), \
             patch.object(t, "trust_entry", side_effect=AssertionError):
            self.docs()

    def test_document_check_is_read_only(self):
        def inventory():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.base.rglob("*") if p.is_file()}
        before = inventory()
        self.docs()
        self.assertEqual(before, inventory())

    def test_ledger_without_original_is_not_original_verification(self):
        self.a.rename(self.base / "offline")
        text = self.cli("check", "--authority")
        self.assertIn("LOCAL LEDGER", text)
        self.assertIn("Original events NOT checked", text)
        self.cli("trail", "--event", "inherit-01", ok=False)
        self.docs()

    def test_partial_evidence_holds_and_restoration(self):
        self.vote("basis-001", basis=self.plan_for())
        self.assertIn("approval unconfirmed", self.page.read_text())
        self.docs()
        self.change("hold-blue", 1, "hold")
        self.docs()
        self.assertNotIn("Keep blue.", self.page.read_text())
        self.assertIn("Keep green.", self.page.read_text())
        self.assertNotIn("decisions in force", self.docs())
        self.change("restore-blue", 1, "restore", old="hold-blue")
        self.assertIn("Keep blue.", self.page.read_text())
        self.docs()
        self.cli("check", "--authority")

    def test_inactive_records_are_in_the_public_comparison(self):
        self.direct(key=r.K2)
        self.vote("put-away", hold={r.K2: "standalone"})
        self.docs()
        path = self.root / t.INACTIVE / (r.K2 + ".md")
        path.write_bytes(path.read_bytes() + b"\n")
        self.docs(ok=False)
        self.cli("check", "--authority", ok=False)

    def test_compact_basis_does_not_export_private_marks(self):
        with patch.object(t, "PAGE_LIMIT", 120):
            self.vote("compact-1", basis=self.plan_for())
            self.docs()
            self.assertNotIn("relayed", self.page.read_text())
            raw = (self.root / t.VIEW).read_text()
            for fragment in ("relayed", "private", r.A, r.K1, "a" * 64, str(self.base)):
                self.assertNotIn(fragment, raw)
            data = json.loads(raw)
            self.assertEqual(set(data), {"format", "config", "pages", "records"})
            self.assertEqual(data["format"], 1)
            for name in ("config", "records", "pages"):
                self.assertRegex(data[name], "^[a-f0-9]{64}$")

    def test_missing_damaged_or_duplicate_index_never_passes_here(self):
        p = self.root / t.VIEW
        original = p.read_bytes()
        p.unlink()
        self.docs(ok=False)
        self.cli("check", ok=False)
        for data in (b"{}", b"{", b'{"format":1,' + original[1:], b"\xff"):
            p.write_bytes(data)
            self.docs(ok=False)
            self.cli("check", "--authority", ok=False)
        self.cli("build")
        self.assertEqual(original, p.read_bytes())
        self.docs()

    def test_broken_or_changed_public_set(self):
        for path in (self.f, self.page, self.d / "config.yml"):
            raw = path.read_bytes()
            path.write_bytes(raw + b"\n")
            self.docs(ok=False)
            path.write_bytes(raw)
        self.f.write_text(self.f.read_text().replace("Keep blue.", "Keep orange."))
        self.docs(ok=False)
        self.cli("check", ok=False)

    def test_recomputed_public_values_cannot_establish_a_ruling(self):
        self.page.write_text(self.page.read_text().replace("Keep blue.", "Keep orange."))
        self.f.write_text(self.f.read_text().replace("Keep blue.", "Keep orange."))
        # Even a self-consistent alternative is only a document set.
        index = t.document_view(t.digest((self.d / "config.yml").read_bytes()), t.record_map(self.root),
                                {t.FOLDER + "/CURRENT.md": self.page.read_bytes()})
        (self.root / t.VIEW).write_bytes(index)
        self.assertIn("Authority NOT checked", self.docs())
        self.cli("check", "--authority", ok=False)
        self.cli("handoff", ok=False)

    def test_link_to_nonshared_file_is_not_read(self):
        p = self.root / t.VIEW
        p.unlink()
        p.symlink_to(self.a)
        text = self.docs(ok=False)
        self.assertNotIn(str(self.base), text)
        self.assertNotIn(r.A, text)
        p.unlink()
        cfg = self.d / "config.yml"
        cfg.write_text(cfg.read_text() + "guides: [../" + self.a.name + "]\n")
        self.assertNotIn(r.A, self.docs(ok=False))

    def test_old_snapshot_check_then_explicit_rebuild(self):
        # Mimic the layout saved by the last pilot. The hidden records do not change.
        config = t.load_config(self.root)
        book = t.book_for(self.root, config)
        before = self.cli("trail")
        del book["document_index"], book["pages"][t.VIEW]
        t.store_book(self.root, book)
        path = self.root / t.VIEW
        path.unlink()
        self.cli("check", "--authority")
        self.docs(ok=False)
        self.assertFalse(path.exists())
        self.cli("build")
        self.docs()
        self.cli("check", "--authority")
        self.assertEqual(before, self.cli("trail"))

    def test_resume_only_after_a_complete_projection(self):
        with patch.object(t, "unpublish", side_effect=OSError("interrupted")):
            self.vote("basis-001", basis=self.plan_for(), ok=False)
        self.cli("check", "--authority", ok=False)
        self.cli("build")
        self.cli("check", "--authority")
        self.docs()
        self.assertFalse(self.cli("handoff")["pending"])

    def test_no_abbreviated_downgrade_and_no_writes(self):
        for args in [("check", "--doc"), ("check", "--auth"), ("check", "--documents", "--authority"),
                     ("build", "--documents"), ("handoff", "--authority"), ("check", "--documents", "--private"),
                     ("check", "--documents", "--event", "inherit-01"), ("check", "--documents", "--exact")]:
            with self.subTest(args=args), patch.object(sys, "argv", ["tool", *args]), \
                 redirect_stderr(StringIO()), self.assertRaises(SystemExit) as gone:
                t.main()
            self.assertEqual(gone.exception.code, 2)


class ProjectionNames(unittest.TestCase):
    cli, vote, change = names.PrivateView.cli, names.PrivateView.vote, names.PrivateView.change
    refresh, ref, transition = names.PrivateView.refresh, names.PrivateView.ref, names.PrivateView.transition
    setUp, entry = names.PrivateView.setUp, names.PrivateView.entry
    set_roles, fixture = names.PrivateView.set_roles, names.PrivateView.fixture

    def test_private_findings_need_no_new_public_bytes(self):
        index = self.root / t.VIEW
        before = index.read_bytes()
        self.fixture(reverse=True)
        self.assertEqual(before, index.read_bytes())
        output = self.cli("check", "--documents") + index.read_text()
        for name in ("private blue", "private solo", "secret exception", str(self.base), r.A):
            self.assertNotIn(name, output)
        self.cli("check", "--authority")


class NewBinding(unittest.TestCase):
    setUp, cli, direct = r.Review.setUp, r.Review.cli, r.Review.direct

    def test_reserved_index_does_not_overwrite_a_user_file(self):
        p = self.root / t.VIEW
        p.write_text("Unrelated content")
        r.act(self.a, "save-item", direct={r.K1: dict(item=r.item(r.K1), verdict="operator")})
        self.cli("decide", "--event", "save-item", ok=False)
        self.assertEqual(p.read_text(), "Unrelated content")
        self.assertEqual(self.cli("trail")["rulings"], {})

    def test_bound_but_no_votes_rebuilds_ordinary_layout(self):
        self.assertFalse((self.root / t.VIEW).exists())
        self.cli("check", "--documents")
        self.page.write_text("Unrelated content")
        self.cli("check", "--documents", ok=False)

    def test_claiming_a_quote_exception_requires_exact_generated_form(self):
        self.direct(who="operator")
        cfg, docs = t.load(self.root, t.Report())
        d = docs[r.K1]
        self.assertTrue(t.projected_record(d, cfg))
        d.body += "\nMore text\n"
        self.assertFalse(t.projected_record(d, cfg))
