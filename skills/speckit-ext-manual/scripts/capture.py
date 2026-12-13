#!/usr/bin/env python3
"""Execute an explicit, reviewed browser walkthrough against a non-production system."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

from manual import Manual, safe, atomic, jbytes, stamp, ID, read_json

def origin(url):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("invalid HTTP(S) target")
    port = u.port
    host = u.hostname.lower()
    if ":" in host:
        host = "[" + host + "]"
    return u.scheme + "://" + host + (":" + str(port) if port and port != (443 if u.scheme=="https" else 80) else "")

def resolve_base(m, plan):
    explicit = plan.get("base_url") or m.cfg.get("runtime", {}).get("base_url")
    if explicit:
        return explicit
    config = safe(m.project, ".specify/verification/config.json")
    if config.is_file():
        value = read_json(config)
        env = value.get("environment", {})
        if value.get("version") != 2 or env.get("mode") not in ("development", "isolated"):
            raise ValueError("unsupported or unsafe verification environment; review development configuration")
        base = env.get("frontend_url")
        if isinstance(base, str) and base.strip():
            # Discovery only; existing target review checks still apply in run().
            return base
    raise ValueError("configure development base URL")

def run(m, plan):
    from playwright.sync_api import sync_playwright, expect
    run_id = plan["run_id"]
    if not ID.fullmatch(run_id):
        raise ValueError("invalid run ID")
    root = safe(m.meta, "runs/" + run_id)
    if root.exists():
        raise ValueError("run ID already exists")
    runtime = m.cfg.get("runtime", {})
    base = resolve_base(m, plan)
    role = plan.get("role", "unspecified")
    account = runtime.get("accounts", {}).get(role, {})
    mask_selectors = m.cfg.get("mask_selectors", [])
    if not isinstance(mask_selectors, list) or not all(isinstance(v, str) and v.strip() for v in mask_selectors):
        raise ValueError("invalid configured mask selectors")
    text_patterns = m.cfg.get("mask_text_patterns", [])
    if not isinstance(text_patterns,list) or any(not isinstance(p,str) or not p or len(p)>500 for p in text_patterns):
        raise ValueError("invalid screenshot text mask patterns")
    compiled_patterns = [re.compile(p) for p in text_patterns]
    main_origin = origin(base)
    allowed = {main_origin, *(origin(s) for s in plan.get("dev_origins", []))}
    # Review actual target against project config; never assume a hostname is safe by name.
    if plan.get("non_production_reviewed") is not True:
        raise ValueError("review effective non-production target before execution")
    host = urlsplit(base).hostname
    if host not in ("localhost", "127.0.0.1", "::1") and plan.get("remote_dev_target_reviewed") is not True:
        raise ValueError("explicitly identify remote development target")
    steps = plan["steps"]
    if not isinstance(steps, list) or not steps:
        raise ValueError("walkthrough must contain steps")
    if not any(s.get("action","").startswith("expect_") for s in steps):
        raise ValueError("walkthrough needs executable assertions")
    ids = [s["id"] for s in steps]
    if len(set(ids)) != len(ids) or any(not ID.fullmatch(s) for s in ids):
        raise ValueError("invalid or duplicate step IDs")
    viewport = plan.get("viewport", m.cfg["viewport"])
    if not all(isinstance(viewport.get(k),int) and 100 <= viewport[k] <= 4096 for k in ("width","height")):
        raise ValueError("invalid viewport")
    try:
        source_snapshot=m.snapshot()
    except (OSError,ValueError,subprocess.SubprocessError):
        source_snapshot=None
    plan_sha256=hashlib.sha256(jbytes(plan)).hexdigest()
    root.mkdir(parents=True)
    records = []
    screenshots = []
    blocked_requests = []
    status = "FAIL"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                context = browser.new_context(viewport=viewport, locale=plan.get("locale","zh-CN"), service_workers="block")
                def restrict(route):
                    try:
                        if origin(route.request.url) in allowed:
                            route.continue_()
                            return
                    except ValueError:
                        pass
                    # Never log query strings, request data or headers.
                    blocked_requests.append("external or invalid request blocked")
                    route.abort()
                context.route("**/*", restrict)
                page = context.new_page()
                page.set_default_timeout(15000)
                secret_selectors = set()
                for step in steps:
                    action, ident = step["action"], step["id"]
                    try:
                        loc = page.locator(step["selector"]) if "selector" in step else None
                        if action == "goto":
                            url = urljoin(base, step["path"])
                            if origin(url) not in allowed:
                                raise ValueError("navigation outside reviewed dev origins")
                            response = page.goto(url, wait_until="domcontentloaded")
                            if response and not response.ok:
                                raise ValueError("navigation HTTP failure")
                        elif action == "click":
                            loc.click()
                        elif action == "fill":
                            loc.fill(str(step["value"]))
                        elif action == "fill_env":
                            # Do not record names or values in runtime output.
                            loc.fill(os.environ[step["env"]])
                            secret_selectors.add(step["selector"])
                        elif action == "fill_account":
                            field = step.get("field")
                            if field not in ("username", "password"):
                                raise ValueError("unsupported account field")
                            env = account.get(field + "_env")
                            if not isinstance(env, str) or not env:
                                raise ValueError("account environment variable not configured")
                            loc.fill(os.environ[env])
                            secret_selectors.add(step["selector"])
                        elif action == "select":
                            loc.select_option(value=step["value"])
                        elif action == "check":
                            loc.check()
                        elif action == "expect_visible":
                            expect(loc).to_be_visible()
                        elif action == "expect_text":
                            expect(loc).to_have_text(step["text"])
                        elif action == "expect_value":
                            expect(loc).to_have_value(step["value"])
                        elif action == "expect_url":
                            target = urljoin(base, step["path"])
                            if origin(target) not in allowed:
                                raise ValueError("assertion URL outside reviewed dev origins")
                            expect(page).to_have_url(target)
                        elif action == "screenshot":
                            # Explicit masks must match visible elements; silence is not proof.
                            masks=[]
                            for selector in step.get("masks", []):
                                candidate = page.locator(selector)
                                if candidate.count() == 0:
                                    raise ValueError("configured mask not found")
                                masks.append(candidate)
                            # Built-in privacy masks and project rules apply whenever present.
                            # This is a baseline; visual review must still cover business PII.
                            automatic = [
                                "input[type=password]", "input[autocomplete=current-password]",
                                "input[autocomplete=new-password]", "[data-sensitive]",
                                "[data-private]", "[data-pii]",
                                "input[autocomplete=email]", "input[autocomplete=tel]",
                            ] + mask_selectors + sorted(secret_selectors)
                            for selector in dict.fromkeys(automatic):
                                candidate = page.locator(selector)
                                if candidate.count():
                                    masks.append(candidate)
                            for pattern in compiled_patterns:
                                candidate = page.get_by_text(pattern)
                                if candidate.count():
                                    masks.append(candidate)
                            if step.get("privacy_reviewed_plan") is not True:
                                raise ValueError("screenshot masking plan requires review")
                            f = safe(root, ident + ".png")
                            args = dict(path=str(f), mask=masks, mask_color="#000000", animations="disabled")
                            if loc is not None:
                                loc.screenshot(**args)
                            else:
                                page.screenshot(full_page=bool(step.get("full_page", False)), **args)
                            screenshots.append({"step":ident, "path":f.relative_to(m.project).as_posix(),
                                                "sha256":hashlib.sha256(f.read_bytes()).hexdigest(),
                                                "privacy_status":"PENDING_VISUAL_REVIEW",
                                                "mask_locator_count":len(masks)})
                        else:
                            raise ValueError("unsupported action")
                        if origin(page.url) not in allowed:
                            raise ValueError("page outside reviewed dev origins")
                        records.append({"step":ident,"action":action,"status":"PASS"})
                    except Exception as exc:
                        # Playwright errors can include field values or URLs. Avoid serializing them.
                        records.append({"step":ident,"action":action,"status":"FAIL","error_type":type(exc).__name__})
                        break
                else:
                    status = "PASS_PENDING_VISUAL_REVIEW"
            finally:
                browser.close()
    except Exception as exc:
        records.append({"step":"runtime","status":"FAIL","error_type":type(exc).__name__})
    try:
        source_unchanged=source_snapshot is not None and m.snapshot()==source_snapshot
    except (OSError,ValueError,subprocess.SubprocessError):
        source_unchanged=False
    if status=="PASS_PENDING_VISUAL_REVIEW" and not source_unchanged:
        status="BLOCKED"
    report = {"run_id":run_id,"at":stamp(),"status":status,
              "source_snapshot":source_snapshot,"source_unchanged":source_unchanged,
              "plan_sha256":plan_sha256,"role":plan.get("role","unspecified"),
              "locale":plan.get("locale","zh-CN"),"viewport":viewport,
              "steps":records,"screenshots":screenshots,"blocked_request_count":len(blocked_requests)}
    atomic(safe(root,"capture.json"),jbytes(report))
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".")
    parser.add_argument("--plan", required=True)
    args = parser.parse_args()
    journal=None
    try:
        m=Manual(args.project)
        from runlog import RunLog
        journal=RunLog(m,"capture")
        result=run(m,json.loads(Path(args.plan).read_text(encoding="utf-8")))
        journal.event("walkthrough",result["status"],count=len(result["steps"]),run_id=result["run_id"])
        result["execution_log"]=journal.finish(result["status"],result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result["status"]=="PASS_PENDING_VISUAL_REVIEW" else 2
    except Exception as exc:
        if journal:
            journal.finish("BLOCKED",error=exc)
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
