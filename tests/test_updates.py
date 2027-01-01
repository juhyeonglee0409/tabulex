"""Exercise a managed update with two fictional, byte-pinned builds."""
from pathlib import Path
from unittest.mock import patch
import unittest
import shutil
import test_integrated

t = test_integrated.t


class Updates(unittest.TestCase):
    git = test_integrated.LocalSetup.git
    install = test_integrated.LocalSetup.install
    # Each case uses a disposable observer with the current schema.
    def setUp(self):
        test_integrated.LocalSetup.setUp(self)
        self.exe = self.root/t.TARGET_SCRIPT
        self.store = self.root/t.LOCAL_WATCH

    def prepare(self):
        old = Path(t.__file__).read_bytes()+b"\n# fixture\n"
        shutil.copytree(Path(t.__file__).parent/"template", self.base/"template")
        fake = self.base/"tabulex.py"
        fake.write_bytes(old)
        with patch.object(t, "__file__", str(fake)):
            self.install()
        pin = t.digest(old)
        env = patch.dict(t.PREVIOUS_OBSERVERS, {pin:"prior"})
        env.start()
        self.addCleanup(env.stop)
        self.files = [self.exe, self.store/"runner.py", self.store/"install.json",
                      *(self.root/k for k in t.CLIENT_FILES.values()), self.root/".git/hooks/post-commit"]
        return self.snapshot()

    def snapshot(self):
        return {f:(f.read_bytes(), f.stat().st_mode) for f in self.files}

    def test_observer_update_rollback_and_repeat(self):
        before = self.prepare()
        original = (self.store/"events.db").read_bytes()
        self.args.dry_run = True
        self.assertEqual(self.install()["update_from"], "prior")
        self.assertEqual(before, self.snapshot())
        self.args.dry_run = False
        self.install()
        self.assertEqual(self.exe.read_bytes(), Path(t.__file__).read_bytes())
        self.assertEqual((self.store/"events.db").read_bytes(), original)
        self.assertEqual(self.install()["connections"]["local"], "enabled")
        self.assertEqual(t.rollback_project(self.root, self.args)["restored"], "prior")
        self.assertEqual(before, self.snapshot())
        self.install()
        self.assertEqual((self.store/"events.db").read_bytes(), original)

    def test_updated_client_cannot_be_overwritten(self):
        self.prepare()
        (self.root/t.CLIENT_FILES["claude"]).write_text("{}")
        before = self.snapshot()
        with self.assertRaises(t.SetupError):
            self.install()
        self.assertEqual(before, self.snapshot())

    def test_mid_update_failure_restores_owned_files(self):
        before = self.prepare()
        original = t.change_file
        def interrupted(path, *args):
            if path == self.store/"install.json":
                raise OSError("test")
            original(path, *args)
        with patch.object(t, "change_file", interrupted), self.assertRaises(OSError):
            self.install()
        self.assertEqual(before, self.snapshot())
