#!/usr/bin/env python3
"""Read-only consumer of speckit-ext-test v0.4.0 evidence. Never runs tests."""
import hashlib
import os
from pathlib import Path
import re
from datetime import datetime

from manual import safe, read_json, atomic, jbytes, git, stamp, sha

RUNS = ".specify/verification/runs"
DESIGN = ("test-case-review.md", "test-plan.md", "test-matrix.json", "test-plan-review.md")
REVIEWS = ("independent_design", "independent_review", "scope_complete",
           "assertions_valid", "environment_safe", "applicability_valid",
           "metrics_valid", "source_approved")
CONTRACT = "speckit-ext-test/0.4.0"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def snapshot(root, extra=()):
    # Exact v0.4.0 fingerprint when extra is empty. Projection only after binding.
    require(Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").strip())).resolve() == root,
            "project must be Git repository root")
    excludes = (RUNS, *extra)
    h = hashlib.sha256()
    head = git(root, "rev-parse", "HEAD").strip()
    h.update(head)
    h.update(git(root, "diff", "--cached", "--binary", "--", ".",
                 *(":(exclude)" + p for p in excludes)))
    raw = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for b in sorted(set(raw.split(b"\0")) - {b""}):
        name = os.fsdecode(b)
        if any(name == p or name.startswith(p + "/") for p in excludes):
            continue
        p = root / name
        h.update(b + b"\0")
        if p.is_symlink():
            h.update(b"link:" + os.fsencode(os.readlink(p)))
        elif p.is_file():
            h.update(digest(p).encode())
        elif not p.exists():
            h.update(b"deleted")
        else:
            raise ValueError("unsupported tracked directory/submodule")
        h.update(b"\0")
    return {"head":head.decode(), "fingerprint":h.hexdigest()}

def excluded(m):
    # Conservative first adapter: no arbitrary exclusion of business-code paths.
    require(m.root == safe(m.project,"docs/manuals") and
            m.dist.is_relative_to(m.root) and m.dist != m.root,
            "test binding currently requires dedicated docs/manuals source and delivery subdirectory")
    return ("docs/manuals", ".specify/manual")

def mapping(path, expected):
    require(isinstance(expected, dict), "missing evidence hash mapping")
    for name, value in expected.items():
        p = safe(path, name)
        require(p.is_file() and digest(p) == value, "test evidence missing or changed: " + name)

def run_time(value):
    require(isinstance(value,str),"test run timestamp missing")
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    except ValueError as exc:
        raise ValueError("invalid test run timestamp") from exc
    require(dt.tzinfo is not None,"test run timestamp must include timezone")
    return dt

def require_current_run(m,run_id,target,seal,gate):
    """A later frozen run for the exact target invalidates an earlier PASS."""
    evaluated=run_time(gate.get("evaluated_at"))
    frozen=run_time(seal.get("frozen_at"))
    require(evaluated>=frozen,"test gate precedes its freeze")
    directory=safe(m.project,RUNS)
    for candidate in directory.iterdir():
        if candidate.name==run_id or not ID.fullmatch(candidate.name):
            continue
        if candidate.is_symlink():
            raise ValueError("symlink in verification run directory")
        if not candidate.is_dir():
            continue
        other_plan=safe(candidate,"plan.json")
        other_freeze=safe(candidate,"freeze.json")
        if not other_plan.is_file() or not other_freeze.is_file():
            continue
        if read_json(other_plan).get("target")!=target:
            continue
        other=read_json(other_freeze)
        other_time=run_time(other.get("frozen_at"))
        other_gate=safe(candidate,"gate.json")
        if other_gate.is_file():
            outcome=read_json(other_gate)
            require(outcome.get("target")==target,"inconsistent later test target")
            other_time=max(other_time,run_time(outcome.get("evaluated_at")))
        require(other_time<=frozen or (other_time<evaluated and run_time(other.get("frozen_at"))<frozen),
                "test run superseded by a later frozen run for this target; select current acceptance")

