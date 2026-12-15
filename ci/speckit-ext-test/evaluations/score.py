#!/usr/bin/env python3
"""Stage-0 evaluation aggregator, Python 3.10+, standard library only.
Consumes independent evaluator records. Does not run an agent, authenticate
artifacts, establish statistical significance or authorize release.
"""
import argparse
import hashlib
import json
import math
import random
import statistics
from pathlib import Path

PHASES = {"init", "incremental", "cold_incremental", "full", "maintain"}
ACCEPTANCE = {"incremental", "cold_incremental", "full"}
STATUSES = {"PASS", "FAIL", "BLOCKED", "NOT_RUN", "READY", "MAINTAINED"}
OLD_BASELINE_COMMIT = "ad7790e5978661207e2986b7c0093c4012bac589"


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


def canonical_sha(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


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


def validate(data, evidence_root=None):
    require(isinstance(data, dict), "evaluation input must be an object")
    require(data.get("schema_version") == 3, "schema_version must be 3")
    require(type(data.get("synthetic")) is bool, "explicit synthetic flag required")
    rows = data.get("pairs")
    require(isinstance(rows, list) and rows, "nonempty pairs required")
    seen = set()
    capture_pair_ids = set()
    sequence_steps = set()
    cluster_by_case = {}
    for i, row in enumerate(rows):
        label = f"pair {i+1}"
        require(isinstance(row, dict), f"{label}: pair must be an object")
        require(all(string(row.get(k)) for k in ("case_id", "host", "host_version", "model", "environment", "snapshot", "task_ref", "oracle_ref", "capture_pair_id", "capture_pair_ref", "project_commit", "project_content_sha256", "task_sha256", "capture_pair_sha256")), f"{label}: missing frozen context or capture-pair provenance")
        require(len(row["project_commit"]) == 40 and all(ch in "0123456789abcdef" for ch in row["project_commit"]), f"{label}: invalid project commit")
        for digest_field in ("project_content_sha256", "task_sha256", "capture_pair_sha256"):
            require(len(row[digest_field]) == 64 and all(ch in "0123456789abcdef" for ch in row[digest_field]), f"{label}: invalid {digest_field}")
        require(row["capture_pair_id"] not in capture_pair_ids, f"{label}: duplicate capture_pair_id")
        capture_pair_ids.add(row["capture_pair_id"])
        if not data["synthetic"]:
            require(evidence_root is not None, f"{label}: evidence root required for real evaluation")
            root = Path(evidence_root).resolve(strict=True)
            ref = Path(row["capture_pair_ref"])
            require(not ref.is_absolute() and not ref.drive and ".." not in ref.parts,
                    f"{label}: capture pair reference must stay inside evidence root")
            pair_path = root / ref
            require(pair_path.is_file() and not pair_path.is_symlink() and pair_path.resolve().is_relative_to(root),
                    f"{label}: capture pair manifest missing or unsafe")
            raw_pair = pair_path.read_bytes()
            require(hashlib.sha256(raw_pair).hexdigest() == row["capture_pair_sha256"],
                    f"{label}: capture pair manifest digest mismatch")
            pair_manifest = json.loads(raw_pair.decode("utf-8"))
            require(isinstance(pair_manifest, dict) and pair_manifest.get("schema_version") == 1
                    and pair_manifest.get("status") == "MATCHED_CAPTURE_ONLY",
                    f"{label}: invalid capture pair manifest")
            old_skill = pair_manifest.get("old")
            new_skill = pair_manifest.get("new")
            require(isinstance(old_skill, dict) and isinstance(new_skill, dict),
                    f"{label}: capture pair Skill identities missing")
            for identity in (old_skill, new_skill):
                require(isinstance(identity.get("skill_commit"), str)
                        and len(identity["skill_commit"]) == 40
                        and all(ch in "0123456789abcdef" for ch in identity["skill_commit"])
                        and isinstance(identity.get("skill_content_sha256"), str)
                        and len(identity["skill_content_sha256"]) == 64
                        and all(ch in "0123456789abcdef" for ch in identity["skill_content_sha256"]),
                        f"{label}: invalid capture pair Skill identity")
            require(old_skill["skill_commit"] == OLD_BASELINE_COMMIT
                    and new_skill["skill_commit"] != OLD_BASELINE_COMMIT,
                    f"{label}: capture pair does not contain pinned old/new Skill commits")
            expected_pair_id = canonical_sha({
                "context": pair_manifest.get("context"),
                "old_skill": {"commit": old_skill["skill_commit"],
                              "content_sha256": old_skill["skill_content_sha256"]},
                "new_skill": {"commit": new_skill["skill_commit"],
                              "content_sha256": new_skill["skill_content_sha256"]},
            })
            require(pair_manifest.get("pair_id") == expected_pair_id,
                    f"{label}: capture pair fingerprint mismatch")
            require(pair_manifest.get("pair_id") == row["capture_pair_id"],
                    f"{label}: capture pair ID mismatch")
            context = pair_manifest.get("context")
            require(isinstance(context, dict), f"{label}: capture pair context missing")
            expected_context = {
                "case_id": row["case_id"], "host": row["host"],
                "host_version": row["host_version"], "model": row["model"],
                "environment": row["environment"], "replicate": row["replicate"],
                "project_commit": row["project_commit"],
                "project_content_sha256": row["project_content_sha256"],
                "task_sha256": row["task_sha256"],
            }
            require(all(context.get(k) == v for k, v in expected_context.items()),
                    f"{label}: score context does not match capture pair manifest")
        require(type(row.get("replicate")) is int and row["replicate"] >= 1, f"{label}: invalid replicate")
        key = (row["host"], row["model"], row["environment"], row["case_id"], row["replicate"])
        require(key not in seen, f"{label}: duplicate pair")
        seen.add(key)
        if "cluster_id" in row:
            require(string(row["cluster_id"]), f"{label}: invalid cluster_id")
        cluster_key = key[:4]
        cluster = row.get("cluster_id")
        require(cluster_by_case.setdefault(cluster_key, cluster) == cluster,
                f"{label}: all replicates of a case must share the registered cluster")
        if "sequence" in row or "step" in row:
            require(string(row.get("sequence")) and type(row.get("step")) is int and row["step"] >= 1,
                    f"{label}: sequence and positive step required together")
            step_key = (*key[:3], row["replicate"], row["sequence"], row["step"])
            require(step_key not in sequence_steps, f"{label}: duplicate lifecycle step")
            sequence_steps.add(step_key)
        require(isinstance(row.get("phase"), str) and row["phase"] in PHASES, f"{label}: invalid phase")
        defects = ids(row.get("truth_defects"), label+" truth")
        obligations = ids(row.get("required_obligations"), label+" obligations")
        require(type(row.get("browser_required")) is bool, f"{label}: browser applicability required")
        if row["phase"] in ACCEPTANCE:
            require(obligations, f"{label}: acceptance needs obligations")
        else:
            require(not defects and not obligations and not row["browser_required"], f"{label}: non-acceptance data must be recorded in an acceptance case separately")
        for arm in ("old", "new"):
            r = row.get(arm)
            require(isinstance(r, dict), f"{label}/{arm}: arm record must be an object")
            require(isinstance(r.get("status"), str) and r["status"] in STATUSES, f"{label}/{arm}: invalid status")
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
            resources = r.get("resources")
            if resources is not None:
                require(isinstance(resources, dict) and set(resources) == {"cpu_ms", "peak_rss_bytes", "asset_bytes", "evidence_ref"},
                        f"{label}/{arm}: invalid resource observation")
                require(all(resources[x] is None or integer(resources[x]) for x in ("cpu_ms", "peak_rss_bytes", "asset_bytes")),
                        f"{label}/{arm}: resource measurements must be nonnegative integers or null")
                require(string(resources["evidence_ref"]), f"{label}/{arm}: resource evidence reference required")
    return rows


def resource_costs(rows, arm):
    # CPU is additive across observed tasks; peak RSS and retained asset size
    # are not. Missing readings must not silently become zero.
    result = {}
    for name, method in (("cpu_ms", sum), ("peak_rss_bytes", max), ("asset_bytes", max)):
        values = [(r[arm].get("resources") or {}).get(name) for r in rows]
        known = [x for x in values if x is not None]
        result[name] = {"measured_rows": len(known), "rows": len(rows),
                        "aggregate": method(known) if rows and len(known) == len(rows) else None}
    return result


def lifecycle_sequences(rows):
    """Descriptive cumulative costs in explicitly ordered observed sequences."""
    groups = {}
    for row in rows:
        if "sequence" in row:
            key = (row["host"], row["model"], row["environment"], row["replicate"], row["sequence"])
            groups.setdefault(key, []).append(row)
    results = []
    for key, group in sorted(groups.items()):
        group.sort(key=lambda r: r["step"])
        steps = [r["step"] for r in group]
        complete = (steps == list(range(1, len(group)+1)) and group[0]["phase"] == "init"
                    and all(r[a]["tokens"] is not None and r[a]["status"] != "NOT_RUN"
                            for r in group for a in ("old", "new")))
        data = {"host": key[0], "model": key[1], "environment": key[2],
                "replicate": key[3], "sequence": key[4], "observed_steps": steps,
                "measurement_complete_for_observed_prefix": complete,
                "cumulative": [], "observed_sustained_break_even_step": None,
                "observed_token_savings": None}
        if complete:
            o = n = 0
            for row in group:
                o += row["old"]["tokens"]
                n += row["new"]["tokens"]
                data["cumulative"].append({"step": row["step"], "phase": row["phase"],
                                           "old_tokens": o, "new_tokens": n, "token_savings": o-n})
            data["observed_token_savings"] = o-n
            # Last negative prefix determines the first observed sustained
            # nonnegative point. This is not a prediction of future savings.
            last_negative = max((i for i,x in enumerate(data["cumulative"]) if x["token_savings"] < 0), default=-1)
            if last_negative+1 < len(group):
                data["observed_sustained_break_even_step"] = steps[last_negative+1]
        results.append(data)
    return results


def costs(rows, arm):
    values = [r[arm]["tokens"] for r in rows]
    known = [v for v in values if v is not None]
    return {"rows": len(rows), "measured_rows": len(known),
            "total": sum(known) if rows and len(known) == len(rows) else None,
            "median": statistics.median(known) if known else None,
            "p95_nearest_rank": sorted(known)[math.ceil(len(known)*.95)-1] if known else None,
            "wall_ms": sum(r[arm]["wall_ms"] for r in rows),
            "interventions": sum(r[arm]["interventions"] for r in rows),
            "resources": resource_costs(rows, arm)}


def quality(rows, arm):
    a = [r for r in rows if r["phase"] in ACCEPTANCE]
    clean = [r for r in a if not r["truth_defects"]]
    defect_total = sum(len(r["truth_defects"]) for r in a)
    missed = sum(len(set(r["truth_defects"]) - set(r[arm]["detected"])) for r in a)
    obligations = sum(len(r["required_obligations"]) for r in a)
    claimed_covered = sum(len(r[arm]["covered"]) for r in a)
    covered = sum(
        len(r[arm]["covered"]) for r in a
        if r[arm]["mandatory_evidence_ok"]
        and (not r["browser_required"] or r[arm]["browser_ok"])
    )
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
            "required_obligations": obligations, "covered_obligations": covered,
            "claimed_covered_obligations": claimed_covered, "coverage": ratio(covered, obligations),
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
            "lifecycle_cost": lifecycle, "lifecycle_sequences": lifecycle_sequences(rows), "incremental_token_ratio": tr,
            "lifecycle_token_ratio": cost_ratio(lifecycle), "miss_rate_ratio": mr,
            "point_estimate_checks_only": checks,
            "all_point_checks_met": all(v is True for v in checks.values())}


