"""Offline transfers between disposable checkouts. Only invented sessions are used."""
import json
import os
import shutil
import stat
import unittest
from pathlib import Path
from unittest.mock import patch

import test_review as r
import test_transcript as evidence
import test_private_view as names
import test_history_basis as basis

t = r.t


class TransferMixin:
    cli, direct, queue, transition = r.Review.cli, r.Review.direct, r.Review.queue, r.Review.transition

    def backup(self, name="snapshot", ok=True):
        self.archive = self.base / name
        return self.cli("backup", "--file", str(self.archive), ok=ok)

    def copy(self, name="next"):
        self.original = self.root
        self.root = shutil.copytree(self.original, self.base / name)
        self.d = self.root / t.FOLDER
        self.page = self.d / "CURRENT.md"
        self.book = t.private_folder(self.root) / "book.json"

    def restore(self, *flags, ok=True):
        return self.cli("restore", "--file", str(self.archive), *flags, ok=ok)

    def move(self, name="next"):
        s = self.backup(name + ".private")
        self.copy(name)
        self.original.rename(self.base / (name + "-unmounted"))
        return self.restore("--sha256", s["sha256"])

    def ticket(self, mark, event="resume01", log=None, **changes):
        r.act(log or self.a, event, "resume", **dict(dict(ticket=mark["ticket"], root=str(self.root)), **changes))

    def resume(self, event="resume01", actor=r.A, path=None, ok=True):
        extra = ["--session", str(path)] if path else []
        with patch.dict(os.environ, CODEX_THREAD_ID=actor):
            return self.cli("resume", "--event", event, *extra, ok=ok)

    def alter_archive(self, mutate):
        value = json.loads(self.archive.read_bytes())
        mutate(value["payload"]["book"])
        value["checksum"] = t.fingerprint(value["payload"])
        self.archive.write_text(t.canonical(value))

    @staticmethod
    def files(root):
        return {k.relative_to(root): k.read_bytes() for k in root.rglob("*") if k.is_file()}


