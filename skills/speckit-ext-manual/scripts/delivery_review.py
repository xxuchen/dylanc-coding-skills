"""Bind final rendered output to an explicit reviewed handoff decision.

Mechanical integrity checks do not establish visual or semantic correctness.
"""
import argparse
from pathlib import Path
import sys

from manual import Manual,safe,sha,jbytes,stamp,atomic,read_json

CHECKS=("content","links","images","layout","customer_style","privacy","page_furniture")

def require(ok,message):
    if not ok:
        raise ValueError(message)

def hashes(stage):
    result={}
    for p in sorted(stage.rglob("*")):
        require(not p.is_symlink(),"symlink in delivery")
        if p.is_file():
            result[p.relative_to(stage).as_posix()]=sha(p.read_bytes())
    require(bool(result),"empty delivery")
    return result

def record(m,stage,fmt,selected,render_check,test_scope):
    require(stage.is_relative_to(m.dist) and stage!=m.dist,"invalid delivery directory")
    evidence={k:sha(safe(m.meta,"evidence/"+k+".json").read_bytes()) for k in selected}
    value={"status":"PENDING_RENDER_REVIEW","format":fmt,
           "output":stage.relative_to(m.project).as_posix(),"files":hashes(stage),
           "snapshot":m.snapshot(),"config_sha256":sha(jbytes(m.cfg)),
           "chapters":{k:v["sha256"] for k,v in selected.items()},
           "chapter_metadata_sha256":sha(jbytes(selected)),
           "revision_sha256":sha(m.revisions(selected).encode("utf-8")),
           "evidence":evidence,"test_scope":list(test_scope) if test_scope else None,
           "structural_check":render_check,"at":stamp()}
    path=safe(m.meta,"delivery-reviews/"+stage.name+"/manifest.json")
    require(not path.exists(),"delivery manifest already exists")
    atomic(path,jbytes(value))
    return path.relative_to(m.project).as_posix()

def validate(m,plan):
    require(plan.get("approved") is True and isinstance(plan.get("reviewer"),str)
            and plan["reviewer"].strip(),"explicit reviewer and approval required")
    path=safe(m.project,plan["manifest"])
    require(path.is_relative_to(safe(m.meta,"delivery-reviews")) and path.name=="manifest.json",
            "invalid delivery manifest")
    require(sha(path.read_bytes())==plan["manifest_sha256"],"delivery manifest changed")
    value=read_json(path)
    stage=safe(m.project,value["output"])
    require(stage.is_relative_to(m.dist) and stage.is_dir() and hashes(stage)==value["files"],
            "delivered output changed")
    require(m.snapshot()==value["snapshot"] and sha(jbytes(m.cfg))==value["config_sha256"],
            "source or configuration changed")
    selected=m.select(ids=list(value["chapters"]),apply_scope=True)
    require({k:v["sha256"] for k,v in selected.items()}==value["chapters"],"chapter selection changed")
    require(sha(jbytes(selected))==value.get("chapter_metadata_sha256") and
            sha(m.revisions(selected).encode("utf-8"))==value.get("revision_sha256"),
            "chapter metadata or customer revision history changed")
    require(all(sha(safe(m.meta,"evidence/"+k+".json").read_bytes())==digest
                for k,digest in value["evidence"].items()),"chapter evidence changed")
    scope=tuple(value["test_scope"]) if value["test_scope"] else None
    gate,_=m.verify(selected,scope)
    require(gate["status"]=="EVIDENCE_PRESENT","chapter evidence gate no longer passes")
    # No relaxed draft mode may be approved for customer handoff.
    report=m.report(selected,scope)
    require(report.get("semantic_status")=="PASS","chapter semantic review incomplete")
    checks=plan.get("checks")
    require(isinstance(checks,dict) and set(checks)==set(CHECKS),"incomplete final delivery checks")
    for name in CHECKS:
        item=checks[name]
        require(isinstance(item,dict),"invalid check review")
        if name=="page_furniture" and value["format"] in ("md","html","site"):
            require(item.get("status") in ("PASS","NOT_APPLICABLE"),"invalid page review")
        else:
            require(item.get("status")=="PASS","unpassed delivery check: "+name)
        require(isinstance(item.get("note"),str) and item["note"].strip(),"review note required")
        proof=safe(m.project,item["evidence_path"])
        require(proof.is_relative_to(m.meta) and not proof.is_relative_to(safe(m.meta,"delivery-reviews"))
                and proof.is_file() and proof.stat().st_size>0 and sha(proof.read_bytes())==item["sha256"],
                "missing or changed render review evidence")
    return path,checks

def review(m,plan):
    path,checks=validate(m,plan)
    result={"status":"REVIEWED_PENDING_HANDOFF","manifest":plan["manifest"],
            "manifest_sha256":plan["manifest_sha256"],"reviewer":plan["reviewer"],
            "checks":checks,"at":stamp(),
            "note":"Recorded reviewer approval of bound artifacts; no automatic publication or customer acceptance."}
    receipt=safe(path.parent,"review.json")
    require(not receipt.exists(),"review already recorded; use a new export for a new review")
    atomic(receipt,jbytes(result))
    return result

def check(m,manifest):
    path=safe(m.project,manifest)
    require(path.name=="manifest.json" and path.is_relative_to(safe(m.meta,"delivery-reviews")),
            "invalid delivery manifest")
    receipt=safe(path.parent,"review.json")
    value=read_json(receipt)
    require(value.get("status")=="REVIEWED_PENDING_HANDOFF" and value.get("manifest")==manifest,
            "missing or mismatched delivery review receipt")
    validate(m,dict(value,approved=True))
    return {"status":"REVIEWED_PENDING_HANDOFF","manifest":manifest,
            "review_sha256":sha(receipt.read_bytes()),"checked_at":stamp()}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",default=".")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan")
    mode.add_argument("--check",help="revalidate an existing delivery manifest and approval before handoff")
    a=p.parse_args()
    try:
        m=Manual(a.project)
        result=review(m,read_json(Path(a.plan))) if a.plan else check(m,a.check)
        print(jbytes(result).decode(),end="")
        return 0
    except Exception as exc:
        print(jbytes({"status":"BLOCKED","error_type":type(exc).__name__}).decode(),file=sys.stderr,end="")
        return 2

if __name__=="__main__":
    sys.exit(main())
