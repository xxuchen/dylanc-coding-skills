"""Agent-driven checkpoints: no implicit test invocation or side-effect replay."""
import argparse
import json
import os
from pathlib import Path
import sys

from manual import Manual,ID,safe,sha,jbytes,stamp,atomic,read_json

STAGES=("impact","prepare","capture","generation","verification","export","render-review")

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def hashes(m,paths):
    require(isinstance(paths,list) and paths and len(paths)==len(set(paths)),
            "unique existing stage artifacts required")
    result={}
    for name in paths:
        p=safe(m.project,name)
        require(p.is_file() and p.stat().st_size<=100*1024*1024,"missing or oversized artifact")
        require(not p.is_relative_to(safe(m.meta,"workflow-runs")),"workflow journal is not stage evidence")
        result[name]=sha(p.read_bytes())
    return result

def directory(m,run_id):
    require(isinstance(run_id,str) and ID.fullmatch(run_id),"invalid workflow run ID")
    return safe(m.meta,"workflow-runs/"+run_id)

def start(m,run_id,plan):
    require(plan.get("reviewed") is True and isinstance(plan.get("target"),str)
            and plan["target"].strip(),"reviewed target required")
    d=directory(m,run_id)
    d.mkdir(parents=True,exist_ok=False)
    record={"run_id":run_id,"target":plan["target"],"plan_sha256":sha(jbytes(plan)),
            "snapshot":m.snapshot(),"config_sha256":sha(jbytes(m.cfg)),
            "created_at":stamp(),"status":"RUNNING",
            "stages":{s:{"status":"PENDING","attempts":0} for s in STAGES}}
    atomic(d/"journal.json",jbytes(record))
    return record

def verify_prior(m,record,stage=None):
    require(record["snapshot"]==m.snapshot() and record["config_sha256"]==sha(jbytes(m.cfg)),
            "workflow source or configuration changed; start new reviewed run")
    for key,item in record["stages"].items():
        if stage is not None and key==stage:
            break
        if item["status"]=="DONE":
            require(hashes(m,list(item["artifacts"]))==item["artifacts"],
                    "completed stage evidence changed: "+key)

def advance(m,run_id,stage,action,detail):
    require(stage in STAGES,"unknown workflow stage")
    d=directory(m,run_id)
    lock=safe(d,"workflow.lock")
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.close(fd)
    path=safe(d,"journal.json")
    try:
        record=read_json(path)
        verify_prior(m,record,stage)
        index=STAGES.index(stage)
        require(all(record["stages"][s]["status"]=="DONE" for s in STAGES[:index]),
                "previous stage not complete")
        item=record["stages"][stage]
        require(all(record["stages"][s]["status"]=="PENDING" for s in STAGES[index+1:]),
                "later stage already started")
        if action=="begin":
            require(item["status"] in ("PENDING","FAILED","RUNNING"),"stage already completed")
            if item["status"]!="PENDING":
                require(detail.get("retry_reviewed") is True,"retry requires explicit review")
                if stage in ("prepare","capture"):
                    require(detail.get("side_effects_reconciled") is True,
                            "reconcile external side effects before retry")
            item.update(status="RUNNING",attempts=item["attempts"]+1,started_at=stamp())
            item.pop("error_type",None)
        elif action=="done":
            require(item["status"]=="RUNNING" and detail.get("reviewed") is True,"stage must be running and reviewed")
            artifacts=hashes(m,detail["artifacts"])
            item.update(status="DONE",artifacts=artifacts,finished_at=stamp())
        elif action=="fail":
            require(item["status"]=="RUNNING","stage is not running")
            error=detail.get("error_type","StageFailure")
            require(isinstance(error,str) and error.isidentifier() and len(error)<=80,"invalid error type")
            item.update(status="FAILED",error_type=error,finished_at=stamp())
        else:
            raise ValueError("invalid stage action")
        record["status"]=("CHECKPOINTS_COMPLETE_PENDING_HANDOFF_REVIEW" if all(
            i["status"]=="DONE" for i in record["stages"].values()) else
            "PARTIAL" if action=="fail" else "RUNNING")
        atomic(path,jbytes(record))
        return record
    finally:
        lock.unlink(missing_ok=True)

def status(m,run_id):
    record=read_json(directory(m,run_id)/"journal.json")
    verify_prior(m,record)
    return record

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",default=".")
    p.add_argument("--run-id",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("start")
    a.add_argument("--plan",required=True)
    sub.add_parser("status")
    for action in ("begin","done","fail"):
        a=sub.add_parser(action)
        a.add_argument("--stage",required=True,choices=STAGES)
        a.add_argument("--detail",required=True)
    args=p.parse_args()
    try:
        m=Manual(args.project)
        if args.command=="start":
            result=start(m,args.run_id,read_json(Path(args.plan)))
        elif args.command=="status":
            result=status(m,args.run_id)
        else:
            result=advance(m,args.run_id,args.stage,args.command,read_json(Path(args.detail)))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
