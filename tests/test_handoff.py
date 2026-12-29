"""Private names and synthetic conversations must stay outside the handoff."""
import json
import unittest
from unittest.mock import patch

import test_roles as old
import test_review as r
import test_transcript as m

t, ONE, TWO = old.t, old.UNIT, old.SECOND


class Handoff(unittest.TestCase):
    setUp, cli, vote, change = old.Roles.setUp, old.Roles.cli, old.Roles.vote, old.Roles.change
    refresh, ref, direct, transition = old.Roles.refresh, old.Roles.ref, old.Roles.direct, old.Roles.transition

    def entry(self, label="Hidden notebook", span=None, reach=None, reply="later"):
        source = self.ref("offer", "1")
        part = dict(part=label, proposal=source, adoption=None, relays=[])
        if span is not None:
            part["rule_span"] = span
        if reach:
            part["adoption"] = dict(mode="reply", reply=self.ref(reply), reach=reach)
        return part

    def set_roles(self, rows, name="record01"):
        plan = self.cli("roles-plan", data=rows)
        return self.vote(name, roles=plan["plan"])

    def handoff(self):
        return self.cli("handoff")["roles"]

    def detail(self, finding, ok=True):
        return self.cli("roles", "--part", finding["ref"], ok=ok)

    def test_scopes_follow_public_spans_in_both_orders(self):
        text = "Choose blue for desks. Choose red only for the trial."
        self.direct(r.K2, rule=text)
        start = text.index("Choose red")
        first = self.entry("Private desks", [0, start-1], "bundle")
        second = self.entry("Private trial", [start, len(text)], "implementation")
        expected = {text[:start-1]: "bundle", text[start:]: "implementation"}
        for name, sequence in (("trialone", [second, first]), ("trialtwo", [first, second])):
            self.set_roles({r.K2: sequence}, name)
            group = self.handoff()[r.K2]
            self.assertEqual({p["rule_excerpt"]: p["reach"] for p in group["findings"]}, expected)
            self.assertEqual(len(set(x["ref"] for x in group["findings"])), 2)
            for p in group["findings"]:
                detail = self.detail(p)
                self.assertEqual(detail["finding"], p)
                self.assertEqual(detail["source_status"], "matched")
                self.assertNotIn("Private", str(detail))
                self.assertNotIn("Private", str(group))
            self.assertEqual(self.cli("roles")[r.K2]["refs"], [p["ref"] for p in group["findings"]])

    def test_legacy_absent_and_withheld_spans_are_not_guessed(self):
        self.set_roles({ONE: [self.entry(), self.entry("Spare", reach="bundle")]})
        a, b = self.handoff()[ONE]["findings"]
        self.assertIsNone(a["rule_excerpt"])
        self.assertIsNone(b["rule_excerpt"])
        self.assertEqual(a["adoption"], "unconfirmed")
        self.assertEqual(b["adoption"], "recorded")
        self.assertNotEqual(a["ref"], b["ref"])
        self.assertEqual(self.detail(a)["unit"], ONE)
        self.assertNotIn("reply", self.detail(a)["evidence"])

    def test_unknown_is_distinct_from_hold_in_both_directions(self):
        self.set_roles({ONE: [self.entry(span=[0, 9])], TWO: [self.entry(span=[0, 10], reach="bundle")]})
        before = self.handoff()
        self.change("pauseone", 1, "hold")
        during = self.handoff()
        self.assertEqual((during[ONE]["state"], during[ONE]["hold_event"]), ("held", "pauseone"))
        self.assertEqual(during[TWO], before[TWO])
        self.assertIsNone(during[ONE]["findings"][0]["rule_excerpt"])
        self.assertNotIn("rule_span", during[ONE]["findings"][0])
        self.change("takeblue", 1, "operator", old="pauseone")
        paused = self.handoff()[ONE]
        self.assertEqual(paused["hold_event"], "pauseone")
        self.assertEqual(paused["head_event"], "takeblue")
        self.assertEqual(paused["authority"], "operator")
        self.change("backblue", 1, "restore", old="takeblue")
        self.change("holdnext", 2, "hold")
        after = self.handoff()
        self.assertEqual(after[ONE]["state"], "active")
        self.assertNotIn("hold_event", after[ONE])
        self.assertEqual(after[TWO]["state"], "held")
        for data in (before, during, after):
            self.assertEqual(data[ONE]["findings"][0]["adoption"], "unconfirmed")
            self.assertEqual(data[TWO]["findings"][0]["adoption"], "recorded")
        self.assertFalse(after[ONE]["head_unchanged"])
        self.assertEqual(self.detail(before[ONE]["findings"][0])["state"], "active")
        self.assertEqual(self.detail(before[TWO]["findings"][0])["state"], "held")

    def test_unknown_decision_remains_unresolved_even_with_a_proposal(self):
        self.direct(r.K2, who="unknown")
        self.set_roles({r.K2: [self.entry(span=[0, 6])]})
        s = self.cli("handoff")
        self.assertEqual(s["unresolved"], [{"id": r.K2, "state": "unknown"}])
        self.assertFalse(s["held"])
        self.assertFalse(s["active"])
        entry = s["roles"][r.K2]
        self.assertEqual(entry["state"], "unknown")
        self.assertNotIn("hold_event", entry)
        self.assertIsNone(entry["findings"][0]["rule_excerpt"])
        self.assertEqual(self.detail(entry["findings"][0])["source_status"], "matched")

    def test_hold_on_fresh_item_and_handover(self):
        self.direct(r.K2)
        self.set_roles({r.K2: [self.entry(span=[0, 6])]})
        self.vote("holdfresh", hold={r.K2: "standalone"})
        view = self.handoff()
        self.assertEqual(view[r.K2]["hold_event"], "holdfresh")
        self.assertEqual(view[r.K2]["state"], "held")
        self.transition()
        self.assertEqual(self.handoff(), view)
        self.vote("resumeit", path=self.b, restore={r.K2: "holdfresh"})
        data = self.detail(view[r.K2]["findings"][0])
        self.assertEqual(data["state"], "active")
        self.assertEqual(data["finding"]["adoption"], "unconfirmed")

    def test_no_private_spill_from_a_sibling_or_pasted_text(self):
        first = self.entry("Stealth token", [0, 4], "bundle")
        second = dict(self.part, rule_span=[5, 9])
        self.set_roles({ONE: [first, second]})
        out = self.cli("handoff")
        a, b = out["roles"][ONE]["findings"]
        result = self.detail(a)
        self.assertEqual(result["evidence"]["relays"], [])
        self.assertNotIn(b["ref"], str(result))
        self.assertNotIn(self.events["sent"]["sha256"], str(result))
        self.assertIn(self.events["sent"]["sha256"], str(self.detail(b)))
        for x in (out, result, self.detail(b)):
            for secret in ("Stealth token", "Private scope", "Yes to the earlier idea.",
                           "Keep blue.", "I agree to blue.", str(self.base), ".jsonl", m.C, r.A):
                self.assertNotIn(secret, json.dumps(x))

    def test_hide_a_label_that_is_also_rule_text(self):
        self.set_roles({ONE: [self.entry("ＢｌＵｅ", [0, 10])]})
        view = self.handoff()[ONE]["findings"][0]
        self.assertIsNone(view["rule_excerpt"])
        self.assertNotIn("rule_span", view)
        self.assertEqual(self.detail(view)["source_status"], "matched")

    def test_selective_check_works_if_a_different_source_disappears(self):
        outside = self.base / (m.D + ".jsonl")
        r.append(outside, dict(id=m.D), "session_meta")
        m.message(outside, "alt", "That label is unrelated.", "assistant")
        scan = t.locate(dict(path=str(outside)))
        other = dict(self.entry("Other notebook"), proposal=dict(log=scan["log"], address=scan["events"][0]["address"]))
        self.set_roles({ONE: [self.entry(reach="implementation"), other]})
        before = self.handoff()
        a, b = before[ONE]["findings"]
        outside.rename(self.base / "unavailable.jsonl")
        self.assertEqual(self.detail(a)["source_status"], "matched")
        mismatch = self.detail(b)
        self.assertEqual(mismatch["source_status"], "unavailable-or-changed")
        self.assertEqual(mismatch["state"], "active")
        self.assertEqual(mismatch["finding"]["adoption"], "unconfirmed")
        self.assertNotIn(str(self.base), str(mismatch))
        self.cli("roles", "--event", "record01", ok=False)
        self.assertEqual(self.handoff(), before)

    def test_ref_does_not_retarget_on_correction(self):
        self.set_roles({ONE: [self.entry()], TWO: [self.entry()]})
        before = self.handoff()
        prior, untouched = [before[u]["findings"][0] for u in (ONE, TWO)]
        self.set_roles({ONE: [self.entry(reach="bundle")]}, "secondrev")
        now = self.handoff()
        self.assertNotEqual(now[ONE]["findings"][0]["ref"], prior["ref"])
        self.assertEqual(now[TWO], before[TWO])
        self.detail(prior, ok=False)
        self.assertEqual(self.detail(untouched)["unit"], TWO)
        self.assertTrue(self.cli("roles", "--event", "record01")["matched"])
        for bad in ["", "z"*64, "0"*64, "../", prior["ref"][:32]]:
            result = self.cli("roles", "--part", bad, ok=False)
            self.assertNotIn("Hidden notebook", result)
        self.cli("roles", "--part", untouched["ref"], "--event", "record01", ok=False)

    def test_bad_ranges_cannot_alter_history(self):
        before = self.cli("trail")
        for span in ([], [1], [0, 0], [2, 1], [-1, 2], [1, 11], [4, 5], ["0", 2],
                     [True, 3], [1, 2, 3], "secret text", {}):
            self.cli("roles-plan", data={ONE: [self.entry(span=span)]}, ok=False)
        self.cli("roles-plan", data={ONE: [self.entry(span=[0, 3]), self.entry("two", [0, 3])]}, ok=False)
        self.assertEqual(before, self.cli("trail"))

    def test_uncommitted_preview_and_unknown_source_do_not_change_policy(self):
        self.set_roles({ONE: [self.entry(span=[0, 9], reach="bundle")]})
        before = self.cli("handoff")
        self.cli("roles-plan", data={ONE: [self.entry("New name", span=[0, 4])]})
        self.assertEqual(before, self.cli("handoff"))
        f = before["roles"][ONE]["findings"][0]
        with patch.object(t, "role_piece", side_effect=ValueError("private location")):
            info = self.detail(f)
        self.assertEqual(info["source_status"], "unavailable-or-changed")
        self.assertEqual(info["finding"]["adoption"], "recorded")
        self.assertEqual(info["state"], "active")
        self.assertNotIn("private location", str(info))

    def test_replacement_retains_historical_link_without_transferring_the_ruling(self):
        self.direct(r.K2, name="original")
        self.set_roles({r.K2: [self.entry(span=[0, 6], reach="implementation")]})
        link = self.handoff()[r.K2]["findings"][0]
        new = "DL_COVER_20250102_005"
        self.vote("replaceit", replace={r.K2: dict(previous="original", item=r.item(new, "A different rule."),
                                                  verdict="operator")})
        info = self.detail(link)
        self.assertEqual(info["state"], "superseded")
        self.assertFalse(info["head_unchanged"])
        self.assertIsNone(info["finding"]["rule_excerpt"])
        self.assertNotIn(new, self.handoff())
        self.assertEqual(info["unit"], r.K2)

    def test_checked_form_returns_only_the_selected_item_number_and_its_receipt(self):
        qid = json.dumps(["request_user_input_async", "qt", 1])
        m.call(self.src, "function_call", "qt", name="request_user_input_async", status="completed",
               arguments=json.dumps({"questions": [{"title": "Other option?"}, {"title": "Selected choice?"}]}))
        m.message(self.src, "choice", "<" + t.FORM_TAG + ">" + json.dumps([
            dict(questionItemId=qid, question="Selected choice?", answer="Confirmed narrowly")]) + "</" + t.FORM_TAG + ">")
        self.refresh()
        q = dict(log=self.log, address=self.events["qt"], item=1)
        ans = dict(log=self.log, address=self.events["choice"], questions=[self.events["qt"]], select=[qid])
        part = dict(self.entry(), proposal=None, adoption=dict(mode="form", reach="exception", target=q, reply=ans))
        self.set_roles({ONE: [part]})
        info = self.detail(self.handoff()[ONE]["findings"][0])
        self.assertEqual(info["source_status"], "matched")
        self.assertIsNone(info["finding"]["proposer"])
        self.assertEqual(info["finding"]["adoption"], "recorded")
        self.assertEqual(info["evidence"]["reply"]["questions"], [1])
        self.assertEqual(info["evidence"]["target"]["question"], 1)
        self.assertEqual(info["evidence"]["reply"]["at"], self.events["choice"]["at"])
        for private in ["Selected choice?", "Other option?", "Confirmed narrowly", "Hidden notebook"]:
            self.assertNotIn(private, str(info))