def run_evidence(m, run_id, target):
    require(isinstance(run_id,str) and ID.fullmatch(run_id), "invalid verification run ID")
    require(isinstance(target,str) and target.strip(), "exact approved test target required")
    run = safe(m.project, RUNS + "/" + run_id)
    gate = read_json(safe(run,"gate.json"))
    seal = read_json(safe(run,"freeze.json"))
    plan = read_json(safe(run,"plan.json"))
    require(gate.get("status") == "PASS" and gate.get("failures") == [] and gate.get("blocked") == [],
            "test gate is not PASS; explicitly invoke speckit-ext-test")
    require(gate.get("target") == target == plan.get("target"), "test target mismatch")
    require(gate.get("snapshot") == seal.get("snapshot"), "test snapshot mismatch")
    require_current_run(m,run_id,target,seal,gate)
    require(gate.get("plan_sha256") == seal.get("plan_sha256") == digest(safe(run,"plan.json")),
            "test plan changed")
    design = seal.get("design_sha256")
    require(isinstance(design,dict) and set(design) == set(DESIGN) and gate.get("design_sha256") == design,
            "unsupported or incomplete v0.4 test design evidence")
    require(isinstance(seal.get("test_design"),dict) and gate.get("test_design") == seal["test_design"],
            "missing or mismatched test design summary")
    mapping(run,design)
    sources = seal.get("design_source_sha256")
    require(isinstance(sources,dict) and bool(sources) and gate.get("design_source_sha256") == sources,
            "missing test design source evidence")
    mapping(m.project,sources)
    inputs = gate.get("input_hashes")
    mapping(run,inputs)
    review = read_json(safe(run,"review.json"))
    require("review.json" in inputs and all(review.get(k) is True for k in REVIEWS),
            "test independent review missing or incomplete")
    require(review.get("blocking_defects") == 0 and review.get("high_security_defects") == 0,
            "unresolved test defects")
    for k in ("design_evidence","review_evidence"):
        require(review.get(k) in inputs, "unbound test review evidence")
    require(review["design_evidence"] != review["review_evidence"], "review evidence must be separate")
    jobs = plan.get("jobs")
    require(isinstance(jobs,list) and bool(jobs), "missing test jobs")
    by_job = {}
    statuses = gate.get("job_statuses")
    for job in jobs:
        key = job["id"]
        require(ID.fullmatch(key) and key not in by_job and isinstance(statuses,dict) and statuses.get(key) == "PASS",
                "test job not passing")
        name = key + ".result.json"
        require(name in inputs, "unbound test job result")
        rec = read_json(safe(run,name))
        require(rec.get("job") == key and rec.get("snapshot") == seal["snapshot"] and
                rec.get("plan_sha256") == seal["plan_sha256"] and rec.get("source_unchanged") is True
                and type(rec.get("exit_code")) is int and rec["exit_code"] == 0 and not rec.get("execution_error"),
                "test job record not passing or stale")
        artifacts = rec.get("artifacts")
        require(isinstance(artifacts,dict), "missing native test artifacts")
        expected = {key + ".log", *job.get("artifacts",[])}
        if job.get("junit"):
            expected.add(job["junit"])
        require(expected.issubset(artifacts), "missing native test artifacts")
        mapping(run,artifacts)
        by_job[key] = artifacts
    counts = gate.get("counts",{})
    require(set(statuses) == set(by_job), "unexpected test job status")
    for group in ("requirements","scenarios","regressions","jobs","browser"):
        count = counts.get(group,{})
        total = len(by_job) if group == "jobs" else len(plan["browser"].get("cases",[])) if group == "browser" else len(plan[group])
        require(count.get("passed") == count.get("total") == total,
                "incomplete test coverage: " + group)
    require(bool(plan["requirements"]) and bool(plan["scenarios"]), "empty test scope")
    browser = plan.get("browser",{})
    require(type(browser.get("required")) is bool, "browser applicability missing")
    cases = browser.get("cases",[]) if browser["required"] else []
    rows = gate.get("browser_cases")
    require(isinstance(rows,list) and len(rows) == len(cases), "browser case mismatch")
    if browser["required"]:
        require(review.get("browser_reviewed") is True and bool(cases), "browser review missing")
    candidates = []
    by_id = {row["id"]:row for row in rows}
    require(len(by_id) == len(rows), "duplicate browser result")
    for case in cases:
        row = by_id.get(case["id"],{})
        require(row.get("status") == "PASS" and all(row.get(k) == case.get(k) for k in
                ("id","category","title","steps","expected","job","case","trace","screenshot")),
                "browser case evidence mismatch")
        artifacts = by_job[case["job"]]
        screenshot, trace = case["screenshot"],case["trace"]
        require(screenshot in artifacts and trace in artifacts, "unbound browser evidence")
        with safe(run,screenshot).open("rb") as f:
            require(f.read(8) == b"\x89PNG\r\n\x1a\n", "invalid browser screenshot")
        candidates.append({"id":case["id"],"category":case["category"],"title":case["title"],
                           "page_url":case["page_url"],"scenarios":case.get("scenarios",[]),
                           "regressions":case.get("regressions",[]),
                           "screenshot":screenshot,"sha256":artifacts[screenshot],"trace":trace,
                           "privacy_status":"REVIEW_REQUIRED","role_locale_status":"UNCONFIRMED"})
    return {"run_id":run_id,"target":target,"test_snapshot":seal["snapshot"],
            "gate_sha256":digest(safe(run,"gate.json")),"freeze_sha256":digest(safe(run,"freeze.json")),
            "screenshot_candidates":candidates}

