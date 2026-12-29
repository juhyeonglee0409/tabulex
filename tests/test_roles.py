"""Fictional role histories on disposable, offline projects."""
import copy
import json
import unittest

import test_inheritance as old
import test_review as r
import test_transcript as m

t = r.t
UNIT, SECOND = r.K1 + "#1", r.K1 + "#2"


class Roles(unittest.TestCase):
    cli, vote, change, units = old.Inheritance.cli, old.Inheritance.vote, old.Inheritance.change, old.Inheritance.units
    direct, transition = old.Inheritance.direct, old.Inheritance.transition

    def setUp(self):
        old.Inheritance.setUp(self)
        self.vote()
        self.src = self.base / (m.C + ".jsonl")
        r.append(self.src, {"id": m.C}, "session_meta")
        m.message(self.src, "ask", "Use blue.")
        m.message(self.src, "offer", "Keep blue.\nAnother idea.", "assistant")
        m.message(self.src, "draft", "1. Keep blue.\n   A_*.txt", "assistant")
        m.message(self.src, "sent", "1\\. Keep blue.\\\n&#x20;  A\\_\\*.txt\nI agree to blue.")
        m.message(self.src, "wrong", "1\\. Keep only blue.\\\n&#x20;  A\\_\\*.txt")
        m.message(self.src, "narrow", "1. Keep blue.")
        m.message(self.src, "later", "Yes to the earlier idea.")
        m.message(self.src, "rest", "We can add a date.", "assistant")
        self.refresh()
        self.step = dict(draft=self.ref("draft"), via=self.ref("sent", "1-2"))
        self.part = dict(part="Private scope", proposal=self.ref("offer", "1"), relays=[self.step], adoption=None)
        self.direct_vote = dict(mode="direct", reach="part")

    def refresh(self):
        out = self.cli("locate", data=dict(path=str(self.src), process=True))
        self.events = {e["address"]["id"]: e["address"] for e in out["events"] + out["process"]}
        self.log = out["log"]

    def ref(self, name, lines="*"):
        return dict(log=self.log, address=self.events[name], lines=lines)

    def prepare(self, entry=None, ok=True, key=UNIT):
        return self.cli("roles-plan", data={key: [entry or self.part]}, ok=ok)

    def record(self, name="credit01", entry=None, key=UNIT):
        return self.vote(name, roles=self.prepare(entry, key=key)["plan"])

    def test_private_receipt_and_no_implicit_authority(self):
        before = self.page.read_bytes(), self.units(), self.cli("trail")["rulings"]
        plan = self.prepare()
        self.assertEqual(self.cli("roles"), {})
        r0 = self.vote("record01", roles=plan["plan"])
        self.assertEqual([r0[k] for k in ("changed", "files", "authority_changes")], [0, 0, 0])
        self.assertTrue(self.cli("decide", "--event", "record01")["already_applied"])
        self.assertEqual(before, (self.page.read_bytes(), self.units(), self.cli("trail")["rulings"]))
        self.assertTrue(self.cli("roles", "--event", "record01")["matched"])
        self.assertTrue(self.cli("trail", "--event", "record01")["verified"])
        view = self.cli("handoff")["roles"]
        self.assertEqual(set(view), {UNIT})
        f = view[UNIT]["findings"][0]
        self.assertEqual((f["proposer"], f["relays"][0]["sender"], f["adopter"]), ("Codex", "user", None))
        self.assertEqual(f["relays"][0]["match"], "codex-formatting")
        self.assertEqual(self.cli("roles")[UNIT]["parts"], ["Private scope"])
        for forbidden in ("Private scope", "Keep blue.", str(self.base), m.C, "jsonl"):
            self.assertNotIn(forbidden, str(view))
        self.assertNotIn("I agree to blue.", (t.private_folder(self.root) / "book.json").read_text())

    def test_delivery_cannot_be_a_vote_or_origin(self):
        via = self.ref("sent", "2")
        self.prepare(dict(self.part, proposal=via), ok=False)
        self.prepare(dict(self.part, adoption=dict(mode="reply", reach="part", reply=via)), ok=False)
        self.prepare(dict(self.part, adoption=dict(mode="direct", reach="part")), ok=False)
        self.prepare(dict(self.part, adoption=dict(mode="relay-reply", reach="part", reply=via)), ok=False)
        self.prepare(dict(self.part, adoption=dict(mode="relay-reply", reach="part", reply=self.ref("sent"))), ok=False)
        self.record()
        self.prepare(dict(self.part, proposal=via, relays=[], adoption=self.direct_vote), key=SECOND, ok=False)

    def test_explicit_extra_line_or_later_reply_can_count(self):
        for answer in (self.ref("sent", "3"), self.ref("later")):
            item = dict(self.part, adoption=dict(mode="relay-reply", reach="part", reply=answer))
            f = self.prepare(item)["findings"][UNIT][0]
            self.assertEqual(f["adopter"], "user")
            self.assertEqual(len(f["relays"]), 1)
        self.prepare(dict(self.part, adoption=dict(mode="relay-reply", reach="part", reply=self.ref("ask"))), ok=False)

    def test_reply_to_named_earlier_proposal_and_direct_instruction(self):
        one = dict(self.part, relays=[], adoption=dict(mode="reply", reach="bundle", reply=self.ref("later")))
        two = dict(part="green", proposal=self.ref("ask"), relays=[], adoption=self.direct_vote)
        data = self.cli("roles-plan", data={UNIT: [one, two]})
        self.assertEqual([(x["proposer"], x["adopter"], x["reach"]) for x in data["findings"][UNIT]],
                         [("Codex", "user", "bundle"), ("user", "user", "part")])
        self.vote("twoparts", roles=data["plan"])
        self.assertEqual(self.units()[0]["authority"], "inherited")
        self.cli("roles-plan", data={UNIT: [one, one]}, ok=False)

    def test_unknown_origin_or_missing_draft_never_infers_a_writer(self):
        p = dict(self.part, proposal=None, relays=[dict(self.step, draft=None)])
        f = self.prepare(p)["findings"][UNIT][0]
        self.assertIsNone(f["proposer"])
        self.assertIsNone(f["relays"][0]["writer"])
        self.assertIsNone(f["relays"][0]["match"])
        self.assertIsNone(f["adopter"])
        self.prepare(dict(p, relays=[]), ok=False)

    def test_changed_dropped_reversed_or_wrong_speaker(self):
        for mid in ("wrong", "narrow", "draft", "ask"):
            self.prepare(dict(self.part, relays=[dict(self.step, via=self.ref(mid))]), ok=False)
        self.prepare(dict(self.part, relays=[dict(self.step, draft=self.ref("sent"))]), ok=False)
        self.prepare(dict(self.part, proposal=self.ref("rest")), ok=False)
        self.prepare(dict(self.part, relays=[self.step, self.step]), ok=False)
        self.prepare(dict(self.part, proposal=self.ref("offer", "1,2")), ok=False)
        for mid in ("ask", "offer"):
            self.prepare(dict(self.part, relays=[], adoption=dict(mode="reply", reach="part", reply=self.ref(mid))), ok=False)

    def test_form_question_is_not_the_operators_idea(self):
        qid = json.dumps(["request_user_input_async", "pick", 0])
        m.call(self.src, "function_call", "pick", name="request_user_input_async", status="completed",
               arguments=json.dumps({"questions": [{"title": "Blue?"}, {"title": "Green?"}]}))
        m.message(self.src, "answer", "<" + t.FORM_TAG + ">" + json.dumps([
            dict(questionItemId=qid, question="Blue?", answer="Yes")]) + "</" + t.FORM_TAG + ">")
        self.refresh()
        a = self.events["pick"]
        q = dict(log=self.log, address=a, item=0)
        reply = dict(log=self.log, address=self.events["answer"], questions=[a], select=[qid])
        part = dict(self.part, proposal=q, relays=[], adoption=dict(mode="form", reach="exception", reply=reply))
        self.record(entry=part)
        f = self.cli("roles")[UNIT]["findings"][0]
        self.assertEqual((f["proposer"], f["adopter"], f["reach"]), ("Codex", "user", "exception"))
        self.prepare(dict(part, proposal=dict(q, item=1)), ok=False)
        self.prepare(dict(part, proposal=reply, adoption=self.direct_vote), ok=False)
        self.prepare(dict(part, adoption=dict(part["adoption"], mode="reply")), ok=False)

    def test_session_attribution_requires_its_own_real_ruling(self):
        session = dict(mode="session", reach="part", event="takeblue")
        entry = dict(self.part, adoption=session)
        self.prepare(entry, ok=False)
        self.change("takeblue", 1, "session")
        self.record(entry=entry)
        self.assertEqual(self.cli("roles")[UNIT]["findings"][0]["adopter"], "session")
        self.prepare(dict(entry, adoption=dict(session, event="credit01")), ok=False)
        self.change("pauseblue", 1, "hold", old="takeblue")
        self.assertFalse(self.cli("roles")[UNIT]["head_unchanged"])
        self.record("credit02", entry)
        self.assertEqual(self.units()[0]["state"], "held")

    def test_current_decisions_and_unknown_ids(self):
        self.direct(r.K2, name="takefresh")
        self.record(entry=dict(self.part, adoption=dict(mode="session", reach="part", event="takefresh")), key=r.K2)
        self.assertEqual(self.cli("roles")[r.K2]["findings"][0]["adopter"], "session")
        for key in (r.K1, r.K2 + "#1", r.K1 + "#0", r.K1 + "#3", r.K1 + "#", r.K3):
            self.prepare(key=key, ok=False)

    def test_revision_keeps_prior_sources_and_blocks_stale_plans(self):
        p = self.prepare()["plan"]
        self.record()
        self.vote("oldagain", roles=p, ok=False)
        self.record("credit02", dict(self.part, proposal=None))
        self.assertIsNone(self.cli("roles")[UNIT]["findings"][0]["proposer"])
        self.assertEqual(self.cli("roles", "--event", "credit01")["plan"]["findings"][UNIT][0]["proposer"], "Codex")
        p = self.prepare()["plan"]
        self.change("pauseblue", 1, "hold")
        self.vote("stalehead", roles=p, ok=False)

    def test_no_mixed_authority_and_no_cross_generation(self):
        p = self.prepare()["plan"]
        self.vote("mixedlst", roles=p, authority={UNIT: dict(previous="inherit-01", verdict="operator")}, ok=False)
        self.assertEqual(self.cli("roles"), {})
        self.record()
        stale = self.prepare()["plan"]
        self.transition()
        self.vote("badlater", path=self.b, roles=stale, ok=False)
        self.assertEqual(self.cli("handoff")["roles"][UNIT]["event"], "credit01")
        self.assertTrue(self.cli("roles", "--event", "credit01")["matched"])

    def test_unavailable_sources_block_new_review_but_not_history(self):
        p = self.prepare()["plan"]
        raw = self.src.read_bytes()
        self.src.write_bytes(raw.replace(b"Keep blue.", b"Keep red. "))
        self.vote("badsourc", roles=p, ok=False)
        self.assertEqual(self.cli("roles"), {})
        self.src.write_bytes(raw)
        self.vote("repaired", roles=p)
        self.src.rename(self.base / "other.jsonl")
        self.cli("roles", "--event", "repaired", ok=False)
        self.assertEqual(self.cli("handoff")["roles"][UNIT]["event"], "repaired")

    def test_snapshot_and_pointer_tampering(self):
        self.record()
        b = t.book_for(self.root, t.load_config(self.root))
        for target in ("plan", "pointer"):
            bad = copy.deepcopy(b)
            if target == "plan":
                token = bad["history"][-1]["action"]["roles"]
                bad["role_plans"][token]["plan"]["findings"][UNIT][0]["adopter"] = "user"
            else:
                bad["roles"][UNIT] = "credit02"
            t.store_book(self.root, bad)
            self.cli("handoff", ok=False)

    def test_sealed_paste_and_source_boundaries(self):
        path = self.base / (m.D + ".jsonl")
        reminder = "<system-reminder>Keep green.</system-reminder>\n"
        paste = '<pasted_content id="z1">\nKeep blue.\n</pasted_content id="z1">\n'
        def put(i, s, origin="human", when="2025-01-01T13:00:01Z", **opts):
            body = [dict(type="text", text=reminder), dict(type="text", text=s)]
            with path.open("a") as f:
                f.write(json.dumps(dict(type="user", sessionId=m.D, uuid=i, timestamp=when,
                                        message=dict(role="user", content=body), origin=dict(kind=origin), **opts)) + "\n")
        put("bounded", paste)
        put("duplicate", paste + paste)
        put("reminder", paste + "Yes")
        put("foreign", paste, origin="tool")
        put("mismatch", paste.replace('id="z1"', 'id="xx"', 1))
        put("fork", paste, isSidechain=True)
        put("early", paste, when=m.STAMP)
        self.assertEqual(t.locate(dict(path=str(path)))["events"], [])
        result = self.cli("locate", data=dict(path=str(path), pastes=True))
        self.assertFalse(result["events"])
        self.assertEqual([x["address"]["id"] for x in result["pastes"]], ["bounded", "early"])
        for i, row in enumerate(result["pastes"]):
            via = dict(log=result["log"], address=row["address"])
            item = dict(self.part, relays=[dict(draft=self.ref("offer", "1"), via=via)])
            if not i:
                self.record(entry=item)
                self.assertEqual(self.cli("roles")[UNIT]["findings"][0]["relays"][0]["match"], "same-lines")
                self.prepare(dict(self.part, proposal=via, relays=[], adoption=self.direct_vote), ok=False)
                self.cli("resolve", data=[dict(log=result["log"], reply=dict(address=row["address"]))], ok=False)
            else:
                self.prepare(item, ok=False)

    def test_bounded_relay_search_and_ambiguity(self):
        window = dict(path=str(self.src), first=1, last=20)
        def find(via, w=window):
            return self.cli("relay-search", data=dict(via=via, sources=[w, w]))["candidates"]
        hit, = find(self.step["via"])
        self.assertEqual(hit["draft"]["address"], self.events["draft"])
        self.assertEqual(hit["match"], "codex-formatting")
        self.assertFalse(find(self.ref("wrong")))
        self.assertFalse(find(self.step["via"], dict(window, first=5)))
        self.assertFalse(self.cli("roles"))
        m.message(self.src, "again", "1. Keep blue.\n   A_*.txt", "assistant")
        m.message(self.src, "third", "1. Keep blue.\n   A_*.txt")
        self.refresh()
        self.assertEqual(len(find(self.step["via"])), 1)
        self.assertEqual([h["draft"]["address"]["id"] for h in find(self.ref("third"))], ["draft", "again"])
        self.cli("relay-search", data=dict(via=self.ref("again"), sources=[window]), ok=False)
        self.cli("relay-search", data=dict(via=self.ref("third"), sources=[]), ok=False)
        self.assertFalse(self.cli("roles"))

    def test_unrelated_consent_cannot_precede_a_new_condition(self):
        old_reply = dict(mode="reply", reply=self.ref("later"), target=self.ref("offer"), reach="implementation")
        self.prepare(dict(self.part, proposal=self.ref("rest"), relays=[], adoption=old_reply), ok=False)
        self.prepare(dict(self.part, proposal=self.ref("offer"), relays=[],
                          adoption=dict(old_reply, target=self.ref("rest"))), ok=False)
        self.cli("roles-plan", data={UNIT: [self.part], SECOND: [dict(
            self.part, proposal=self.ref("sent"), relays=[], adoption=self.direct_vote)]}, ok=False)
        self.assertFalse(self.cli("roles"))
