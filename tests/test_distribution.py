"""Exercise the release instructions with local Git projects and fictional records."""
import os
from pathlib import Path
import re
import subprocess
import sys
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NOTICE = Path("scripts/TABULEX-LICENSE.txt")


class Distribution(unittest.TestCase):
    def project(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        return root

    def execute(self, *args, cwd=ROOT, expected=0, env=None):
        p = subprocess.run([sys.executable, "-B", *args], cwd=cwd, capture_output=True, encoding="utf-8", env=env)
        self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def test_readme_install_lines_pin_the_candidate(self):
        version = self.execute("tabulex.py", "--version").strip().split()[-1]
        for suffix, option in (("", ""), (".ko", " --lang ko")):
            text = (ROOT / ("README" + suffix + ".md")).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"^git clone .*", text, re.M), [
                f'git clone --depth 1 --branch v{version} https://github.com/juhyeonglee0409/tabulex "$tabulex_dir"',
                'git clone --depth 1 --branch v1.7.6 https://github.com/juhyeonglee0409/tabulex "$dir"'])
            self.assertIn('python3 "$tabulex_dir/tabulex.py" setup' + option + "\n", text)
            self.assertIn('python3 "$dir/tabulex.py" init' + option + "\n", text)

    def test_project_license_preserved_in_all_four_install_modes(self):
        for lang in ("en", "ko"):
            for flags in ([], ["--extended"]):
                with self.subTest(lang=lang, flags=flags):
                    root = self.project()
                    (root / "LICENSE").write_bytes(b"Project owner's own terms\n")
                    self.execute("tabulex.py", "init", "--lang", lang, *flags, "--root", root)
                    self.assertEqual((root / "LICENSE").read_bytes(), b"Project owner's own terms\n")
                    self.assertEqual((root / NOTICE).read_bytes(), (ROOT / "LICENSE").read_bytes())
                    self.assertEqual((root / "scripts/tabulex.py").read_bytes(), (ROOT / "tabulex.py").read_bytes())

    def test_notice_collision_before_any_write(self):
        root = self.project()
        (root / NOTICE).parent.mkdir()
        (root / NOTICE).write_bytes(b"Keep this\n")
        names = list(sorted(root.rglob("*")))
        out = self.execute("tabulex.py", "init", "--root", root, expected=1)
        self.assertIn(NOTICE.as_posix(), out)
        self.assertEqual(names, list(sorted(root.rglob("*"))))
        self.assertEqual((root / NOTICE).read_bytes(), b"Keep this\n")

    def test_setup_preserves_project_terms_in_all_four_modes(self):
        for lang in ("en", "ko"):
            for extra in ([], ["--extended"]):
                with self.subTest(lang=lang, extra=extra):
                    root = self.project()
                    (root / "LICENSE").write_bytes(b"Project terms")
                    args = (ROOT / "tabulex.py", "setup", "--lang", lang, *extra)
                    self.assertIn(NOTICE.as_posix(), self.execute(*args, "--dry-run", cwd=root))
                    self.assertFalse((root / NOTICE).exists())
                    self.execute(*args, cwd=root)
                    self.assertEqual((root / "LICENSE").read_bytes(), b"Project terms")
                    self.assertEqual((root / NOTICE).read_bytes(), (ROOT / "LICENSE").read_bytes())

    def test_invalid_package_notice_rejected_before_writes(self):
        for command in ("init", "setup"):
            for kind in ("absent", "empty", "different", "link"):
                with self.subTest(command=command, kind=kind):
                    root, source = self.project(), self.project()
                    for file in ("tabulex.py", "LICENSE"):
                        shutil.copy2(ROOT / file, source / file)
                    shutil.copytree(ROOT / "template", source / "template")
                    notice = source / "template" / NOTICE
                    notice.unlink()
                    if kind == "link":
                        notice.symlink_to(source / "LICENSE")
                    if kind in ("empty", "different"):
                        notice.write_bytes(b"" if kind == "empty" else b"other")
                    result = self.execute(source / "tabulex.py", command, cwd=root, expected=1)
                    self.assertIn(NOTICE.name, result)
                    self.assertEqual([x.name for x in root.iterdir()], [".git"])

    def test_notices_follow_a_standalone_script(self):
        src = (ROOT / "tabulex.py").read_text(encoding="utf-8")
        terms = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(terms.startswith("MIT License\n\nCopyright (c) 2026 juhyeonglee0409\n"))
        self.assertIn("SPDX-License-Identifier: MIT", src)
        self.assertIn(NOTICE.name, src)
        header = src.splitlines()[4:4 + len(terms.splitlines())]
        self.assertEqual(header, ["# " + line if line else "#" for line in terms.splitlines()])
        self.assertEqual((ROOT / "template" / NOTICE).read_bytes(), (ROOT / "LICENSE").read_bytes())

    def test_readme_demo_in_isolation(self):
        for suffix, options in (("", []), (".ko", ["--lang", "ko"])):
            text = (ROOT / ("README" + suffix + ".md")).read_text(encoding="utf-8")
            command = re.findall(r"^python3 (demo/scope.py.*)", text, re.M)
            self.assertEqual(command, [" ".join(["demo/scope.py", *options])])
            with tempfile.TemporaryDirectory() as temp:
                sentinel = Path(temp) / "original"
                sentinel.write_text("untouched", encoding="utf-8")
                env = dict(os.environ, TMPDIR=temp, GIT_DIR=str(sentinel), GIT_WORK_TREE=temp)
                out = self.execute("demo/scope.py", *options, env=env)
                self.assertEqual(re.findall(r"check: (\d+) blocked, (\d+) warnings", out),
                                 [("0", "0"), ("0", "0"), ("1", "0")])
                self.assertEqual(list(Path(temp).iterdir()), [sentinel])
                self.assertEqual(sentinel.read_bytes(), b"untouched")

    def test_readme_sample_renders_scope_in_both_languages(self):
        for lang, suffix in (("en", ""), ("ko", ".ko")):
            root = self.project()
            self.execute("tabulex.py", "init", "--lang", lang, "--root", root)
            text = (ROOT / ("README" + suffix + ".md")).read_text(encoding="utf-8")
            sample = re.search(r"\x60{3}markdown\n(---\n.*?)\x60{3}", text, re.S)[1]
            key = re.search(r"^id: (\S+)", sample, re.M)[1]
            doc = root / "docs/decisions" / (key + ".md")
            doc.write_text(sample, encoding="utf-8")
            self.execute("scripts/tabulex.py", "build", cwd=root)
            self.execute("scripts/tabulex.py", "check", cwd=root)
            current = (doc.parent / "CURRENT.md").read_text(encoding="utf-8")
            self.assertIn(re.search(r'^scope: "(.*)"$', sample, re.M)[1], current)
            self.assertIn(key, current)
