"""Compare reviewed business outcomes against fresh native job observations."""
import math

import knowledge as k
import reconcile as r


def scalar(value):
    return (type(value) in (int, bool) or
            type(value) is float and math.isfinite(value) or
            type(value) is str and len(value) <= 4096)


def bindings(matrix, jobs):
    """Validate the optional extension before execution. One native case per artifact."""
    bound, used = {}, set()
    for case in matrix["cases"]:
        if "outcome" not in case:
            continue
        rule = case["outcome"]
        k.fields(rule, ("artifact", "same"), ("distinct", "equals"))
        filename = k.ident(rule["artifact"])
        job = jobs[case["job"]]
        k.require(filename.endswith(".json") and filename in job.get("artifacts", [])
                  and filename not in used and job.get("junit"),
                  "outcome requires a unique JSON artifact on the same native job")
        used.add(filename)
        for kind in ("same", "distinct"):
            groups = rule.get(kind, [])
            k.require(isinstance(groups, list) and len(groups) <= 64, "invalid outcome groups")
            for group in groups:
                k.require(isinstance(group, list) and 2 <= len(group) <= 16
                          and len({k.ident(name) for name in group}) == len(group),
                          "outcome needs distinct field labels")
        k.require(rule["same"], "compare actual business fields, not status alone")
        expected = rule.get("equals", {})
        k.require(isinstance(expected, dict) and len(expected) <= 64
                  and all(k.ident(name) and scalar(val) for name, val in expected.items()),
                  "invalid expected outcome values")
        bound.setdefault(case["job"], []).append(case)
    return bound


def evaluate(run, case, native, hashes):
    """Return field labels only. Never disclose data values or evaluate expressions."""
    rule = case["outcome"]
    name = rule["artifact"]
    row = {"case_id": case["id"], "artifact": name, "status": "BLOCKED"}
    if native.get(case["case"]) not in ("PASS", "FAIL"):
        return dict(row, reason="missing or skipped native case")
    try:
        path = r.local_file(run, name)
        data = r.read_json(path, 128 * 1024)
        k.require(r.digest(path) == hashes[name], "artifact changed")
        k.fields(data, ("case", "values"))
        values = data["values"]
        k.require(data["case"] == case["case"] and isinstance(values, dict)
                  and all(k.ident(key) and scalar(v) for key, v in values.items()),
                  "invalid observation")
        # Python considers True == 1. A boolean must not satisfy a numeric assertion.
        def value(key):
            return type(values[key]), values[key]

        for group in rule.get("distinct", []):
            if len({value(key) for key in group}) != len(group):
                return dict(row, reason="indistinguishable test inputs", fields=group)
        mismatches, missing = [], []
        for group in rule["same"]:
            if not all(key in values for key in group):
                missing.append(group)
            elif len({value(key) for key in group}) != 1:
                mismatches.append(group)
        for key, expected in rule.get("equals", {}).items():
            if key not in values:
                missing.append([key])
            elif value(key) != (type(expected), expected):
                mismatches.append([key])
        if mismatches:
            return dict(row, status="FAIL", reason="business value mismatch",
                        fields=mismatches, missing=missing)
        if missing:
            return dict(row, reason="missing observation", fields=missing)
        return dict(row, status="PASS")
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return dict(row, reason="unusable or mismatched observations")