def receipt_path(m, run_id):
    require(isinstance(run_id,str) and ID.fullmatch(run_id), "invalid verification run ID")
    return safe(m.meta,"test-bindings/"+run_id+".json")

def bind(m, run_id, target):
    path = receipt_path(m,run_id)
    if path.exists():
        return check(m,run_id,target)
    extra = excluded(m)
    before = snapshot(m.project)
    evidence = run_evidence(m,run_id,target)
    require(before == evidence["test_snapshot"], "test source snapshot stale; run explicit acceptance again")
    projected = snapshot(m.project,extra)
    require(snapshot(m.project) == before, "project changed during test evidence binding")
    result = dict(evidence, contract=CONTRACT, projected_snapshot=projected,
                  manual_config_sha256=digest(m.cfg_path) if m.cfg_path.is_file() else None,
                  effective_config_sha256=sha(jbytes(m.cfg)),
                  status="BOUND_TEST_PASS", at=stamp())
    atomic(path,jbytes(result))
    return result

def check(m, run_id, target):
    receipt = read_json(receipt_path(m,run_id))
    require(receipt.get("contract") == CONTRACT, "unsupported test binding")
    extra = excluded(m)
    current = snapshot(m.project,extra)
    require(current == receipt.get("projected_snapshot"), "tested implementation changed; run explicit acceptance again")
    require(receipt.get("manual_config_sha256") == (digest(m.cfg_path) if m.cfg_path.is_file() else None),
            "manual configuration changed since binding")
    require(receipt.get("effective_config_sha256")==sha(jbytes(m.cfg)), "effective manual policy changed since binding")
    evidence = run_evidence(m,run_id,target)
    require(all(receipt.get(k) == v for k,v in evidence.items()), "bound test evidence changed")
    require(snapshot(m.project,extra) == current, "project changed during evidence check")
    return receipt

def chapter_binding(m, ev):
    binding = ev.get("test_binding")
    if not isinstance(binding,dict):
        raise ValueError("chapter test binding missing")
    receipt = check(m,binding["run_id"],binding["target"])
    require(binding.get("sha256") == digest(receipt_path(m,binding["run_id"])), "chapter test binding changed")
    return receipt
