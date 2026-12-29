"""Exercise a historical reader that points to one of its own generated pages."""
import unittest
import os
from unittest.mock import patch

import test_review as r
from test_review import K1, K2, act, item, t


class Migration(unittest.TestCase):
    setUp, cli, direct = r.Review.setUp, r.Review.cli, r.Review.direct

    def test_cold_rebuild_of_referenced_index(self):
        self.direct(rule="Read `docs/decisions/CURRENT.md` before editing.")
        history = self.cli("trail")
        before = self.page.read_bytes()
        self.page.unlink()
        self.cli("check", ok=False)
        self.cli("build")
        self.assertEqual(self.page.read_bytes(), before)
        self.assertEqual(self.cli("trail"), history)
        self.cli("check")

    def test_missing_unmanaged_reference_still_blocks_rebuild(self):
        path = self.d.parent / "guide.md"
        path.write_text("The actual guide.")
        self.direct(rule="Read `docs/decisions/CURRENT.md` and `docs/guide.md`.")
        path.unlink()
        self.page.unlink()
        reason = self.cli("build", ok=False)
        self.assertIn("docs/guide.md", reason)
        self.assertNotIn("missing file: docs/decisions/CURRENT.md", reason)
        self.assertFalse(self.page.exists())
        path.write_text("The actual guide.")
        self.cli("build")
        self.cli("check")

    def test_lookalike_reference_is_not_a_page(self):
        for i, path in enumerate(("docs/CURRENT.md", "docs/decisions/areas/Unknown.md",
                                  "docs/decisions/CURRENT.md.bak", "x/docs/decisions/CURRENT.md")):
            event = "mistaken-" + str(i)
            act(self.a, event, direct={K1: dict(item=item(K1, "Read `" + path + "`."), verdict="session")})
            self.assertIn(path, self.cli("decide", "--event", event, ok=False))
        self.assertFalse(self.cli("trail")["rulings"])

    def area_setup(self):
        previous = self.root
        self.root = self.base / "second"
        self.d = self.root / t.FOLDER
        self.d.mkdir(parents=True)
        (self.d / "config.yml").write_text(
            "areas: [Work, Printing]\nalways-read: [Work]\nowner: Owner\nlanguage: en\n")
        self.page = self.d / "CURRENT.md"
        (self.d.parent / "STATUS.md").write_bytes((previous / "docs/STATUS.md").read_bytes())
        self.cli("build")
        r.user(self.a, "msg_second")
        act(self.a, "register2", "bind", root=str(self.root), grant="msg_second")
        with patch.dict(os.environ, CODEX_THREAD_ID=r.A):
            self.cli("bind", "--session", str(self.a), "--event", "register2",
                     "--grant", "msg_second", "--project", r.PROJECT)
        acct = item(K2, "Read `docs/decisions/areas/Printing.md` before printing.")
        act(self.a, "two-areas", direct={K1: dict(item=item(K1, area="Printing"), verdict="session"),
                                         K2: dict(item=acct, verdict="session")})
        self.cli("decide", "--event", "two-areas")
        return self.d / "areas/Printing.md"

    def test_area_reference_and_full_regeneration(self):
        area = self.area_setup()
        before = (area.read_bytes(), self.page.read_bytes())
        area.unlink()
        self.page.unlink()
        self.cli("build")
        self.assertEqual((area.read_bytes(), self.page.read_bytes()), before)
        self.cli("check")

    def test_dangling_reference_to_disappearing_area(self):
        area = self.area_setup()
        before = area.read_bytes()
        act(self.a, "remove-area", hold={K1: "two-areas"})
        self.assertIn("Printing.md", self.cli("decide", "--event", "remove-area", ok=False))
        self.assertEqual(area.read_bytes(), before)
        self.assertFalse(self.cli("handoff")["held"])
        act(self.a, "both-held", hold={K1: "two-areas", K2: "two-areas"})
        self.cli("decide", "--event", "both-held")
        self.assertFalse(area.exists())
        self.cli("check")

    def test_changed_decision_does_not_become_a_generated_page(self):
        self.direct(rule="Read `docs/decisions/CURRENT.md`.")
        record = self.d / (K1 + ".md")
        record.write_bytes(record.read_bytes() + b"\nUnreviewed change\n")
        self.page.unlink()
        self.cli("build", ok=False)
        self.assertFalse(self.page.exists())