def paired_cluster_bootstrap(rows, draws=2000, seed=20261215):
    """Exploratory paired interval; cluster IDs must be independently registered.

    All repeated runs and related tasks within a cluster are resampled together.
    Never infer independence from case IDs. No pooled inference across strata.
    """
    require(type(draws) is int and draws >= 100, "bootstrap draws must be an integer >= 100")
    require(type(seed) is int, "bootstrap seed must be an integer")
    acceptance = [r for r in rows if r["phase"] in ACCEPTANCE]
    result = {"method": "paired_cluster_percentile_bootstrap",
              "status": "UNAVAILABLE", "draws": draws, "seed": seed,
              "cluster_count": None, "valid_ratio_draws": 0,
              "old_miss_rate_95": None, "new_miss_rate_95": None,
              "miss_rate_difference_95": None, "miss_rate_ratio_95": None,
              "target_contrast_95": None,
              "warning": "Exploratory only; independent cluster registration, adequate sample size and zero-event uncertainty require separate review."}
    if not acceptance or any("cluster_id" not in r for r in acceptance):
        result["reason"] = "missing independently registered cluster IDs"
        return result
    groups = {}
    for r in acceptance:
        if not r["truth_defects"]:
            continue
        truth = set(r["truth_defects"])
        counts = groups.setdefault(r["cluster_id"], [0, 0, 0])
        counts[0] += len(truth)
        counts[1] += len(truth - set(r["old"]["detected"]))
        counts[2] += len(truth - set(r["new"]["detected"]))
    result["cluster_count"] = len(groups)
    if len(groups) < 2:
        result["reason"] = "fewer than two defect-bearing clusters"
        return result
    values = [groups[key] for key in sorted(groups)]
    # Zero-event samples can yield a spuriously degenerate bootstrap interval.
    if not sum(v[1] for v in values) or not sum(v[2] for v in values):
        result["reason"] = "zero observed misses in an arm; bootstrap cannot bound unseen events"
        return result
    rng = random.Random(seed)
    old, new, delta, ratios, contrast = [], [], [], [], []
    for _ in range(draws):
        sample = rng.choices(values, k=len(values))
        total, o, n = map(sum, zip(*sample))
        op, np = o/total, n/total
        old.append(op)
        new.append(np)
        delta.append(np-op)
        contrast.append(np-op/20)
        if o:
            ratios.append(np/op)
    def interval(items):
        ordered = sorted(items)
        return [ordered[math.floor((len(ordered)-1)*.025)],
                ordered[math.ceil((len(ordered)-1)*.975)]]
    result.update(status="EXPLORATORY_ONLY", valid_ratio_draws=len(ratios),
                  old_miss_rate_95=interval(old), new_miss_rate_95=interval(new),
                  miss_rate_difference_95=interval(delta), target_contrast_95=interval(contrast))
    # Do not silently discard draws with zero baseline miss rate.
    if len(ratios) == draws:
        result["miss_rate_ratio_95"] = interval(ratios)
    return result


