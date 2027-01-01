"""Private 2.1 milestone tests. Local Git, native-shaped fixtures, no network or model calls."""
import concurrent.futures
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import tabulex as t

SESSION='12345678-1122-3344-5566-778899aabbcc'
CANARY="SENSITIVE_DEMO_DO_NOT_SAVE"
class Observe(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base=Path(td.name).resolve()
        self.repo=self.base/'example local work'
        self.repo.mkdir()
        self.git('init','-q')
        docs=self.repo/'docs/decisions'
        docs.mkdir(parents=True)
        (docs/'config.yml').write_text('language: en\n')
        self.log=self.base/('rollout-demo-'+SESSION+'.jsonl')
        self.log.write_text(json.dumps(dict(type='session_meta',payload=dict(id=SESSION)))+'\n')
        self.path=self.repo/(CANARY+'.py')
        self.path.write_text('a=2\n')
        self.git('add','.')
        self.git('commit','-qm','first')
        self.run_cli('init')

    def git(self,*args):
        return subprocess.check_output(['git','-c','user.name=test','-c','user.email=test@example.invalid',
            '-c','commit.gpgsign=false',*args],cwd=self.repo)

    def run_cli(self,*args,body=None,expected=0):
        proc=subprocess.run([sys.executable,'-B',str(ROOT/'tabulex.py'),'observe',*args],cwd=self.repo,
                              input=json.dumps(body),capture_output=True,text=True)
        self.assertEqual(proc.returncode,expected,proc.stderr)
        self.assertNotIn(CANARY,proc.stderr+proc.stdout)
        return json.loads(proc.stdout or '{}')

    def hook(self,event='Stop',**fields):
        data=dict(hook_event_name=event,cwd=str(self.repo),session_id=SESSION,turn_id='one',
                  transcript_path=str(self.log),tool_response=CANARY,prompt=CANARY)
        data.update(fields)
        return self.run_cli('codex',body=data)

    def replay(self,**kw):
        return self.run_cli('replay','--file',self.log,**kw)

    def msg(self,i):
        return json.dumps(dict(type='response_item',timestamp='2026-05-01T00:00:00Z',
               payload=dict(id='m'+str(i),type='message',role='user',
                   content=[dict(type='input_text',text=CANARY+str(i))])))+'\n'

    def test_no_reset_and_no_record_by_self_report(self):
        self.path.write_text('a=3\n')
        self.hook(last_assistant_message='I recorded this.')
        self.run_cli("init",expected=1)
        status=self.run_cli('status')
        self.assertEqual(status['authority'],'none')
        self.assertEqual([r['state'] for r in status['pending']],['no-decision-file-delta'])
        self.assertFalse((self.base/'.tabulex-private').exists())

    def test_parallel_is_serialized(self):
        self.path.write_text('a=6\n')
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda s:self.hook(session_id=s),['a','a','b','b']))
        s=self.run_cli('status')
        self.assertEqual(s['events'],{'codex.Stop':2,'codex.Stop.snapshot':1})
        self.assertEqual(len(s['pending']),1)

    def test_postcommit_and_repeated_scan(self):
        hook=self.repo/'.git/hooks/post-commit'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nexec '+shlex.join([sys.executable,'-B',str(ROOT/'tabulex.py'),
                        'observe','git','--root',str(self.repo)])+'\n')
        hook.chmod(0o700)
        self.path.write_text('a=4\n')
        self.git('commit','-qam','silent change')
        self.assertEqual(self.run_cli('status')['events'],{'git.snapshot':1})
        self.assertEqual(self.run_cli('scan')['changes'],0)

    def test_unrelated_record_does_not_close(self):
        (self.repo/'docs/decisions/DL_EXAMPLE_20251201_005.md').write_text('fiction')
        self.path.write_text('a=8\n')
        self.hook()
        s=self.run_cli('status')
        self.assertCountEqual([r['state'] for r in s['pending']],['cochange-unverified','observation-only'])

    def test_delete_recreate_revert_and_untracked(self):
        self.path.unlink()
        self.hook('Interrupt')
        self.path.write_text('a=2\n')
        (self.repo/'notes.md').write_text('notes')
        self.hook('SessionStart')
        s=self.run_cli('status')
        rows=[r for r in s['pending'] if r['category']=='work']
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['before'],rows[1]['after'])
        self.assertIsNone(rows[0]['after'])
        self.assertEqual(len(s['pending']),3)

    def test_interrupted_replay_does_not_drop_partial_row(self):
        line=self.msg(2)
        with self.log.open('a') as f: f.write(self.msg(1)+line[:33])
        self.assertEqual(self.replay()['state'],'partial')
        with self.log.open('a') as f: f.write(line[33:])
        self.hook('SessionStart')
        self.replay()
        s=self.run_cli('status')
        self.assertEqual(s['events']['replay.prompt-observed'],2)
        self.assertEqual(s['cursors'],[self.log.stat().st_size])

    def test_unregistered_path_never_read(self):
        with self.log.open('a') as f: f.write(self.msg(1))
        self.hook()
        self.assertEqual(self.run_cli('status')['cursors'],[])

    def test_truncation_keeps_cursor(self):
        header=self.log.read_bytes()
        with self.log.open('a') as f: f.write(self.msg(1))
        self.replay()
        pos=self.log.stat().st_size
        self.log.write_bytes(header)
        self.assertEqual(self.replay(expected=1)['state'],'gap')
        self.hook()
        s=self.run_cli('status')
        self.assertEqual(s['cursors'],[pos])
        self.assertEqual(s['events']['replay.gap'],1)

    def test_disappearing_source_preserves_file_event(self):
        self.replay()
        self.log.unlink()
        self.path.write_text('a=7\n')
        self.hook('Stop')
        s=self.run_cli('status')
        self.assertEqual(s['events']['replay.gap'],1)
        self.assertEqual(len(s['pending']),1)

    def test_data_minimisation(self):
        with self.log.open('a') as f:f.write(self.msg(1))
        self.replay()
        self.path.write_text(CANARY)
        self.hook()
        folder=self.repo/'.git/tabulex-observer-v1'
        for path in folder.iterdir():
            self.assertFalse(path.stat().st_mode & 0o077)
            self.assertNotIn(CANARY.encode(),path.read_bytes())
            self.assertNotIn(os.fsencode(self.base),path.read_bytes())

    def test_unknown_source_is_not_a_clean_check(self):
        self.run_cli('claude',body=dict(session_id='x',cwd=str(self.base),hook_event_name='Stop'),expected=1)
        self.assertFalse(self.run_cli('status')['events'])
        (self.repo/'.git/tabulex-observer-v1/events.db').unlink()
        self.run_cli('status',expected=1)
