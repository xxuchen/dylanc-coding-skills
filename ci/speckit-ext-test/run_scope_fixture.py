"""Real pytest/JUnit acceptance of a synchronized native asset, with injected defects.
Synthetic approvals only; runs inside disposable repositories, no actual business data.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
SKILL=HERE.parents[1]/"skills/speckit-ext-test"
sys.path.insert(0,str(SKILL/"tests"))
from test_reconcile import Stage3Tests
import assets as a
import reconcile as r
import knowledge as k
import scope_contract as sc
import verify


def execute(case,output):
    f=Stage3Tests("test_bound_gate_positive")
    f.setUp()
    try:
        old_test=f.test
        (f.root/old_test).unlink()
        f.test="test_quote.py"
        f.old=("from quote import quote\n\n"
               "def test_quote():\n"
               "    result = quote('old')\n"
               "    assert result['price'] == 100\n"
               "    assert result['currency'] == 'USD'\n")
        f.put(f.test,f.old)
        f.put("quote.py","def quote(locator):\n    return {'price':100, 'currency':'USD'}\n")
        f.put(".gitignore",r.RUNS+"/\nlocal.json\n__pycache__/\n.pytest_cache/\n")
        f.data["features"]=f.data["features"][:1]
        f.data["edges"]=[]
        f.data["features"][0]["entrypoints"]=[{"kind":"module","source_ref":"I1"}]
        f.data["sources"]=[s for s in f.data["sources"] if s["id"] not in {"I2","I3","I1","T","T2","D"}]
        f.data["sources"]+=[f.src("I1","implementation","quote.py",2),f.src("T","test",f.test,5),
                            f.src("T2","test",f.test,6),f.src("D","test",f.test,4)]
        f.data["assets"][0].update(path=f.test,native_key="test_quote::test_quote")
        f.save_catalog()
        f.git("add","-A")
        f.git("commit","-qm","native fixture baseline")
        f.base=r.head(f.root)
        baseline=f.baseline/"workspace.baseline.json"
        baseline.unlink()
        r.write_new(baseline,r.manifest(f.root,["local.json"]))
        if case=="price_defect":
            f.put("quote.py","def quote(locator):\n    return {'price':1, 'currency':'USD'}\n")
        elif case=="currency_defect":
            f.put("quote.py","def quote(locator):\n    return {'price':100, 'currency':'EUR'}\n")
        f.request(f.old.replace("'old'","'new'"))
        result=f.apply()
        assert result["status"]=="APPLIED_UNVERIFIED"
        f.data["sources"]=[f.src(s["id"],s["kind"],s["path"],s["start_line"])
                           if s["path"] in (f.test,"quote.py") else s for s in f.data["sources"]]
        expected=f.publication()
        assert r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)["status"]=="PUBLISHED_UNVERIFIED"
        ref={"job":"native","case":"test_quote::test_quote"}
        plan={"target":"native quote fixture","baseline":f.base,"environment":"disposable pytest fixture",
              "requirements":{"R1":[ref],"R2":[ref]},"scenarios":{"S":[ref]},
              "regressions":{"feature:F1":[ref]},"metrics":{},
              "browser":{"required":False,"reason":"pure native calculation fixture"},
              "asset_execution":{"TC":{"path":f.test,**ref}},
              "jobs":[{"id":"native","cwd":".","timeout":60,"junit":"native.xml",
                  "argv":[sys.executable,"-m","pytest","-p","no:cacheprovider",f.test,
                          "-q","--junitxml="+str(f.run/"native.xml")]}]}
        spec={"schema_version":1,"mode":"catalog","catalog_sha256":r.catalog_hash(f.root),"scope":"release",
              "view":"target","feature_ids":["F1"],"requirement_ids":["R1","R2"],
              "review":"scope.review.json","extra_inputs":["local.json"],"baseline_run":"baseline",
              "asset_records":["asset-change-change1.json"]}
        from design_fixture import approve_fixture_quality
        approve_fixture_quality(f.run,plan)
        facts=sc.facts(f.root,plan,spec,f.model())
        assert f.test in facts["test_changes"],facts
        r.write_new(f.run/"scope.facts.json",facts)
        scope_evidence=f.run/"scope-evidence.md"
        scope_evidence.write_text("SYNTHETIC CI review only",encoding="utf-8")
        change=facts["test_changes"][f.test]
        review=dict(spec)
        review.pop("review")
        review.update(decision="APPROVED",reviewer="fixture reviewer",provenance="synthetic CI",
                      unknowns_reviewed=True,scope_complete=True,reason="native asset and scope fixture",
                      evidence=scope_evidence.name,evidence_sha256=r.digest(scope_evidence),
                      extra_input_sha256={"local.json":r.digest(f.root/"local.json")},
                      scope_facts_sha256=r.digest(f.run/"scope.facts.json"),
                      test_change_reviews=[{"path":f.test,**change,"decision":"APPROVED",
                           "reason":"synthetic driver-only review","evidence":"asset-review.md",
                           "evidence_sha256":r.digest(f.run/"asset-review.md"),"assertions_reviewed":True,
                           "coverage_reviewed":True,"operation_reviewed":True}])
        r.write_new(f.run/"scope.review.json",review)
        spec["review_sha256"]=r.digest(f.run/"scope.review.json")
        plan["knowledge_binding"]=spec
        from design_fixture import prepare_design
        prepare_design(f.root,f.run,plan,"specs/quote/spec.md")
        r.write_new(f.run/"plan.json",plan)
        final=dict.fromkeys(verify.CHECKS,True)
        final.update(blocking_defects=0,high_security_defects=0,design_evidence="design.md",review_evidence="review.md")
        r.write_new(f.run/"review.json",final)
        for name in ("design.md","review.md"):
            (f.run/name).write_text("SYNTHETIC CI evidence",encoding="utf-8")
        freeze=f.cli("freeze")
        assert freeze.returncode==0,freeze.stdout+freeze.stderr
        result=f.cli("run","--job","native")
        expect=0 if case=="healthy" else 1
        assert result.returncode==expect,result.stdout+result.stderr
        # Synthetic post-execution reviewer evidence for gate mechanics only.
        (f.run/"final-review.md").write_text(
            "SYNTHETIC post-execution review fixture; no real independent reviewer claim.",
            encoding="utf-8")
        final.update(reviewer="fixture-final-reviewer",
                     provenance="SYNTHETIC post-execution CI fixture only",
                     review_evidence="final-review.md")
        (f.run/"review.json").write_text(json.dumps(final,indent=2),encoding="utf-8")
        gate=f.cli("gate")
        assert gate.returncode==expect,gate.stdout+gate.stderr
        data=json.loads(gate.stdout)
        status="PASS" if expect==0 else "FAIL"
        assert data["status"]==status,data
        native=ET.parse(f.run/"native.xml").find(".//testcase")
        assert native is not None and native.get("name")=="test_quote"
        failure=native.find("failure")
        if case=="healthy":
            assert failure is None
        else:
            text=failure.text if failure is not None else ""
            assert failure is not None and ("price" if case=="price_defect" else "currency") in text,text
        dest=output/case
        dest.mkdir(parents=True,exist_ok=True)
        for name in ("native.xml","gate.json","native.result.json","scope.facts.json","asset-change-change1.json"):
            shutil.copy2(f.run/name,dest/name)
        print(f"catalog native {case}: expected {status}; actual {data['status']}",flush=True)
        return {"case":case,"expected":status,"actual":data["status"],"matched":True}
    finally:
        f.doCleanups()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    os.environ["PYTHONUTF8"]="1"
    results=[]
    for case in ("healthy","price_defect","currency_defect"):
        try:
            results.append(execute(case,args.output))
        except Exception as exc:
            results.append({"case":case,"matched":False,"error":str(exc)})
            print(case+": "+str(exc),file=sys.stderr)
    (args.output/"summary.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    return 0 if all(x["matched"] for x in results) else 1


if __name__=="__main__":
    sys.exit(main())
