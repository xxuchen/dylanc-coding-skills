"""Check reviewed per-operation mappings. No claim of independent semantic judgment."""
import re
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
        else:
            raise ValueError("unsupported operation evidence kind")
    return {"status":"PASS","operation_count":len(seen),
            "note":"Reviewed evidence mapping present; semantic judgment remains with the identified reviewer."}
