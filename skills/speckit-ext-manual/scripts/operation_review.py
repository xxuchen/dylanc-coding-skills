"""Check reviewed per-operation mappings. No claim of independent semantic judgment."""
import re
import xml.etree.ElementTree as ET
from manual import safe,sha,read_json

CHECKS=("coverage","business_rules","roles","language","privacy","screenshot_alignment")
ACTIONS={"goto","click","fill","fill_env","fill_account","select","check"}

def require(ok,message):
    if not ok:
        raise ValueError(message)

def check(m,entry,ev,snapshot):
    review=ev.get("operation_review")
    require(isinstance(review,dict) and review.get("approved") is True,"missing approved operation review")
    require(isinstance(review.get("reviewer"),str) and review["reviewer"].strip(),"missing reviewer identity")
    checks=review.get("checks",{})
    require(isinstance(checks,dict) and all(checks.get(k)=="PASS" for k in CHECKS),
            "incomplete semantic review checks")
    proof=safe(m.project,review["review_path"])
    require(proof.is_file() and proof.stat().st_size>0 and sha(proof.read_bytes())==review["review_sha256"],
            "operation review artifact missing or changed")
    operations=review.get("operations")
    require(isinstance(operations,list) and bool(operations),"no reviewed operations")
    sources={item["path"]:item["sha256"] for item in ev.get("runtime_evidence",[])}
    seen=set()
    cache={}
    for operation in operations:
        ident=operation["id"]
        require(isinstance(ident,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}",ident) and ident not in seen,
                "invalid or duplicate operation ID")
        seen.add(ident)
        require(isinstance(operation.get("manual_step"),str) and operation["manual_step"].strip(),
                "missing reviewed manual step")
        kind=operation.get("kind")
        if kind=="capture":
            name=operation["capture"]
            path=safe(m.project,name)
            require(path.name=="capture.json" and path.is_relative_to(safe(m.meta,"runs")) and name in sources,
                    "capture report is not bound runtime evidence")
            if name not in cache:
                require(sha(path.read_bytes())==sources[name],"capture report changed")
                capture=read_json(path)
                require(capture.get("status")=="PASS_PENDING_VISUAL_REVIEW" and
                        capture.get("source_snapshot")==snapshot and capture.get("source_unchanged") is True and
                        re.fullmatch(r"[a-f0-9]{64}",capture.get("plan_sha256","")) is not None,
                        "capture execution incomplete or stale")
                require(capture.get("role")==entry["role"] and
                        str(capture.get("locale","")).casefold()==entry["lang"].casefold(),
                        "capture role or language mismatch")
                rows=capture.get("steps",[])
                by_step={r["step"]:r for r in rows}
                require(bool(rows) and len(by_step)==len(rows) and all(r.get("status")=="PASS" for r in rows),
                        "capture contains failed or duplicate steps")
                cache[name]=(capture,by_step)
            capture,rows=cache[name]
            actions=operation.get("action_steps",[])
            asserts=operation.get("assertion_steps",[])
            require(isinstance(actions,list) and actions and all(rows.get(k,{}).get("action") in ACTIONS for k in actions),
                    "operation has no executed action")
            require(isinstance(asserts,list) and asserts and all(str(rows.get(k,{}).get("action","")).startswith("expect_") for k in asserts),
                    "operation has no executed assertion")
            order={k:i for i,k in enumerate(rows)}
            require(len(set(actions))==len(actions) and len(set(asserts))==len(asserts) and
                    max(order[k] for k in actions)<max(order[k] for k in asserts),
                    "operation needs an assertion after its final executed action")
            images=operation.get("screenshot_steps",[])
            require(isinstance(images,list),"invalid screenshot step mapping")
            available={item["step"]:item for item in capture.get("screenshots",[])}
            for image in images:
                item=available[image]
                raw=safe(m.project,item["path"])
                require(rows.get(image,{}).get("action")=="screenshot" and raw.is_relative_to(path.parent) and
                        raw.is_file() and sha(raw.read_bytes())==item["sha256"],"capture screenshot missing or changed")
        elif kind=="test-browser":
            from test_evidence import chapter_binding
            receipt=chapter_binding(m,ev)
            rows={item["id"]:item for item in receipt["screenshot_candidates"]}
            require(operation.get("case_id") in rows and operation.get("role_locale_reviewed") is True,
                    "upstream browser case or role/locale review missing")
        elif kind=="native-capture":
            if m.cfg.get("require_test_binding") or "test_binding" in ev:
                from test_evidence import chapter_binding, RUNS
                bound=chapter_binding(m,ev)
                plan=read_json(safe(m.project,RUNS+"/"+bound["run_id"]+"/plan.json"))
                require(plan["browser"]["required"] is False,"native-only proof cannot replace required browser proof")
            from native_capture import check as check_native
            check_native(m,entry,operation,sources,snapshot)
        elif kind=="test-native":
            from test_evidence import chapter_binding, RUNS
            receipt=chapter_binding(m,ev)
            root=safe(m.project,RUNS+"/"+receipt["run_id"])
            plan=read_json(safe(root,"plan.json"))
            require(plan["browser"]["required"] is False,"native-only proof cannot replace required browser proof")
            require(operation.get("role_locale_reviewed") is True,"native role and language applicability not reviewed")
            scenario=operation["scenario_id"]
            refs=plan["scenarios"].get(scenario,[])
            job_id,case_id=operation["job"],operation["case"]
            require(any(ref["job"]==job_id and ref["case"]==case_id for ref in refs),
                    "native case is outside the reviewed scenario")
            job=next((j for j in plan["jobs"] if j["id"]==job_id),None)
            require(job is not None and bool(job.get("junit")),"missing native JUnit job")
            result=read_json(safe(root,job_id+".result.json"))
            report=safe(root,job["junit"])
            raw=report.read_bytes()
            require(len(raw)<=20*1024*1024 and sha(raw)==result["artifacts"][job["junit"]],
                    "native JUnit evidence changed or oversized")
            require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"unsupported XML declaration")
            try:
                xml=ET.fromstring(raw)
            except ET.ParseError as exc:
                raise ValueError("invalid native JUnit XML") from exc
            matches=[c for c in xml.iter() if c.tag.rsplit("}",1)[-1]=="testcase" and
                     c.get("classname","")+"::"+c.get("name","")==case_id]
            require(len(matches)==1 and not any(c.tag.rsplit("}",1)[-1] in
                    ("failure","error","skipped") for c in matches[0]),"native case did not pass")
        else:
            raise ValueError("unsupported operation evidence kind")
    return {"status":"PASS","operation_count":len(seen),
            "note":"Reviewed evidence mapping present; semantic judgment remains with the identified reviewer."}