class Transfer(TransferMixin, unittest.TestCase):
    setUp = r.Review.setUp

    def test_dry_run_private_permissions_and_no_transcript(self):
        self.direct()
        r.user(self.a, "unrelated-private-line")
        before = self.files(self.root)
        ledger = self.files(t.private_folder(self.root))
        result = self.backup()
        self.assertEqual(stat.S_IMODE(self.archive.stat().st_mode), 0o600)
        self.assertEqual(result["sha256"], t.digest(self.archive.read_bytes()))
        self.assertNotIn(b"unrelated-private-line", self.archive.read_bytes())
        self.assertNotIn(str(self.base), str(result))
        self.assertTrue(result["private_plaintext"])
        self.assertEqual(self.files(t.private_folder(self.root)), ledger)
        self.copy()
        self.restore("--sha256", "0" * 64, ok=False)
        self.assertTrue(self.restore("--dry-run", "--sha256", result["sha256"])["pinned"])
        self.assertFalse(self.book.parent.exists())
        mark = self.restore()
        self.assertFalse(mark["writable"])
        self.assertEqual(self.files(self.root), before)
        self.assertEqual(stat.S_IMODE(self.book.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.book.stat().st_mode), 0o600)
        self.assertIn("READ-ONLY RESTORE", self.cli("check", "--authority"))
        self.assertTrue(self.cli("handoff")["restored_read_only"])
        self.assertFalse(self.cli("handoff")["available"])

    def test_invalid_private_config_cannot_leak_to_recovery_output(self):
        self.backup()
        self.copy()
        cfg = self.root / t.FOLDER / "config.yml"
        cfg.write_text("private-sample-value: [", encoding="utf-8")
        for cmd in (("restore", "--file", str(self.archive)), ("recovery-status",)):
            text = self.cli(*cmd, ok=False)
            self.assertIn("BLOCK", text)
            self.assertNotIn("private-sample-value", text)
            self.assertNotIn(str(self.root), text)
        self.assertFalse(self.book.parent.exists())

    def test_no_overwrite_or_export_under_git(self):
        self.backup()
        previous = self.archive.read_bytes()
        self.backup(ok=False)
        self.assertEqual(previous, self.archive.read_bytes())
        self.restore(ok=False)
        target = self.root / "do-not-write"
        self.cli("backup", "--file", str(target), ok=False)
        self.assertFalse(target.exists())
        another = self.base / "another"
        (another / ".git").mkdir(parents=True)
        self.cli("backup", "--file", str(another / "inside"), ok=False)
        self.assertEqual(len(list(another.iterdir())), 1)
        self.copy()
        self.restore()
        first = self.book.read_bytes()
        self.restore(ok=False)
        self.assertEqual(self.book.read_bytes(), first)

    def test_symlink_and_public_permissions_refused(self):
        self.backup()
        self.copy()
        alias = self.base / "alias"
        alias.symlink_to(self.archive)
        self.cli("restore", "--file", str(alias), ok=False)
        self.archive.chmod(0o644)
        self.restore(ok=False)
        self.archive.chmod(0o600)
        self.book.parent.mkdir(mode=0o700)
        self.book.symlink_to(self.base / "missing")
        self.restore(ok=False)
        self.assertFalse((self.base / "missing").exists())

    def test_truncated_duplicate_and_modified_payloads(self):
        self.direct()
        self.backup()
        raw = self.archive.read_bytes()
        self.copy()
        for broken in (raw[:-20], raw.replace(b"blue", b"pink"), b'{"checksum":0,' + raw[1:], b"\xff"):
            self.archive.write_bytes(broken)
            text = self.restore(ok=False)
            self.assertNotIn(str(self.base), text)
            self.assertNotIn("pink", text)
            self.assertFalse(self.book.exists())
        self.archive.write_bytes(raw)
        self.restore()

    def test_replay_blocks_a_relabelled_verdict_even_with_new_checksum(self):
        self.direct()
        self.backup()
        self.copy()
        self.alter_archive(lambda b: b["rows"][r.K1].update(verdict="operator"))
        self.restore(ok=False)
        self.assertFalse(self.book.exists())

    def test_wrong_checkout_or_document_drift_no_install(self):
        self.direct()
        self.backup()
        self.copy()
        for p in (self.page, self.d / "config.yml", self.d / (r.K1 + ".md"), self.root / t.VIEW):
            raw = p.read_bytes()
            p.write_bytes(raw + b"\n")
            self.restore(ok=False)
            self.assertFalse(self.book.exists())
            p.write_bytes(raw)
        p = self.d / "config.yml"
        p.write_bytes(p.read_bytes().replace(r.PROJECT.encode(), b"other-project"))
        self.restore(ok=False)
        self.assertFalse(self.book.exists())

    def test_no_write_after_install_or_implicit_rebind(self):
        self.direct()
        self.move()
        before = self.files(self.base)
        for command in ("build", "bind", "handover", "decide", "inbox", "collect", "basis-plan", "roles-plan",
                        "inherit-plan", "capture"):
            self.cli(command, ok=False)
        self.backup("detached", ok=False)
        self.assertEqual(self.files(self.base), before)
        self.assertEqual(self.cli("trail")["rulings"][r.K1]["verdict"], "session")

    def test_same_path_lost_book_preserves_writes(self):
        self.direct()
        expected = self.cli("trail")
        self.backup()
        folder = t.private_folder(self.root)
        (folder / "book.json").rename(self.base / "removed")
        before = self.files(folder)
        self.restore()
        self.assertEqual(self.cli("trail"), expected)
        self.assertTrue(all((folder / k).read_bytes() == data for k, data in before.items()))

    def test_interruption_prevents_partial_backup(self):
        self.direct()
        r.act(self.a, "hold-item", hold={r.K1: "standalone"})
        with patch.object(t, "unpublish", side_effect=OSError("stop")):
            self.cli("decide", "--event", "hold-item", ok=False)
        self.backup(ok=False)
        self.assertFalse(self.archive.exists())
        self.cli("build")
        self.backup()
        self.copy()
        self.restore()
        self.assertEqual(self.cli("handoff")["held"][0]["id"], r.K1)

    def test_interrupted_install_has_no_half_book_and_can_retry(self):
        self.backup()
        self.copy()
        with patch.object(t.os, "link", side_effect=OSError("stop")):
            self.restore(ok=False)
        self.assertFalse(self.book.exists())
        self.assertEqual(list(self.book.parent.iterdir()), [])
        self.restore()
        self.cli("check", "--authority")

    def test_install_cannot_replace_a_concurrent_writer(self):
        self.backup()
        self.copy()
        link = os.link
        def race(src, dest):
            Path(dest).write_bytes(b"concurrent")
            link(src, dest)
        with patch.object(t.os, "link", race):
            self.restore(ok=False)
        self.assertEqual(self.book.read_bytes(), b"concurrent")

    def test_restore_without_logs_preserves_recorded_rulings(self):
        self.direct()
        previous = self.cli("trail")
        self.a.rename(self.base / "lost")
        self.assertFalse(self.backup()["current_prefix_saved"])
        self.copy()
        self.restore()
        self.assertEqual(previous, self.cli("trail"))
        self.assertEqual(self.cli("recovery-status")["sources"]["missing"], 1)
        self.cli("trail", "--event", "standalone", ok=False)
        self.cli("check", "--authority")
        self.resume(ok=False)

    def test_original_still_active_blocks_resume(self):
        self.direct()
        self.backup()
        self.copy()
        mark = self.restore()
        self.ticket(mark)
        self.resume(ok=False)
        self.assertTrue(self.cli("recovery-status")["read_only"])
        self.original.rename(self.base / "offline")
        self.resume()

    def test_reject_outdated_backup_after_new_private_draft(self):
        self.backup()
        self.queue(r.item(r.K2))
        self.copy()
        self.original.rename(self.base / "offline")
        mark = self.restore()
        self.ticket(mark)
        self.assertIn("advanced", self.resume(ok=False))

    def test_resume_wrong_actor_ticket_path_or_mismatched_log(self):
        self.direct()
        mark = self.move()
        self.ticket(mark, "wrongloc", root=str(self.base))
        self.ticket(mark, "wrongkey", ticket="wrong")
        self.ticket(mark)
        raw = self.book.read_bytes()
        self.resume("wrongloc", ok=False)
        self.resume("wrongkey", ok=False)
        self.resume(actor=r.B, ok=False)
        self.resume(path=self.b, ok=False)
        self.a.write_bytes(self.a.read_bytes().replace(b"blue", b"pink"))
        self.resume(ok=False)
        self.assertEqual(self.book.read_bytes(), raw)
        self.assertEqual(self.cli("recovery-status")["sources"]["changed"], 1)

    def test_moved_log_same_thread_resume_then_real_handover(self):
        self.direct()
        old = self.cli("trail")
        mark = self.move()
        moved = self.base / "moved"
        moved.mkdir()
        new = self.a.rename(moved / self.a.name)
        self.cli("relink", "--session", str(new))
        self.assertTrue(self.cli("trail", "--event", "register1")["verified"])
        self.assertEqual(self.cli("trail"), old)
        self.ticket(mark, log=new)
        self.assertEqual(self.resume()["generation"], 2)
        self.a = new
        self.direct(r.K2, name="new-item")
        self.transition()
        self.direct(r.K3, name="third-one", path=self.b)
        self.cli("check", "--authority")
        self.assertEqual(self.cli("trail")["generation"], 3)
        self.assertEqual(self.cli("trail")["events"][2]["action"], "resume")
        self.assertTrue(self.cli("trail", "--event", "resume01")["verified"])
        self.assertEqual(self.cli("recovery-status")["sources"]["matched"], 2)

    def test_pending_items_held_but_old_vote_batch_expires(self):
        old = self.queue(r.item(r.K1))
        mark = self.move()
        self.assertEqual(self.cli("pending")["items"], [r.item(r.K1)])
        self.ticket(mark)
        self.resume()
        r.act(self.a, "stale-one", batch=old, votes={r.K1: "operator"})
        self.cli("decide", "--event", "stale-one", ok=False)
        fresh = self.cli("inbox")["batch"]
        self.assertNotEqual(old, fresh)
        r.act(self.a, "new-vote", batch=fresh, votes={r.K1: "session"})
        self.cli("decide", "--event", "new-vote")
        self.cli("check", "--authority")

    def test_repeated_transfer_keeps_original_binding_and_predecessors(self):
        self.direct()
        root = self.root
        first = self.move("second")
        self.ticket(first)
        self.resume()
        self.direct(r.K2, name="vote-two")
        second = self.move("third")
        self.ticket(second, "resume02")
        self.resume("resume02")
        self.cli("check", "--authority")
        book = json.loads(self.book.read_bytes())["book"]
        self.assertEqual(book["root"], str(root))
        self.assertEqual(book["history"][0]["action"]["root"], str(root))
        self.assertEqual(t.current_root(book), str(self.root))
        self.assertEqual(self.cli("recovery-status")["moves"], 2)
        self.assertEqual(self.cli("trail", "--event", "standalone")["generation"], 1)

    def test_cannot_skip_an_intervening_decision_marker(self):
        mark = self.move()
        r.act(self.a, "newer-one", direct={r.K1: dict(item=r.item(r.K1), verdict="operator")})
        self.ticket(mark)
        self.assertIn("another project ruling", self.resume(ok=False))


    def transfer(self, mark):
        self.ticket(mark, transfer_from=str(self.original))
        return ["resume", "--event", "resume01", "--transfer-from", str(self.original)]

    def test_explicit_transfer_disables_old_writer_without_changing_its_documents(self):
        self.direct()
        first = self.cli("trail")
        original_files = self.files(self.root)
        self.backup()
        self.copy()
        args = self.transfer(self.restore())
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            self.cli(*args[:-2], ok=False)
            self.cli(*args[:-1], str(self.root), ok=False)
            self.assertTrue(self.cli(*args)["prior_read_only"])
        self.direct(r.K2, name="second-one")
        self.cli("check", "--authority")
        self.root = self.original
        self.assertEqual(self.files(self.root), original_files)
        self.assertTrue(self.cli("recovery-status")["transferred_out"])
        self.assertFalse(self.cli("handoff")["available"])
        self.assertEqual(self.cli("trail"), first)
        for cmd in ("build", "decide", "capture", "handover", "inbox", "relink", "resume"):
            extra = {"resume": ["--event", "resume01"], "relink": ["--session", str(self.a)]}.get(cmd, [])
            self.cli(cmd, *extra, ok=False)
        with self.assertRaises(SystemExit):
            t.extend(self.root)
        self.assertEqual(self.files(self.root), original_files)

    def test_transfer_needs_explicit_source_in_the_ruling_too(self):
        self.backup()
        self.copy()
        self.ticket(self.restore())
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            self.cli("resume", "--event", "resume01", "--transfer-from", str(self.original), ok=False)
        self.assertTrue(self.cli("recovery-status")["read_only"])
        self.root = self.original
        self.assertFalse(self.cli("recovery-status")["read_only"])

    def test_crash_between_transfer_writes_retries_the_same_event(self):
        self.direct()
        self.backup()
        self.copy()
        args = self.transfer(self.restore())
        destination = self.root
        real = t.store_book
        def stop(root, b):
            if root == destination:
                raise OSError("interrupted")
            real(root, b)
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            with patch.object(t, "store_book", stop):
                self.cli(*args, ok=False)
            for p in (self.original, destination):
                self.root = p
                self.assertTrue(self.cli("recovery-status")["read_only"])
                self.cli("build", ok=False)
            self.assertTrue(self.cli(*args)["resumed"])
        self.assertEqual(self.cli("trail")["generation"], 2)
        self.assertEqual(len(self.cli("trail")["events"]), 3)
        self.cli("check", "--authority")

    def test_transfer_respects_new_private_work_and_wrong_roots(self):
        self.backup()
        self.queue(r.item(r.K2))
        self.copy()
        args = self.transfer(self.restore())
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            self.assertIn("advanced", self.cli(*args, ok=False))
        self.root = self.original
        self.assertEqual(len(self.cli("pending")["items"]), 1)
        self.assertFalse(self.cli("recovery-status")["read_only"])

    def test_another_checkout_cannot_reuse_the_first_move(self):
        self.backup()
        self.copy()
        base = self.original
        left = self.root
        first = self.restore()
        self.root = base
        self.copy("third")
        second = self.restore()
        right = self.root
        self.assertNotEqual(first["ticket"], second["ticket"])
        self.root = left
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            self.cli(*self.transfer(first))
            self.root = right
            self.resume(ok=False)
            self.ticket(second, event="resume02", transfer_from=str(base))
            self.cli("resume", "--event", "resume02", "--transfer-from", str(base), ok=False)
            self.assertTrue(self.cli("recovery-status")["read_only"])

    def test_nested_project_does_not_restore_secrets_under_an_outer_repo(self):
        self.backup()
        self.copy("inside/project")
        (self.root.parent / ".git").mkdir()
        self.restore(ok=False)
        self.assertFalse(self.book.parent.exists())

    def test_failed_same_destination_marker_can_be_corrected(self):
        mark = self.move()
        self.ticket(mark, "wrongkey", ticket="wrong")
        self.resume("wrongkey", ok=False)
        self.ticket(mark)
        self.resume()
        self.assertEqual(self.cli("trail")["generation"], 2)

    def test_binding_with_no_decisions_can_transfer_and_then_publish_a_first_local_page(self):
        mark = self.move()
        self.assertFalse((self.root / t.VIEW).exists())
        self.ticket(mark)
        self.resume()
        self.direct()
        self.assertTrue((self.root / t.VIEW).is_file())
        self.cli("check", "--documents")
        self.cli("check", "--authority")

    def test_wrong_resume_root_in_resealed_history_is_not_replayed(self):
        mark = self.move()
        self.ticket(mark)
        self.resume()
        b = t.book_for(self.root, t.load_config(self.root))
        b["history"][-1]["action"]["root"] = str(self.base)
        t.store_book(self.root, b)
        self.cli("check", "--authority", ok=False)

    def test_generation_before_move_includes_a_normal_handover(self):
        self.transition()
        self.direct(r.K1, name="successor", path=self.b)
        mark = self.move()
        self.ticket(mark, log=self.b)
        self.resume(actor=r.B)
        self.direct(r.K2, name="continued", path=self.b)
        self.assertEqual(self.cli("trail")["generation"], 3)
        self.assertTrue(self.cli("trail", "--event", "successor")["verified"])
        self.cli("check", "--authority")


