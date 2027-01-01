"""No-decision reviews. The actor, projects, documents and logs are fictional."""
import json
import os
import subprocess
import unittest
from unittest.mock import patch

import test_review as r

t = r.t


class ReviewClosure(unittest.TestCase):
    def setUp(self):
        self.fx = r.Review()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        self.root = self.fx.root
        self.book = t.private_folder(self.root) / 'book.json'
        self.cli = self.fx.cli
        self.source = self.root / 'price.py'
        self.page = self.fx.page
        self.git('init', '-q')
        self.source.write_text('price = 5\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        t.wire_local(self.root, t.watch_plan(self.root))
        self.source.write_text('price = 6\n')
        self.item, = self.view()['tickets']
        self.ticket = self.item['ticket']
        self.name = 'review_local_01'

    def git(self, *args):
        subprocess.check_call(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', *args],
                              cwd=self.root)

    def view(self):
        return self.cli('handoff', '--private')['local_observations']

    def record(self, **kw):
        fields = dict(ticket=self.ticket, before=self.item['before'], after=self.item['after'],
                      reason='Case A, local fixture only.')
        fields.update(kw)
        r.act(self.fx.a, self.name, op='close-review', **fields)

    def request(self, ok=True, verify=False, thread=r.A, **kw):
        data = dict(ticket=self.ticket)
        if not verify:
            data['event'] = self.name
        data.update(kw)
        with patch.dict(os.environ, CODEX_THREAD_ID=thread):
            out = self.cli('observe', 'verify-review' if verify else 'close-review', data=data, ok=ok)
        if ok:
            return json.loads(out)

    def test_closes_just_one_preserves_deltas_decisions_queue_and_privacy(self):
        self.fx.queue(r.item(r.K1))
        (self.root/'second.py').write_text('n = 42\n')
        a = self.view()
        self.assertEqual(a['open_changes'], 2)
        old = self.book.read_bytes(), self.page.read_bytes()
        self.record()
        first = self.request()
        self.assertEqual((first['changed'], first['decision_created'], first['authority']), (True, False, 'none'))
        self.assertFalse(self.request()['changed'])
        self.assertTrue(self.request(verify=True)['verified'])
        b = self.view()
        self.assertEqual(b['open_changes'], 1)
        self.assertEqual(b['history_count'], a['history_count'])
        self.assertNotEqual(b['tickets'][0]['ticket'], self.ticket)
        last = b['history'][-1]
        self.assertEqual((last['ticket'], last['state'], last['priority']),
                         (self.ticket, 'no-decision-needed', 'normal'))
        self.assertEqual(old, (self.book.read_bytes(), self.page.read_bytes()))
        self.assertNotIn('Case A', str(b))
        shared = str(self.cli('handoff'))
        for value in (self.name, self.ticket, 'Case A', self.source.name):
            self.assertNotIn(value, shared)

    def test_foreign_and_missing_actor(self):
        self.record()
        self.request(ok=False, thread=r.B)
        self.request(ok=False, thread='')
        self.assertEqual(self.view()['open_changes'], 1)

    def test_quoted_text_and_stdin_cannot_create_authority(self):
        fake = r.marker(self.name, op='close-review', ticket=self.ticket, before=self.item['before'],
                        after=self.item['after'], reason='example')
        r.append(self.fx.a, dict(type='message', role='user', content=[dict(type='input_text', text=fake)]))
        self.request(ok=False)
        self.request(ok=False, verify=True)
        self.record()
        self.request(ok=False, verdict='operator')
        self.request(ok=False, ticket='0'*64)
        self.assertEqual(self.view()['open_changes'], 1)

    def test_wrong_file_version_and_project(self):
        for n, extra in enumerate((dict(before=None), dict(after=None), dict(ticket='z'), dict(reason='  '),
                                   dict(project='other'), dict(rule='new rule'))):
            self.name = 'bad_review_%d' % n
            self.record(**extra)
            self.request(ok=False)
        self.assertEqual(self.view()['open_changes'], 1)

    def test_rejects_newer_unobserved_edit_and_observed_return(self):
        self.record()
        self.source.write_text('price = 7\n')
        self.request(ok=False)
        self.view()
        self.source.write_text('price = 6\n')
        self.view()
        self.request(ok=False)
        self.assertIn(self.ticket, [q['ticket'] for q in self.view()['tickets']])

    def test_new_edits_get_new_tickets_and_old_receipts_do_not_close_them(self):
        self.record()
        self.request()
        self.source.write_text('price = 5\n')
        fresh, = self.view()['tickets']
        self.assertNotEqual(fresh['ticket'], self.ticket)
        self.request(ok=False, ticket=fresh['ticket'])
        self.assertTrue(self.request(verify=True)['verified'])
        self.assertEqual(self.view()['tickets'][0], fresh)

    def test_duplicate_marker_and_source_tampering(self):
        self.record()
        save = self.fx.a.read_bytes()
        self.record()
        self.request(ok=False)
        self.fx.a.write_bytes(save)
        self.request()
        self.fx.a.write_bytes(save.replace(b'Case A', b'Case B'))
        self.request(ok=False, verify=True)
        self.assertEqual(self.view()['history'][0]['state'], 'no-decision-needed')

    def test_deleted_file_and_recreation(self):
        self.source.unlink()
        self.item = self.view()['history'][-1]
        self.ticket = self.item['ticket']
        self.assertIsNone(self.item['after'])
        self.record()
        self.request()
        self.source.write_text('price = 7\n')
        self.assertTrue(self.request(verify=True)['verified'])
        self.assertEqual(self.view()['history_count'], 3)

    def test_unrelated_decision_does_not_authorize_or_replay_an_old_review(self):
        self.record()
        self.fx.direct()
        saved = self.book.read_bytes()
        self.request(ok=False)
        self.assertEqual(self.book.read_bytes(), saved)

    def test_ordinary_row_and_read_only_ledger(self):
        (self.root/'memo.md').write_text('Only a note.')
        plain = self.view()['history'][-1]
        self.assertEqual(plain['priority'], 'normal')
        self.record()
        with patch.object(t, 'read_only', return_value=True):
            self.request(ok=False)
        self.request(ok=False, ticket=plain['ticket'])
        self.assertEqual(self.view()['open_changes'], 1)

    def test_backup_roundtrip(self):
        self.record()
        self.request()
        saved = self.fx.base/'observer-copy.db'
        meta = json.loads(self.cli('observe', 'snapshot', '--file', str(saved)))
        (self.root/t.LOCAL_WATCH/'events.db').rename(self.fx.base/'prior.db')
        self.cli('observe', 'restore-store', '--file', str(saved), '--sha256', meta['sha256'])
        self.assertTrue(self.request(verify=True)['verified'])
        self.assertEqual(self.view()['open_changes'], 0)
