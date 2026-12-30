"""Conservative workflow regressions. Uses only a local temporary git worktree."""
import json,sys,tempfile,unittest,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import preflight as pf, design_docs as dd, verify
def dump(f,x):
    f.write_text(json.dumps(x),encoding='utf-8')
class Core(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=r=Path(td.name).resolve()
        subprocess.run(['git','init','-q',str(r)],check=True)
        self.new=n=r/verify.RUNS/'next'
        n.mkdir(parents=True)
        self.cfg=cfg=r/pf.setup.CONFIG
        dump(cfg,{'environment':{}})
        (r/'spec.md').write_text('spec')
        (r/'test.py').write_text('test')
        self.old=o=n.parent/'old'
        o.mkdir()
        self.plan={'target':'feature','baseline':'old','core_workflow':True,'environment':'dev',
            'browser':{'required':False,'reason':'native'},'metrics':{k:{'minimum':v} for k,v in verify.METRIC_FLOORS.items()},
            'jobs':[{'id':'native','junit':'x.xml','argv':['not-invoked']}]}
        self.data={'version':1,'review':{},'candidates':[],
            'documentation':dict.fromkeys('scope test_data impact risks applicability tools browser_mode'.split(),'explanation')|{'candidate_assessments':[]},
            'sources':[dict(id=kind,kind=kind,path=p,locator='file',candidate_count=0,no_candidates_reason='none') for p,kind in
                         [(pf.setup.CONFIG,'policy'),('spec.md','spec'),('test.py','existing-test')]],
            'cases':[dict(id='one',job='native',case='A::a',source_ids=['spec'],origin='new',title='t',steps='s',expected='e',assertion='a',reason='r')],
            'coverage':[dict(group=key,id='ID',case_ids=['one'],source_ids=['spec']) for key in ['requirements','scenarios','regressions']]}
        dump(o/'plan.json',self.plan)
        dump(o/'test-matrix.json',dict(self.data,review={'decision':'APPROVED'},documentation={'review_scope':'old'}))
        dump(o/'freeze.json',{'workflow_mode':'core','plan_sha256':verify.digest(o/'plan.json'),
            'design_sha256':{'test-matrix.json':verify.digest(o/'test-matrix.json')},
            'design_source_sha256':{s['path']:verify.digest(r/s['path']) for s in self.data['sources']}})
    def seed(self):
        return pf.seed(self.root,'feature','old','next')
    def test_seed(self):
        self.assertEqual(self.seed()['status'],'UNREVIEWED_DRAFT')
        self.assertEqual([x.name for x in self.new.iterdir()],['test-matrix.json'])
        d=verify.read(self.new/'test-matrix.json')
        self.assertFalse(d['review'] or d['documentation'])
        with self.assertRaises(ValueError): self.seed()
    def test_reject_changed(self):
        for f in [self.cfg,self.root/'spec.md',self.old/'plan.json',self.old/'test-matrix.json']:
            txt=f.read_bytes()
            f.write_bytes(txt+b' ')
            with self.assertRaises(ValueError): self.seed()
            f.write_bytes(txt)
        with self.assertRaises(ValueError): pf.seed(self.root,'other','old','next')
        self.assertFalse(list(self.new.iterdir()))
    def test_bad_config(self):
        self.cfg.unlink()
        with self.assertRaises(ValueError): self.seed()
        self.cfg.write_bytes(b' '*(pf.k.MAX_BYTES+1))
        with self.assertRaises(ValueError): self.seed()
        self.cfg.unlink()
        alt=self.root/'alt'
        dump(alt,{'environment':{}})
        try: self.cfg.symlink_to(alt)
        except OSError: self.skipTest('symlinks unavailable')
        with self.assertRaises(ValueError): self.seed()
    def test_changed_test(self):
        (self.root/'test.py').write_text('changed')
        self.assertEqual(self.seed()['inspect_source_ids'],['existing-test'])
    def test_managed(self):
        f=self.old/'freeze.json'
        dump(f,dict(verify.read(f),workflow_mode='managed'))
        with self.assertRaises(ValueError): self.seed()
    def draft(self):
        dump(self.new/'plan.base.json',self.plan)
        dump(self.new/'test-matrix.json',self.data)
        return dd.check_draft(self.root,self.new)
    def test_draft_readonly(self):
        self.assertEqual(self.draft()['status'],'DRAFT_ONLY')
        self.assertEqual({f.name for f in self.new.iterdir()},{'test-matrix.json','plan.base.json'})
        self.assertEqual(verify.read(self.new/'test-matrix.json'),self.data)
        dump(self.new/'freeze.json',{})
        with self.assertRaises(ValueError):self.draft()
    def test_invalid_draft(self):
        self.data['coverage'][0]['case_ids']=['missing']
        with self.assertRaises(ValueError):self.draft()
    def test_policy_required(self):
        self.plan['metrics']={}
        with self.assertRaises(ValueError):self.draft()
    def test_conflict(self):
        self.plan['requirements']={}
        with self.assertRaises(ValueError):self.draft()
if __name__=='__main__':unittest.main()