class LinkedSources(TransferMixin, unittest.TestCase):
    setUp, refresh, store = evidence.Sources.setUp, evidence.Sources.refresh, evidence.Sources.store

    def test_evidence_identifiers_stay_the_same_when_the_log_moves(self):
        key = self.store()
        self.queue(r.item(r.K1, evidence=key))
        self.move()
        p = self.base / "new"
        p.mkdir()
        new = self.path.rename(p / self.path.name)
        self.assertEqual(self.cli("inspect", data=[key])[key], "unavailable-or-changed")
        self.cli("relink", "--session", str(self.b), ok=False)
        original = new.read_bytes()
        self.assertIn(b"Go with the earlier one.", original)
        new.write_bytes(original.replace(b"Go with the earlier one.", b"Go with the changed one."))
        self.cli("relink", "--session", str(new), ok=False)
        # This unrelated line is deliberately outside both selected records.
        self.assertIn(b"Cost?", original)
        new.write_bytes(original.replace(b"Cost?", b"Late?"))
        self.cli("relink", "--session", str(new))
        self.assertEqual(self.cli("inspect", data=[key])[key], "matched")
        self.assertEqual(self.cli("recovery-status")["sources"]["matched"], 2)
        self.assertEqual(key, self.cli("pending")["items"][0]["evidence"])

    def test_cached_packet_in_a_resealed_archive_cannot_change(self):
        self.store()
        self.backup()
        self.copy()
        self.alter_archive(lambda b: next(iter(b["evidence"].values())).update(reply={}))
        self.restore(ok=False)
        self.assertFalse(self.book.exists())


