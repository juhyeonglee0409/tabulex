"""Fresh Git projects and prior appointment settings, using fictional Desktop receipts."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from unittest.mock import patch

import test_review as r

t = r.t


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.new("작업 폴더")
        self.home = self.base / "separate home"
        self.path = self.home / "sessions" / "year" / "day" / ("rollout-sample-" + r.A + ".jsonl")
        self.path.parent.mkdir(parents=True)
        r.append(self.path, {"id": r.A}, "session_meta")
        env = patch.dict(os.environ, CODEX_HOME=str(self.home), CODEX_THREAD_ID=r.A, GIT_ALLOW_PROTOCOL="file")
        env.start()
        self.addCleanup(env.stop)

    def new(self, name):
        dest = self.base / name
        dest.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=dest, check=True)
        return dest

    def cli(self, *args, code=0):
        out = StringIO()
        with patch.object(sys, "argv", ["tool", *map(str, args), "--root", str(self.root)]), \
                redirect_stdout(out), redirect_stderr(out):
            try:
                result = t.main()
            except SystemExit as exc:
                result = exc.code
        text = out.getvalue()
        self.assertEqual(result, code, (args, text))
        if args[0] in ("setup", "doctor", "trust") and code != 2:
            for forbidden in (str(self.root), str(self.home), r.A, "private-owner-address", "private-owner-note"):
                self.assertNotIn(forbidden, text)
        return json.loads(text) if not code and text.startswith("{") else text

    def say(self, text="I designate this conversation for this project. private-owner-note", mid="private-owner-address"):
        r.append(self.path, {"type": "message", "role": "user", "id": mid,
                             "content": [{"type": "input_text", "text": text}]})

    def previous_setup(self, lang="en"):
        """An existing, unbound checkout from before the phrase default."""
        self.cli("setup", "--lang", lang)
        settings = self.root / t.FOLDER / "config.yml"
        raw = settings.read_bytes()
        suffix = b"\ninitial-appointment: phrase\n"
        self.assertTrue(raw.endswith(suffix))
        settings.write_bytes(raw[:-len(suffix)])
        self.assertFalse(self.cli("doctor")["phrase_required"])

    def start(self, lang="en", phrase=False):
        if phrase:
            self.cli("setup", "--lang", lang)
        else:
            self.previous_setup(lang)
        if phrase:
            self.say(self.cli("doctor")["phrase"])
        else:
            self.say()
        return self.cli("trust", "--prepare", "--phrase" if phrase else "--current")

    def marker(self, plan, **changes):
        values = {"type": "custom_tool_call", "name": "exec", "call_id": plan["event"] + "-native",
                  "status": "completed", "input": plan["first_line"] + "\nrun()"}
        r.append(self.path, dict(values, **changes))

    def finish(self, plan, code=0):
        cmd = shlex.split(plan["command"])
        self.assertEqual(cmd[:3], ["python3", "scripts/tabulex.py", "trust"])
        return self.cli(*cmd[2:], code=code)

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".git" not in p.parts}

    def unbound(self):
        self.assertFalse(t.private_folder(self.root).exists())
        self.assertNotIn("trust-project", t.load_config(self.root))


class Installation(Project):
    def test_preview_and_no_session_needed_in_both_languages(self):
        for lang in ("ko", "en"):
            self.root = self.new(lang)
            with patch.object(t, "session_file", side_effect=AssertionError), \
                    patch.object(t, "latest_user", side_effect=AssertionError), patch.dict(os.environ, CODEX_THREAD_ID=""):
                self.assertEqual(self.cli("doctor")["state"], "not_installed")
                preview = self.cli("setup", "--dry-run", "--lang", lang)
                self.assertEqual(self.snapshot(), {})
                self.assertFalse(t.private_folder(self.root).exists())
                self.assertTrue(preview["phrase_required"])
                # The nine shared files are fixed. Each locally detected app
                # also gets exactly one private hook file on a fresh checkout.
                clients = {".codex/hooks.json", ".claude/settings.local.json"}
                detected = {k for k in clients if (Path.home() / Path(k).parent).is_dir()}
                self.assertEqual(set(preview["create"]) & clients, detected)
                self.assertEqual(len(set(preview["create"]) - clients), 9)
                self.assertEqual(len(preview["create"]), 9 + len(detected))
                self.assertIn("scripts/TABULEX-LICENSE.txt", preview["create"])
                result = self.cli("setup", "--lang", lang)
                self.assertTrue(result["phrase_required"])
                self.assertEqual((result["language"], result["warnings"]), (lang, 1))
                start = self.snapshot()
                self.assertEqual(sorted(start), preview["create"])
                self.assertEqual(start["scripts/TABULEX-LICENSE.txt"], Path(t.__file__).with_name("LICENSE").read_bytes())
                self.assertEqual(start["scripts/tabulex.py"], Path(t.__file__).read_bytes())
                self.assertEqual(self.cli("setup", "--lang", lang)["state"], "documents")
                self.assertEqual(self.cli("doctor")["language"], lang)
                self.assertEqual(start, self.snapshot())
                self.unbound()

    def test_existing_guides_keep_bytes_and_mode(self):
        p = self.root / "AGENTS.md"
        p.write_bytes(b"local\r\nnotes")
        p.chmod(0o640)
        (self.root / "CLAUDE.md").write_bytes(b"@AGENTS.md\n")
        preview = self.cli("setup", "--dry-run")
        self.assertEqual(preview["append"], ["AGENTS.md", "CLAUDE.md"])
        self.cli("setup")
        self.assertTrue(p.read_bytes().startswith(b"local\r\nnotes\n\n"))
        self.assertEqual(p.stat().st_mode & 0o777, 0o640)
        self.assertEqual((self.root / "CLAUDE.md").read_text().count("@AGENTS.md"), 1)

    def test_link_to_same_local_guide_survives(self):
        p = self.root / "AGENTS.md"
        p.write_bytes(b"keep")
        link = self.root / "CLAUDE.md"
        link.symlink_to("AGENTS.md")
        self.cli("setup")
        self.assertTrue(link.is_symlink())
        self.assertNotIn("@AGENTS.md", p.read_text())
        self.assertEqual(self.cli("doctor")["state"], "documents")

    def test_extended_setup_and_default_setup_are_distinct(self):
        self.cli("setup", "--lang", "ko", "--extended")
        self.assertTrue(t.load_config(self.root)["extended"])
        self.assertEqual(self.cli("doctor")["state"], "documents")
        self.root = self.new("normal")
        self.cli("setup")
        start = self.snapshot()
        self.cli("setup", "--extended", code=1)
        self.assertEqual(start, self.snapshot())

    def test_installation_conflicts_leave_no_partial_changes(self):
        for n, key in enumerate(("docs/STATUS.md", "docs/decisions/old.md", "scripts/tabulex.py",
                                 "scripts/TABULEX-LICENSE.txt",
                                 ".github/workflows/decisions.yml", "AGENTS.md")):
            self.root = self.new("conflict" + str(n))
            dest = self.root / key
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(b"\xfflocal-only")
            start = self.snapshot()
            self.cli("setup", "--dry-run", code=1)
            self.cli("setup", code=1)
            self.assertEqual(start, self.snapshot())

    def test_no_write_through_external_links_or_shared_inode(self):
        out = self.base / "outside"
        out.write_text("keep")
        for n, key in enumerate(("docs", "AGENTS.md", "CLAUDE.md", "scripts", "shared")):
            self.root = self.new("links" + str(n))
            if key == "shared":
                os.link(out, self.root / "AGENTS.md")
            else:
                (self.root / key).symlink_to(self.base if key in ("docs", "scripts") else out)
            self.cli("setup", code=1)
            self.assertEqual(out.read_text(), "keep")
            self.assertFalse((self.base / "STATUS.md").exists())

    def test_invalid_project_or_subfolder_stays_untouched(self):
        for target in (self.base / "notgit", self.root / "subdir"):
            target.mkdir()
            self.root = target
            self.cli("setup", code=1)
            self.assertEqual(list(target.iterdir()), [])

    def test_setup_does_not_upgrade_a_different_copy(self):
        self.cli("setup")
        p = self.root / "scripts/tabulex.py"
        p.write_bytes(b"previous build")
        start = self.snapshot()
        self.cli("setup", code=1)
        self.cli("trust", "--prepare", "--current", code=1)
        self.assertEqual(start, self.snapshot())

    def test_validation_failure_restores_the_original_guides(self):
        (self.root / "AGENTS.md").write_bytes(b"mine")
        (self.root / "CLAUDE.md").write_bytes(b"ours")
        start = self.snapshot()
        real = t.check

        def fail(root, *args, **kwargs):
            result = real(root, *args, **kwargs)
            if root == self.root:
                result.errors.append("deliberately interrupted")
            return result

        with patch.object(t, "check", side_effect=fail):
            self.cli("setup", code=1)
        self.assertEqual(start, self.snapshot())
        self.assertFalse((self.root / "docs").exists())
        self.cli("setup")

    def test_file_appearing_during_setup_is_preserved(self):
        target = self.root / "scripts/tabulex.py"
        real = os.link

        def before_link(src, dst):
            if Path(dst) == target:
                target.write_text("written by someone else")
            return real(src, dst)

        with patch.object(t.os, "link", side_effect=before_link):
            self.cli("setup", code=1)
        self.assertEqual(self.snapshot(), {"scripts/tabulex.py": b"written by someone else"})

    def test_short_extra_and_repeated_options_are_rejected(self):
        for cmd in (("setup", "--dr"), ("setup", "--event", "some-event"), ("setup", "--lang", "ko", "--lang", "en"),
                    ("doctor", "--session", "file"), ("check", "--current")):
            self.cli(*cmd, code=2)
        self.assertEqual(self.snapshot(), {})


class Appointment(Project):
    def test_both_methods_both_languages_record_the_real_user_address_once(self):
        for lang in ("en", "ko"):
            for phrase in (False, True):
                self.root = self.new(lang + str(phrase))
                self.path.write_bytes(self.path.read_bytes().splitlines(keepends=True)[0])
                plan = self.start(lang, phrase)
                self.assertFalse(plan["bound"])
                self.assertFalse(plan["user_meaning_checked"])
                self.unbound()
                self.marker(plan)
                result = self.finish(plan)
                self.assertTrue(result["bound"])
                self.assertTrue(self.finish(plan)["already_applied"])
                self.assertTrue(self.cli("doctor")["this_session"])
                self.assertTrue(self.cli("trail", "--event", plan["event"])["verified"])
                book = t.book_for(self.root, t.load_config(self.root))
                self.assertEqual(len(book["history"]), 1)
                self.assertEqual(book["history"][0]["grant"]["id"], "private-owner-address")
                self.assertEqual(book["history"][0]["action"]["choice"], "phrase" if phrase else "current")
                self.assertNotIn("private-owner-note", t.canonical(book))
                for secret in (r.A, "private-owner-address", str(self.root), str(self.path), "private-owner-note"):
                    self.assertFalse(any(secret.encode() in data for data in self.snapshot().values()))
                self.assertEqual(self.cli("setup")["state"], "bound")

    def test_no_default_or_implicit_appointment(self):
        self.previous_setup()
        self.say()
        for cmd in ([], ["--prepare"], ["--current"], ["--prepare", "--current", "--phrase"],
                    ["--prepare", "--current", "--event", "other-id"], ["--event", "manual-id"]):
            self.cli("trust", *cmd, code=1)
            self.unbound()
        plan = self.cli("trust", "--prepare", "--current")
        self.finish(plan, code=1)
        self.unbound()

    def test_no_environment_and_no_transcript(self):
        self.previous_setup()
        with patch.dict(os.environ, CODEX_THREAD_ID=""):
            self.cli("trust", "--prepare", "--current", code=1)
        self.path.rename(self.base / "offsite")
        self.cli("trust", "--prepare", "--current", code=1)
        self.unbound()

    def test_only_matching_logs_are_opened_and_ambiguity_needs_selection(self):
        self.start()
        (self.path.parent / ("rollout-sample-" + r.B + ".jsonl")).write_bytes(b"unrelated data")
        self.cli("trust", "--prepare", "--current")
        copy = self.path.with_name("rollout-second-" + r.A + ".jsonl")
        shutil.copyfile(self.path, copy)
        self.cli("trust", "--prepare", "--current", code=1)
        plan = self.cli("trust", "--prepare", "--current", "--session", self.path)
        self.marker(plan)
        self.finish(plan, code=1)
        self.unbound()
        self.cli("trust", "--event", plan["event"], "--session", self.path)

    def test_wrong_actor_header_and_symlink(self):
        self.start()
        with patch.dict(os.environ, CODEX_THREAD_ID=r.B):
            self.cli("trust", "--prepare", "--current", "--session", self.path, code=1)
        duplicate = self.base / self.path.name
        self.path.rename(duplicate)
        self.path.symlink_to(duplicate)
        self.cli("trust", "--prepare", "--current", code=1)
        self.path.unlink()
        r.append(self.path, {"id": r.B}, "session_meta")
        self.say()
        self.cli("trust", "--prepare", "--current", code=1)
        self.unbound()

    def test_generated_context_and_missing_id_are_not_selections(self):
        self.start()
        for n, text in enumerate(("# AGENTS.md notes", "<codex_delegation>message", "<turn_aborted>",
                                  "<send_user_message_question_reply>", "# Files mentioned by the user:", "")):
            self.say(text, "ambient-" + str(n))
            self.cli("trust", "--prepare", "--current", code=1)
        self.say("Missing identity.", None)
        self.cli("trust", "--prepare", "--current", code=1)
        self.unbound()

    def test_latest_owner_row_beyond_a_long_tool_result(self):
        self.previous_setup()
        self.say()
        r.append(self.path, {"type":"custom_tool_call_output", "call_id":"extra", "output":"q" * 600000})
        plan = self.cli("trust", "--prepare", "--current")
        self.marker(plan)
        self.finish(plan)
        self.assertTrue(self.cli("doctor")["ledger_verified"])

    def test_exact_message_rejects_general_assent_quotation_and_wrong_project(self):
        self.cli("setup")
        phrase = self.cli("doctor")["phrase"]
        for n, text in enumerate(("yes", "install", "I reject " + phrase, '"' + phrase + '"', phrase + "\nMore")):
            self.say(text, "other-" + str(n))
            self.cli("trust", "--prepare", "--phrase", code=1)
            self.unbound()
        self.say(phrase)
        self.cli("trust", "--prepare", "--phrase")
        self.root = self.new("not this project")
        self.cli("setup")
        self.cli("trust", "--prepare", "--phrase", code=1)
        self.unbound()

    def test_no_assumption_that_a_session_understood_the_user(self):
        self.previous_setup()
        self.say("Ambiguous wording in a fictional conversation.")
        plan = self.cli("trust", "--prepare", "--current")
        self.assertFalse(plan["user_meaning_checked"])
        self.unbound()

    def test_another_owner_message_after_preparation_cancels_the_request(self):
        plan = self.start(phrase=True)
        self.say("cancel", "cancel-reply")
        self.marker(plan)
        self.finish(plan, code=1)
        self.unbound()

    def test_owner_message_after_call_before_installation_is_not_skipped(self):
        plan = self.start()
        self.marker(plan)
        self.say("Actually, wait.", "second-message")
        self.finish(plan, code=1)
        self.unbound()

    def test_duplicate_id_and_duplicate_call_are_refused(self):
        plan = self.start()
        original = self.path.read_bytes()
        self.say()
        self.marker(plan)
        self.finish(plan, code=1)
        self.path.write_bytes(original)
        self.marker(plan)
        self.marker(plan)
        self.finish(plan, code=1)
        self.unbound()

    def test_no_call_from_text_output_prefix_or_incomplete_status(self):
        plan = self.start()
        r.append(self.path, {"type": "message", "role": "assistant", "id": "test-reply",
                            "content": [{"type": "output_text", "text": plan["first_line"]}]})
        for changes in ({"type":"custom_tool_call_output"}, {"name":"other"}, {"status":"in_progress"},
                        {"input":"intro\n" + plan["first_line"]}, {"input":" " + plan["first_line"]}):
            self.marker(plan, **changes)
            self.finish(plan, code=1)
            self.unbound()
        self.marker(plan)
        self.finish(plan)

    def test_file_mutation_and_truncated_log_do_not_bind(self):
        plan = self.start()
        self.marker(plan)
        original = self.path.read_bytes()
        self.path.write_bytes(original.replace(b"private-owner-note", b"changed value"))
        self.finish(plan, code=1)
        self.path.write_bytes(original[:-3])
        self.finish(plan, code=1)
        self.unbound()

    def test_config_changed_after_designation_needs_a_fresh_plan(self):
        plan = self.start()
        self.marker(plan)
        with (self.root / t.FOLDER / "config.yml").open("a") as cfg:
            cfg.write("\n# revised project\n")
        self.finish(plan, code=1)
        self.unbound()

    def test_binding_cannot_move_or_be_replayed_on_another_checkout(self):
        plan = self.start()
        self.marker(plan)
        target = self.new("other")
        old, self.root = self.root, target
        self.cli("setup")
        self.finish(plan, code=1)
        self.unbound()
        self.root = old
        self.finish(plan)
        dest = self.base / "copy"
        shutil.copytree(old, dest)
        self.root = dest
        self.assertEqual(self.cli("doctor")["state"], "no_local_ledger")
        self.cli("trust", "--prepare", "--current", code=1)
        self.finish(plan, code=1)
        self.cli("check", "--documents")
        self.cli("check", "--authority", code=1)
        self.assertFalse(t.private_folder(self.root).exists())

    def test_private_ledger_is_not_put_in_a_parent_repository(self):
        self.root = self.new("작업 폴더/child")
        self.previous_setup()
        self.say()
        self.cli("trust", "--prepare", "--current", code=1)
        self.unbound()

    def test_deceptive_change_of_method_is_rejected(self):
        plan = self.start(phrase=True)
        self.marker(plan, input=plan["first_line"].replace('"phrase"', '"current"'))
        self.finish(plan, code=1)
        self.unbound()

    def test_stored_appointment_cannot_be_relabelled_and_resealed(self):
        plan = self.start()
        self.marker(plan)
        self.finish(plan)
        path = t.private_folder(self.root) / "book.json"
        data = json.loads(path.read_bytes())
        data["book"]["history"][0]["action"]["choice"] = "phrase"
        data["checksum"] = t.fingerprint(data["book"])
        path.write_text(t.canonical(data))
        self.cli("doctor", code=1)
        self.cli("check", "--authority", code=1)

    def test_doctor_distinguishes_another_reader_and_a_lost_source(self):
        plan = self.start()
        self.marker(plan)
        self.finish(plan)
        with patch.dict(os.environ, CODEX_THREAD_ID=r.B):
            self.assertFalse(self.cli("doctor")["this_session"])
            self.finish(plan, code=1)
            self.cli("trust", "--prepare", "--current", code=1)
        self.path.rename(self.base / "gone")
        self.assertEqual(self.cli("doctor")["state"], "source_unavailable")
        self.cli("trust", "--prepare", "--current", code=1)

    def test_interrupted_first_binding_completes_once(self):
        plan = self.start()
        self.marker(plan)
        real = t.write_atom

        def fail(config, content):
            if config.name == "config.yml":
                raise OSError("interrupted")
            return real(config, content)

        with patch.object(t, "write_atom", side_effect=fail):
            self.finish(plan, code=1)
        self.assertTrue((t.private_folder(self.root) / "book.json").exists())
        self.assertNotIn("trust-project", t.load_config(self.root))
        self.cli("trust", "--prepare", "--current", code=1)
        with patch.dict(os.environ, CODEX_THREAD_ID=r.B):
            self.finish(plan, code=1)
        self.assertTrue(self.finish(plan)["recovered"])
        self.assertEqual(len(self.cli("trail")["events"]), 1)
        self.cli("check", "--authority")

    def test_document_errors_or_incomplete_setup_block_trust(self):
        self.cli("trust", "--prepare", "--current", code=1)
        plan = self.start()
        self.marker(plan)
        (self.root / t.FOLDER / "CURRENT.md").write_text("changed")
        self.finish(plan, code=1)
        self.unbound()

    def test_later_direct_decision_then_read_only_restore(self):
        plan = self.start()
        self.marker(plan)
        project = self.finish(plan)["project"]
        with patch.object(r, "PROJECT", project):
            r.act(self.path, "first-change", direct={r.K1: {"item": r.item(r.K1, area="Product"), "verdict":"session"}})
        self.cli("decide", "--event", "first-change")
        archive = self.base / "ledger"
        before = self.cli("backup", "--file", archive)
        dest = self.base / "restore"
        shutil.copytree(self.root, dest)
        self.root = dest
        self.cli("restore", "--file", archive, "--sha256", before["sha256"])
        self.assertEqual(self.cli("doctor")["state"], "read_only")
        self.assertTrue(self.cli("trail", "--event", plan["event"])["verified"])
        self.cli("trust", "--prepare", "--current", code=1)
        self.finish(plan, code=1)
        self.cli("check", "--authority")

    def test_optional_phrase_profile_covers_both_short_and_original_entry_points(self):
        result = self.cli("setup", "--lang", "ko", "--phrase")
        self.assertTrue(result["phrase_required"])
        self.assertEqual(result["phrase"], self.cli("doctor")["phrase"])
        self.say("No appointment.")
        self.cli("trust", "--prepare", "--current", code=1)
        self.cli("trust", "--prepare", "--phrase", code=1)
        r.act(self.path, "register1", "bind", root=str(self.root), grant="private-owner-address")
        self.cli("bind", "--session", self.path, "--grant", "private-owner-address", "--project",
                 r.PROJECT, "--event", "register1", code=1)
        self.unbound()
        self.say(result["phrase"], "next-owner-address")
        plan = self.cli("trust", "--prepare", "--phrase")
        self.marker(plan)
        self.assertTrue(self.finish(plan)["bound"])
        self.cli("check", "--authority")
        self.cli("check", "--documents")
        self.assertTrue(self.cli("trail", "--event", plan["event"])["verified"])

    def test_setup_does_not_change_an_existing_appointment_policy(self):
        self.previous_setup()
        old = self.snapshot()
        self.cli("setup", "--phrase", code=1)
        self.assertEqual(self.snapshot(), old)
        self.assertFalse(self.cli("doctor")["phrase_required"])

    def test_interrupted_book_creation_does_not_strand_an_empty_ledger(self):
        plan = self.start()
        self.marker(plan)
        with patch.object(t, "install_private", side_effect=OSError("disk interruption")):
            self.finish(plan, code=1)
        self.unbound()
        self.finish(plan)

    def test_user_changed_after_an_interruption_does_not_silently_activate(self):
        plan = self.start(phrase=True)
        self.marker(plan)
        with patch.object(t, "write_atom", side_effect=OSError("marker failure")):
            self.finish(plan, code=1)
        self.say("Wait.", "second-request")
        self.finish(plan, code=1)
        self.assertNotIn("trust-project", t.load_config(self.root))
        self.assertTrue((t.private_folder(self.root) / "book.json").is_file())

    def test_unrecognized_appointment_setting_is_not_a_fallback(self):
        self.cli("setup", "--phrase")
        settings = self.root / t.FOLDER / "config.yml"
        settings.write_text(settings.read_text().replace("initial-appointment: phrase", "initial-appointment: unsupported"))
        self.cli("doctor", code=1)
        self.cli("trust", "--prepare", "--current", code=1)
        self.assertFalse(t.private_folder(self.root).exists())

    def test_copy_with_a_marker_and_an_empty_private_folder_cannot_be_rebound(self):
        plan = self.start()
        self.marker(plan)
        self.finish(plan)
        other = self.base / "other"
        shutil.copytree(self.root, other)
        self.root = other
        t.private_folder(other).mkdir(parents=True)
        self.assertEqual(self.cli("doctor")["state"], "no_local_ledger")
        self.cli("trust", "--prepare", "--current", code=1)
        self.assertFalse((t.private_folder(other) / "book.json").exists())


class FirstAppointmentDefaults(Project):
    """Fresh installations and prior configurations follow their own recorded policies."""

    def test_new_setup_defaults_to_one_phrase_then_accepts_rulings(self):
        for lang, area in (("en", "Product"), ("ko", "결과물")):
            with self.subTest(lang=lang):
                self.root = self.new(lang + "-new")
                self.path.write_bytes(self.path.read_bytes().splitlines(keepends=True)[0])
                self.assertTrue(self.cli("setup", "--lang", lang, "--dry-run")["phrase_required"])
                self.assertEqual(self.snapshot(), {})
                response = self.cli("setup", "--lang", lang)
                self.assertFalse(response["bound"])
                self.assertTrue(response["phrase_required"])
                self.assertEqual(self.cli("doctor")["phrase"], response["phrase"])
                self.cli("check")
                self.cli("check", "--documents")
                self.unbound()
                self.say("I agree to everything.", "general-owner")
                self.cli("trust", "--prepare", "--current", code=1)
                self.cli("trust", "--prepare", "--phrase", code=1)
                r.act(self.path, "manual-attempt", "bind", root=str(self.root), grant="general-owner")
                self.cli("bind", "--session", self.path, "--grant", "general-owner", "--project", r.PROJECT,
                         "--event", "manual-attempt", code=1)
                self.unbound()
                self.say(response["phrase"], "confirm-once")
                self.cli("trust", "--prepare", "--current", code=1)
                plan = self.cli("trust", "--prepare", "--phrase")
                self.marker(plan)
                project = self.finish(plan)["project"]
                self.assertTrue(self.finish(plan)["already_applied"])
                with patch.object(r, "PROJECT", project):
                    for event, key in (("paper-one", r.K1), ("paper-two", r.K2)):
                        r.act(self.path, event, direct={key: {"item": r.item(key, area=area), "verdict": "session"}})
                        self.cli("decide", "--event", event)
                self.assertEqual(len(self.cli("trail")["events"]), 3)
                self.cli("check", "--authority")
                self.assertTrue(self.cli("doctor")["this_session"])

    def test_new_init_and_extended_setup_also_use_the_default(self):
        for op in ("init", "setup"):
            for lang in ("en", "ko"):
                for extra in ((), ("--extended",)):
                    with self.subTest(op=op, lang=lang, extra=extra):
                        self.root = self.new(op + "-" + lang + str(len(extra)))
                        self.cli(op, "--lang", lang, *extra)
                        self.assertTrue(self.cli("doctor")["phrase_required"])
                        cfg = (self.root / t.FOLDER / "config.yml").read_text(encoding="utf-8")
                        self.assertEqual(cfg.count("initial-appointment: phrase"), 1)
                        self.cli("check", "--documents")
                        self.unbound()

    def test_prior_appointment_survives_setup_and_a_missing_ledger_stays_missing(self):
        plan = self.start(phrase=False)
        self.marker(plan)
        self.finish(plan)
        before = self.snapshot()
        folder = t.private_folder(self.root)
        book = (folder / "book.json").read_bytes()
        self.assertTrue(self.cli("setup")["bound"])
        self.cli("setup", "--phrase", code=1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual((folder / "book.json").read_bytes(), book)
        self.assertTrue(self.cli("trail", "--event", plan["event"])["verified"])
        folder.rename(self.base / "detached")
        self.assertEqual(self.cli("doctor")["state"], "no_local_ledger")
        self.assertIn("BLOCK", self.cli("check", code=1))
        self.cli("check", "--authority", code=1)
        self.assertIn("DOCUMENTS ONLY", self.cli("check", "--documents"))
        self.assertFalse(folder.exists())
        self.assertEqual(self.snapshot(), before)
        (self.base / "detached").rename(folder)
        self.cli("check", "--authority")
