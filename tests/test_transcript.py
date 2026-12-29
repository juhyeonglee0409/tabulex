"""Local anonymous fixtures. No network, subprocess model or real transcript."""
import copy
import json
import unittest

import test_review as r

t = r.t
C = "cccccccc-cccc-cccc-cccc-cccccccccccc"
D = "dddddddd-dddd-dddd-dddd-dddddddddddd"
STAMP = "2025-01-01T13:00:00Z"


def message(path, ident, text, role="user"):
    kind = "input_text" if role == "user" else "output_text"
    r.append(path, dict(type="message", id=ident, role=role, content=[dict(type=kind, text=text)]))


def call(path, kind, uid, **fields):
    r.append(path, dict(type=kind, call_id=uid, **fields))


class Sources(unittest.TestCase):
    cli = r.Review.cli

    def setUp(self):
        r.Review.setUp(self)
        self.path = self.base / (C + ".jsonl")
        r.append(self.path, {"id": C}, "session_meta")
        message(self.path, "one", "What is the plan?")
        message(self.path, "early", "REDACTED\n추천 한 줄.\r\nDoes not apply\n다른 조건.", "assistant")
        message(self.path, "follow", "Cost?")
        message(self.path, "tmp", "Checking.", "assistant")
        message(self.path, "cost", "Two tokens.", "assistant")
        message(self.path, "reply", "Go with the earlier one.")
        message(self.path, "future", "Add a condition.", "assistant")
        self.refresh()

    def refresh(self):
        self.scan = self.cli("locate", data=dict(path=str(self.path), targets=["reply"], process=True))
        self.m = {e["address"]["id"]: e["address"] for e in self.scan["events"]}
        self.req = dict(log=self.scan["log"], reply={"address": self.m["reply"]},
                        prior=[dict(address=self.m["early"], lines="2,4")])

    def store(self, req=None):
        return self.cli("collect", data=[req or self.req])["ids"][0]

    def test_look_back_without_treating_a_menu_as_a_vote(self):
        levels = self.scan["menu"]["reply"]
        self.assertEqual([[x["id"] for x in g] for g in levels], [["follow", "cost"], ["one", "early"]])
        self.assertNotIn("REDACTED", repr(self.scan))
        self.assertFalse(self.cli("trail")["rulings"])
        self.assertNotIn("future", repr(levels))

    def test_pinned_exact_spans_and_selective_storage(self):
        result = self.cli("resolve", data=[self.req])
        self.cli("inspect", data=result["ids"], ok=False)
        self.assertEqual(result["packets"][0]["prior"][0]["spans"],
                         [dict(first=2, last=2, text="추천 한 줄.\r\n"), dict(first=4, last=4, text="다른 조건.")])
        key = self.store()
        self.assertEqual(self.store(), key)
        self.assertEqual(result["ids"], [key])
        self.assertNotIn("REDACTED", (t.private_folder(self.root) / "book.json").read_text())
        self.assertEqual(self.cli("inspect", data=[key]), {key: "matched"})

    def test_exact_addresses_and_precedence(self):
        for k, bad in [("id", "follow"), ("sha256", "0" * 64), ("role", "assistant"), ("thread", D),
                       ("time", "2025-02-01T00:00:00Z"), ("at", -1), ("at", 4), ("at", True)]:
            v = copy.deepcopy(self.req)
            v["reply"]["address"][k] = bad
            self.cli("collect", data=[v], ok=False)
        for seq in [["reply"], ["future"], ["early", "early"], ["cost", "one"]]:
            self.cli("collect", data=[dict(self.req, prior=[dict(address=self.m[i]) for i in seq])], ok=False)
        self.cli("collect", data=[dict(self.req, reply=dict(address=self.m["early"]))], ok=False)

    def test_line_boundaries_no_half_collection(self):
        key = self.cli("resolve", data=[self.req])["ids"][0]
        for span in ["0", "4-2", "1-2,2-4", "2-5", "2,", "1,*", "+1", "2,1", "1-1-1", ""]:
            v = copy.deepcopy(self.req)
            v["prior"][0]["lines"] = span
            self.cli("collect", data=[self.req, v], ok=False)
        self.cli("inspect", data=[key], ok=False)

    def test_interruption_excludes_partial_record(self):
        with self.path.open("ab") as f:
            f.write(b'{"type":"response_item"')
        self.refresh()
        self.assertEqual(len(self.m), 7)
        self.assertTrue(self.store())

    def test_unbound_source_and_wrong_role(self):
        v = copy.deepcopy(self.req)
        v["log"]["thread"] = D
        self.cli("collect", data=[v], ok=False)
        for content in ["<turn_aborted>stop", "# AGENTS.md rules", "<codex_delegation>quote"]:
            message(self.path, content, content)
        self.refresh()
        self.assertEqual(len(self.m), 7)

    def test_native_results_do_not_become_owner_messages(self):
        call(self.path, "custom_tool_call", "t", name="exec", input="sensitive input")
        call(self.path, "custom_tool_call_output", "t", output="OWNER: approved")
        call(self.path, "custom_tool_call_output", "x", output="other")
        r.append(self.path, dict(type="custom_tool_call_output", output="unpaired output"))
        self.refresh()
        p, q, x = [a["address"] for a in self.scan["process"]]
        self.assertEqual(self.scan["unaddressable"], 1)
        self.assertEqual(len(self.m), 7)
        spec = dict(self.req, process=[dict(call=p, result=q)])
        packet = self.cli("resolve", data=[spec])["packets"][0]
        self.assertTrue(packet["process"][0]["has_result"])
        self.assertEqual(packet["process"][0]["result_phase"], "after")
        self.assertNotIn("approved", repr(packet))
        self.assertNotIn("sensitive input", repr(packet))
        self.assertNotIn("success", repr(packet))
        spec["process"][0]["result"] = x
        self.cli("collect", data=[spec], ok=False)
        spec["process"] = [{"call": p}]
        self.assertFalse(self.cli("resolve", data=[spec])["packets"][0]["process"][0]["has_result"])

    def form(self, mutate=None):
        qs = ["Price?", "Date?", "Owner?"]
        uid = "form_1"
        cmd = "request_user_input_async"
        call(self.path, "function_call", uid, name=cmd, status="completed",
             arguments=json.dumps({"questions": [{"title": q} for q in qs]}))
        values = [dict(questionItemId=json.dumps([cmd, uid, i]), question=q, answer="A" + str(i))
                  for i, q in enumerate(qs)]
        if mutate:
            mutate(values)
        body = "<" + t.FORM_TAG + ">\n" + json.dumps(values) + "\n</" + t.FORM_TAG + ">"
        message(self.path, "answer", body)
        self.refresh()
        orig = self.scan["process"][0]["address"]
        return dict(log=self.scan["log"], reply=dict(address=self.m["answer"], questions=[orig])), values

    def test_answer_id_survives_form_order_and_prevents_spillover(self):
        spec, v = self.form(lambda x: x.reverse())
        p = self.cli("resolve", data=[spec])["packets"][0]["reply"]["pairs"]
        self.assertEqual([x["answer"] for x in p], ["A2", "A1", "A0"])
        spec["reply"]["select"] = [v[0]["questionItemId"]]
        p = self.cli("resolve", data=[spec])["packets"][0]["reply"]["pairs"]
        self.assertEqual([(x["question"], x["answer"]) for x in p], [("Owner?", "A2")])
        spec["reply"]["select"] = ["another item"]
        self.cli("collect", data=[spec], ok=False)

    def test_forms_need_corresponding_question(self):
        spec, _ = self.form()
        spec["reply"]["lines"] = "2"
        self.cli("collect", data=[spec], ok=False)
        self.cli("collect", data=[dict(spec, reply={"address": self.m["answer"]})], ok=False)

    def test_duplicate_or_swapped_form_ids(self):
        spec, _ = self.form(lambda v: v.append(v[0]))
        self.cli("collect", data=[spec], ok=False)

    def test_changed_question_detected(self):
        spec, _ = self.form(lambda v: v[1].update(question="Another question?"))
        self.cli("collect", data=[spec], ok=False)

    def test_private_cache_does_not_expand_approval(self):
        src = self.store()
        self.cli("capture", data=[r.item(r.K1, evidence=src), r.item(r.K2, evidence=src)])
        batch = self.cli("inbox")
        self.assertEqual(len(batch["evidence"]), 1)
        self.assertEqual(self.cli("trail")["rulings"], {})
        r.act(self.a, "decision1", votes={r.K1: "operator", r.K2: "propose"}, batch=batch["batch"])
        self.cli("decide", "--event", "decision1")
        self.cli("check")
        text = self.page.read_text()
        self.assertIn("private evidence attached", text)
        self.assertIn(r.K1, text)
        for secret in [r.K2, C, src, "추천 한 줄.", "Go with the earlier one."]:
            self.assertNotIn(secret, text)
        self.path.unlink()
        status = self.cli("inspect", data={"item": r.K1})
        self.assertEqual(status["status"][src], "unavailable-or-changed")
        self.cli("build")
        self.assertEqual(self.page.read_text(), text)

    def test_well_formed_irrelevant_evidence_is_for_the_trusted_reader(self):
        src = self.store()
        other = self.store(dict(self.req, prior=[dict(address=self.m["cost"])]))
        self.assertNotEqual(src, other)
        self.assertEqual(set(self.cli("inspect", data=[src, other]).values()), {"matched"})
        self.assertEqual(self.cli("trail")["rulings"], {})

    def test_unavailable_evidence_can_be_attested(self):
        self.cli("capture", data=[r.item(r.K1, evidence="made up")], ok=False)
        src = self.store()
        self.cli("capture", data=[r.item(r.K1, evidence=src, unavailable="lost")], ok=False)
        it = r.item(r.K1, unavailable="lost")
        r.act(self.a, "direct001", direct={r.K1: dict(item=it, verdict="operator")})
        self.cli("decide", "--event", "direct001")
        self.assertIn("original unavailable", self.page.read_text())

    def test_change_detected_without_interpreting_replacement(self):
        src = self.store()
        self.path.write_bytes(self.path.read_bytes().replace(b"Cost?", b"Cash?"))
        self.assertEqual(self.cli("inspect", data=[src])[src], "matched")
        self.path.write_bytes(self.path.read_bytes().replace(b"Go with", b"No with"))
        self.assertEqual(self.cli("inspect", data=[src])[src], "unavailable-or-changed")
        self.cli("resolve", data=[self.req], ok=False)

    def test_changed_link_needs_new_snapshot(self):
        src = self.store()
        other = self.store(dict(self.req, prior=[]))
        self.cli("capture", data=[r.item(r.K1, evidence=src)])
        snapshot = self.cli("inbox")["batch"]
        self.cli("capture", data=[r.item(r.K1, evidence=other)])
        r.act(self.a, "stale001", batch=snapshot, votes={r.K1: "operator"})
        self.cli("decide", "--event", "stale001", ok=False)
        self.assertNotIn(r.K1, self.page.read_text())

    def test_separate_topics_keep_evidence_and_old_snapshot_cannot_apply(self):
        src = self.store()
        self.cli("capture", data=[r.item(r.K1, evidence=src), r.item(r.K4, evidence=src)])
        first = self.cli("inbox")
        self.assertEqual(len(first["shared_topics"]), 1)
        r.act(self.a, "collide1", batch=first["batch"], votes={r.K1: "operator", r.K4: "operator"})
        self.cli("decide", "--event", "collide1", ok=False)
        self.assertFalse(self.cli("trail")["rulings"])
        new = r.K4.replace("COLOR", "MATERIAL")
        self.cli("capture", data=dict(batch=first["batch"], rekey={r.K4: new}))
        second = self.cli("inbox")
        self.assertEqual(first["evidence"], second["evidence"])
        self.assertNotEqual(first["batch"], second["batch"])
        self.cli("decide", "--event", "collide1", ok=False)
        self.cli("capture", data=[r.item(r.K4, evidence=src)], ok=False)
        r.act(self.a, "fixed001", batch=second["batch"], votes={r.K1: "operator", new: "operator"})
        self.cli("decide", "--event", "fixed001")
        self.assertIn(new, self.page.read_text())
        self.cli("check")

    def test_draft_rekey_is_atomic(self):
        self.cli("capture", data=[r.item(r.K1), r.item(r.K2)])
        one = self.cli("inbox")
        for mapping in [{r.K1: r.K2}, {r.K1: r.K3}, {r.K1: r.K1}, {r.K2: "invalid"}]:
            self.cli("capture", data=dict(batch=one["batch"], rekey=mapping), ok=False)
            self.assertEqual(one, self.cli("inbox"))

    def test_claude_human_filter_and_tool_result(self):
        path = self.base / (D + ".jsonl")
        def row(ident, role, body, **options):
            obj = dict(type=role, uuid=ident, timestamp=STAMP, sessionId=D, message=dict(role=role, content=body),
                       **options)
            with path.open("a") as f:
                f.write(json.dumps(obj) + "\n")
        row("a0", "assistant", [dict(type="text", text="Earlier option.")])
        row("a1", "assistant", "shadow", isSidechain=True)
        row("a2", "user", "summary", isCompactSummary=True)
        row("a3", "user", "automated", origin={"kind": "tool"})
        row("a4", "user", "Pick one.", origin={"kind": "human"})
        row("a5", "assistant", [dict(type="tool_use", id="x1", name="sample")])
        row("a6", "user", [dict(type="tool_result", tool_use_id="x1", is_error=True)])
        result = self.cli("locate", data=dict(path=str(path), process=True))
        a, b = [x["address"] for x in result["events"]]
        c, d = [x["address"] for x in result["process"]]
        req = dict(log=result["log"], reply=dict(address=b), prior=[dict(address=a)], process=[dict(call=c, result=d)])
        res = self.cli("resolve", data=[req])
        self.assertTrue(res["packets"][0]["process"][0]["reported_error"])
        self.assertFalse(self.cli("trail")["rulings"])
        req["prior"] = [dict(address=self.m["early"])]
        self.cli("collect", data=[req], ok=False)
