"""Private pilot. All rollouts here are invented in a temporary directory."""
import json
import os
import unittest
from unittest.mock import patch

import test_review as r
from test_review import A, B, K1, K2, K3, K4, act, item, t, user

K5 = "DL_COLOR_20250103_005"


def successor(previous="standalone", key=K4, rule="Try green.", **kw):
    return dict(previous=previous, item=item(key, rule), verdict="session", **kw)


class Lifecycle(unittest.TestCase):
    setUp, cli, queue = r.Review.setUp, r.Review.cli, r.Review.queue
    direct, transition = r.Review.direct, r.Review.transition

    def event(self, name, ok=True, path=None, **actions):
        act(path or self.a, name, **actions)
        return self.cli("decide", "--event", name, ok=ok)

    def chain(self, key=K1):
        return self.cli("lineage", data={"item": key})

    def state(self):
        return self.cli("handoff")

    def snapshot(self):
        return {p: p.read_bytes() for p in self.d.rglob("*") if p.is_file()}

    def test_one_held_does_not_hold_siblings(self):
        key = self.queue(item(K1), item(K2, "Include the art."), item(K3, "Leave space."))
        self.event("choose-all", votes={K1: "operator", K2: "session", K3: "operator"}, batch=key)
        before = self.snapshot()
        self.event("pause-one", hold={K2: "choose-all"})
        self.assertEqual([x["id"] for x in self.state()["held"]], [K2])
        self.assertNotIn(K2, self.page.read_text())
        for sibling in (K1, K3):
            self.assertIn(sibling, self.page.read_text())
            p = self.d / (sibling + ".md")
            self.assertEqual(before[p], p.read_bytes())
            self.assertEqual(len(self.chain(sibling)["steps"]), 1)
        self.cli("check")
        self.event("resume-one", restore={K2: "pause-one"})
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([s["kind"] for s in self.chain(K2)["steps"]], ["votes", "hold", "restore"])

    def test_explicit_many_can_be_restored_individually(self):
        self.event("together", direct={k: dict(item=item(k), verdict="session") for k in (K1, K2)})
        self.event("hold-both", hold={K1: "together", K2: "together"})
        self.event("resume-left", restore={K1: "hold-both"})
        self.assertEqual([v["id"] for v in self.state()["active"]], [K1])
        self.assertEqual([v["id"] for v in self.state()["held"]], [K2])

    def test_replace_then_hold_does_not_revive_the_predecessor(self):
        self.direct(who="operator")
        self.event("new-rule", replace={K1: successor()})
        self.event("pause-new", hold={K4: "new-rule"})
        self.assertNotIn(K1, self.page.read_text())
        self.assertNotIn(K4, self.page.read_text())
        self.assertEqual(self.chain(), self.chain(K4))
        self.assertEqual([(m["state"], m["origin"]) for m in self.chain()["members"]],
                         [("superseded", "operator"), ("held", "session")])
        self.event("wrong-old", restore={K1: "new-rule"}, ok=False)
        self.cli("check")

    def test_correction_and_policy_change_are_distinct(self):
        self.direct()
        self.event("fixed-typo", correct={K1: successor()}, note="Color label corrected.")
        self.event("new-policy", replace={K4: successor("fixed-typo", K5, "Try purple.")})
        self.assertEqual([s["kind"] for s in self.chain()["steps"]], ["direct", "correct", "replace"])
        self.assertEqual(self.chain()["steps"][1]["note"], "Color label corrected.")
        self.assertNotIn("Color label corrected.", self.page.read_text())
        self.cli("check")

    def test_restore_rule_as_new_version_without_overwriting_history(self):
        self.direct()
        self.event("new-rule", replace={K1: successor()})
        before = (self.d / "inactive" / (K1 + ".md")).read_bytes()
        self.event("restore1", replace={K4: successor("new-rule", K5, item(K1)["rule"], restore_from=K1)})
        self.assertEqual(before, (self.d / "inactive" / (K1 + ".md")).read_bytes())
        self.assertEqual(self.chain(K5)["steps"][-1]["restore_from"], K1)
        self.assertIn(K5, self.page.read_text())
        self.assertNotIn(K1, self.page.read_text())
        self.cli("check")

    def test_reject_fake_restore_wrong_scope_or_wrong_branch(self):
        self.direct()
        self.direct(K2, name="cover-all")
        self.event("new-rule", replace={K1: successor()})
        before = self.snapshot()
        for i, spec in enumerate([successor("new-rule", K5, restore_from=K1),
                                  successor("new-rule", K5, item(K1)["rule"], restore_from=K2),
                                  successor("new-rule", K5, item(K1)["rule"], restore_from=K4)]):
            self.event("fake-back-" + str(i), replace={K4: spec}, ok=False)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.state()["last_completed"], "new-rule")

    def test_holding_a_rule_reserves_its_topic(self):
        self.direct()
        self.event("hold-old1", hold={K1: "standalone"})
        self.event("same-topic", direct={K4: dict(item=item(K4), verdict="session")}, ok=False)
        self.event("silent-swap", replace={K1: successor("hold-old1")})
        self.assertEqual([h["id"] for h in self.state()["held"]], [K4])
        self.assertFalse(self.state()["active"])
        self.event("resume-new", restore={K4: "silent-swap"})
        self.assertIn(K4, self.page.read_text())
        self.assertNotIn(K1, self.page.read_text())

    def test_unknown_proposal_rejection_never_hold_an_accepted_one(self):
        self.direct()
        for i, (k, verdict) in enumerate([(K4, "unknown"), (K2, "propose"), (K3, "reject")]):
            self.direct(k, name="new-input" + str(i), who=verdict)
            self.event("not-live" + str(i), hold={k: "new-input" + str(i)}, ok=False)
        self.assertEqual(len(self.state()["unresolved"]), 2)
        self.assertNotIn(K3, str(self.state()["unresolved"]))
        self.assertEqual([i["id"] for i in self.state()["active"]], [K1])
        self.assertFalse(self.state()["held"])

    def test_held_then_retired_does_not_allow_direct_resurrection(self):
        self.direct()
        self.event("hold-old1", hold={K1: "standalone"})
        self.event("retire-it", retire={K1: "hold-old1"})
        self.assertEqual(self.state()["retired"], [K1])
        self.event("revive-it", restore={K1: "retire-it"}, ok=False)
        self.assertFalse(self.state()["held"])
        self.cli("check")

    def test_event_is_atomic_if_a_later_target_is_stale(self):
        self.direct()
        self.direct(K2, name="second-one")
        batch = self.queue(item(K3))
        before = self.cli("trail")
        self.event("mixed-all", hold={K1: "standalone", K2: "old-event"}, batch=batch, votes={K3: "session"}, ok=False)
        self.event("bad-vote", hold={K1: "standalone"}, batch=batch, votes={K3: "invalid"}, ok=False)
        self.assertEqual(self.cli("trail"), before)
        self.assertEqual(self.cli("inbox")["batch"], batch)

    def test_transition_requires_specific_current_version(self):
        self.direct()
        for i, opts in enumerate([dict(hold={K1: "older"}), dict(restore={K1: "standalone"}),
                                  dict(replace={K1: successor(key=K2)}), dict(replace={K1: successor(key=K1)}),
                                  dict(replace={K1: {}}), dict(hold={K1: "standalone"}, retire={K1: "standalone"}),
                                  dict(hold={K1: "standalone"}, replace={K1: successor()}),
                                  dict(hold={}), dict(hold=[K1]), dict(hold={K2: "standalone"})]):
            self.event("bad-action-" + str(i), ok=False, **opts)
        self.assertEqual(len(self.chain()["steps"]), 1)

    def test_replay_of_earlier_success_cannot_undo_newer_action(self):
        self.direct()
        self.event("hold-old1", hold={K1: "standalone"})
        self.event("resume-it", restore={K1: "hold-old1"})
        self.assertTrue(self.cli("decide", "--event", "hold-old1")["already_applied"])
        self.event("new-stale", hold={K1: "standalone"}, ok=False)
        self.assertIn(K1, self.page.read_text())
        self.assertEqual(len(self.chain()["steps"]), 3)

    def test_original_evidence_and_revision_are_not_inferred(self):
        self.direct()
        self.queue(item(K4))
        self.event("in-queue", replace={K1: successor()}, ok=False)
        spec = successor(key=K5)
        spec["item"]["evidence"] = "missing"
        self.event("wrong-ref", replace={K1: spec}, ok=False)
        self.assertEqual(self.state()["active"][0]["id"], K1)


    def test_compact_transfer_keeps_only_review_pointers(self):
        self.direct(rule="A private rehearsal sentence.")
        self.event("hold-one", hold={K1: "standalone"}, note="Explanation stays in private records.")
        old = self.queue(item(K2, rule="An unpublished candidate."))
        before = self.state()
        self.transition()
        after = self.state()
        for key in ("waiting", "held", "pages"):
            self.assertEqual(before[key], after[key])
        self.assertEqual(after["generation"], 2)
        self.assertGreater(after["predecessor"]["stop"], before["cursor"])
        self.assertEqual(after["start"], self.b.stat().st_size)
        self.assertNotEqual(old, self.cli("inbox")["batch"])
        for hidden in (str(self.base), A, B, "Explanation stays", "candidate.", "rehearsal sentence", "msg_next"):
            self.assertNotIn(hidden, json.dumps(after))
        self.event("reopened", path=self.b, restore={K1: "hold-one"})
        self.assertEqual([x["generation"] for x in self.chain()["steps"]], [1, 1, 2])

    def test_replaying_a_transfer_checks_the_intended_successor(self):
        self.transition()
        cmd = ["handover", "--event", "transfer1", "--grant", "msg_next", "--session"]
        self.assertTrue(self.cli(*cmd, str(self.b))["already_applied"])
        self.cli(*cmd, str(self.a), ok=False)
        self.assertEqual(self.state()["generation"], 2)

    def test_returning_session_has_no_authority_in_the_gap(self):
        self.direct()
        self.transition()
        act(self.a, "in-the-gap", hold={K1: "standalone"})
        user(self.b, "new_grant")
        act(self.b, "transfer2", "handover", next=A, grant="new_grant")
        self.cli("handover", "--event", "transfer2", "--grant", "new_grant", "--session", str(self.a))
        self.cli("decide", "--event", "in-the-gap", ok=False)
        self.event("late-old-b", path=self.b, ok=False, hold={K1: "standalone"})
        self.event("fresh-now", hold={K1: "standalone"})
        self.assertEqual([x["generation"] for x in self.chain()["steps"]], [1, 3])

    def test_lost_designated_session_allows_capture_but_no_takeover(self):
        self.direct()
        self.a.rename(self.base / "missing")
        self.cli("capture", data=[item(K2)])
        self.assertFalse(self.state()["available"])
        self.assertEqual(self.state()["waiting"][0]["id"], K2)
        self.assertEqual(self.cli("pending")["items"], [item(K2)])
        self.cli("handover", "--event", "transfer2", "--grant", "new_grant", "--session", str(self.b), ok=False)
        self.cli("check")

    def test_missing_book_reports_inventory_without_making_a_new_authority(self):
        self.direct()
        self.event("pause-it", hold={K1: "standalone"})
        path = t.private_folder(self.root) / "book.json"
        path.rename(self.base / "lost_book")
        before = self.snapshot()
        report = self.cli("inventory")
        self.assertFalse(report["verified"])
        self.assertIn("authority", report["not_established"])
        self.assertEqual(list(report["local_files"].values()), ["suspended"])
        for command in (["build"], ["handoff"], ["check"], self.binding):
            self.cli(*command, ok=False)
        self.assertFalse(path.exists())
        self.assertEqual(self.snapshot(), before)

    def test_losing_only_output_is_repairable_without_repeating_votes(self):
        self.direct()
        self.event("new-rule", replace={K1: successor()})
        before = self.snapshot()
        self.page.unlink()
        (self.d / (K4 + ".md")).unlink()
        (self.d / "inactive" / (K1 + ".md")).unlink()
        self.a.unlink()
        self.cli("check", ok=False)
        self.cli("build")
        self.assertEqual(before, self.snapshot())
        self.assertEqual(len(self.chain()["steps"]), 2)
        self.cli("check")

    def test_modified_page_blocks_new_ruling_and_is_preserved_on_explicit_rebuild(self):
        self.direct()
        altered = self.page.read_bytes() + b"\nDraft beside the rule."
        self.page.write_bytes(altered)
        self.event("pause-it", hold={K1: "standalone"}, ok=False)
        self.assertEqual(self.page.read_bytes(), altered)
        self.cli("build")
        self.assertIn(altered, [p.read_bytes() for p in t.private_folder(self.root).rglob("CURRENT.md")])
        self.assertIn(K1, self.page.read_text())
        self.assertEqual(self.state()["last_completed"], "standalone")

    def test_handoff_reports_interruption_without_partial_projection(self):
        self.direct()
        act(self.a, "pause-it", hold={K1: "standalone"})
        with patch.object(t, "unpublish", side_effect=OSError("interrupted")):
            self.cli("decide", "--event", "pause-it", ok=False)
        report = self.state()
        self.assertEqual((report["resume"], report["last_completed"], report["interrupted"]),
                         ("build", "standalone", "pause-it"))
        self.assertEqual(report["pages"], [])
        self.cli("lineage", data={"item": K1}, ok=False)
        user(self.a, "new_grant")
        act(self.a, "transfer2", "handover", next=B, grant="new_grant")
        self.cli("handover", "--event", "transfer2", "--grant", "new_grant", "--session", str(self.b), ok=False)
        self.cli("decide", "--event", "standalone", ok=False)
        self.cli("build")
        self.assertFalse(self.state()["pending"])
        self.assertEqual(self.state()["generation"], 1)
        self.assertEqual(self.state()["held"][0]["id"], K1)

    def test_concurrent_insert_is_never_replaced(self):
        self.direct()
        dest = self.d / (K4 + ".md")
        original = t.write_atom
        def race(path, data):
            if path == dest:
                path.write_bytes(b"concurrent change")
            original(path, data)
        with patch.object(t, "write_atom", race):
            self.event("racing-1", replace={K1: successor()}, ok=False)
        self.cli("build", ok=False)
        self.assertEqual(dest.read_bytes(), b"concurrent change")
        dest.rename(self.base / "other-work")
        self.cli("decide", "--event", "racing-1")
        self.assertIn(K4, self.page.read_text())
        self.assertEqual(len(self.chain()["steps"]), 2)
        self.cli("check")

    def test_crash_after_detach_before_install(self):
        self.direct()
        old = t.unpublish
        def detach(*args):
            old(*args)
            raise OSError("stopped after saving original")
        with patch.object(t, "unpublish", detach):
            self.event("pause-it", hold={K1: "standalone"}, ok=False)
        self.assertTrue(self.state()["pending"])
        self.cli("build")
        self.cli("build")
        self.assertEqual(len(self.chain()["steps"]), 2)
        self.assertNotIn(K1, self.page.read_text())
        self.cli("check")

    def test_previous_open_handle_write_is_detected(self):
        self.direct()
        original = t.unpublish
        def race(root, path, saved, expected):
            with path.open("ab") as old:
                original(root, path, saved, expected)
                old.write(b"concurrent addition")
        with patch.object(t, "unpublish", race):
            self.event("pause-it", hold={K1: "standalone"}, ok=False)
        self.assertTrue(self.state()["pending"])
        self.cli("build", ok=False)
        self.assertTrue(any(p.read_bytes().endswith(b"concurrent addition")
                            for p in t.private_folder(self.root).rglob("*.md")))

    def test_replay_all_receipts_without_the_source_log(self):
        batch = self.queue(item(K1), item(K2))
        self.event("choose-it", batch=batch, votes={K1: "operator", K2: "session"})
        self.event("pause-it", hold={K2: "choose-it"})
        self.transition()
        self.event("new-rule", path=self.b, replace={K1: successor("choose-it")}, restore={K2: "pause-it"})
        self.a.unlink()
        self.b.unlink()
        config = t.load_config(self.root)
        book = t.book_for(self.root, config)
        self.assertEqual(book["rows"], t.replay_rows(dict(book, rows={}), config))
        self.cli("check")

    def test_replay_detects_disagreement_despite_a_fresh_container_checksum(self):
        self.direct()
        config = t.load_config(self.root)
        book = t.book_for(self.root, config)
        book["rows"][K1]["verdict"] = "operator"
        t.store_book(self.root, book)
        self.cli("handoff", ok=False)
        self.cli("build", ok=False)
        self.assertIn("Trusted session decision", self.page.read_text())

    def test_replay_refuses_cross_generation_relabeling(self):
        self.direct()
        self.transition()
        config = t.load_config(self.root)
        book = t.book_for(self.root, config)
        book["history"][1]["generation"] = 2
        t.store_book(self.root, book)
        self.cli("handoff", ok=False)
        self.cli("check", ok=False)

    def test_old_correction_labels_are_derived_on_read(self):
        self.direct()
        self.event("fixed-it", correct={K1: successor()})
        config = t.load_config(self.root)
        book = t.book_for(self.root, config)
        del book["rows"][K1]["head"], book["rows"][K4]["change"]
        del book["pages"], book["completed"]
        t.store_book(self.root, book)
        self.cli("check")
        self.assertEqual(self.state()["last_completed"], "fixed-it")
        self.assertEqual(self.chain()["steps"][-1]["kind"], "correct")
