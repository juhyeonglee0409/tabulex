"""Compatibility tests for a populated, unbound decision tree and its first optional review."""
from pathlib import Path
import hashlib
import json
import re
from unittest.mock import patch

import test_onboarding as onboarding
import test_review as r
import test_tabulex as old

t = r.t
SCRIPT = "scripts/tabulex.py"
CI = ".github/workflows/decisions.yml"
CONFIG = "docs/decisions/config.yml"
ACTIVE = "docs/decisions/" + old.A + ".md"
DRAFT = "docs/decisions/inactive/" + old.B + ".md"


class Upgrade(onboarding.Project):
    """Use fictional records. No distribution, owner history or external service is needed."""

    def put(self, key, raw):
        dest = self.root / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw if isinstance(raw, bytes) else raw.encode())

    def populate(self, lang="en", extended=False):
        self.cli("init", "--lang", lang, *(["--extended"] if extended else []))
        area = "Workflow" if lang == "en" else "작업 방식"
        self.put("AGENTS.md", "# Local guide\n\nKeep this paragraph.\n")
        self.put("docs/STATUS.md", old.STATE if lang == "en" else f"상태: 진행 중 ({old.TODAY} 확인)\n")
        self.put(CONFIG, (self.root / CONFIG).read_bytes() + b"\n# Locally maintained settings\n")
        for path, key, state in ((ACTIVE, old.A, "accepted"), (DRAFT, old.B, "proposed")):
            data = old.record(key, status=state, by="Owner" if lang == "en" else "사용자",
                              rules=("Use the small format.", "Keep the margin."))
            data = data.replace("area: Work\n", "area: " + area + "\n")
            if lang == "ko":
                data = data.replace("Owner's words:", "확정 원문:")
            self.put(path, data)
        if extended:
            guide = Path(t.__file__).parent / "template-extended/EXTENDED.md"
            blocks = re.findall(r"```markdown\n(.*?)```", guide.read_text(encoding="utf-8"), re.S)
            for folder, content in zip(("research", "releases", "decisions"), blocks[:3]):
                key = re.search(r"\nid: (\w+)", content)[1]
                self.put(f"docs/{folder}/{key}.md", content)
        self.cli("build")
        self.cli("check")
        self.put(SCRIPT, "# Different installed copy\n")
        self.put(CI, "# Preserve the local CI header\n# check --base\n")
        return self.snapshot()

    def replace_pair(self):
        self.put(SCRIPT, Path(t.__file__).read_bytes())
        self.put(CI, (self.root / CI).read_bytes().replace(b"check --base", b"check --documents --base"))
        self.cli("check", "--documents")
        self.assertEqual(self.cli("doctor")["state"], "documents")

    def designate(self):
        self.say(self.cli("doctor")["phrase"])
        plan = self.cli("trust", "--prepare", "--phrase")
        self.marker(plan)
        self.finish(plan)
        self.cli("check", "--authority")
        return t.book_for(self.root, t.load_config(self.root))

    def commit_baseline(self):
        old.Case.git(self, "add", "-f", ".")
        old.Case.git(self, "commit", "-qm", "Fixture")

    def test_setup_leaves_both_different_and_missing_copies_alone(self):
        before = self.populate()
        for absent in (False, True):
            if absent:
                (self.root / SCRIPT).unlink()
                before.pop(SCRIPT)
            for extra in ([], ["--dry-run"]):
                self.assertIn("does not upgrade", self.cli("setup", *extra, code=1))
                self.assertEqual(self.snapshot(), before)
                self.unbound()

    def test_document_upgrade_and_rollback_keep_the_original_tree(self):
        for lang in ("en", "ko"):
            self.root = self.new("local-" + lang)
            before = self.populate(lang)
            self.replace_pair()
            self.cli("build")
            self.cli("check", "--authority", code=1)
            # This fixture manually swaps in a different program, with no
            # supported MIT predecessor. Undo its local client files as part
            # of the manual downgrade. Never exclude them from the snapshot.
            expected = t.watch_plan(self.root)[1]
            self.assertEqual(self.cli("setup")["state"], "documents")
            self.unbound()
            for name, raw in expected.items():
                path = self.root / name
                self.assertTrue(path.is_relative_to(self.base))
                self.assertNotIn(name, before)
                self.assertEqual(path.read_bytes(), raw)
                if name in t.CLIENT_FILES.values():
                    path.unlink()
            for name in (SCRIPT, CI):
                self.put(name, before[name])
            self.assertEqual(self.snapshot(), before)

    def test_binding_records_baseline_without_retrospective_approval(self):
        self.populate("ko")
        self.replace_pair()
        before = self.snapshot()
        b = self.designate()
        self.assertEqual(b["legacy"], {k: hashlib.sha256(before[k]).hexdigest() for k in (ACTIVE, DRAFT)})
        for field in ("rows", "applied", "basis", "inheritance"):
            self.assertFalse(b.get(field))
        self.cli("handoff")
        self.cli("build")
        before[CONFIG] += b"\ntrust-project: " + json.dumps(b["project"]).encode() + b"\n"
        self.assertEqual(before, self.snapshot())

    def test_first_new_ruling_preserves_extended_records_and_pending_decision(self):
        self.populate(extended=True)
        self.commit_baseline()
        self.replace_pair()
        b = self.designate()
        before = self.snapshot()
        with patch.object(r, "PROJECT", b["project"]):
            r.act(self.path, "first-review", direct={
                r.K1: dict(item=r.item(r.K1, area="Workflow"), verdict="session")})
            self.cli("decide", "--event", "first-review")
        self.cli("check", "--documents", "--base", "HEAD", "--exact")
        self.cli("check", "--authority")
        self.cli("done", "DL_PRINT_SIZE_20260502_007")
        self.cli("impact", "RS_PRINT_SIZE_20260501_001")
        after = t.book_for(self.root, t.load_config(self.root))
        self.assertEqual(after["legacy"], b["legacy"])
        self.assertEqual(set(after["rows"]), {r.K1})
        self.assertFalse(after.get("inheritance"))
        for k in before:
            if k != "docs/decisions/CURRENT.md":
                self.assertEqual(before[k], (self.root / k).read_bytes(), k)
        self.assertTrue((self.root / t.VIEW).is_file())

    def test_compare_with_the_old_commit_catches_a_rewritten_rule_after_rebuild(self):
        before = self.populate()
        self.commit_baseline()
        self.replace_pair()
        self.put(ACTIVE, before[ACTIVE].replace(b"Keep the margin.", b"Remove the margin."))
        self.cli("build")
        self.cli("check", "--documents")
        self.assertIn("rewritten (rule)", self.cli("check", "--documents", "--base", "HEAD", "--exact", code=1))

    def test_unbound_local_review_file_is_a_conflict_not_a_grant(self):
        self.populate()
        self.replace_pair()
        self.put(t.VIEW, b"{}\n")
        before = self.snapshot()
        self.cli("check", "--documents", code=1)
        self.cli("doctor", code=1)
        self.unbound()
        self.assertEqual(self.snapshot(), before)

    def test_preserve_history_directories_even_if_empty(self):
        self.populate()
        self.replace_pair()
        self.put(CONFIG, (self.root / CONFIG).read_bytes() + b"history:\n  - old-notes\n")
        self.assertIn("history names a missing", self.cli("check", "--documents", code=1))
        (self.root / "old-notes").mkdir()
        self.cli("check", "--documents")
        self.unbound()