class PrivateRoles(TransferMixin, unittest.TestCase):
    setUp, vote, change = names.PrivateView.setUp, names.PrivateView.vote, names.PrivateView.change
    refresh, ref, entry = names.PrivateView.refresh, names.PrivateView.ref, names.PrivateView.entry
    set_roles, fixture = names.PrivateView.set_roles, names.PrivateView.fixture

    def test_private_names_survive_without_becoming_public(self):
        self.fixture(reverse=True)
        before = self.cli("handoff")
        detail = self.cli("handoff", "--private")
        mark = self.move()
        self.assertEqual(self.cli("handoff")["roles"], before["roles"])
        self.assertEqual(self.cli("handoff", "--private")["roles"], detail["roles"])
        actual = self.base / "logs"
        actual.mkdir()
        moved = self.src.rename(actual / self.src.name)
        ref = before["roles"][names.ONE]["findings"][0]["ref"]
        self.assertEqual(self.cli("roles", "--part", ref)["source_status"], "unavailable-or-changed")
        result = self.cli("relink", "--session", str(moved))
        self.assertEqual(self.cli("roles", "--part", ref)["source_status"], "matched")
        self.assertTrue(self.cli("roles", "--event", "reverse1")["matched"])
        for public in (result, self.cli("handoff"), self.cli("recovery-status"), mark):
            for hidden in ("private blue", "secret exception", str(self.base), r.A):
                self.assertNotIn(hidden, str(public))


class Inherited(TransferMixin, unittest.TestCase):
    setUp, vote, change = basis.HistoryBasis.setUp, basis.HistoryBasis.vote, basis.HistoryBasis.change
    units, plan_for = basis.HistoryBasis.units, basis.HistoryBasis.plan_for

    def test_unconfirmed_and_held_keep_distinct_states(self):
        self.vote("earlier1", basis=self.plan_for())
        self.change("pause-it", 2, "hold")
        before = self.units()
        mark = self.move()
        self.assertEqual(before, self.units())
        self.assertEqual(self.units()[0]["history_basis"]["approval_evidence"], "unconfirmed")
        self.assertIn("Keep blue.", self.page.read_text())
        self.assertNotIn("Keep green.", self.page.read_text())
        self.ticket(mark)
        self.resume()
        self.change("open-it1", 2, "restore", old="pause-it")
        self.assertIn("Keep green.", self.page.read_text())
        self.cli("check", "--authority")
