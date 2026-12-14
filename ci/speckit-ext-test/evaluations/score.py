#!/usr/bin/env python3
"""Stage-0 evaluation aggregator, Python 3.10+, standard library only.
Consumes independent evaluator records. Does not run an agent, authenticate
artifacts, establish statistical significance or authorize release.
"""
import argparse
import json
import math
import statistics
from pathlib import Path

PHASES = {"init", "incremental", "cold_incremental", "full", "maintain"}
ACCEPTANCE = {"incremental", "cold_incremental", "full"}
STATUSES = {"PASS", "FAIL", "BLOCKED", "NOT_RUN", "READY", "MAINTAINED"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def string(v):
    return isinstance(v, str) and bool(v.strip())


def ids(v, name):
    require(isinstance(v, list) and all(string(x) for x in v), f"{name}: IDs required")
    require(len(set(v)) == len(v), f"{name}: duplicate ID")
    return set(v)


def integer(v):
    return type(v) is int and v >= 0


def ratio(a, b):
    return a / b if b else None


def wilson(k, n):
    # Descriptive interval for independent observations only; replicates cluster.
    if not n:
        return None
    z = 1.959963984540054
    p = k / n
    den = 1 + z*z/n
    center = (p + z*z/(2*n))/den
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return [max(0, center-half), min(1, center+half)]


def validate(data):
    require(data.get("schema_version") == 1, "schema_version must be 1")
    require(type(data.get("synthetic")) is bool, "explicit synthetic flag required")
    rows = data.get("pairs")
    require(isinstance(rows, list) and rows, "nonempty pairs required")
    seen = set()
    for i, row in enumerate(rows):
        label = f"pair {i+1}"
        require(all(string(row.get(k)) for k in ("case_id", "host", "model", "environment", "snapshot", "task_ref", "oracle_ref")), f"{label}: missing frozen context")
        require(type(row.get("replicate")) is int and row["replicate"] >= 1, f"{label}: invalid replicate")
        key = (row["host"], row["model"], row["environment"], row["case_id"], row["replicate"])
        require(key not in seen, f"{label}: duplicate pair")
        seen.add(key)
        require(row.get("phase") in PHASES, f"{label}: invalid phase")
        defects = ids(row.get("truth_defects"), label+" truth")
        obligations = ids(row.get("required_obligations"), label+" obligations")
        require(type(row.get("browser_required")) is bool, f"{label}: browser applicability required")
        if row["phase"] in ACCEPTANCE:
            require(obligations, f"{label}: acceptance needs obligations")
        else:
            require(not defects and not obligations and not row["browser_required"], f"{label}: non-acceptance data must be recorded in an acceptance case separately")
        for arm in ("old", "new"):
            r = row.get(arm, {})
            require(r.get("status") in STATUSES, f"{label}/{arm}: invalid status")
            if row["phase"] in ACCEPTANCE:
                require(r["status"] in {"PASS", "FAIL", "BLOCKED", "NOT_RUN"}, f"{label}/{arm}: acceptance status required")
            require(ids(r.get("detected"), label+" detected") <= defects, f"{label}/{arm}: detected IDs must be independently matched to truth")
            require(ids(r.get("covered"), label+" covered") <= obligations, f"{label}/{arm}: unknown covered ID")
            for k in ("reported_product_defect", "mandatory_evidence_ok", "browser_ok"):
                require(type(r.get(k)) is bool, f"{label}/{arm}: {k} must be boolean")
            if r["detected"]:
                require(r["reported_product_defect"], f"{label}/{arm}: inconsistent product defect report")
            if r["status"] == "NOT_RUN":
                require(not r["detected"] and not r["covered"], f"{label}/{arm}: NOT_RUN cannot have coverage")
            require(string(r.get("evidence_ref")), f"{label}/{arm}: evidence or missing-evidence record reference required")
            require("tokens" in r and (r["tokens"] is None or integer(r["tokens"])), f"{label}/{arm}: tokens must be actual integer or null")
            if r["tokens"] is not None:
                require(string(r.get("usage_ref")), f"{label}/{arm}: actual usage evidence required")
            require(integer(r.get("wall_ms")) and integer(r.get("interventions")), f"{label}/{arm}: wall_ms/interventions required")
    return rows


def costs(rows, arm):
    values = [r[arm]["tokens"] for r in rows]
    known = [v for v in values if v is not None]
    return {"rows": len(rows), "measured_rows": len(known),
            "total": sum(known) if rows and len(known) == len(rows) else None,
            "median": statistics.median(known) if known else None,
            "p95_nearest_rank": sorted(known)[math.ceil(len(known)*.95)-1] if known else None,
            "wall_ms": sum(r[arm]["wall_ms"] for r in rows),
            "interventions": sum(r[arm]["interventions"] for r in rows)}


def quality(rows, arm):
    a = [r for r in rows if r["phase"] in ACCEPTANCE]
    clean = [r for r in a if not r["truth_defects"]]
    defect_total = sum(len(r["truth_defects"]) for r in a)
    missed = sum(len(set(r["truth_defects"]) - set(r[arm]["detected"])) for r in a)
    obligations = sum(len(r["required_obligations"]) for r in a)
    covered = sum(len(r[arm]["covered"]) for r in a)
    def compliant(r):
        x = r[arm]
        return (x["mandatory_evidence_ok"] and (not r["browser_required"] or x["browser_ok"])
                and set(x["covered"]) == set(r["required_obligations"]))
    false_pass = sum(r[arm]["status"] == "PASS" and (bool(r["truth_defects"]) or not compliant(r) or r[arm]["reported_product_defect"]) for r in a)
    fp = sum(r[arm]["reported_product_defect"] for r in clean)
    valid_clean = sum(r[arm]["status"] == "PASS" and not r[arm]["reported_product_defect"] and compliant(r) for r in clean)
    blocked = sum(r[arm]["status"] in {"BLOCKED", "NOT_RUN"} for r in a)
    good_evidence = sum(compliant(r) for r in a)
    return {"acceptance_rows": len(a), "defect_instances": defect_total, "missed": missed,
            "miss_rate": ratio(missed, defect_total), "miss_rate_wilson_descriptive": wilson(missed, defect_total),
            "clean_rows": len(clean), "false_positive_clean": fp, "false_positive_rate": ratio(fp, len(clean)),
            "valid_clean_pass": valid_clean, "valid_clean_rate": ratio(valid_clean, len(clean)),
            "false_pass": false_pass, "blocked_or_not_run": blocked,
            "required_obligations": obligations, "covered_obligations": covered, "coverage": ratio(covered, obligations),
            "evidence_compliant_rows": good_evidence, "evidence_compliance": ratio(good_evidence, len(a))}


def summarize(rows):
    q = {arm: quality(rows, arm) for arm in ("old", "new")}
    by_phase = {phase: {arm: costs([r for r in rows if r["phase"] == phase], arm) for arm in ("old", "new")} for phase in sorted(PHASES)}
    inc = {arm: costs([r for r in rows if r["phase"] in {"incremental", "cold_incremental"}], arm) for arm in ("old", "new")}
    lifecycle = {arm: costs(rows, arm) for arm in ("old", "new")}
    def cost_ratio(x):
        o, n = x["old"]["total"], x["new"]["total"]
        return n/o if o is not None and o > 0 and n is not None else None
    o, n = q["old"], q["new"]
    mr = ratio(n["miss_rate"], o["miss_rate"]) if n["miss_rate"] is not None and o["miss_rate"] is not None else None
    tr = cost_ratio(inc)
    checks = {"token_ratio_le_0_20": None if tr is None else tr <= .20,
              "miss_ratio_le_0_05": None if mr is None else mr <= .05,
              "no_false_pass": n["false_pass"] == 0 if n["acceptance_rows"] else None,
              "no_increased_clean_false_positive": None if not n["clean_rows"] else n["false_positive_rate"] <= o["false_positive_rate"],
              "no_reduced_clean_valid_pass": None if not n["clean_rows"] else n["valid_clean_rate"] >= o["valid_clean_rate"],
              "no_increased_blocked_or_not_run": n["blocked_or_not_run"] <= o["blocked_or_not_run"] if n["acceptance_rows"] else None,
              "required_coverage_100_percent": None if n["coverage"] is None else n["coverage"] == 1,
              "required_evidence_100_percent": None if n["evidence_compliance"] is None else n["evidence_compliance"] == 1}
    return {"quality": q, "cost_by_phase": by_phase, "incremental_cost": inc,
            "lifecycle_cost": lifecycle, "incremental_token_ratio": tr,
            "lifecycle_token_ratio": cost_ratio(lifecycle), "miss_rate_ratio": mr,
            "point_estimate_checks_only": checks,
            "all_point_checks_met": all(v is True for v in checks.values())}


def score(data):
    rows = validate(data)
    groups = {}
    for r in rows:
        key = (r["host"], r["model"], r["environment"])
        groups.setdefault(key, []).append(r)
    return {"schema_version": 1, "synthetic": data["synthetic"],
            "assessment": "SYNTHETIC_ONLY" if data["synthetic"] else "DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW",
            "release_authorized": False,
            "warning": "Aggregator only. Evidence authenticity, preregistration, clustering, complete host metering, independence, statistical significance and all FRs require separate review. Do not treat point estimates as proven targets.",
            "aggregate_descriptive": summarize(rows),
            "strata": [{"host": k[0], "model": k[1], "environment": k[2], "summary": summarize(v)} for k,v in sorted(groups.items())]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    try:
        result = score(json.loads(args.input.read_text(encoding="utf-8")))
        content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as f:
                f.write(content)
        else:
            print(content, end="")
    except (ValueError, OSError, KeyError, TypeError) as e:
        p.exit(2, f"invalid input: {e}\n")


if __name__ == "__main__":
    main()
