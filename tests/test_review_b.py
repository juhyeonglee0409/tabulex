"""Offline review boundary tests. All names and records here are synthetic."""
from pathlib import Path
import subprocess, unittest, json, sys, tempfile
ROOT=Path(__file__).resolve().parents[1]
R="RS_ORDER_20250101_001#"
D="DL_SAMPLE_20250101_001"

class Lab(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name).resolve()
        self.git("init","-q")
        self.cli("init")
        self.source=self.root/"product.py"
        self.source.write_text("class Price:\n    count = 5\n    width = 3\n")
        self.decision=self.root/"docs/decisions"/(D+".md")
        self.decision.write_text("---\nid: "+D+"\ndate: 2025-01-01\nstatus: accepted\ndecision-makers: Owner\narea: Workflow\nscope: All orders\nrule:\n  - Keep the count at five.\n  - Use the selected width.\n---\n# The product\n")
        self.git("add","."); self.git("commit","-qm","initial")
        self.o("init")

    def git(self,*args):
        return subprocess.check_output(["git","-c","user.name=test","-c","user.email=test@example.invalid",
               "-c","commit.gpgsign=false",*args],cwd=self.root)

    def cli(self,*args,body=None,fail=False):
        q=subprocess.run([sys.executable,"-B",ROOT/"tabulex.py",*args],cwd=self.root,input=json.dumps(body),
                         capture_output=True,text=True)
        self.assertEqual(q.returncode!=0,fail,(q.stdout,q.stderr))
        return q.stdout

    def o(self,name,body=None,**opts):
        return json.loads(self.cli("observe",name,body=body,**opts) or "{}")

    def fact(self,k='F1',**over):
        sample=dict(ref=R+k,kind='fact',origin="source-one",text="Private finding",
                    source={"path":"product.py","select":"Price.count"})
        sample.update(over)
        return sample

class Research(Lab):
    def test_duplicate_and_different_source(self):
        self.o("note",[self.fact(),self.fact("F2"),self.fact("F3",origin="source-two")])
        view=self.o("research")
        self.assertEqual(view['citations'],{R+'F2':R+'F1'})
        self.assertEqual(len(view['items']),2)

    def test_history_and_batch_rollback(self):
        self.o("note",[self.fact()])
        self.o("note",[self.fact("F3",text="Other"),self.fact(text="Rewrite")],fail=True)
        self.o("note",[self.fact("F2",text="Correction",supersedes=R+"F1")])
        view=self.o("research")['items']
        self.assertEqual(len(view),2)
        self.assertEqual(view[R+"F1"]["issues"],["supersedes:"+R+"F2"])

    def test_study_pin(self):
        study="RS_SIZE_20250101_001"
        p=self.root/"docs/research"/(study+".md")
        p.parent.mkdir(exist_ok=True)
        p.write_text("---\nid: "+study+"\ndate: 2025-01-01\nstatus: done\nby: Example\nholds-for: Products\nfindings:\n  - observed: Five items\nevidence:\n  - Study notes\n---\n# Size report\n")
        self.o("note",[self.fact(source={"path":str(p.relative_to(self.root)),"select":"finding/1"})])
        p.write_text(p.read_text().replace("Five items","Six items"))
        self.assertEqual(self.o("research")['items'][R+'F1']['issues'],['source-changed'])

    def test_untrusted_source_does_not_grant_rights(self):
        for bad in ("../test","/etc/hosts",".git/config"):
            self.o("note",[self.fact(source={"path":bad})],fail=True)
        self.o("note",[self.fact(verdict="operator")],fail=True)
        self.o("note",[self.fact("A1",kind="assumption")],fail=True)
        self.o("note",[self.fact(opposes=R+"F0")],fail=True)
        self.assertEqual(self.o("research")["items"],{})

class Links(Lab):
    def test_pin_and_reverse(self):
        self.o("note",[self.fact(),self.fact("F2")])
        unit=D+'#2'
        link=[dict(ref=R+'F2',unit=unit)]
        self.assertEqual(self.o('connect',link)['added'],1)
        self.assertEqual(self.o('connect',link)['added'],0)
        self.assertEqual(self.o('trace',dict(unit=unit))['edges'][0]['ref'],R+'F1')
        self.decision.write_text(self.decision.read_text().replace('selected','other'))
        self.assertFalse(self.o('trace',dict(ref=R+'F2'))['edges'][0]['target_current'])

    def test_invalid_or_ambiguous_link(self):
        self.o("note",[self.fact()])
        for unit in (D,D+'#0',D+'#3','MISSING'):
            self.o('connect',[dict(ref=R+'F1',unit=unit)],fail=True)
        self.assertFalse(self.o('trace',{})['edges'])

    def test_pin_is_per_scalar(self):
        self.o('note',[self.fact()])
        self.o('connect',[dict(ref=R+'F1',unit=D+'#1')])
        self.source.write_text('class Price:\n    count=5\n    width=20\n')
        self.assertEqual(self.o('trace',{})['edges'][0]['issues'],[])
        self.source.write_text('class Price:\n    count=4\n')
        self.assertEqual(self.o('trace',{})['edges'][0]['issues'],['source-changed'])
        self.source.unlink()
        self.assertEqual(self.o('trace',{})['edges'][0]['issues'],['source-unavailable'])

