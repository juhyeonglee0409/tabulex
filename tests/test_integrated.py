"""Offline integration. Only disposable projects with fictional data."""
import json, os, shlex, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tabulex as t


class LocalSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "demo's local repo"
        self.root.mkdir()
        (self.base/'.codex').mkdir()
        (self.base/'.claude').mkdir()
        env=patch.dict(os.environ,HOME=str(self.base),GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM="1")
        env.start()
        self.addCleanup(env.stop)
        self.git("init","-q")
        self.args=SimpleNamespace(extended=False,phrase=False,lang="en",dry_run=False)

    def git(self,*args):
        return subprocess.check_output(['git','-c','user.name=Fixture','-c','user.email=test@example.invalid',*args],
                                       cwd=self.root)

    def install(self):
        return t.integrated_setup(self.root,self.args)

    def test_setup_preview_and_reentry(self):
        self.args.dry_run=True
        before=self.install()
        self.assertEqual([p.name for p in self.root.iterdir()],['.git'])
        self.args.dry_run=False
        r=self.install()
        self.assertEqual(r["connections"],before["connections"])
        for k in t.CLIENT_FILES.values():
            self.assertIn(k,before["create"])
            self.assertTrue((self.root/k).is_file())
        self.git('add','.')
        staged=self.git('ls-files')
        self.assertNotIn(b"hooks.json",staged)
        self.assertNotIn(b"settings.local.json",staged)
        self.assertEqual(self.install()['connections'],r['connections'])
        self.assertFalse(t.private_folder(self.root).exists())

    def test_git_commit_and_native_shape(self):
        self.install()
        (self.root/'value.py').write_text('VALUE=1\n')
        self.git("add",".")
        self.git("commit","-qm","sample")
        db=t.obs_db(self.root,False)
        try:
            self.assertEqual(t.review_queue(db,self.root)['open_changes'],1)
        finally:
            db.close()
        for k,name in t.CLIENT_FILES.items():
            event="SessionStart"
            cmd=json.loads((self.root/name).read_text())["hooks"][event][0]["hooks"][0]["command"]
            payload=dict(cwd=str(self.root),hook_event_name=event,session_id='session'+k)
            r=subprocess.run(shlex.split(cmd),input=json.dumps(payload),text=True,capture_output=True,cwd=self.root)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertIn("1 unresolved",json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_other_integrations_survive(self):
        for k in t.CLIENT_FILES.values():
            p=self.root/k
            p.parent.mkdir()
            p.write_bytes(b"{}\n")
        hook=self.root/".git/hooks/post-commit"
        hook.write_bytes(b"retain\n")
        r=self.install()
        self.assertIn("preserved",r["connections"]["git"])
        for k in t.CLIENT_FILES.values():
            self.assertEqual((self.root/k).read_bytes(),b"{}\n")
        self.assertEqual(hook.read_bytes(),b"retain\n")
        self.assertFalse(t.check(self.root,documents=True).errors)

    def test_failure_after_local_setup_restores_guides(self):
        info=self.root/".git/info/exclude"
        original=info.read_bytes() if info.exists() else None
        (self.root/"AGENTS.md").write_bytes(b"Sample\n")
        with patch.object(t,'watch_report',return_value={}):
            with self.assertRaises(t.SetupError):
                self.install()
        self.assertEqual(original,info.read_bytes() if info.exists() else None)
        self.assertFalse((self.root/t.LOCAL_WATCH).exists())
        self.assertFalse((self.root/".git/hooks/post-commit").exists())
        self.assertEqual((self.root/"AGENTS.md").read_bytes(),b"Sample\n")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),['.git','AGENTS.md'])

    def test_unsupported_shared_hook_path(self):
        self.git("config","core.hooksPath","my-hooks")
        r=self.install()
        self.assertIn("preserved",r['connections']['git'])
        self.assertFalse((self.root/'my-hooks').exists())
        self.assertFalse(t.check(self.root,documents=True).errors)

    def test_missing_store_and_recovery(self):
        self.install()
        p=self.root/t.LOCAL_WATCH/'events.db'
        (self.root/'value.py').write_text('VALUE=1\n')
        db=t.obs_db(self.root,False)
        try:
            t.obs_scan(self.root,db,"scan")
            ticket=t.review_queue(db,self.root,True)["tickets"][0]['ticket']
            db.commit()
        finally:
            db.close()
        args=SimpleNamespace(file=self.base/"sample.db",mode="snapshot")
        r=t.observer_archive(self.root,args)
        self.assertEqual(r["counts"]["recovered"],1)
        args.mode="restore-store"
        args.sha256=r['sha256']
        with self.assertRaises(ValueError):
            t.observer_archive(self.root,args)
        p.rename(self.base/"detached")
        self.assertEqual(t.watch_report(self.root)['local'],'unavailable')
        args.sha256="f"*64
        with self.assertRaises(ValueError):
            t.observer_archive(self.root,args)
        self.assertFalse(p.exists())
        args.sha256=r['sha256']
        self.assertEqual(t.observer_archive(self.root,args),r)
        db=t.obs_db(self.root,False)
        try:
            self.assertEqual(t.review_queue(db,self.root,True)['tickets'][0]['ticket'],ticket)
        finally:
            db.close()

    def test_rollback_does_not_erase_external_edits(self):
        self.install()
        with self.assertRaises((ValueError,OSError)):
            t.rollback_project(self.root,self.args)
        self.assertTrue((self.root/t.TARGET_SCRIPT).is_file())
        p=self.root/t.CLIENT_FILES["codex"]
        p.write_text("{}")
        self.assertEqual(self.install()["connections"]["codex"],"changed")
        self.assertEqual(p.read_text(),"{}")
