"""Run a pinned upstream disposable HTTP/SQLite/Chromium fixture and consume its real gate.

Executed only by explicit compatibility CI, never by a consumer manual hook.
Synthetic review metadata exercises mechanics, not real independent reviewers.
"""
import argparse
import importlib.util
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import test_evidence as te
import post_test
from operation_review import CHECKS
from delivery_review import CHECKS as DELIVERY_CHECKS, review as review_delivery

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream",required=True)
    args=p.parse_args()
    root=Path(args.upstream).resolve()
    source=root/"ci/speckit-ext-test/run_fixture.py"
    spec=importlib.util.spec_from_file_location("upstream_fixture",source)
    fixture=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    command=fixture.command
    seen=[]
    def wrapped(project,script,*argv,**kw):
        if script == fixture.VERIFY and argv[0] == "freeze":
            # Initialize before upstream freezes its exact Git snapshot.
            m=manual.Manual(project)
            with patch.object(manual,"inventory",return_value={}):
                m.init()
            run_id=argv[argv.index("--run-id")+1]
            plan=manual.read_json(project/te.RUNS/run_id/"plan.json")
            m.cfg.update(auto=True,post_test_auto=True,post_test_targets={plan["target"]:["fixture"]})
            manual.atomic(m.cfg_path,manual.jbytes(m.cfg))
        result=command(project,script,*argv,**kw)
        if script != fixture.VERIFY or argv[0] != "gate":
            return result
        m=manual.Manual(project)
        run_id=argv[argv.index("--run-id")+1]
        run=project/te.RUNS/run_id
        target="CI synthetic fixture: "+run_id
        gate=manual.read_json(run/"gate.json")
        if gate["status"] != "PASS":
            try:
                post_test.begin(m,run_id,target)
            except ValueError:
                seen.append(gate["status"])
                return result
            raise AssertionError("non-PASS gate was consumed")
        claim=post_test.begin(m,run_id,target)
        assert claim["status"]=="READY_FOR_MANUAL"
        receipt=claim["binding"]
        assert post_test.begin(m,run_id,target)["status"]=="BLOCKED_IN_PROGRESS"
        assert receipt["test_snapshot"]==gate["snapshot"]
        assert len(receipt["screenshot_candidates"])==4
        assert all(c["privacy_status"]=="REVIEW_REQUIRED" and
                   c["role_locale_status"]=="UNCONFIRMED" for c in receipt["screenshot_candidates"])
        # Drive the whole mechanical handoff using the real test browser case.
        # This is a disposable fixture; text/reviewer records are intentionally synthetic.
        entry=dict(module="orders",title="Create order",role="customer",lang="en",
                   specs=["fixture"],routes=["/"],version="1",release="fixture",code_ref="fixture")
        m.apply({"changes":[{"id":"fixture","action":"add","entry":entry,
                             "markdown":"# Create order\n\nEnter an item and quantity. Submit the order and check confirmation."}]})
        case=next(c for c in receipt["screenshot_candidates"] if c["category"]=="current")
        proof=m.meta/"fixture-impact.md"
        proof.write_text("SYNTHETIC fixture impact and review; not real Agent or customer acceptance.",encoding="utf-8")
        runtime=run/"gate.json"
        ev=dict(id="fixture",status="PASS",reviewed=True,
                source_sha256=m.select()["fixture"]["sha256"],snapshot=m.snapshot(),code_ref="fixture",
                asset_hashes={},runtime_evidence=[{"path":runtime.relative_to(project).as_posix(),
                                                   "sha256":manual.sha(runtime.read_bytes())}],
                test_binding={"run_id":run_id,"target":target,"sha256":manual.sha(te.receipt_path(m,run_id).read_bytes())},
                operation_review={"approved":True,"reviewer":"synthetic-fixture",
                                  "checks":dict.fromkeys(CHECKS,"PASS"),
                                  "review_path":proof.relative_to(project).as_posix(),"review_sha256":manual.sha(proof.read_bytes()),
                                  "operations":[{"id":"create","kind":"test-browser","case_id":case["id"],
                                                 "manual_step":"Submit order and check confirmation",
                                                 "role_locale_reviewed":True}]})
        manual.atomic(m.meta/"evidence/fixture.json",manual.jbytes(ev))
        exported=m.export(m.select(),"md",test_scope=(run_id,target))
        assert exported["status"]=="EXPORTED_PENDING_RENDER_REVIEW",exported
        manifest=project/exported["manifest"]
        review_plan={"approved":True,"reviewer":"synthetic-fixture","manifest":exported["manifest"],
                     "manifest_sha256":manual.sha(manifest.read_bytes()),
                     "checks":{k:{"status":"NOT_APPLICABLE" if k=="page_furniture" else "PASS",
                                  "note":"Synthetic fixture only","evidence_path":proof.relative_to(project).as_posix(),
                                  "sha256":manual.sha(proof.read_bytes())} for k in DELIVERY_CHECKS}}
        assert review_delivery(m,review_plan)["status"]=="REVIEWED_PENDING_HANDOFF"
        outcome={"reviewed":True,"reviewer":"synthetic-fixture","result":"REVIEWED_MANUAL",
                 "chapter_ids":["fixture"],"manifests":{"md":exported["manifest"]},
                 "impact_evidence":{"path":proof.relative_to(project).as_posix(),"sha256":manual.sha(proof.read_bytes())}}
        assert post_test.complete(m,run_id,target,outcome)["status"]=="COMPLETED"
        assert post_test.begin(m,run_id,target)["status"]=="ALREADY_COMPLETED"
        assert te.check(m,run_id,target)==receipt
        # Altering actual captured test evidence must invalidate the receipt.
        image=run/receipt["screenshot_candidates"][0]["screenshot"]
        original=image.read_bytes()
        try:
            image.write_bytes(original+b"tampered")
            try:
                te.check(m,run_id,target)
            except ValueError:
                pass
            else:
                raise AssertionError("altered browser evidence accepted")
        finally:
            image.write_bytes(original)
        assert te.check(m,run_id,target)==receipt
        assert post_test.begin(m,run_id,target)["status"]=="ALREADY_COMPLETED"
        seen.append("PASS")
        return result
    fixture.command=wrapped
    with tempfile.TemporaryDirectory(prefix="manual-test-compat-") as tmp:
        output=Path(tmp)
        for name in ("healthy","ui_defect","missing_review"):
            fault,expected,code=fixture.CASES[name]
            row=fixture.fixture(name,fault,expected,code,output)
            assert row["matched"],row
    assert seen==["PASS","FAIL","BLOCKED"],seen
    print("Upstream gate compatibility: PASS, FAIL, BLOCKED; real browser artifacts, drift and privacy candidate checks passed")

if __name__=="__main__":
    main()
