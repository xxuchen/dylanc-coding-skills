import unittest
from unittest.mock import patch
import test_reconcile as fixture
import scan_index as si
import scope_contract as sc


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Stage3Tests("test_bound_gate_positive")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f=self.f
        f.put(".gitignore",(f.root/".gitignore").read_text()+".specify/verification/cache/\n")

    def run_dir(self,name):
        p=self.f.root/fixture.r.RUNS/name
        p.mkdir()
        return p

    def test_refresh_reuses_and_reparses_actual_changed_bytes(self):
        f=self.f
        one=si.refresh(f.root,self.run_dir("index1"),["specs"])
        two=si.refresh(f.root,self.run_dir("index2"),["specs"])
        self.assertGreater(one["cache"]["parsed"],0)
        self.assertGreater(two["cache"]["reused"],0)
        self.assertEqual(two["cache"]["parsed"],0)
        f.put("src/Quote.java",'@GetMapping("/changed")\n')
        three=si.refresh(f.root,self.run_dir("index3"),["specs"])
        self.assertGreaterEqual(three["cache"]["parsed"],1)
        self.assertGreater(three["cache"]["reused"],0)

    def test_page_is_local_snapshot_not_rescan(self):
        f=self.f
        run=self.run_dir("index1")
        value=si.refresh(f.root,run,["specs"])
        with patch.object(fixture.k,"discover",side_effect=AssertionError("unexpected rescan")):
            page=si.page(f.root,run,value["snapshot_sha256"],2,0)
        self.assertEqual(page["status"],"SNAPSHOT_ONLY")
        self.assertLessEqual(len(page["records"]["items"]),2)

    def test_corrupted_cache_rebuilds(self):
        f=self.f
        si.refresh(f.root,self.run_dir("index1"),["specs"])
        (f.root/si.CACHE).write_text("invalid",encoding="utf-8")
        value=si.refresh(f.root,self.run_dir("index2"),["specs"])
        self.assertGreater(value["cache"]["parsed"],0)

    def test_nonignored_cache_not_written(self):
        f=self.f
        f.put(".gitignore",fixture.r.RUNS+"/\nlocal.json\n")
        value=si.refresh(f.root,self.run_dir("index1"),["specs"])
        self.assertFalse(value["persistent_cache_written"])
        self.assertFalse((f.root/si.CACHE).exists())


if __name__=="__main__":
    unittest.main()