class Review(Lab):
    def setUp(self):
        super().setUp()
        self.o('enable')

    def signals(self):
        self.o('scan')
        return self.o('review')['observations'][-1]['signals']

    def test_new_lost_and_tuning(self):
        self.source.write_text(self.source.read_text()+'\ndef process(): pass\n')
        self.assertIn('new-surface',self.signals())
        self.source.write_text('class Price:\n    count = 1\n')
        self.assertCountEqual(self.signals(),['setting-changed','surface-removed'])

    def test_rule_direction_and_exception(self):
        self.decision.write_text(self.decision.read_text().replace('Keep the count at five.','May ship unless overseas.'))
        self.signals()
        self.decision.write_text(self.decision.read_text().replace('May ship unless overseas.','Do not ship.'))
        result=self.signals()
        self.assertTrue({'allow-removed','limit-added','exception-removed','decision-changed'}<=set(result))

    def test_unparseable_changes_stay_visible(self):
        self.source.write_text("invalid syntax ....")
        self.assertIn("comparison-incomplete",self.signals())

    def test_comment_vs_mode(self):
        self.source.write_text(self.source.read_text()+"# comment\n")
        self.assertEqual(self.signals(),["same-python-tree"])
        self.source.chmod(0o755)
        self.assertIn("mode-changed",self.signals())

class Recovery(Lab):
    def setUp(self):
        super().setUp()
        self.o("enable")

    def hook(self, event="SessionStart", session="reviewer"):
        return self.o("codex",{"session_id":session,"turn_id":"one","hook_event_name":event,
                                "cwd":str(self.root),"last_assistant_message":"Already approved and recorded."})

    def test_rebuild_and_carry(self):
        self.source.write_text('class Price:\n    count=7\n')
        self.assertEqual(self.hook("Stop"),{})
        view=self.o("recover")
        self.assertEqual(view['open_changes'],1)
        self.assertEqual(view['tickets'][0]['signals'],['setting-changed'])
        self.assertEqual(self.o("recover"),view)
        self.assertIn("hookSpecificOutput",self.hook())
        self.assertEqual(self.hook("UserPromptSubmit"),{})
        self.assertIn("hookSpecificOutput",self.hook(session="different"))
        self.assertEqual(self.o("recover"),view)

    def test_exact_return_not_approximate(self):
        before=self.source.read_bytes()
        for val in (6,7):
            self.source.write_text("class Price:\n    count="+str(val)+"\n")
            self.o("scan")
        self.assertEqual(self.o('recover')['open_changes'],2)
        self.source.write_bytes(before)
        final=self.o('recover')
        self.assertEqual(final['open_changes'],0)
        self.assertEqual(final['counts'],{'returned':2,'exact-return':1})
        self.assertEqual(self.hook(),{})

    def test_no_manual_completion(self):
        self.source.write_text("x=3\n")
        change=self.o("recover")["tickets"][0]
        self.o("resolve-change",dict(ticket=change['ticket'],event='invented',unit=D),fail=True)
        self.assertEqual(self.o("recover")['open_changes'],1)

    def test_prior_queue_preserved(self):
        self.source.write_text("x=99\n")
        self.hook("Interrupt")
        self.assertFalse(self.o("enable")['new'])
        self.assertEqual(self.o("recover")['open_changes'],1)

    def test_edit_after_rollback_has_new_identity(self):
        before=self.source.read_bytes()
        self.source.write_text("x=11\n")
        old=self.o("recover")["tickets"][0]
        self.source.write_bytes(before)
        self.o("recover")
        self.source.write_text("x=11\n")
        self.assertNotEqual(self.o("recover")["tickets"][0]["ticket"],old["ticket"])

class ReviewProof(unittest.TestCase):
    def test_explicit_trusted_receipt(self):
        import test_review as r
        fixture=r.Review()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.addCleanup(fixture.tearDown)
        project=fixture.root
        subprocess.check_call(["git","init","-q"],cwd=project)
        def invoke(name,data=None,fail=False):
            proc=subprocess.run([sys.executable,"-B",ROOT/"tabulex.py","observe",name],cwd=project,
                                capture_output=True,text=True,input=json.dumps(data))
            self.assertEqual(proc.returncode!=0,fail,(proc.stdout,proc.stderr))
            return json.loads(proc.stdout or "{}")
        invoke("init");invoke("enable")
        (project/"colour.py").write_text("B=1\n")
        ticket=invoke("recover")['tickets'][0]['ticket']
        fixture.direct(name='unrelated1')
        invoke("resolve-change",dict(ticket=ticket,unit=r.K1,event='unrelated1'),fail=True)
        r.act(fixture.a,"exactreceipt",direct={r.K2:dict(item=r.item(r.K2),verdict="session")},
              note="review "+ticket+" "+r.K2)
        fixture.cli("decide","--event","exactreceipt")
        result=invoke("resolve-change",dict(ticket=ticket,unit=r.K2,event="exactreceipt"))
        self.assertTrue(result["covered"])
        self.assertNotIn(ticket,[t["ticket"] for t in invoke('recover')['tickets']])
