"""Opt-in post-acceptance handoff. Never invokes tests or an Agent by itself."""
import argparse
import os
from pathlib import Path
import sys

from manual import Manual, safe, sha, jbytes, atomic, read_json, stamp
from test_evidence import ID, RUNS, bind, check, receipt_path

def require(ok,message):
    if not ok:
        raise ValueError(message)

def policy(m,target):
    # Only an explicit project-local opt-in authorizes the automatic continuation.
    if not m.cfg_path.is_file():
        return None
    config=read_json(m.cfg_path)
    if config.get("auto") is not True or config.get("post_test_auto") is not True:
        return None
    targets=config.get("post_test_targets",{})
    require(isinstance(targets,dict) and target in targets,"exact post-test target mapping required")
    specs=targets[target]
    require(isinstance(specs,list) and specs and all(isinstance(s,str) and s.strip() for s in specs)
            and len(specs)==len(set(specs)),"invalid post-test Spec mapping")
    excluded=set(m.cfg.get("excluded_specs",[]))
    if set(specs)<=excluded:
        return None
    require(not set(specs)&excluded,"mixed enabled and excluded Specs require separate explicit scopes")
    return specs

def state_path(m,run_id):
    require(isinstance(run_id,str) and ID.fullmatch(run_id),"invalid run ID")
    return safe(m.meta,"post-test/"+run_id+".json")

def lock_path(m,run_id):
    state_path(m,run_id)
    # Verification-run contents are excluded from the upstream exact snapshot.
    root=safe(m.project,RUNS+"/"+run_id)
    require(root.is_dir(),"explicit test run missing")
    return safe(root,".manual-handoff.lock")

def proof(m,item):
    p=safe(m.project,item["path"])
    require(p.is_relative_to(m.meta) and not p.is_relative_to(safe(m.meta,"post-test"))
            and p.is_file() and p.stat().st_size>0 and sha(p.read_bytes())==item["sha256"],
            "reviewed impact evidence missing or changed")

def verify_outcome(m,state,outcome):
    require(outcome.get("reviewed") is True and isinstance(outcome.get("reviewer"),str)
            and outcome["reviewer"].strip(),"actual reviewer required")
    proof(m,outcome["impact_evidence"])
    if outcome["result"]=="NO_IMPACT":
        require(not outcome.get("manifests") and not outcome.get("chapter_ids"),
                "no-impact outcome cannot claim delivery")
        return
    require(outcome["result"]=="REVIEWED_MANUAL","invalid handoff outcome")
    ids=outcome["chapter_ids"]
    require(isinstance(ids,list) and ids and len(ids)==len(set(ids)),"reviewed affected chapters required")
    selected=m.select(ids=ids,apply_scope=True)
    require(set(selected)==set(ids) and all(set(v["specs"])&set(state["specs"]) for v in selected.values()),
            "chapter selection does not match approved Specs")
    formats=m.cfg["formats"]
    require(isinstance(formats,list) and formats and all(f in ("md","html","docx","pdf","site") for f in formats),
            "invalid configured formats")
    manifests=outcome["manifests"]
    require(isinstance(manifests,dict) and set(manifests)==set(formats),"missing required format review")
    from delivery_review import check as check_delivery
    for fmt,name in manifests.items():
        path=safe(m.project,name)
        manifest=read_json(path)
        require(manifest["format"]==fmt and manifest["test_scope"]==[state["run_id"],state["target"]]
                and set(manifest["chapters"])==set(ids),"delivery scope or format mismatch")
        check_delivery(m,name)

def begin(m,run_id,target):
    specs=policy(m,target)
    if specs is None:
        return {"status":"SKIPPED_POLICY","run_id":run_id}
    path=state_path(m,run_id)
    lock=lock_path(m,run_id)
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.close(fd)
    try:
        # Bind before any claim/log write outside the excluded test run.
        receipt=bind(m,run_id,target)
        digest=sha(receipt_path(m,run_id).read_bytes())
        if path.exists():
            state=read_json(path)
            require(state["target"]==target and state["specs"]==specs and state["binding_sha256"]==digest,
                    "post-test claim changed")
            if state["status"]=="IN_PROGRESS":
                return {"status":"BLOCKED_IN_PROGRESS","run_id":run_id,
                        "note":"Do not replay automatically. Review existing work and resume explicitly."}
            require(state["status"]=="COMPLETED","unknown post-test state")
            verify_outcome(m,state,state["outcome"])
            return {"status":"ALREADY_COMPLETED","run_id":run_id,"result":state["outcome"]["result"]}
        state={"status":"IN_PROGRESS","run_id":run_id,"target":target,"specs":specs,
               "binding_sha256":digest,"at":stamp()}
        atomic(path,jbytes(state))
        return dict(state,status="READY_FOR_MANUAL",binding=receipt)
    finally:
        lock.unlink(missing_ok=True)

def complete(m,run_id,target,outcome):
    path=state_path(m,run_id)
    lock=lock_path(m,run_id)
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.close(fd)
    try:
        state=read_json(path)
        require(state["status"]=="IN_PROGRESS" and state["target"]==target and
                policy(m,target)==state["specs"],"missing or changed post-test claim")
        check(m,run_id,target)
        require(sha(receipt_path(m,run_id).read_bytes())==state["binding_sha256"],"test binding changed")
        verify_outcome(m,state,outcome)
        state.update(status="COMPLETED",outcome=outcome,finished_at=stamp())
        atomic(path,jbytes(state))
        return {"status":"COMPLETED","run_id":run_id,"result":outcome["result"],
                "note":"Reviewed manual outcome recorded; no commit, publication or customer acceptance."}
    finally:
        lock.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",default=".")
    p.add_argument("--run-id",required=True)
    p.add_argument("--target",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("begin")
    done=sub.add_parser("complete")
    done.add_argument("--plan",required=True)
    a=p.parse_args()
    try:
        m=Manual(a.project)
        result=begin(m,a.run_id,a.target) if a.command=="begin" else complete(m,a.run_id,a.target,read_json(Path(a.plan)))
        print(jbytes(result).decode(),end="")
        return 2 if result["status"].startswith("BLOCKED") else 0
    except Exception as exc:
        print(jbytes({"status":"BLOCKED","error_type":type(exc).__name__}).decode(),file=sys.stderr,end="")
        return 2

if __name__=="__main__":
    sys.exit(main())
