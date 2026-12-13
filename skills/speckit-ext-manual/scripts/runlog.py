"""Local, redacted execution journals. Never store command arguments or exception messages."""
from pathlib import Path
import uuid
from manual import safe, atomic, jbytes, stamp

class RunLog:
    def __init__(self,m,command):
        self.m=m
        self.path=safe(m.meta,"execution/"+uuid.uuid4().hex+".json")
        self.record={"command":command,"status":"RUNNING","started_at":stamp(),"events":[]}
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
