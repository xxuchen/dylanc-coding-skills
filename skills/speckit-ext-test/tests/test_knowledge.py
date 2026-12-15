"""Stage-2 synthetic catalog tests: source and relation mechanics, not business approval."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import knowledge as k


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        subprocess.run(["git","-C",str(self.root),"init","-q"],check=True)
        self.put("custom/requirements.md","# Quote\nFR-001 Price 100\nFR-002 Currency USD\n")
        self.put("custom/change.md","# Amend\nFR-001 Price 90\n")
        self.put("decisions/approval.md","Synthetic approval baseline and target\n")
        self.put("decisions/review.md","Synthetic review reference only\n")
        self.put("app/Quote.java","@PostMapping(\"/quote\")\nvoid quote() {}\n@Scheduled(cron=\"*\")\nvoid sync() {}\n")
        self.put("app/routes.ts","const routes=[{ path: '/quote' }];\n")
        self.put("app/cli.py","from argparse import ArgumentParser\n")
        self.put("app/events.java","@KafkaListener(topics=\"quote\")\n")
        self.put("tests/quote.spec.ts","test('quote', () => expect(price).toBe(100));\n")
        self.put("pom.xml","<project/>\n")
        self.put("AGENTS.md","Synthetic instructions\n")
        self.sources=[self.src("S1","spec","custom/requirements.md",2),
                      self.src("S2","spec","custom/requirements.md",3),
                      self.src("S3","spec","custom/change.md",2),
                      self.src("A","approval","decisions/approval.md",1),
                      self.src("V","review","decisions/review.md",1),
                      self.src("I","implementation","app/Quote.java",1),
                      self.src("T","test","tests/quote.spec.ts",1)]
        self.r1=self.req("R1","price","CURRENT","S1")
        self.r2=self.req("R2","currency","CURRENT","S2")
        self.r3=self.req("R3","price","PENDING_IMPLEMENTATION","S3",[{"kind":"supersedes","target":"R1"}])
        self.f=self.feature("F1","Quote",["R1","R2","R3"],["TC1"])
        self.data={"schema_version":1,"sources":self.sources,"requirements":[self.r1,self.r2,self.r3],
                   "features":[self.f],"edges":[],
                   "assets":[{"id":"TC1","native_key":"Quote::test","path":"tests/quote.spec.ts","feature_ids":["F1"],
                       "requirement_ids":["R1","R2"],"assertion_refs":["T"],"driver_refs":["T"],"review_ref":"V"}]}

    def put(self,name,text):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(text,encoding="utf-8")
        return p

    def src(self,id_,kind,path,line):
        return {"id":id_,"kind":kind,"path":path,"start_line":line,"end_line":line,
                **k.fingerprint(self.root,path,line,line)}

    def req(self,id_,rule,state,source,relations=None):
        return {"id":id_,"rule_key":rule,"scope":"release","state":state,"source_refs":[source],
                "approval_ref":"A","review_ref":"V","relations":relations or []}

    def feature(self,id_,name,requirements,assets):
        return {"id":id_,"name":name,"aliases":["old-name"],"lifecycle":"ACTIVE","predecessors":[],
                "requirements":requirements,"source_refs":["I"],"entrypoints":[{"kind":"api","source_ref":"I"}],
                "asset_ids":assets,"unknowns":["dynamic calls unknown"],"review_ref":"V",
                "details":{"preconditions":[],"operations":["request"],"interfaces":[],"data":[],"side_effects":[]}}

    def model(self):
        return k.validate(self.root,self.data)

    def effective(self,view="target"):
        return k.effective(self.model(),"release",view)

    def test_current_and_target_separated(self):
        self.assertEqual(self.effective("current")["effective_candidates"],["R1","R2"])
        self.assertEqual(self.effective()["effective_candidates"],["R2","R3"])
        self.assertEqual(self.effective()["suppressed"],["R1"])
        self.assertEqual(self.effective()["status"],"REVIEW_REQUIRED")

    def test_draft_never_replaces_approved(self):
        self.r3.update(state="DRAFT",approval_ref=None,review_ref=None)
        self.assertEqual(self.effective()["effective_candidates"],["R1","R2"])

    def test_later_number_not_approval(self):
        self.r3["relations"]=[]
        d=self.effective()
        self.assertEqual(d["status"],"BLOCKED")
        self.assertEqual(d["effective_candidates"],[])

    def test_approved_missing_evidence_rejected(self):
        self.r3["approval_ref"]=None
        with self.assertRaises(ValueError): self.model()

    def test_approval_review_overlap_rejected(self):
        self.sources[4]=self.src("V","review","decisions/approval.md",1)
        with self.assertRaises(ValueError): self.model()

    def test_current_cannot_replace_pending_target(self):
        self.r3["relations"]=[]
        self.r1["relations"]=[{"kind":"supersedes","target":"R3"}]
        with self.assertRaises(ValueError): self.model()

    def test_record_expansion_paged(self):
        self.f["details"]["operations"]=["step "+str(i) for i in range(25)]
        d=k.record(self.model(),"features","F1",10,10)
        ops=d["record"]["details"]["operations"]
        self.assertEqual(ops["items"][0],"step 10")
        self.assertEqual(ops["next_offset"],20)
        self.assertEqual(d["state"],"UNVERIFIED")

    def test_record_missing_rejected(self):
        with self.assertRaises(ValueError): k.record(self.model(),"features","missing",10,0)

    def test_task_is_not_authority(self):
        self.sources[2]["kind"]="task"
        with self.assertRaises(ValueError): self.model()

    def test_observed_behavior_is_not_authority(self):
        self.sources[2]["kind"]="observation"
        with self.assertRaises(ValueError): self.model()

    def test_stale_approved_change_blocks_target(self):
        self.put("custom/change.md","Changed\nFR-001 Price 75\n")
        self.assertEqual(self.effective()["status"],"BLOCKED")
        self.assertEqual(self.effective("current")["effective_candidates"],["R1","R2"])

    def test_stale_approval_blocks(self):
        self.put("decisions/approval.md","Different decision\n")
        self.assertEqual(self.effective()["status"],"BLOCKED")

    def test_explicit_conflict(self):
        self.r3["state"]="CONFLICT"
        self.assertEqual(self.effective()["status"],"BLOCKED")

    def test_cycle_rejected(self):
        self.r1["relations"]=[{"kind":"supersedes","target":"R3"}]
        with self.assertRaises(ValueError): self.model()

    def test_cross_scope_replacement_rejected(self):
        self.r3["scope"]="another"
        with self.assertRaises(ValueError): self.model()

    def test_replacement_other_rule_rejected(self):
        self.r3["relations"]=[{"kind":"supersedes","target":"R2"}]
        with self.assertRaises(ValueError): self.model()

    def test_retirement_keeps_other_atomic_rule(self):
        self.r3["relations"]=[{"kind":"retires","target":"R1"}]
        self.assertEqual(self.effective()["effective_candidates"],["R2"])

    def test_competing_retirement_blocks(self):
        self.data["requirements"].append(self.req("R4","price","APPROVED","S3",[{"kind":"retires","target":"R1"}]))
        self.assertEqual(self.effective()["status"],"BLOCKED")

    def test_invalid_locator_stale(self):
        self.sources[0].update(start_line=99,end_line=99)
        self.assertEqual(self.model()["source_states"]["S1"],"STALE")

    def test_false_locator_hash_stale(self):
        self.sources[0]["locator_sha256"]="0"*64
        self.assertEqual(self.model()["source_states"]["S1"],"STALE")

    def test_deleted_source_stale(self):
        (self.root/"app/Quote.java").unlink()
        self.assertEqual(self.model()["feature_states"]["F1"],"STALE")

    def test_test_edit_stales_feature_and_asset(self):
        self.put("tests/quote.spec.ts","test('quote', () => expect(price).toBe(1));\n")
        m=self.model()
        self.assertEqual(m["asset_states"]["TC1"],"STALE")
        self.assertEqual(m["feature_states"]["F1"],"STALE")

    def test_runtime_dependency_lead_extends_impact_and_stales(self):
        # Actual two HTTP operations in a disposable local app. Use its
        # existing operation log, not a custom trace platform. The review
        # source here is synthetic fixture evidence, not a genuine approval.
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        import threading
        import urllib.request
        import reconcile as r
        observed=[]
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                observed.append(self.path)
                if self.path=="/quote":
                    with urllib.request.urlopen("http://127.0.0.1:"+str(self.server.server_port)+"/currency",timeout=5) as reply:
                        raw=reply.read()
                elif self.path=="/currency":
                    raw=b"USD"
                else:
                    self.send_error(404);return
                self.send_response(200);self.end_headers();self.wfile.write(raw)
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with urllib.request.urlopen("http://127.0.0.1:"+str(server.server_port)+"/quote",timeout=5) as reply:
                self.assertEqual(reply.read(),b"USD")
        finally:
            server.shutdown();server.server_close()
        self.assertEqual(observed,["/quote","/currency"])
        self.put("evidence/operation.md"," -> ".join(observed)+"\n")
        self.put("app/Currency.java","class Currency {}\n")
        self.sources.extend([self.src("O","observation","evidence/operation.md",1),
                             self.src("I2","implementation","app/Currency.java",1)])
        f2=self.feature("F2","Currency",[],[])
        f2.update(source_refs=["I2"],entrypoints=[{"kind":"module","source_ref":"I2"}])
        self.data["features"].append(f2)
        before=r.impacted(self.model(),["app/Quote.java"],[])
        self.assertNotIn("F2",before["related_features"])
        # Unresolved fixture boundaries already force conservative fallback.
        self.assertIn("F2",before["regression_candidates"])
        self.assertTrue(before["expand_scope"])
        self.data["edges"].append({"id":"E","from":"F1","to":"F2","kind":"runtime-call",
                                   "source_refs":["O","V","I2"],"evidence_level":5,"unknowns":[]})
        model=self.model()
        self.assertEqual(model["edge_states"]["E"],"UNVERIFIED")
        after=r.impacted(model,["app/Quote.java"],[])
        self.assertIn("F2",after["related_features"])
        self.assertIn("F2",after["regression_candidates"])
        self.assertTrue(after["expand_scope"])
        self.put("evidence/operation.md","changed evidence\n")
        self.assertEqual(self.model()["edge_states"]["E"],"STALE")

    def test_runtime_dependency_lead_needs_actual_source_categories(self):
        self.data["features"].append(self.feature("F2","Other",[],[]))
        edge={"id":"E","from":"F1","to":"F2","kind":"call","source_refs":["I","V"],
              "evidence_level":5,"unknowns":[]}
        self.data["edges"].append(edge)
        with self.assertRaisesRegex(ValueError,"observed operation"):
            self.model()
        self.put("evidence/operation.md","synthetic operation locator\n")
        self.sources.append(self.src("O","observation","evidence/operation.md",1))
        edge.update(source_refs=["O","V"],evidence_level=4)
        with self.assertRaisesRegex(ValueError,"native test locator"):
            self.model()
        edge["source_refs"].append("T")
        self.assertEqual(self.model()["edge_states"]["E"],"UNVERIFIED")

    def test_no_false_runtime_or_fresh(self):
        s=k.summary(self.model())
        self.assertEqual(s["verified_features"],0)
        self.assertEqual(s["runtime_status"],"NOT_RUN")
        self.assertEqual(s["features"],{"UNVERIFIED":1})
        self.assertEqual(s["assets"],{"UNREVIEWED":1})

    def test_feature_rename_preserves_id(self):
        self.f["name"]="New quote"
        d=k.query(self.model(),"old-name",10,0)
        self.assertIn("F1",[x["id"] for x in d["matches"]["items"]])
        self.assertIn("TC1",[x["id"] for x in d["matches"]["items"]])

    def test_requirement_path_and_asset_query(self):
        for target in ("R1","custom/requirements.md","TC1","tests/quote.spec.ts"):
            d=k.query(self.model(),target,100,0)
            self.assertIn("F1",[x["id"] for x in d["matches"]["items"]])
            self.assertEqual(d["coverage"],"UNKNOWN")

    def test_paging_and_unknown(self):
        m=self.model()
        d=k.query(m,"F1",1,0)
        self.assertEqual(len(d["matches"]["items"]),1)
        self.assertGreater(d["matches"]["total"],1)
        self.assertEqual(d["matches"]["next_offset"],1)
        self.assertEqual(k.query(m,"missing",10,0)["matches"]["total"],0)

    def test_legacy_not_authority(self):
        self.f.update(lifecycle="LEGACY_UNSPECIFIED",requirements=[])
        self.data["assets"][0]["requirement_ids"]=[]
        self.assertEqual(self.model()["features"]["F1"]["lifecycle"],"LEGACY_UNSPECIFIED")
        self.f["requirements"]=["R1"]
        with self.assertRaises(ValueError): self.model()

    def test_split_merge_lineage(self):
        self.f["lifecycle"]="RETIRED"
        self.data["features"].extend([self.feature("F2","One",["R1"],[]),self.feature("F3","Two",["R2"],[])])
        for f in self.data["features"][1:]:
            f["predecessors"]=["F1"]
        self.data["features"].append(self.feature("F4","Merged",["R1","R2"],[]))
        self.data["features"][-1]["predecessors"]=["F2","F3"]
        self.assertEqual(self.model()["features"]["F4"]["predecessors"],["F2","F3"])
        self.f["predecessors"]=["F4"]
        with self.assertRaises(ValueError): self.model()

    def test_duplicate_test_and_orphan_reference_rejected(self):
        self.f["asset_ids"]=[]
        with self.assertRaises(ValueError): self.model()

    def test_discover_custom_spec_and_multiple_entry_kinds(self):
        d=k.scan(self.root,["custom"],100,0)
        for kind in ("spec-artifact-candidate","obligation-candidate","page","api","cli","schedule","message","module","test-asset-candidate"):
            self.assertGreater(d["counts"].get(kind,0),0,kind)
        self.assertEqual(d["coverage"],"UNKNOWN")
        self.assertNotIn("Price 100",json.dumps(d))

    def test_audit_unmapped_entry_spec_and_test(self):
        self.put("tests/new.spec.ts","test('new', () => {});\n")
        d=k.audit(self.root,self.model(),["custom"],100,0)
        issues=d["issues"]["items"]
        self.assertTrue(any(x.get("kind")=="schedule" and x["issue"]=="unmapped-entry-candidate" for x in issues))
        self.assertTrue(any(x.get("path")=="tests/new.spec.ts" and x["issue"]=="unmapped-test-candidate" for x in issues))
        self.assertTrue(any(x.get("id")=="R3" and x["issue"]=="no-indexed-test" for x in issues))
        self.assertTrue(any(x.get("path")=="custom/requirements.md" and x["issue"]=="unmapped-spec-candidate" for x in issues))

    def test_unsafe_paths(self):
        self.put(".env","secret\n")
        for path in ("../outside","/etc/passwd",".env",".specify/verification/runs/x/log.txt"):
            with self.assertRaises(ValueError): k.fingerprint(self.root,path,1,1)

    def test_scan_excludes_sensitive_paths(self):
        self.put(".env","secret\n")
        d=k.scan(self.root,["custom"],100,0)
        self.assertNotIn(".env",json.dumps(d))
        self.assertGreater(d["unknown"]["excluded_sensitive_or_internal"],0)

    def test_duplicate_json_member(self):
        self.put("candidate.json",'{"schema_version":1,"schema_version":2}')
        with self.assertRaises(ValueError): k.read_catalog(self.root,"candidate.json")

    def test_cli_read_only(self):
        catalog=self.put(k.CATALOG,json.dumps(self.data))
        before=catalog.read_bytes()
        env=__import__("os").environ|{"PYTHONIOENCODING":"utf-8"}
        p=subprocess.run([sys.executable,k.__file__,"effective","--root",str(self.root),"--scope","release","--limit","1"],
                         capture_output=True,encoding="utf-8",env=env)
        self.assertEqual(p.returncode,0,p.stderr)
        d=json.loads(p.stdout)
        self.assertEqual(d["effective_candidates"]["total"],2)
        self.assertEqual(d["effective_candidates"]["next_offset"],1)
        self.assertEqual(before,catalog.read_bytes())


if __name__=="__main__":
    unittest.main()
