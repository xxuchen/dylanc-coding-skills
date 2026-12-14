"""Actual pytest, HTTP and SQLite maintenance evidence with a positive and negative control."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"skills/speckit-ext-test"/"tests"))
from test_maintain import MaintenanceTests
import maintain as m
import reconcile as r


def execute(defect,output):
    f=MaintenanceTests("test_actual_operation_history_and_stale_invalidation")
    f.setUp()
    try:
        f.configure(native=True,defect=defect)
        gate=f.execute()
        if defect:
            evidence=f.run/"diagnosis.md"
            evidence.write_text("Synthetic fixture reviewer: observed amount 1 versus approved 100.",encoding="utf-8")
            f.review("FAILED",issues=[{"id":"DEF-AMOUNT","classification":"PRODUCT_DEFECT",
                     "feature_ids":["F1"],"asset_ids":["TC"],**f.ref,"evidence":evidence.name,
                     "evidence_sha256":r.digest(evidence),"reason":"actual injected incorrect amount"}])
        else:
            f.review()
        result=m.record(f.root,f.run)
        expected="PRODUCT_FAILURE" if defect else "VERIFIED_SCOPE"
        assert result["maintenance_status"]==expected,result
        assert gate["status"]==("FAIL" if defect else "PASS"),gate
        if defect:
            assert result["features"]=={"UNVERIFIED":1}
            assert result["issues"]=={"PRODUCT_DEFECT":1}
        else:
            assert result["features"]=={"VERIFIED_IN_RUN":1}
        name="amount_defect" if defect else "healthy"
        dest=output/name
        dest.mkdir(parents=True,exist_ok=True)
        for filename in ("api.xml","operation.json","gate.json","runtime.cleanup.json","maintenance.result.json"):
            shutil.copy2(f.run/filename,dest/filename)
        print("maintenance native "+name+": "+expected,flush=True)
        return {"scenario":name,"maintenance":result["maintenance_status"],"gate":gate["status"]}
    finally:
        f.doCleanups()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    os.environ["PYTHONUTF8"]="1"
    values=[execute(False,args.output),execute(True,args.output)]
    (args.output/"summary.json").write_text(json.dumps(values,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
