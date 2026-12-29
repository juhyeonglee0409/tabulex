"""Check what a reader can actually reproduce from either introduction."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class Reader(unittest.TestCase):
    def run_example(self, lang, stages):
        suffix = ".ko" if lang == "ko" else ""
        text = read("README" + suffix + ".md")
        command = re.search(r"^```sh\npython3 (demo/deploy.py[^\n]*)\n```", text, re.M)[1]
        args = ["demo/deploy.py"] + (["--lang", "ko"] if suffix else [])
        self.assertEqual(command.split(), args)
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            sentinel = base / "existing"
            sentinel.write_bytes(b"unrelated")
            env = dict(os.environ, TMPDIR=str(base), CODEX_HOME=str(sentinel), CODEX_THREAD_ID="outside",
                       GIT_DIR=str(base / "outside"), GIT_WORK_TREE=str(base / "other"))
            result = subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env,
                                    capture_output=True, encoding="utf-8", timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            actual = [line.split(" · ")[1:] for line in result.stdout.splitlines() if re.match(r"^[1-4]  ", line)]
            self.assertEqual(actual, stages)
            self.assertNotIn(str(base), result.stdout + result.stderr)
            self.assertNotIn("local-detail-", result.stdout + result.stderr)
            self.assertEqual(sentinel.read_bytes(), b"unrelated")
            self.assertEqual(list(base.iterdir()), [sentinel])

    def test_english_print_order(self):
        self.run_example("en", [["recorded", "active"], ["unconfirmed", "active"],
                                ["unconfirmed", "held"], ["unconfirmed", "active"]])

    def test_korean_print_order(self):
        self.run_example("ko", [["채택으로 기록", "유효"], ["미확인", "유효"],
                                ["미확인", "보류"], ["미확인", "유효"]])

    def test_example_record_and_impact_are_exact(self):
        sample_id = "DL_DEPLOY_20260612_001"
        for name in ("README.md", "README.ko.md"):
            text = read(name)
            sample = re.search(r"```markdown\n(.*?)```", text, re.S)[1]
            self.assertIn("id: " + sample_id, sample)
            self.assertIn('scope: "0.8.2 버전"' if ".ko." in name else 'scope: "Release 0.8.2"', sample)
            quote = "이번 버전은 테스트가 통과하면 바로 배포해 줘." if ".ko." in name else "For this release, deploy as soon as the tests pass."
            for source in (sample, read("demo/scope.py"), read("demo/deploy.py")):
                self.assertIn(quote, source)
            query = re.search(r"^python3 tabulex.py impact (\S+) --root example$", text, re.M)[1]
            result = subprocess.run([sys.executable, "-B", "tabulex.py", "impact", query, "--root", "example"],
                                    cwd=ROOT, capture_output=True, encoding="utf-8", check=True)
            self.assertIn("$ python3 scripts/tabulex.py impact " + query + "\n" + result.stdout + "```", read("example/README.md"))

    def test_bilingual_entry_points(self):
        for name in ("README", "DESIGN", "REVIEW-PILOT"):
            en, ko = (read(name + suffix) for suffix in (".md", ".ko.md"))
            for pattern in (r"^(#+) ", r"^\|", r"^```(\w*)", r"^\d+\. "):
                self.assertEqual(re.findall(pattern, en, re.M), re.findall(pattern, ko, re.M), name)
        for name in ("README.md", "README.ko.md"):
            text = read(name)
            self.assertEqual(re.findall(r"git clone .*?--branch (\S+)", text), ["v2.0.0-alpha.1", "v1.7.6"])
            self.assertLess(text.index("demo/deploy.py"), text.index("git clone"))
            self.assertIn("REVIEW-PILOT", text)
