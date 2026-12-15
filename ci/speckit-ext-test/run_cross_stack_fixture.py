"""Actual Node/Chromium and single-JVM connection evidence fixtures.
All review records remain synthetic. No Maven/Gradle/JDBC server claim.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

HERE=Path(__file__).resolve().parent
SKILL=HERE.parents[1]/"skills/speckit-ext-test"
sys.path.insert(0,str(SKILL/"tests"))
sys.path.insert(0,str(SKILL/"scripts"))
import test_runtime
import runtime
import runtime_session
import reconcile as r
from design_fixture import prepare_design,approve_fixture_quality

def bind(f,adapter,targets):
    # These cross-stack fixtures validate actual browser/API/DB target identity;
    # coverage and mutation tooling are outside this fixture's declared scope.
    f.plan["metrics"]={}
    f.f.job["artifacts"]=[]
    approve_fixture_quality(f.run,f.plan)
    f.spec["job_targets"]={"api":{"adapter":adapter,"job_sha256":runtime.canonical(f.f.job),**targets}}
    ev=f.run/"runtime-review.md"
    ev.write_text("Synthetic reviewed disposable local targets",encoding="utf-8")
    review={"schema_version":1,"contract_sha256":runtime.canonical({k:v for k,v in f.spec.items() if k not in {"review","review_sha256"}}),
            "decision":"APPROVED","reviewer":"fixture","provenance":"synthetic","evidence":ev.name,
            "evidence_sha256":r.digest(ev),"targets_reviewed":True,"side_effects_reviewed":True}
    f.f.put("runtime.review.json",review)
    f.spec["review_sha256"]=r.digest(f.run/"runtime.review.json")
    f.f.put("plan.json",f.plan)
    prepare_design(f.root,f.run,f.plan,"spec.md")

def finish(f,name,expected,output):
    result=runtime_session.session(f.root,f.run)
    assert result["status"]=="EXECUTED_REVIEW_REQUIRED",result
    out=f.f.call("gate")
    expected_code={"PASS":0,"BLOCKED":2,"FAIL":1}[expected]
    assert out.returncode==expected_code,(name,out.stdout,out.stderr,result)
    gate=json.loads(out.stdout)
    assert gate["status"]==expected,gate
    dest=output/name
    dest.mkdir(parents=True,exist_ok=True)
    for item in f.run.iterdir():
        if item.is_file() and item.suffix in {".json",".xml",".jfr",".zip",".png",".log"}:
            shutil.copy2(item,dest/item.name)
    print(name+": "+expected,flush=True)
    return {"case":name,"status":gate["status"]}

def fixture():
    f=test_runtime.RuntimeTests("test_real_owned_process_job_gate_cleanup")
    f.setUp()
    return f

def java_case(output,wrong):
    f=fixture()
    server=None
    try:
        java=Path(shutil.which("java")).resolve()
        javac=java.with_name("javac.exe" if os.name=="nt" else "javac")
        assert javac.is_file()
        shutil.copy2(HERE/"cross-stack"/"NativeQuote.java",f.root/"NativeQuote.java")
        subprocess.run([str(javac),str(f.root/"NativeQuote.java")],cwd=f.root,check=True,timeout=60)
        url=f.url+"/quote"
        if wrong:
            class Other(BaseHTTPRequestHandler):
                def do_GET(self):
                    self.send_response(200); self.end_headers(); self.wfile.write(b'{"amount":100}')
                def log_message(self,*args): pass
            server=HTTPServer(("127.0.0.1",0),Other)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            url="http://127.0.0.1:"+str(server.server_port)+"/quote"
        f.f.job.update(argv=[str(java),"-cp",".","NativeQuote",url,str(f.f.report)],timeout=60)
        bind(f,"java-jfr",{"http":["api"],"sqlite":{}})
        return finish(f,"java_wrong_peer" if wrong else "java_healthy","BLOCKED" if wrong else "PASS",output)
    finally:
        if server:
            server.shutdown();server.server_close()
        f.doCleanups()

def browser_case(output,mock):
    import playwright
    f=fixture()
    old={k:os.environ.get(k) for k in ("SPECKIT_PLAYWRIGHT_LIBRARY","SPECKIT_BROWSER_BASE","SPECKIT_BROWSER_EVIDENCE","SPECKIT_BROWSER_MOCK")}
    try:
        # The Python distribution bundles playwright-core (not @playwright/test).
        # CI uses a real Node @playwright/test install, pinned to 1.51.0.
        lib=HERE/"cross-stack"/"node_modules"/"playwright"
        assert lib.is_dir(),"pinned Node Playwright missing"
        os.environ.update(SPECKIT_PLAYWRIGHT_LIBRARY=str(lib),SPECKIT_BROWSER_BASE=f.url,
                          SPECKIT_BROWSER_EVIDENCE=str(f.run),SPECKIT_BROWSER_MOCK="1" if mock else "0")
        # Same actual disposable server provides separate reviewed frontend and API roles.
        front=copy.deepcopy(f.spec["components"][0]);front.pop("launch")
        front.update(id="front",kind="frontend")
        f.spec["components"].append(front)
        categories=("current","related","smoke","exploratory")
        ref=lambda x:[{"job":"api","case":"test::"+x}]
        f.plan["requirements"]={"FR":ref("current")}
        f.plan["scenarios"]={"SC":ref("current")}
        f.plan["regressions"]={"REG":ref("related")}
        cases=[]
        for name in categories:
            item={"id":name,"category":name,"title":name,"steps":"Click quote","expected":"Amount 100",
                  "job":"api","case":"test::"+name,"trace":name+".zip","screenshot":name+".png","page_url":f.url,
                  "api_requests":[{"method":"GET","url":f.url+"/quote","status":200}]}
            if name=="current":item["scenarios"]=["SC"]
            if name=="related":item["regressions"]=["REG"]
            cases.append(item)
        f.plan["browser"]={"required":True,"base_url":f.url,"cases":cases,"non_browser":{}}
        shutil.copy2(HERE/"cross-stack"/"browser.test.cjs",f.root/"browser.test.cjs")
        f.f.job.update(argv=[str(Path(shutil.which("node")).resolve()),"--test","--test-reporter=junit",
                             "--test-reporter-destination="+str(f.f.report),str(f.root/"browser.test.cjs")],
                       timeout=180,artifacts=[x+ext for x in categories for ext in (".zip",".png")])
        f.f.review["browser_reviewed"]=True
        f.f.put("review.json",f.f.review)
        bind(f,"playwright-trace",{"http":["front","api"],"sqlite":{}})
        return finish(f,"browser_mock" if mock else "browser_healthy","BLOCKED" if mock else "PASS",output)
    finally:
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        f.doCleanups()

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",required=True,type=Path)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    rows=[java_case(args.output,False),java_case(args.output,True),browser_case(args.output,False),browser_case(args.output,True)]
    (args.output/"summary.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")

if __name__=="__main__":
    main()
