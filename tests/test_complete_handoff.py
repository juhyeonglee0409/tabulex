"""Priority must not filter the private history. All projects and events are fictional."""
import json, os, subprocess, unittest
from unittest.mock import patch
import test_review as r
t = r.t

class HistoryDelivery(unittest.TestCase):
    def setUp(self):
        self.fx=r.Review()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        self.root=self.fx.root
        self.cli=self.fx.cli
        self.git('init','-q')
        self.page=self.root/'private-note.md'
        self.page.write_text('Agent chose 120.')
        self.git('add','.')
        self.git('commit','-qm','fixture')
        self.cli("observe","init")
        self.cli("observe","enable")
        self.original=(t.private_folder(self.root)/'book.json').read_bytes()
        self.addCleanup(self.assert_book)

    def git(self,*args):
        subprocess.check_call(['git','-c','user.name=Test','-c','user.email=test@example.invalid',*args],cwd=self.root)

    def assert_book(self):
        self.assertEqual(self.original,(t.private_folder(self.root)/'book.json').read_bytes())

    def private(self):
        return self.cli("handoff","--private")["local_observations"]

    def signal(self,thread,service='codex',event='UserPromptSubmit'):
        data=dict(session_id=thread,turn_id='one',hook_event_name=event,cwd=str(self.root))
        return json.loads(self.cli("observe",service,data=data))

    def test_ordinary_change_alone_survives_without_an_open_ticket(self):
        self.page.write_text('Owner chose 120.')
        self.git('commit','-qam','plain rewording')
        a=self.private()
        self.assertEqual(a['open_changes'],0)
        self.assertEqual(a["history_count"],1)
        self.assertEqual(a['history'][0]['state'],'observed-document')
        self.assertEqual(a['history'][0]['path'],self.page.name)
        self.assertEqual(a,self.private())
        public=self.cli('handoff')['local_observations']
        self.assertEqual(public['history_count'],1)
        self.assertNotIn('history',public)
        self.assertNotIn(self.page.name,str(public))
        self.assertNotIn('Owner chose',str(a))

    def test_all_deltas_once_first_then_normal(self):
        self.page.write_text('Owner chose 120.')
        self.private()
        (self.root/'x.py').write_text('VALUE=5')
        self.page.write_text('Owner chose 120.  ')
        a=self.private()
        raw=json.loads(self.cli('observe','status'))['pending']
        self.assertEqual(a['history_count'],3)
        self.assertEqual([x['priority'] for x in a['history']],['first','normal','normal'])
        fields=lambda x:(x['batch'],x['file_id'],x['before'],x['after'])
        self.assertCountEqual(list(map(fields,a['history'])),list(map(fields,raw)))
        self.assertFalse(a['semantic_review'])
        self.assertEqual(a['authority'],'none')

    def test_reversion_and_missing_path_retain_distinct_rows(self):
        p=self.root/'new.py'
        p.write_text('VALUE=5')
        self.private()
        p.unlink()
        first=self.private()
        self.assertEqual(first['open_changes'],0)
        a,b=first['history']
        self.assertEqual((a['state'],b['state']),('returned','exact-return'))
        self.assertEqual(a['file_id'],b['file_id'])
        self.assertIsNone(a['path'])
        self.assertNotEqual(a['ticket'],b['ticket'])

    def test_only_bound_actor_gets_ordinary_notice(self):
        self.page.write_text('Owner chose 120.')
        with patch.dict(os.environ,CODEX_THREAD_ID=r.B):
            self.assertEqual(self.signal(r.A),{})
        with patch.dict(os.environ,CODEX_THREAD_ID=r.A):
            self.assertEqual(self.signal(r.B),{})
            self.assertEqual(self.signal(r.A,'claude'),{})
            result=self.signal(r.A)
            self.assertIn('all 1 observed',str(result))
            self.assertNotIn(self.page.name,str(result))
            self.assertEqual(self.signal(r.A),{})
            self.assertIn('all 1 observed',str(self.signal(r.A,event='SessionStart')))
            self.page.write_text('Agent chose 120.')
            self.assertIn('all 2 observed',str(self.signal(r.A)))