def score(data, evidence_root=None):
    rows = validate(data, evidence_root)
    groups = {}
    for r in rows:
        key = (r["host"], r["model"], r["environment"])
        groups.setdefault(key, []).append(r)
    return {"schema_version": 1, "synthetic": data["synthetic"],
            "assessment": "SYNTHETIC_ONLY" if data["synthetic"] else "DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW",
            "release_authorized": False,
            "warning": "Aggregator only. Evidence authenticity, preregistration, clustering, complete host metering, independence, statistical significance and all FRs require separate review. Do not treat point estimates as proven targets.",
            "aggregate_descriptive": summarize(rows),
            "strata": [{"host": k[0], "model": k[1], "environment": k[2], "summary": summarize(v), "paired_cluster_uncertainty": paired_cluster_bootstrap(v)} for k,v in sorted(groups.items())]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--evidence-root", type=Path,
                   help="Required for real schema-v3 results; root for capture-pair manifests")
    args = p.parse_args()
    try:
        result = score(json.loads(args.input.read_text(encoding="utf-8")), args.evidence_root)
        content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as f:
                f.write(content)
        else:
            print(json.dumps(result, ensure_ascii=True, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as e:
        p.exit(2, f"invalid input: {e}\n")


if __name__ == "__main__":
    main()
