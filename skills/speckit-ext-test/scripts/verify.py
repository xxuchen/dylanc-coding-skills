#!/usr/bin/env python3
"""Local evidence runner. Python 3.10+, Git; no third-party Python packages."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import stat
import sys
import xml.etree.ElementTree as ET
import browser_gate
import business_checks
import plan_review
import assets
import runtime
import sqlite3
import zipfile
import fixture_data
import diagnostic
import runtime_usage

RUNS = ".specify/verification/runs"
CHECKS = ("independent_design", "independent_review", "scope_complete",
          "assertions_valid", "environment_safe", "applicability_valid",
          "metrics_valid", "source_approved")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def safe(base, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError("expected a relative path")
    p = (base / value).resolve()
    if not p.is_relative_to(base.resolve()):
        raise ValueError("path escapes root")
    return p


def ident(s):
    if not isinstance(s, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", s):
        raise ValueError("invalid identifier: " + str(s))
    return s


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def snapshot(root):
    if Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").strip())).resolve() != root:
        raise ValueError("--root must be the Git repository root")
    h = hashlib.sha256()
    head = git(root, "rev-parse", "HEAD").strip()
    h.update(head)
    # Include staged changes, worktree changes and non-ignored untracked files.
    h.update(git(root, "diff", "--cached", "--binary", "--", ".", ":(exclude)" + RUNS))
    raw = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for b in sorted(set(raw.split(b"\0")) - {b""}):
        name = os.fsdecode(b)
        if name == RUNS or name.startswith(RUNS + "/"):
            continue
        p = root / name
        h.update(b + b"\0")
        # A link may point to an ignored or external runtime input. Until a
        # reviewed target-binding adapter exists, fail closed for links,
        # junctions and redirected ancestors (including missing targets).
        if p.is_symlink() or p.resolve() != p:
            raise ValueError("redirected source input requires explicit review: " + name)
        if p.is_file():
            h.update(digest(p).encode())
        elif not p.exists():
            h.update(b"deleted")
        else:
            raise ValueError("unsupported tracked directory/submodule: " + name)
        h.update(b"\0")
    return {"head": head.decode(), "fingerprint": h.hexdigest()}


def content_snapshot(root):
    """Optional cross-commit evidence identity; never replaces strict snapshot().
    Hash the actual working files, including paths and effective modes.
    Unsupported index/worktree states make reuse unavailable, not a test failure.
    """
    try:
        flags = git(root, "ls-files", "-v", "-z").split(b"\0")
        if any(row and not row.startswith(b"H ") for row in flags):
            return None
        sparse = subprocess.run(["git", "-C", str(root), "config", "--bool",
                                 "core.sparseCheckout"], capture_output=True, check=False)
        if sparse.returncode not in (0, 1) or sparse.stdout.strip() == b"true":
            return None
        modes = {}
        for row in git(root, "ls-files", "--stage", "-z").split(b"\0"):
            if not row:
                continue
            meta, name = row.split(b"\t", 1)
            mode, _, stage = meta.split()
            if stage != b"0" or mode not in (b"100644", b"100755", b"120000"):
                return None
            if name == RUNS.encode() or name.startswith(RUNS.encode() + b"/"):
                return None  # Never exclude tracked evidence from reuse identity.
            modes[name] = mode
        filemode = subprocess.run(["git", "-C", str(root), "config", "--bool",
                                   "core.filemode"], capture_output=True, check=False)
        if filemode.returncode not in (0, 1):
            return None
        honor_exec = filemode.stdout.strip() != b"false" and os.name != "nt"
        raw = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        h = hashlib.sha256()
        h.update(b"speckit-content-v1\0")
        for name in sorted(set(raw.split(b"\0")) - {b""}):
            if name == RUNS.encode() or name.startswith(RUNS.encode() + b"/"):
                continue
            p = root / os.fsdecode(name)
            # Refuse symlink ancestors, submodules, missing tracked files and
            # special files rather than guessing their content or semantics.
            if any(parent.is_symlink() for parent in p.parents if parent != root and parent.is_relative_to(root)):
                return None
            if p.is_symlink() or p.resolve() != p:
                return None
            if p.is_file():
                mode = (b"100755" if p.stat().st_mode & stat.S_IXUSR else b"100644") if honor_exec else modes.get(name, b"100644")
                value = digest(p).encode()
            else:
                return None
            if mode not in (b"100644", b"100755", b"120000"):
                return None
            if name in modes and modes[name] != mode:
                return None
            # Length-prefix variable bytes (including arbitrary symlink targets).
            for part in (name, mode, value):
                h.update(len(part).to_bytes(8, "big"))
                h.update(part)
        return {"schema": "speckit-content-v1", "sha256": h.hexdigest()}
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


METRIC_FLOORS = {"changed_line": 90, "changed_branch": 85, "core_mutation": 80}


def quality_binding(root, run, plan, *, allow_legacy_frozen=False):
    """Bind exact pre-freeze quality exceptions and managed applicability.
    Only pre-existing frozen legacy runs retain the old unmetered plan contract.
    New lightweight and managed runs account for every canonical metric.
    """
    metrics = plan.get("metrics", {})
    lowered = {name: {"default": floor, "minimum": metrics[name]["minimum"]}
               for name, floor in METRIC_FLOORS.items()
               if name in metrics and metrics[name]["minimum"] < floor}
    if "core_workflow" in plan and plan["core_workflow"] is not True:
        raise ValueError("core_workflow marker must be true")
    has_managed_binding = (plan.get("knowledge_binding") is not None
                           or plan.get("runtime_binding") is not None)
    core_workflow = plan.get("core_workflow") is True
    if not core_workflow and not has_managed_binding:
        # Only runs frozen by an older version retain the old unmetered plan
        # contract. Every new lightweight run must opt into the core quality
        # floors; omission must not silently select legacy semantics.
        legacy_freeze = run / "freeze.json"
        legacy = False
        if allow_legacy_frozen and legacy_freeze.is_file() and not legacy_freeze.is_symlink():
            try:
                old_seal = read(legacy_freeze)
                legacy = (isinstance(old_seal, dict) and "workflow_mode" not in old_seal
                          and old_seal.get("plan_sha256") == digest(run / "plan.json"))
            except (OSError, ValueError, TypeError, KeyError):
                legacy = False
        if not legacy:
            raise ValueError("new lightweight runs must declare core_workflow=true; legacy unmetered plans are read-only reuse candidates")
    managed = has_managed_binding or core_workflow
    missing = set(METRIC_FLOORS) - set(metrics) if managed else set()
    policy = plan.get("quality_policy")
    if not lowered and not missing and policy is None:
        return None
    if not isinstance(policy, dict) or set(policy) != {"review", "sha256"}:
        raise ValueError("lower quality floor or missing managed metric requires explicit pre-freeze policy approval")
    path = safe(run, policy["review"])
    if path.parent != run or digest(path) != policy["sha256"]:
        raise ValueError("quality policy approval changed")
    review = read(path)
    required = {"schema_version", "decision", "reviewer", "provenance", "target", "baseline",
                "exceptions", "evidence", "evidence_sha256", "reason"}
    if (not required<=set(review)<=required|{"omissions"} or type(review["schema_version"]) is not int or
            review["schema_version"] != 1 or review["decision"] != "APPROVED" or
            review["exceptions"] != lowered or review["target"] != plan["target"] or
            review["baseline"] != plan["baseline"] or
            any(not isinstance(review[x], str) or not review[x].strip()
                for x in ("reviewer", "provenance", "reason"))):
        raise ValueError("quality exception approval does not bind exact thresholds and scope")
    omissions = review.get("omissions", {})
    if (not isinstance(omissions, dict) or set(omissions) != missing or
            any(not isinstance(x, str) or not x.strip() for x in omissions.values())):
        raise ValueError("managed metric omissions require exact approved applicability rationale")
    ev = safe(run, review["evidence"])
    if ev.parent != run or ev == path or not ev.is_file() or not ev.stat().st_size or digest(ev) != review["evidence_sha256"]:
        raise ValueError("quality exception approval evidence missing or changed")
    return {"review_sha256": digest(path), "evidence_sha256": digest(ev), "exceptions": lowered,
            "omissions": sorted(omissions)}


def plan_jobs(plan, run, root, *, allow_legacy_frozen=False):
    jobs = {}
    used = set()
    for job in plan["jobs"]:
        key = ident(job["id"])
        if key in jobs:
            raise ValueError("duplicate job: " + key)
        argv = job["argv"]
        if not isinstance(argv, list) or not argv or any(not isinstance(a, str) or not a for a in argv):
            raise ValueError("argv must be nonempty strings")
        if type(job.get("timeout", 900)) is not int or not 1 <= job.get("timeout", 900) <= 86400:
            raise ValueError("invalid timeout")
        if job.get("junit"):
            report = safe(run, job["junit"])
            if report.suffix.lower() != ".xml" or report.parent != run.resolve() or report in used:
                raise ValueError("JUnit report must be a unique XML file directly under run directory")
            used.add(report)
        for name in job.get("artifacts", []):
            artifact = safe(run, name)
            if artifact.parent != run.resolve() or artifact in used or artifact.suffix.lower() not in (".xml", ".json", ".txt", ".csv", ".html", ".zip", ".png") or artifact.name in ("plan.json", "freeze.json", "gate.json", "review.json", "metrics.json", *plan_review.FILES) or artifact.name.endswith(".result.json"):
                raise ValueError("invalid or reused raw artifact: " + name)
            used.add(artifact)
        jobs[key] = job
    if not jobs:
        raise ValueError("empty job plan")
    if any(safe(run, name) in used for key in jobs for name in
           (runtime_usage.filename(key),runtime_usage.recording_name(key))):
        raise ValueError("runtime target observation filename is reserved")
    for group in ("requirements", "scenarios", "regressions"):
        mapping = plan[group]
        if not isinstance(mapping, dict):
            raise ValueError("invalid mapping: " + group)
        if not mapping and (group != "regressions" or not str(plan.get("no_regressions_reason", "")).strip()):
            raise ValueError("empty mapping: " + group)
        for key, refs in mapping.items():
            if not key.strip() or not isinstance(refs, list) or not refs:
                raise ValueError("unmapped item: " + key)
            for ref in refs:
                if ref["job"] not in jobs or not jobs[ref["job"]].get("junit") or not isinstance(ref["case"], str) or not ref["case"]:
                    raise ValueError("invalid testcase mapping: " + key)
    for field in ("target", "baseline", "environment"):
        if not isinstance(plan[field], str) or not plan[field].strip():
            raise ValueError("missing " + field)
    for name, metric in plan.get("metrics", {}).items():
        minimum = metric["minimum"]
        if type(minimum) not in (int, float) or not 0 <= minimum <= 100:
            raise ValueError("invalid metric threshold: " + name)
    quality_binding(root, run, plan, allow_legacy_frozen=allow_legacy_frozen)
    names = [os.fsdecode(x) for x in git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0") if x]
    browser_gate.validate(plan, jobs, browser_gate.detected_web(root, names), browser_gate.configured_frontend(root))
    return jobs


def parse_junit(path):
    if path.stat().st_size > 25 * 1024 * 1024:
        raise ValueError("JUnit report too large; split into jobs")
    root = ET.parse(path).getroot()
    tag = lambda element: element.tag.rsplit("}", 1)[-1]
    if tag(root) not in ("testsuite", "testsuites"):
        raise ValueError("not a JUnit testsuite")
    result = {}
    for case in root.iter():
        if tag(case) != "testcase":
            continue
        if not case.get("name"):
            raise ValueError("unnamed testcase")
        key = case.get("classname", "") + "::" + case.get("name")
        if key in result:
            raise ValueError("duplicate testcase: " + key)
        tags = {tag(x) for x in case}
        result[key] = ("FAIL" if tags & {"failure", "error"} else
                       "SKIPPED" if "skipped" in tags else "PASS")
    # Some producers report suite-level errors without a testcase.
    for suite in root.iter():
        if tag(suite) not in ("testsuite", "testsuites"):
            continue
        children = {tag(child) for child in suite}
        for attr, element in (("failures", "failure"), ("errors", "error"),
                              ("skipped", "skipped"), ("disabled", "disabled")):
            count = int(suite.get(attr, "0"))
            if count < 0:
                raise ValueError("invalid JUnit outcome count")
            if count or element in children:
                result["[suite]::" + attr] = "FAIL" if attr in ("failures", "errors") else "SKIPPED"
    if not result:
        raise ValueError("empty JUnit report")
    return result


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def frozen(root, run):
    seal = read(run / "freeze.json")
    if digest(run / "plan.json") != seal["plan_sha256"] or snapshot(root) != seal["snapshot"]:
        raise ValueError("plan or source changed; create a fresh run")
    check_quality(root, run, seal)
    check_design(root, run, seal)
    check_knowledge(root, run, seal)
    check_runtime_contract(root, run, seal)
    check_maintenance_contract(root, run, seal)
    check_diagnostic_contract(root, run, seal)
    return seal


def check_quality(root, run, seal, *, allow_legacy_frozen=False):
    if quality_binding(root, run, read(run / "plan.json"),
                       allow_legacy_frozen=allow_legacy_frozen) != seal.get("quality_binding"):
        raise ValueError("quality policy changed; create a fresh run")


def check_diagnostic_contract(root, run, seal):
    bound = diagnostic.contract(root, run, read(run / "plan.json"))
    if bound != seal.get("diagnostic_binding"):
        raise ValueError("diagnostic request changed")
    return bound


def check_maintenance_contract(root, run, seal):
    import maintain
    bound = maintain.plan_contract(root, run, read(run / "plan.json"))
    if bound != seal.get("maintenance_binding"):
        raise ValueError("maintenance scope changed; create fresh run")
    return bound


def check_runtime_contract(root, run, seal):
    bound = runtime.contract(root, run, read(run / "plan.json"))
    if bound != seal.get("runtime_binding"):
        raise ValueError("runtime contract changed; create fresh run")
    return bound


def check_knowledge(root, run, seal, *, reuse=False):
    actual = assets.binding(root, run, read(run / "plan.json"), reuse=reuse)
    if actual != seal.get("knowledge_binding"):
        raise ValueError("knowledge or runtime input changed; create a fresh run")
    return actual


def check_design(root, run, seal):
    for filename in plan_review.FILES:
        if digest(safe(run, filename)) != seal.get("design_sha256", {}).get(filename):
            raise ValueError("reviewed test design changed; create a fresh run: " + filename)
    for path, sha in seal.get("design_source_sha256", {}).items():
        if digest(safe(root, path)) != sha:
            raise ValueError("reviewed source changed; create a fresh run: " + path)



def execute(root, run, job, seal):
    key = job["id"]
    record = run / (key + ".result.json")
    log = run / (key + ".log")
    if record.exists() or log.exists():
        raise ValueError("job already attempted; use a new run")
    report = safe(run, job["junit"]) if job.get("junit") else None
    raw_reports = [safe(run, name) for name in job.get("artifacts", [])]
    if any(p.exists() for p in ([report] if report else []) + raw_reports):
        raise ValueError("stale report; use a new run")
    cwd = safe(root, job.get("cwd", "."))
    start = stamp()
    reuse_before = content_snapshot(root) if seal.get("reuse_content") else None
    check_knowledge(root, run, seal)
    runtime_bound = check_runtime_contract(root, run, seal)
    fixture_data.check_active(root,run,runtime_bound)
    live_before = runtime.observe(runtime_bound,run)
    code, problem = None, None
    target_policy = runtime_bound["job_targets"][key] if runtime_bound is not None and runtime_bound.get("mode")!="native" else None
    target_path = safe(run, runtime_usage.filename(key)) if target_policy is not None else None
    argv = runtime_usage.command(job, run, target_policy) if target_policy is not None else job["argv"]
    with log.open("xb") as output:
        try:
            p = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                               stdout=output, stderr=subprocess.STDOUT,
                               timeout=job.get("timeout", 900), check=False)
            code = p.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            problem = type(e).__name__
    artifacts = {log.name: digest(log)}
    for path in ([report] if report else []) + raw_reports:
        if path.is_file():
            artifacts[path.name] = digest(path)
    target_error = False
    if target_path is not None:
        try:
            if target_policy["adapter"]=="java-jfr":
                recording=safe(run,runtime_usage.recording_name(key))
                artifacts[recording.name]=digest(recording)
            runtime_usage.capture(target_policy,run,key)
            artifacts[target_path.name] = digest(target_path)
            runtime_usage.validate(target_policy, target_path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile, ET.ParseError):
            target_error = True
    knowledge_unchanged = True
    try:
        check_knowledge(root, run, seal)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        knowledge_unchanged = False
    value = {"job": key, "plan_sha256": seal["plan_sha256"],
                   "snapshot": seal["snapshot"], "started": start, "finished": stamp(),
                   "exit_code": code, "execution_error": problem,
                   "artifacts": artifacts, "source_unchanged": snapshot(root) == seal["snapshot"],
                   "reuse_unchanged": bool(reuse_before and reuse_before == seal.get("reuse_content")
                                           and content_snapshot(root) == reuse_before)}
    if seal.get("runtime_binding") is not None:
        value["runtime_usage_error"] = target_error
        value["runtime_before"] = live_before
        try:
            runtime_bound = check_runtime_contract(root, run, seal)
            fixture_data.check_active(root,run,runtime_bound)
            value["runtime_after"] = runtime.observe(runtime_bound,run)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error):
            value["runtime_after"] = None
            value["runtime_error"] = "identity unavailable or changed"
    if seal.get("knowledge_binding") is not None:
        value["knowledge_unchanged"] = knowledge_unchanged
    write(record, value)
    return 0 if code == 0 and not problem and knowledge_unchanged and not value.get("runtime_error") and not target_error else 1


def gate(root, run, plan, jobs, seal):
    failures, blocked, cases, statuses, input_hashes = [], [], {}, {}, {}
    checks = business_checks.bindings(read(run / "test-matrix.json"), jobs)
    outcomes = []
    passed_raw_artifacts = {}
    reuse_ok = bool(seal.get("reuse_content"))
    for key, job in jobs.items():
        try:
            record = run / (key + ".result.json")
            r = read(record)
            input_hashes[record.name] = digest(record)
            reuse_ok = reuse_ok and r.get("reuse_unchanged") is True
            if (r["job"] != key or r["plan_sha256"] != seal["plan_sha256"] or
                    r["snapshot"] != seal["snapshot"] or r["source_unchanged"] is not True):
                raise ValueError("record identity or snapshot mismatch")
            if seal.get("knowledge_binding") is not None and r.get("knowledge_unchanged") is not True:
                raise ValueError("knowledge input changed during job")
            expected = {key + ".log"}
            if job.get("junit"):
                expected.add(job["junit"])
            expected.update(job.get("artifacts", []))
            if type(r["exit_code"]) is int and r["exit_code"] != 0:
                failures.append(key + ": nonzero exit")
            if not expected.issubset(r["artifacts"]):
                raise ValueError("missing native artifact")
            for name, sha in r["artifacts"].items():
                if digest(safe(run, name)) != sha:
                    raise ValueError("artifact changed: " + name)
            if r["execution_error"] or type(r["exit_code"]) is not int:
                raise ValueError("execution incomplete")
            if seal.get("runtime_binding") is not None:
                try:
                    runtime.validate_observations(seal["runtime_binding"], r.get("runtime_before"), r.get("runtime_after"))
                except (ValueError, KeyError, TypeError, AttributeError):
                    blocked.append(key + ": runtime identity evidence missing or inconsistent")
            failed = r["exit_code"] != 0
            if job.get("junit"):
                parsed = parse_junit(safe(run, job["junit"]))
                if "FAIL" in parsed.values():
                    failed = True
                if "SKIPPED" in parsed.values():
                    blocked.append(key + ": skipped mandatory testcase")
                cases[key] = parsed
                statuses[key] = "FAIL" if failed else "BLOCKED" if "SKIPPED" in parsed.values() else "PASS"
            else:
                statuses[key] = "FAIL" if failed else "PASS"
            if failed:
                failures.append(key + ": command or native test failed")
            if seal.get("runtime_binding") is not None and seal["runtime_binding"].get("mode")!="native":
                # Preserve an actual native failure even when target evidence
                # is incomplete; missing target evidence can never yield PASS.
                try:
                    policy=seal["runtime_binding"]["job_targets"][key]
                    name=runtime_usage.filename(key)
                    path=safe(run,name)
                    if r.get("runtime_usage_error") is not False or r["artifacts"].get(name)!=digest(path):
                        raise ValueError("runtime target usage evidence missing or inconsistent")
                    if policy["adapter"]=="java-jfr":
                        raw=safe(run,runtime_usage.recording_name(key))
                        if r["artifacts"].get(raw.name)!=digest(raw):
                            raise ValueError("native JFR recording missing or changed")
                    runtime_usage.validate(policy,path)
                except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError,zipfile.BadZipFile,ET.ParseError):
                    blocked.append(key+": runtime target usage evidence missing or inconsistent")
                    if not failed:
                        statuses[key]="BLOCKED"
            for case in checks.get(key, []):
                outcome = business_checks.evaluate(run, case, cases[key], r["artifacts"])
                outcomes.append(outcome)
                if outcome["status"] != "PASS":
                    reason = key + "/" + case["id"] + ": " + outcome["reason"] + " (" + outcome["artifact"] + ")"
                    if outcome["status"] == "FAIL":
                        failures.append(reason)
                        statuses[key] = "FAIL"
                    else:
                        blocked.append(reason)
                        if statuses[key] == "PASS":
                            statuses[key] = "BLOCKED"
            if statuses[key] == "PASS":
                passed_raw_artifacts.update({name: r["artifacts"][name] for name in job.get("artifacts", [])})
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as e:
            statuses[key] = "BLOCKED"
            blocked.append(key + ": " + str(e))
    if seal.get("runtime_binding") is not None:
        try:
            runtime.validate_completion(run,seal["runtime_binding"],jobs,input_hashes,root)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error):
            blocked.append("runtime cleanup or required sandbox evidence missing or inconsistent")
    if seal.get("maintenance_binding") is not None:
        for token, row in plan["maintenance"]["checks"].items():
            if statuses.get(row["job"]) != "PASS" or cases.get(row["job"], {}).get(row["case"]) != "PASS" or row["artifact"] not in passed_raw_artifacts:
                blocked.append("maintenance operation missing passing evidence: " + token)
            else:
                path = safe(run, row["artifact"])
                if not path.is_file() or path.stat().st_size == 0:
                    blocked.append("maintenance operation evidence empty: " + token)
    counts = {}
    for group in ("requirements", "scenarios", "regressions"):
        mapping = plan[group]
        passed = 0
        for key, refs in mapping.items():
            if all(statuses.get(r["job"]) == "PASS" and cases.get(r["job"], {}).get(r["case"]) == "PASS" for r in refs):
                passed += 1
            else:
                blocked.append(group + ": no passing evidence for " + key)
        counts[group] = {"passed": passed, "total": len(mapping)}
    counts["jobs"] = {"passed": sum(v == "PASS" for v in statuses.values()), "total": len(jobs)}
    browser_rows, browser_blocked = browser_gate.evaluate(run, plan["browser"].get("cases", []) if plan["browser"]["required"] else [], statuses, cases, safe)
    blocked.extend(browser_blocked)
    counts["browser"] = {"passed": sum(x["status"] == "PASS" for x in browser_rows), "total": len(browser_rows)}
    actual_metrics = {}
    for name, target in plan.get("metrics", {}).items():
        try:
            mp = run / "metrics.json"
            item = read(mp)[name]
            input_hashes[mp.name] = digest(mp)
            n, d = item["numerator"], item["denominator"]
            if type(n) is not int or type(d) is not int or not 0 <= n <= d or d == 0:
                raise ValueError("invalid or unknown denominator")
            evidence = safe(run, item["evidence"])
            if not evidence.is_file() or evidence.stat().st_size == 0:
                raise ValueError("raw metric evidence absent or empty")
            if passed_raw_artifacts.get(item["evidence"]) != digest(evidence):
                raise ValueError("metric evidence not captured by a passing planned job")
            input_hashes[item["evidence"]] = digest(evidence)
            pct = 100 * n / d
            actual_metrics[name] = {"actual": pct, "minimum": target["minimum"]}
            if pct < target["minimum"]:
                failures.append(name + ": metric below minimum")
        except (OSError, ValueError, KeyError, TypeError) as e:
            blocked.append(name + ": " + str(e))
    try:
        review = read(run / "review.json")
        input_hashes["review.json"] = digest(run / "review.json")
        for check in CHECKS + (("browser_reviewed",) if plan["browser"]["required"] else ()):
            if review.get(check) is not True:
                blocked.append("review: " + check)
        evidence_paths = {}
        for field in ("design_evidence", "review_evidence"):
            path = safe(run, review[field])
            if not path.is_file() or path.stat().st_size == 0:
                raise ValueError("empty " + field)
            evidence_paths[field] = path
            input_hashes[review[field]] = digest(path)
        if evidence_paths["design_evidence"] == evidence_paths["review_evidence"]:
            blocked.append("design and review evidence must be separate")
        pre_execution_reviews = {safe(run, name) for name in plan_review.FILES}
        if evidence_paths["review_evidence"] in pre_execution_reviews:
            blocked.append("final review evidence cannot reuse a pre-execution design artifact")
        reviewer = review.get("reviewer")
        provenance = review.get("provenance")
        if not plan_review.text(reviewer) or not plan_review.text(provenance):
            blocked.append("review: final reviewer identity and session provenance required")
        else:
            matrix = read(safe(run, "test-matrix.json"))
            designer = matrix.get("review", {}).get("designer")
            if not plan_review.text(designer):
                blocked.append("review: test designer identity unavailable")
            elif plan_review.identity_key(reviewer) == plan_review.identity_key(designer):
                blocked.append("review: final reviewer must be distinct from test designer")
        for field in ("blocking_defects", "high_security_defects"):
            v = review[field]
            if type(v) is not int or v < 0:
                raise ValueError("invalid " + field)
            if v:
                failures.append(field + ": " + str(v))
    except (OSError, ValueError, KeyError, TypeError) as e:
        blocked.append("review: " + str(e))
    if (seal.get("runtime_binding") or {}).get("mode")=="native":
        try:
            runtime.native_final(run,seal["runtime_binding"],plan,seal,read(run/"review.json"),input_hashes)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            blocked.append("runtime native evidence or independent final review missing or inconsistent")
    if seal.get("diagnostic_binding") is not None:
        blocked.append(diagnostic.ONLY)
    result = {"status": "FAIL" if failures else "BLOCKED" if blocked else "PASS",
            "target": plan["target"], "snapshot": seal["snapshot"],
            "reuse_content": seal.get("reuse_content") if reuse_ok and not failures and not blocked and content_snapshot(root) == seal.get("reuse_content") else None,
            "plan_sha256": seal["plan_sha256"], "counts": counts,
            "job_statuses": statuses, "metrics": actual_metrics, "browser_cases": browser_rows,
            "test_design": seal["test_design"], "design_sha256": seal["design_sha256"],
            "design_source_sha256": seal["design_source_sha256"],
            "failures": failures, "blocked": blocked, "input_hashes": input_hashes,
            "evaluated_at": stamp()}
    if checks:
        result["business_checks"] = outcomes
        counts["business_checks"] = {"passed": sum(x["status"] == "PASS" for x in outcomes),
                                     "total": sum(len(v) for v in checks.values())}
    if seal.get("quality_binding") is not None:
        result["quality_binding"] = seal["quality_binding"]
    if seal.get("diagnostic_binding") is not None:
        result["diagnostic_binding"] = seal["diagnostic_binding"]
    if seal.get("maintenance_binding") is not None:
        result["maintenance_binding"] = seal["maintenance_binding"]
    if seal.get("knowledge_binding") is not None:
        result["knowledge_binding"] = seal["knowledge_binding"]
    if seal.get("runtime_binding") is not None:
        if seal["runtime_binding"].get("mode")=="native":
            result["runtime_identity"] = "REVIEWED_NATIVE" if not failures and not blocked and counts["jobs"]["passed"] == counts["jobs"]["total"] else "UNVERIFIED"
        else:
            result["runtime_identity"] = "RECORDED_MATCH" if not any("runtime " in x for x in blocked) and counts["jobs"]["passed"] == counts["jobs"]["total"] else "UNVERIFIED"
    return result


def reuse_check(root, run, plan, jobs):
    """Read-only re-evaluation of original evidence; never mint a new PASS."""
    if git(root, "-c", "core.fsmonitor=false", "status", "--porcelain=v1",
           "--untracked-files=all").strip():
        raise ValueError("reuse requires a clean committed worktree")
    original = read(run / "gate.json")
    seal = read(run / "freeze.json")
    identity = seal.get("reuse_content")
    if original.get("status") != "PASS" or not identity or original.get("reuse_content") != identity:
        raise ValueError("no eligible original PASS/content identity; run fresh verification")
    current = content_snapshot(root)
    head = git(root, "rev-parse", "HEAD").strip()
    tree = git(root, "rev-parse", "HEAD^{tree}").strip()
    if current != identity or digest(run / "plan.json") != seal["plan_sha256"]:
        raise ValueError("content or plan changed; run fresh verification")
    if seal.get("diagnostic_binding") is not None:
        raise ValueError("diagnostic evidence cannot be reused")
    check_quality(root, run, seal, allow_legacy_frozen=True)
    check_design(root, run, seal)
    check_knowledge(root, run, seal, reuse=True)
    check_runtime_contract(root, run, seal)
    check_maintenance_contract(root, run, seal)
    recalculated = gate(root, run, plan, jobs, seal)
    if recalculated["status"] != "PASS" or recalculated.get("reuse_content") != identity:
        raise ValueError("original evidence no longer passes")
    if ({k: v for k, v in original.items() if k != "evaluated_at"} !=
            {k: v for k, v in recalculated.items() if k != "evaluated_at"}):
        raise ValueError("original gate or evidence differs from re-evaluation")
    check_quality(root, run, seal, allow_legacy_frozen=True)
    check_design(root, run, seal)
    check_knowledge(root, run, seal, reuse=True)
    check_runtime_contract(root, run, seal)
    check_maintenance_contract(root, run, seal)
    if (content_snapshot(root) != current or git(root, "rev-parse", "HEAD").strip() != head
            or digest(run / "plan.json") != seal["plan_sha256"]
            or git(root, "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "--untracked-files=all").strip()):
        raise ValueError("source changed during evidence review")
    return {"status": "REUSE_CANDIDATE", "target": original["target"], "run_id": run.name,
            "original_snapshot": original["snapshot"], "content": current,
            "current_commit": head.decode(), "current_tree": tree.decode(),
            "gate_sha256": digest(run / "gate.json"), "counts": original["counts"],
            "jobs": [{"id": key, "argv": job["argv"], "cwd": job.get("cwd", "."),
                      "status": original["job_statuses"][key]} for key, job in jobs.items()],
            "environment": plan["environment"],
            "note": "Original evidence only; confirm current required scope, relevant environment and policy before reuse. No tests executed."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "gate", "reuse-check"))
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--job")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    run = safe(root, RUNS + "/" + ident(args.run_id))
    plan = read(run / "plan.json")
    jobs = plan_jobs(plan, run, root, allow_legacy_frozen=args.action == "reuse-check")
    if args.action == "reuse-check":
        print(json.dumps(reuse_check(root, run, plan, jobs), ensure_ascii=True, indent=2))
        return 0
    if args.action == "freeze":
        if any((run / name).exists() for name in ("freeze.json", "gate.json")) or any(run.glob("*.result.json")):
            raise ValueError("run already frozen")
        design_hashes, source_hashes, design_summary = plan_review.validate(root, run, plan, safe, digest)
        bound = assets.binding(root, run, plan)
        import maintain
        maintenance_bound = maintain.plan_contract(root, run, plan)
        diagnostic_bound = diagnostic.contract(root,run,plan)
        runtime_bound = runtime.contract(root, run, plan)
        fixture_data.check_active(root,run,runtime_bound)
        runtime.observe(runtime_bound,run)
        seal = {"snapshot": snapshot(root),
                                    "reuse_content": content_snapshot(root),
                                    "plan_sha256": digest(run / "plan.json"), "frozen_at": stamp(),
                                    "workflow_mode": "core" if plan.get("core_workflow") is True else "managed",
                                    "design_sha256": design_hashes, "design_source_sha256": source_hashes,
                                    "test_design": design_summary}
        quality = quality_binding(root, run, plan)
        if quality is not None:
            seal["quality_binding"] = quality
        if bound is not None:
            seal["knowledge_binding"] = bound
        if diagnostic_bound is not None:
            seal["diagnostic_binding"] = diagnostic_bound
        if maintenance_bound is not None:
            seal["maintenance_binding"] = maintenance_bound
        if runtime_bound is not None:
            seal["runtime_binding"] = runtime_bound
        if runtime.contract(root, run, plan) != runtime_bound:
            raise ValueError("runtime inputs changed during freeze")
        if diagnostic.contract(root,run,plan) != diagnostic_bound:
            raise ValueError("diagnostic request changed during freeze")
        if maintain.plan_contract(root, run, plan) != maintenance_bound:
            raise ValueError("maintenance scope changed during freeze")
        if assets.binding(root, run, plan) != bound or snapshot(root) != seal["snapshot"]:
            raise ValueError("inputs changed during freeze")
        check_quality(root, run, seal)
        write(run / "freeze.json", seal)
        return 0
    seal = frozen(root, run)
    if args.action == "run":
        return execute(root, run, jobs[args.job], seal)
    result = gate(root, run, plan, jobs, seal)
    # Recheck at the end to reject concurrent modification during review.
    frozen(root, run)
    write(run / "gate.json", result)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 2}[result["status"]]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, sqlite3.Error) as e:
        print("BLOCKED: " + str(e), file=sys.stderr)
        sys.exit(2)
