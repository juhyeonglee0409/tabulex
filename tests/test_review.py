"""Offline contract tests. Rollouts are synthetic; no interaction with another agent."""
import io
import json
import os
from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tabulex as t

A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
PROJECT = "fictional-lab"
K1 = "DL_COLOR_20250101_001"
K2 = "DL_COVER_20250101_002"
K3 = "DL_OTHER_20250101_003"
K4 = "DL_COLOR_20250102_004"


def item(key, rule="Choose the blue color.", **opts):
    return dict({"id": key, "area": "Work", "scope": key.split("_")[1].lower(),
                 "title": "Preview " + key.split("_")[1], "rule": rule}, **opts)


def append(path, payload, kind="response_item"):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"timestamp": "2025-01-01T13:00:00Z", "type": kind, "payload": payload}) + "\n")


def user(path, grant):
    append(path, {"type": "message", "id": grant, "role": "user",
                  "content": [{"type": "input_text", "text": "Designate the next reviewer."}]})


def marker(name, op="decide", **kw):
    return "// TABULEX " + t.canonical({"event": name, "op": op, "project": PROJECT, **kw})


def act(path, name, op="decide", **kw):
    append(path, {"type": "custom_tool_call", "status": "completed", "call_id": name + "-native",
                  "name": "exec", "input": marker(name, op, **kw) + "\nrun()"})


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "repository"
        self.d = self.root / t.FOLDER
        self.d.mkdir(parents=True)
        (self.d / "config.yml").write_text("areas:\n  - Work\nowner: Owner\nlanguage: en\n", encoding="utf-8")
        (self.d.parent / "STATUS.md").write_text(
            "# Status\n\nState: active (confirmed " + date.today().isoformat() + ")\n", encoding="utf-8")
        self.page = self.d / "CURRENT.md"
        self.a, self.b = [self.base / ("rollout-date-" + k + ".jsonl") for k in [A, B]]
        for ident, path in zip((A, B), (self.a, self.b)):
            append(path, {"id": ident}, "session_meta")
        self.cli("build")
        user(self.a, "msg_user")
        act(self.a, "register1", "bind", root=str(self.root), grant="msg_user")
        self.binding = ["bind", "--session", str(self.a), "--grant", "msg_user",
                        "--project", PROJECT, "--event", "register1"]
        with patch.dict(os.environ, CODEX_THREAD_ID=A):
            self.cli(*self.binding)

    def cli(self, *args, data=None, ok=True):
        out, err = io.StringIO(), io.StringIO()
        argv = ["tool", *args, "--root", str(self.root)]
        with redirect_stdout(out), redirect_stderr(err), patch.object(sys, "argv", argv), \
             patch.object(sys, "stdin", io.StringIO(json.dumps(data))):
            code = t.main()
        self.assertEqual(code, 0 if ok else 1, (args, out.getvalue(), err.getvalue()))
        if not ok:
            return err.getvalue() + out.getvalue()
        return json.loads(out.getvalue()) if args[0] in t.REVIEW_COMMANDS else out.getvalue()

    def queue(self, *items):
        self.cli("capture", data=items)
        return self.cli("inbox")["batch"]

    def direct(self, key=K1, rule="Choose the blue color.", name="standalone", who="session", path=None):
        act(path or self.a, name, direct={key: {"item": item(key, rule), "verdict": who}})
        return self.cli("decide", "--event", name)

    def transition(self):
        user(self.a, "msg_next")
        act(self.a, "transfer1", "handover", grant="msg_next", next=B)
        return self.cli("handover", "--session", str(self.b), "--event", "transfer1", "--grant", "msg_next")

    def test_batch_readback_and_replay(self):
        batch = self.queue(item(K1), item(K2, "Write a summary."), item(K3, "Add a hidden condition."))
        act(self.a, "batchvote", votes={K1: "operator", K2: "session", K3: "propose"}, batch=batch)
        r = self.cli("decide", "--event", "batchvote")
        self.assertEqual(r["files"], 3)
        page = t.read(self.page)
        for value in (K1, K2, "Operator decision attested", "Trusted session decision"):
            self.assertIn(value, page)
        for value in (K3, "hidden condition", "msg_user", A):
            self.assertNotIn(value, page)
        self.assertTrue((self.d / "inactive" / (K3 + ".md")).exists())
        self.assertTrue(self.cli("decide", "--event", "batchvote")["already_applied"])
        self.cli("build")
        self.assertEqual(page, t.read(self.page))
        self.assertEqual(len(self.cli("trail")["events"]), 2)
        self.cli("check")

    def test_empty_inbox_and_no_guess(self):
        self.assertEqual(self.cli("inbox")["items"], [])
        v = self.queue(item(K1))
        act(self.a, "uncertain", batch=v, votes={K1: "unknown"})
        self.cli("decide", "--event", "uncertain")
        self.assertNotIn(K1, t.read(self.page))
        self.assertEqual(self.cli("trail")["rulings"][K1]["verdict"], "unknown")

    def test_no_vote_cannot_create_a_rule(self):
        self.queue(item(K1))
        self.cli("build")
        self.assertNotIn(K1, t.read(self.page))
        self.assertEqual(self.cli("pending")["items"], [item(K1)])

    def test_self_decision_no_explanation_or_source_required(self):
        self.direct()
        self.assertIn("Trusted session decision", t.read(self.page))
        self.cli("check")

    def test_attestation_without_fabricated_owner_quote(self):
        self.direct(who="operator")
        s = t.read(self.d / (K1 + ".md"))
        self.assertIn("No quote on record", s)
        self.assertNotIn("Owner's words:", s)
        self.assertNotIn("Designate the next", s)
        self.cli("check")

    def test_actual_refusal_is_separate(self):
        self.direct(who="reject")
        self.assertNotIn(K1, t.read(self.page))
        self.cli("check")
        self.assertIn("rejected", t.read(self.d / "inactive" / (K1 + ".md")))

    def test_other_session_cannot_pass_its_own_file(self):
        act(self.b, "outsider", direct={K1: {"item": item(K1), "verdict": "session"}})
        self.cli("decide", "--event", "outsider", ok=False)
        self.cli("decide", "--session", str(self.b), "--event", "outsider", ok=False)
        self.assertFalse(self.cli("trail")["rulings"])

    def test_copied_words_tool_outputs_summaries_or_failed_calls_are_not_actions(self):
        value = marker("mimicked", direct={K1: {"item": item(K1), "verdict": "session"}})
        for role in ("assistant", "user", "tool"):
            append(self.a, {"type": "message", "role": role, "content": [{"type": "input_text", "text": value}]})
        append(self.a, {"type": "custom_tool_call_output", "output": value})
        append(self.a, {"type": "summary", "text": value}, "compacted")
        for text, status in [(value, "failed"), ("echo\n" + value, "completed"), (" " + value, "completed")]:
            append(self.a, {"type": "custom_tool_call", "input": text, "status": status, "name": "exec", "call_id": "x"})
        self.cli("decide", "--event", "mimicked", ok=False)
        self.assertNotIn(K1, t.read(self.page))

    def test_cannot_bind_twice(self):
        with patch.dict(os.environ, CODEX_THREAD_ID=B):
            self.cli(*self.binding, ok=False)

    def test_switch_starts_at_the_new_tail_and_retires_old_calls(self):
        act(self.b, "prestart", direct={K2: {"item": item(K2), "verdict": "session"}})
        self.direct()
        self.assertEqual(self.transition()["generation"], 2)
        act(self.a, "too-late", direct={K2: {"item": item(K2), "verdict": "session"}})
        for name in ("prestart", "too-late"):
            self.cli("decide", "--event", name, ok=False)
        self.direct(K2, "Add a note.", "newreview", path=self.b)
        self.assertIn(K1, t.read(self.page))
        self.assertIn(K2, t.read(self.page))
        self.cli("check")

    def test_transfer_with_stale_user_message_is_refused(self):
        act(self.a, "transfer2", "handover", grant="msg_user", next=B)
        self.cli("handover", "--session", str(self.b), "--event", "transfer2", "--grant", "msg_user", ok=False)

    def test_transfer_cannot_use_an_assistant_quote_as_grant(self):
        append(self.a, {"type": "message", "role": "assistant", "id": "fake_approval",
                        "content": [{"type": "input_text", "text": "Switch to another session."}]})
        act(self.a, "transfer3", "handover", grant="fake_approval", next=B)
        self.cli("handover", "--session", str(self.b), "--event", "transfer3", "--grant", "fake_approval", ok=False)
        self.assertEqual(self.cli("trail")["generation"], 1)

    def test_no_retroactive_grant(self):
        act(self.a, "transfer4", "handover", grant="later", next=B)
        user(self.a, "later")
        self.cli("handover", "--session", str(self.b), "--event", "transfer4", "--grant", "later", ok=False)

    def test_event_must_precede_exact_replay_not_cross_batches(self):
        later = self.queue(item(K1))
        act(self.a, "first-one", batch=later, votes={K1: "session"})
        self.direct(key=K2)
        self.cli("decide", "--event", "first-one", ok=False)
        self.assertEqual(self.cli("pending")["items"], [item(K1)])

    def test_no_authority_from_preexisting_record_adding_conditions(self):
        self.direct()
        doc = self.d / (K1 + ".md")
        doc.write_text(t.read(doc).replace('  - "Choose the blue color."', '  - "Choose the blue color."\n  - "Always seal it."'))
        self.cli("check", ok=False)
        self.cli("build", ok=False)
        self.assertNotIn("Always seal", t.read(self.page))

    def test_projection_does_not_depend_on_enrollment_issuer_environment(self):
        self.direct()
        with patch.dict(os.environ, CODEX_THREAD_ID=B):
            before = self.page.read_bytes()
            self.cli("build")
            self.cli("check")
            self.assertEqual(before, self.page.read_bytes())

    def test_independent_content_cannot_inherit_an_event_for_a_new_id(self):
        self.direct()
        act(self.a, "copyruling", correct={K1: {"item": item(K4), "previous": "other123", "verdict": "operator"}})
        self.cli("decide", "--event", "copyruling", ok=False)
        self.assertIn(K1, t.read(self.page))
        self.assertNotIn(K4, t.read(self.page))

    def test_wrong_topic_and_split_vote_are_atomic(self):
        self.direct()
        batch = self.queue(item(K2))
        act(self.a, "duplicate-topic", batch=batch, votes={K2: "operator"},
            direct={K4: {"item": item(K4), "verdict": "session"}})
        self.cli("decide", "--event", "duplicate-topic", ok=False)
        self.assertNotIn(K2, t.read(self.page))
        self.assertEqual(self.cli("pending")["items"], [item(K2)])

    def test_reissue_batch_after_transfer(self):
        old = self.queue(item(K1))
        self.transition()
        act(self.b, "retired1", batch=old, votes={K1: "session"})
        self.cli("decide", "--event", "retired1", ok=False)
        new = self.cli("inbox")["batch"]
        self.assertNotEqual(new, old)
        act(self.b, "issuednow", batch=new, votes={K1: "session"})
        self.cli("decide", "--event", "issuednow")
        self.cli("check")

    def test_extra_item_cannot_ride_a_batch(self):
        key = self.queue(item(K1))
        self.queue(item(K2))
        act(self.a, "overreach", batch=key, votes={K1: "session", K2: "session"})
        self.cli("decide", "--event", "overreach", ok=False)
        self.assertNotIn(K1, t.read(self.page))
        act(self.a, "scope-ok", batch=key, votes={K1: "session"})
        self.cli("decide", "--event", "scope-ok")
        self.assertEqual(self.cli("pending")["items"], [item(K2)])
        self.assertNotIn(K2, t.read(self.page))

    def test_invalid_candidate_and_multiline_rule(self):
        for bad in [item(K1, "First\n- second"), dict(item(K1), id="../../x"), item(K1, area="Nowhere"),
                    item(K1, owner="Owner"), item(K1, rule="   "), item(K1, rule=["One", "Two"])]:
            self.cli("capture", data=[item(K2), bad], ok=False)
        self.assertFalse(self.cli("pending")["items"])

    def test_same_snapshot_cannot_be_approved_twice(self):
        batch = self.queue(item(K1))
        for name, ok in (("valid-vote", True), ("voteagain", False)):
            act(self.a, name, batch=batch, votes={K1: "session"})
            self.cli("decide", "--event", name, ok=ok)
        self.assertEqual(len(self.cli("trail")["events"]), 2)

    def test_foreign_project_or_duplicate_marker(self):
        act(self.a, "wrong-id", project="foreign-id")
        self.cli("decide", "--event", "wrong-id", ok=False)
        for _ in range(2):
            act(self.a, "duplicate", direct={K1: {"item": item(K1), "verdict": "session"}})
        self.cli("decide", "--event", "duplicate", ok=False)

    def test_changed_draft_cannot_get_the_old_vote(self):
        old = self.queue(item(K1))
        new = self.queue(item(K1, "Green"))
        self.assertNotEqual(old, new)
        act(self.a, "outdated", batch=old, votes={K1: "session"})
        self.cli("decide", "--event", "outdated", ok=False)
        self.cli("capture", data=[item(K1)], ok=False)
        act(self.a, "new-vote", batch=new, votes={K1: "session"})
        self.cli("decide", "--event", "new-vote")
        self.assertIn("Green", t.read(self.page))

    def test_audit_changed_call_without_revoking_history(self):
        self.direct()
        self.assertTrue(self.cli("trail", "--event", "register1")["user_designation"])
        self.assertTrue(self.cli("trail", "--event", "standalone")["verified"])
        self.a.write_bytes(self.a.read_bytes().replace(b"blue color", b"grey color"))
        self.cli("trail", "--event", "standalone", ok=False)
        self.cli("check")
        self.assertIn("blue color", t.read(self.page))

    def test_same_session_cannot_use_another_header(self):
        self.a.write_text(self.a.read_text().replace(A, B))
        act(self.a, "switched", direct={K1: {"item": item(K1), "verdict": "session"}})
        self.cli("decide", "--event", "switched", ok=False)

    def test_direct_library_build_also_checks_projection(self):
        self.direct()
        doc = self.d / (K1 + ".md")
        doc.write_text(doc.read_text().replace("blue color", "extra condition"))
        self.assertTrue(t.build(self.root).errors)
        self.assertNotIn("extra condition", t.read(self.page))

    def test_current_manual_edit_check_and_rebuild(self):
        self.direct()
        s = self.page.read_text()
        self.page.write_text(s + "Not approved.")
        self.cli("check", ok=False)
        self.cli("build")
        self.assertEqual(self.page.read_text(), s)

    def test_fake_approved_file_or_change_of_bound_config(self):
        self.direct()
        d = self.d / (K1 + ".md")
        s = t.read(d)
        for change in [s.replace("blue color.", "blue color. Always use a seal."), s.replace("Trusted session", "Owner")]:
            d.write_text(change)
            self.cli("check", ok=False)
            self.cli("build", ok=False)
        d.write_text(s)
        (self.d / (K3 + ".md")).write_text(s.replace(K1, K3))
        self.cli("build", ok=False)
        (self.d / (K3 + ".md")).unlink()
        config = self.d / "config.yml"
        config.write_text(t.read(config).split("trust-project")[0])
        self.cli("build", ok=False)
        self.cli("check", ok=False)

    def test_correction_keeps_the_history(self):
        self.direct()
        correction = {"item": item(K4, "Choose green."), "previous": "standalone", "verdict": "operator"}
        act(self.a, "amendment", correct={K1: correction})
        self.cli("decide", "--event", "amendment")
        self.assertIn("Choose green", t.read(self.page))
        self.assertNotIn("blue color", t.read(self.page))
        self.assertTrue((self.d / "inactive" / (K1 + ".md")).is_file())
        self.cli("check")
        self.assertEqual(self.cli("trail")["rulings"][K1]["next"], K4)

    def test_lost_session_keeps_earlier_projection(self):
        self.direct()
        self.a.unlink()
        self.cli("build")
        self.cli("check")
        self.cli("decide", "--event", "no-file1", ok=False)
        self.assertIn(K1, t.read(self.page))

    def test_projection_interruption(self):
        act(self.a, "simulate", direct={K1: {"item": item(K1), "verdict": "session"}})
        writer = t.write_atom
        def interrupt(path, data):
            if path == self.page:
                raise OSError("interrupted")
            writer(path, data)
        with patch.object(t, "write_atom", interrupt):
            self.cli("decide", "--event", "simulate", ok=False)
        self.assertTrue(self.cli("pending")["pending"])
        self.cli("check", ok=False)
        self.cli("build")
        self.assertFalse(self.cli("pending")["pending"])
        self.assertIn(K1, t.read(self.page))
        self.cli("check")

    def test_can_read_but_cannot_mix_a_different_book(self):
        self.direct()
        folder = t.private_folder(self.root)
        book = folder / "book.json"
        book.write_text(book.read_text().replace("Choose the blue", "more text"))
        self.cli("build", ok=False)
        self.cli("check", ok=False)

    def test_symlink_must_not_write_another_directory(self):
        safe = self.base / "elsewhere"
        safe.mkdir()
        (self.d / "inactive").symlink_to(safe, target_is_directory=True)
        self.cli("build", ok=False)
        self.assertFalse(list(safe.iterdir()))


if __name__ == "__main__":
    unittest.main()
