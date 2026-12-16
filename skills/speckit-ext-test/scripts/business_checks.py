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


def fee_vectors(rate, places=2):
    """Small exact examples for a signed flat rate and round-half-up once per group."""
    from fractions import Fraction
    k.require(type(rate) is str and re.fullmatch(r"(?:0[.][0-9]{1,6}|1(?:[.]0{1,6})?)", rate)
              and type(places) is int and 0 <= places <= 6, "invalid rate or currency scale")
    factor = Fraction(rate)
    k.require(factor > 0, "positive rate required")
    a, b = factor.numerator, factor.denominator

    def rounded(units):
        return (-1 if units < 0 else 1) * ((2 * abs(units) * a + b) // (2 * b))

    def money(units):
        return format(Decimal(units).scaleb(-places), "." + str(places) + "f")

    # For a reduced rational rate with even denominator, half ties occur at
    # odd multiples of b/2. Odd denominators have no exact half-unit case.
    first = (b + 1) // 2
    probes = [(0,), (1,), (first,), (first + b,), (-first,), (-first - b,),
              (first, -first), (1, -first), (-first, 1), (first, first), (-first, -first)]
    if first > 1:
        probes += [(first - 1,), (first + 1,), (1, first - 1), (-1, 1 - first)]
    result = []
    for group in dict.fromkeys(probes):
        expected = rounded(sum(group))
        result.append({"inputs":[money(x) for x in group], "expected":money(expected),
                       "differs_per_line":expected != sum(map(rounded, group))})
    return result


def calendar_vectors(cutover):
    """Candidate calendar partitions, subject to the approved history and date range."""
    from datetime import date, timedelta
    from calendar import isleap
    pivot = date.fromisoformat(cutover)
    k.require(10 < pivot.year < 9990, "unsupported boundary year")
    year = pivot.year
    dates = {pivot - timedelta(days=1), pivot, pivot + timedelta(days=1),
             date(year-1, 12, 31), date(year, 1, 1), date(year, 12, 31), date(year+1, 1, 1)}
    for leap in (next(y for y in range(year, year-9, -1) if isleap(y)),
                 next(y for y in range(year+1, year+10) if isleap(y))):
        dates.add(date(leap,2,29))
    return {"before":[d.isoformat() for d in sorted(dates) if d < pivot],
            "from":[d.isoformat() for d in sorted(dates) if d >= pivot]}


def boundaries():
    """Small illustrative seeds. Apply only inside the approved input domain."""
    prefix = "ref" + "0" * 13
    return {
        "distinct_pairs":[["A","a"],["01","1"],[prefix+"1",prefix+"2"]],
        "keys":[["A","x","p"],["A","y","p"],["B","x","p"],["A","x","q"]],
        "events":[["A",1],["B",1],["A",2],["B",2],["A",3]],
        "sequences":[["x","x","y"],["y","x","y"],["x","y","y"]],
        "magnitudes":[n+d for n in (10,100,1000,10000) for d in (-1,0,1)]
    }


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description="Signed flat-rate examples for native tests")
    parser.add_argument("--boundaries", action="store_true", help="include key, sequence and quantity inputs")
    parser.add_argument("--fee-rate", help="approved decimal multiplier, e.g. 0.125")
    parser.add_argument("--places", type=int, default=2, help="same input/output currency scale")
    parser.add_argument("--cutover", help="optional inclusive effective date YYYY-MM-DD")
    args = parser.parse_args()
    try:
        if args.fee_rate is None and (not args.boundaries or args.cutover):
            parser.error("specify --fee-rate for fees and calendar or --boundaries for general inputs")
        output = fee_vectors(args.fee_rate, args.places) if args.fee_rate is not None else []
        if args.cutover or args.boundaries:
            output = {"fees": output} if args.fee_rate else {}
            if args.cutover:
                output["calendar"] = calendar_vectors(args.cutover)
            if args.boundaries:
                output["boundaries"] = boundaries()
        print(json.dumps(output, separators=(",", ":")))
    except ValueError as exc:
        parser.error(str(exc))
