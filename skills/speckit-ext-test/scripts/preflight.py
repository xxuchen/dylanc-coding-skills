#!/usr/bin/env python3
"""One bounded inventory for incremental acceptance. Live probes require an explicitly reviewed configuration digest."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import browser_gate
import feature_index
import knowledge as k
import reconcile as r
import setup

ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, subprocess.SubprocessError)


def compact(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def inventory(root, target, base, offset=0):
    k.label(target)
    k.require(offset >= 0, "invalid offset")
    delta = r.git_changes(root, base)
    items, warnings = [], []
    key = target.split("=", 1)[1] if target.startswith(("spec=", "bug=")) else target
    k.label(key)
    paths = k.tracked_paths(root)
    # The index may be absent or obsolete. Always include exact conventional
    # Spec/Bug locations and all Git layers independently of fingerprints.
    for path in paths:
        if path.startswith(("specs/", ".specify/bugs/")) and path.endswith(
                ("/spec.md", "/assessment.md", "/fix.md", "/test.md")):
            if key == "all" or key in Path(path).parts[1:-1]:
                try:
                    if k.direct(root, path).is_file():
                        items.append(["candidate", path])
                except ERRORS:
                    warnings.append("unsafe candidate path omitted")
    try:
        impact = feature_index.query(root, key, delta=delta)
        warnings.extend(impact["review_reasons"])
    except ERRORS:
        impact = None
        warnings.extend(delta["unknown"])
        warnings.append("index unavailable; inspect actual sources and dependencies")
    config = "missing"
    web = "unknown"
    try:
        cfg = r.safe_path(root, setup.CONFIG)
        if cfg.is_file():
            r.read_json(cfg, k.MAX_BYTES)
            blockers, _, probes = setup.inspect_config(root)
            config = "blocked" if blockers else "static_only"
            if blockers:
                warnings.append("check config with doctor")
            items.extend(["probe", p] for p in sorted(probes))
        web = "required" if browser_gate.detected_web(root, paths) else "inspect"
    except ERRORS:
        config = "check_required"
        warnings.append("inspect config and Web scope")
    if impact:
        for field in ("selected", "regression_candidates", "context_only", "uninspected_candidates"):
            items.extend([field, name] for name in impact[field])
    unmapped = set(impact["unmapped_paths"]) if impact else set(delta["changes"])
    for path, layers in sorted(delta["changes"].items()):
        items.append(["unmapped" if path in unmapped else "change", path,
                      [x["layer"] + ":" + x["status"] for x in layers]])
    if impact:
        for rec in impact["records"]:
            stale, tests = set(rec["changed_sources"]), set(rec["tests"])
            for path in sorted(rec["sources"], key=lambda p: p not in tests):
                item = ["test" if path in tests else "source", rec["id"], path]
                if path in stale:
                    item.append("stale")
                items.append(item)
            if rec["unknowns"] or rec["notes"]:
                items.append(["inspect_index_notes", rec["id"]])
    k.require(offset <= len(items), "offset outside current inventory")
    page, size = [], 0
    for item in items[offset:]:
        cost = len(compact(item)) + 1
        if page and size + cost > 4096:
            break
        page.append(item)
        size += cost
    end = offset + len(page)
    return {"status": "REVIEW_REQUIRED", "head": delta["head"], "base": delta["base"],
            "config": config, "web": web, "probes_run": False,
            "review": list(dict.fromkeys(warnings)), "items": page,
            "total": len(items), "next_offset": end if end < len(items) else None}


def seed(root, target, origin_id, new_id):
    """Reuse design text, never previous commands, review, approval, metrics or results."""
    origin = r.run_directory(root, origin_id)
    dest = r.run_directory(root, new_id)
    k.require(origin != dest and not any(dest.iterdir()), "fresh empty destination required")
    seal = r.read_json(r.local_file(origin, "freeze.json"))
    plan = r.local_file(origin, "plan.json")
    matrix = r.local_file(origin, "test-matrix.json")
    k.require(seal.get("workflow_mode") == "core" and not seal.get("knowledge_binding")
              and seal["plan_sha256"] == r.digest(plan) and r.read_json(plan)["target"] == target
              and seal["design_sha256"]["test-matrix.json"] == r.digest(matrix),
              "exact target and intact core design required")
    old = r.read_json(matrix, 10 * 1024 * 1024)
    changed = []
    for src in old["sources"]:
        path = src["path"]
        try:
            # The freeze accepts this exact internal policy as a design source.
            # Compare bytes only. This never grants approval to run probes.
            if path == setup.CONFIG and src["kind"] == "policy":
                cfg = r.safe_path(root, setup.CONFIG)
                k.require(cfg.is_file() and cfg.stat().st_size <= k.MAX_BYTES,
                          "invalid verification configuration")
                current = r.digest(cfg)
            else:
                current = feature_index.source_hash(root, path)
            unchanged = current == seal["design_source_sha256"][path]
        except ERRORS:
            unchanged = False
        if not unchanged:
            changed.append(src["id"])
    # Do not pre-fill expectations from an obsolete source of authority.
    k.require(not any(s["id"] in changed and s["kind"] in ("spec", "contract", "history", "policy")
                      for s in old["sources"]), "authority changed; derive current expectations afresh")
    draft = {name: old[name] for name in ("version", "sources", "candidates", "cases", "coverage")}
    draft["review"] = {}
    draft["documentation"] = {k: v for k, v in old.get("documentation", {}).items()
                              if k in ("scope", "test_data", "candidate_assessments")}
    r.write_new(r.local_file(dest, "test-matrix.json"), draft)
    return {"status": "UNREVIEWED_DRAFT", "cases": len(draft["cases"]),
            "changed_sources": len(changed), "inspect_source_ids": [str(i)[:64] for i in changed[:10]]}


def reviewed_probes(root, digest):
    # Bind execution to the reviewed bytes. Never auto-trust a hash from the checkout.
    path = r.safe_path(root, setup.CONFIG)
    k.require(path.is_file() and path.stat().st_size <= k.MAX_BYTES, "invalid probe configuration")
    raw = path.read_bytes()
    k.require(r.sha(raw) == digest, "reviewed probe configuration changed")

    def unique(entries):
        obj = dict(entries)
        k.require(len(obj) == len(entries), "duplicate probe field")
        return obj

    config = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    result = setup.doctor(root, None, probe_all=True, config=config)
    k.require(r.digest(path) == digest, "configuration changed during probes")
    tested = result.get("executed_probes", [])
    problems = [p["id"] for p in tested if p["status"] != "PASS"]
    return {"status":result["status"], "attempted":len(tested),
            "failed":problems[:12], "failed_count":len(problems)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".")
    p.add_argument("--target", required=True)
    p.add_argument("--base")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--from-run")
    p.add_argument("--probe-config-sha256", help="only for explicitly reviewed safe probes, first page")
    p.add_argument("--run-id")
    args = p.parse_args()
    try:
        root = k.project(args.root)
        result = inventory(root, args.target, args.base, args.offset)
        if args.probe_config_sha256 is not None:
            k.require(args.offset == 0 and result["config"] == "static_only", "inspect config first")
            result["readiness"] = reviewed_probes(root, args.probe_config_sha256)
            result["probes_run"] = bool(result["readiness"]["attempted"])
            if result["readiness"]["status"] != "READY":
                result["status"] = "BLOCKED"
                print(compact(result))
                return 2
        if args.from_run is not None or args.run_id is not None:
            k.require(args.offset == 0 and args.from_run and args.run_id, "specify both run IDs on page one")
            result["draft"] = seed(root, args.target, args.from_run, args.run_id)
        print(compact(result))
        return 0
    except ERRORS as exc:
        print(compact({"status": "PREFLIGHT_UNAVAILABLE", "error_type": type(exc).__name__,
                       "note": "Inspect Git, actual Spec, configuration and tests. Start a fresh design if needed."}),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
