"""Compare reviewed business outcomes against fresh native job observations."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
import math
import re

import knowledge as k
import reconcile as r


def scalar(value):
    return (type(value) in (int, bool) or
            type(value) is float and math.isfinite(value) or
            type(value) is str and len(value) <= 4096)


def sequence(value):
    return isinstance(value, list) and len(value) <= 512 and all(scalar(v) for v in value)


def amount(raw):
    k.require(type(raw) is str and re.fullmatch(r"-?[0-9]{1,20}(?:[.][0-9]{1,9})?", raw),
              "exact decimal strings required")
    return Decimal(raw)


def sum_matches(parts, total, places):
    k.require(sequence(parts) and parts, "nonempty line items required")
    with localcontext() as ctx:
        ctx.prec = 40  # 20 integral + 9 fractional + carry for at most 512 lines
        exact = sum(map(amount, parts), Decimal(0))
        return exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) == amount(total)


def bindings(matrix, jobs):
    """Validate the optional extension before execution. One native case per artifact."""
    bound, used = {}, set()
    for case in matrix["cases"]:
        if "outcome" not in case:
            continue
        rule = case["outcome"]
        k.fields(rule, ("artifact", "same"), ("distinct", "equals", "ordered", "counts", "sum_half_up"))
        filename = k.ident(rule["artifact"])
        job = jobs[case["job"]]
        k.require(filename.endswith(".json") and filename in job.get("artifacts", [])
                  and filename not in used and job.get("junit"),
                  "outcome requires a unique JSON artifact on the same native job")
        used.add(filename)
        for kind in ("same", "distinct", "ordered"):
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
        sizes = rule.get("counts", {})
        k.require(isinstance(sizes, dict) and len(sizes) <= 64 and all(
            k.ident(name) and type(n) is int and 0 <= n <= 512 for name, n in sizes.items()),
            "invalid outcome counts")
        totals = rule.get("sum_half_up", [])
        k.require(isinstance(totals, list) and len(totals) <= 16, "invalid sums")
        arrays = set(sizes)
        scalars = set(expected)
        for kind in ("same", "distinct"):
            scalars.update(key for group in rule.get(kind, []) for key in group)
        for group in rule.get("ordered", []):
            k.require(sizes.get(group[0], 0) > 0, "anchor ordered data to a positive reference count")
            arrays.update(group)
        for entry in totals:
            k.fields(entry, ("parts", "total", "places"))
            arrays.add(k.ident(entry["parts"]))
            scalars.add(k.ident(entry["total"]))
            k.require(type(entry["places"]) is int and 0 <= entry["places"] <= 6
                      and sizes.get(entry["parts"], 0) > 0, "anchor line count and precision")
        k.require(not arrays & scalars, "incompatible outcome field types")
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
                  and all(k.ident(key) and (scalar(v) or sequence(v)) for key, v in values.items()),
                  "invalid observation")
        # Python considers True == 1. A boolean must not satisfy a numeric assertion.
        def value(key):
            k.require(scalar(values[key]), "scalar required")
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
        def ordered(key):
            return tuple((type(v), v) for v in values[key])

        for key, expected in rule.get("counts", {}).items():
            if not sequence(values.get(key)):
                missing.append([key])
            elif len(values[key]) != expected:
                mismatches.append([key])
        for group in rule.get("ordered", []):
            if not all(sequence(values.get(key)) for key in group):
                missing.append(group)
            elif len({ordered(key) for key in group}) != 1:
                mismatches.append(group)
        for entry in rule.get("sum_half_up", []):
            group = [entry["parts"], entry["total"]]
            try:
                if not sum_matches(values[group[0]], values[group[1]], entry["places"]):
                    mismatches.append(group)
            except (ValueError, KeyError):
                missing.append(group)
        if mismatches:
            return dict(row, status="FAIL", reason="business value mismatch",
                        fields=mismatches, missing=missing)
        if missing:
            return dict(row, reason="missing observation", fields=missing)
        return dict(row, status="PASS")
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return dict(row, reason="unusable or mismatched observations")
