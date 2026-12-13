"""Local, redacted execution journals. Never store command arguments or exception messages."""
from pathlib import Path
import os
import uuid
from manual import ID, safe, atomic, jbytes, stamp, read_json

class RunLog:
    def __init__(self,m,command):
        self.m=m
        workflow=os.environ.get("SPECKIT_MANUAL_RUN_ID")
        stage=None
        if workflow:
            if not ID.fullmatch(workflow):
                raise ValueError("invalid correlated workflow run ID")
            record=read_json(safe(m.meta,"workflow-runs/"+workflow+"/journal.json"))
            running=[k for k,v in record["stages"].items() if v["status"]=="RUNNING"]
            if len(running)!=1:
                raise ValueError("start one workflow stage before executing a correlated command")
            stage=running[0]
        prefix="execution/"+(workflow+"/" if workflow else "")
        self.path=safe(m.meta,prefix+uuid.uuid4().hex+".json")
        self.record={"command":command,"workflow_run_id":workflow,"stage":stage,
                     "status":"RUNNING","started_at":stamp(),"events":[]}
        atomic(self.path,jbytes(self.record))
    def event(self,stage,status,**details):
        allowed={k:v for k,v in details.items() if k in ("error_type","count","format","run_id")
                 and isinstance(v,(str,int,bool))}
        self.record["events"].append(dict(stage=stage,status=status,at=stamp(),**allowed))
        atomic(self.path,jbytes(self.record))
    def finish(self,status,result=None,error=None):
        self.record.update(status=status,finished_at=stamp())
        if error:
            self.record["error_type"]=type(error).__name__
        artifacts=[]
        if isinstance(result,dict):
            for key in ("path","archive","report_path","draft","original"):
                value=result.get(key)
                if isinstance(value,str):
                    try:
                        path=Path(value).resolve()
                        if path.is_relative_to(self.m.project):
                            artifacts.append(path.relative_to(self.m.project).as_posix())
                    except (ValueError,OSError):
                        pass
            if isinstance(result.get("outputs"),list):
                for item in result["outputs"]:
                    for key in ("path","archive"):
                        value=item.get(key) if isinstance(item,dict) else None
                        if isinstance(value,str):
                            path=Path(value).resolve()
                            if path.is_relative_to(self.m.project):
                                artifacts.append(path.relative_to(self.m.project).as_posix())
        self.record["artifacts"]=sorted(set(artifacts))
        atomic(self.path,jbytes(self.record))
        return self.path.relative_to(self.m.project).as_posix()
