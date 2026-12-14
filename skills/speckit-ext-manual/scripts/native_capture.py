"""Explicit reviewed non-Web execution in a development environment.

The project-owned test command writes fresh JUnit XML to MANUAL_JUNIT_PATH.
No shell, implicit upstream test invocation, production access or auto-replay.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from manual import Manual, ID, safe, sha, jbytes, atomic, read_json, stamp

def require(ok,message):
    if not ok:
        raise ValueError(message)

def passing_cases(raw):
    require(0<len(raw)<=20*1024*1024,"invalid JUnit report size")
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"unsupported XML declaration")
    try:
        root=ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("invalid JUnit report") from exc
    tag=lambda e:e.tag.rsplit("}",1)[-1]
    require(tag(root) in ("testsuite","testsuites"),"not a JUnit report")
    cases={}
    for c in root.iter():
        if tag(c)=="testsuite":
            require(all(int(c.get(k,"0"))==0 for k in ("failures","errors","skipped")),"suite has nonpassing cases")
        if tag(c)!="testcase":
            continue
        require(bool(c.get("name")),"unnamed testcase")
        key=c.get("classname","")+"::"+c.get("name")
        require(key not in cases,"duplicate JUnit case")
        cases[key]=not any(tag(e) in ("failure","error","skipped") for e in c)
    require(bool(cases) and all(cases.values()),"nonpassing or empty JUnit execution")
    return sorted(cases)

def run(m,plan):
    require(plan.get("reviewed") is True and plan.get("non_production_reviewed") is True
            and plan.get("browser_required") is False and plan.get("side_effects_reviewed") is True,
            "review native execution scope, environment and side effects first")
    run_id=plan["run_id"]
    require(ID.fullmatch(run_id),"invalid native run ID")
    require(all(isinstance(plan.get(k),str) and plan[k].strip() for k in ("role","locale","target")),
            "native role, locale and target required")
    command=plan["argv"]
    require(isinstance(command,list) and command and all(isinstance(x,str) and x and "\x00" not in x for x in command),
            "explicit command argument list required")
    require(plan.get("credentials_in_argv") is False,"credentials must not be passed in argv")
    expected=plan["cases"]
    require(isinstance(expected,list) and expected and len(set(expected))==len(expected)
            and all(isinstance(x,str) and "::" in x for x in expected),"explicit unique expected cases required")
    timeout=plan.get("timeout_seconds",120)
    require(type(timeout) is int and 1<=timeout<=1800,"invalid execution timeout")
    cwd=safe(m.project,plan.get("cwd","."))
    require(cwd.is_dir(),"invalid working directory")
    root=safe(m.meta,"native-runs/"+run_id)
    snapshot=m.snapshot()
    root.mkdir(parents=True,exist_ok=False)
    report=root/"junit.xml"
    env=os.environ.copy()
    env["MANUAL_JUNIT_PATH"]=str(report)
    result={"run_id":run_id,"status":"FAIL","source_snapshot":snapshot,"target":plan["target"],
            "role":plan["role"],"locale":plan["locale"],"plan_sha256":sha(jbytes(plan)),
            "expected_cases":expected,"at":stamp()}
    try:
        # Do not persist stdout/stderr: native output may contain confidential data.
        proc=subprocess.run(command,cwd=cwd,env=env,shell=False,stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=timeout)
        result["exit_code"]=proc.returncode
        require(proc.returncode==0,"native command failed")
        report=safe(root,"junit.xml")
        require(report.is_file(),"command did not generate fresh JUnit")
        raw=report.read_bytes()
        cases=passing_cases(raw)
        require(set(expected)<=set(cases),"expected native case missing")
        result.update(cases=cases,junit_sha256=sha(raw))
        require(m.snapshot()==snapshot,"business source changed during execution")
        result["status"]="PASS_PENDING_REVIEW"
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        result["error_type"]=type(exc).__name__
    result["source_unchanged"]=m.snapshot()==snapshot
    atomic(root/"native.json",jbytes(result))
    return result

def check(m,entry,operation,sources,snapshot):
    name=operation["native_report"]
    path=safe(m.project,name)
    require(path.name=="native.json" and path.is_relative_to(safe(m.meta,"native-runs"))
            and name in sources and sha(path.read_bytes())==sources[name],"native run record missing or changed")
    rec=read_json(path)
    require(rec.get("status")=="PASS_PENDING_REVIEW" and rec.get("exit_code")==0
            and rec.get("source_snapshot")==snapshot and rec.get("source_unchanged") is True,
            "native execution failed or stale")
    require(rec.get("role")==entry["role"] and str(rec.get("locale","")).casefold()==entry["lang"].casefold()
            and rec.get("target")==operation.get("target") and operation.get("assertions_reviewed") is True,
            "native target, role, locale or assertion review mismatch")
    junit=safe(path.parent,"junit.xml")
    raw=junit.read_bytes()
    rel=junit.relative_to(m.project).as_posix()
    require(rel in sources and sha(raw)==sources[rel]==rec.get("junit_sha256"),"native report not bound")
    cases=passing_cases(raw)
    require(cases==rec.get("cases") and operation["case"] in rec.get("expected_cases",[])
            and operation["case"] in cases,"native operation testcase missing")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",default=".")
    p.add_argument("--plan",required=True)
    a=p.parse_args()
    journal=None
    try:
        m=Manual(a.project)
        from runlog import RunLog
        journal=RunLog(m,"native-capture")
        result=run(m,read_json(Path(a.plan)))
        result["execution_log"]=journal.finish(result["status"],result)
        print(jbytes(result).decode(),end="")
        return 0 if result["status"]=="PASS_PENDING_REVIEW" else 2
    except Exception as exc:
        if journal:
            journal.finish("BLOCKED",error=exc)
        print(jbytes({"status":"BLOCKED","error_type":type(exc).__name__}).decode(),file=sys.stderr,end="")
        return 2

if __name__=="__main__":
    sys.exit(main())
