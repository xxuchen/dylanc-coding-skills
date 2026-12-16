"""Structural pre-execution test-design review. Semantic judgments remain with reviewers."""
import json

import business_checks

FILES = ("test-case-review.md", "test-plan.md", "test-matrix.json", "test-plan-review.md")
GROUPS = ("requirements", "scenarios", "regressions")
ACTIONS = {"keep", "improve", "replace", "merge", "exclude", "unresolved"}
KINDS = {"spec", "contract", "history", "existing-test", "implementation", "impact", "exploration", "policy"}
CHECKS = ("inventory_complete", "business_expectations_valid", "scope_complete",
          "assertions_effective", "dispositions_justified", "executable",
          "regression_complete", "browser_scope_valid", "independent_review")


def require(ok, message):
    if not ok:
        raise ValueError("test plan review: " + message)


def text(v):
    return isinstance(v, str) and bool(v.strip())


def identity_key(value):
    return " ".join(value.split()).casefold()


def index(rows, label):
    require(isinstance(rows, list), label + " must be an array")
    out = {}
    for row in rows:
        require(isinstance(row, dict) and text(row.get("id")), "invalid " + label + " ID")
        require(row["id"] not in out, "duplicate " + label + ": " + row["id"])
        out[row["id"]] = row
    return out


def unique_strings(value, label):
    require(isinstance(value, list) and all(text(x) for x in value), "invalid " + label)
    require(len(value) == len(set(value)), "duplicate " + label)
    return set(value)


def ref(value):
    require(isinstance(value, dict) and text(value.get("job")) and text(value.get("case")), "invalid native testcase reference")
    return value["job"], value["case"]


def validate(root, run, plan, safe, digest):
    hashes = {}
    for filename in FILES:
        p = safe(run, filename)
        require(p.is_file() and p.stat().st_size > 0 and p.stat().st_size <= 10 * 1024 * 1024,
                "missing, empty or oversized " + filename)
        require(bool(p.read_text(encoding="utf-8").strip()), "blank " + filename)
        hashes[filename] = digest(p)
    data = json.loads(safe(run, "test-matrix.json").read_text(encoding="utf-8"))
    require(isinstance(data, dict) and data.get("version") == 1, "unsupported matrix version")
    sources = index(data.get("sources"), "source")
    require(bool(sources), "source inventory empty")
    require(any(x.get("kind") == "spec" for x in sources.values()), "approved Spec source required")
    source_hashes = {}
    for key, source in sources.items():
        require(source.get("kind") in KINDS and text(source.get("locator")), "invalid source: " + key)
        p = safe(root, source.get("path"))
        require(p.is_file(), "source missing: " + key)
        source_hashes[source["path"]] = digest(p)
        require(type(source.get("candidate_count")) is int and source["candidate_count"] >= 0,
                "invalid source candidate count: " + key)
        if source["candidate_count"] == 0:
            require(text(source.get("no_candidates_reason")), "zero candidate rationale missing: " + key)
    obligations = {}
    for group in GROUPS:
        for key, refs in plan[group].items():
            obligations[(group, key)] = {ref(x) for x in refs}
    browser_refs = {(x["job"], x["case"]) for x in plan["browser"].get("cases", [])} if plan["browser"]["required"] else set()
    planned = set().union(*obligations.values(), browser_refs)
    cases = index(data.get("cases"), "final case")
    native = {}
    for key, case in cases.items():
        for field in ("title", "steps", "expected", "assertion", "reason"):
            require(text(case.get(field)), "missing " + field + ": " + key)
        require(case.get("origin") in ("reused", "modified", "new"), "invalid case origin: " + key)
        basis = unique_strings(case.get("source_ids"), "case source IDs")
        require(bool(basis) and basis <= sources.keys(), "missing or unknown case basis: " + key)
        pair = ref(case)
        require(pair in planned and pair not in native, "unplanned or duplicate native case: " + key)
        native[pair] = key
    require(set(native) == planned, "final cases do not match all planned native cases")
    business_checks.bindings(data, {job["id"]: job for job in plan["jobs"]})
    scope = {}
    require(isinstance(data.get("coverage"), list), "coverage must be an array")
    for row in data["coverage"]:
        require(isinstance(row, dict), "invalid coverage row")
        key = row.get("group"), row.get("id")
        require(key in obligations and key not in scope, "unknown or duplicate obligation: " + str(key))
        ids = unique_strings(row.get("case_ids"), "coverage case IDs")
        require(ids <= cases.keys() and bool(ids), "missing or unknown coverage case: " + str(key))
        require({ref(cases[x]) for x in ids} == obligations[key], "coverage differs from execution plan: " + str(key))
        basis = unique_strings(row.get("source_ids"), "coverage source IDs")
        require(bool(basis) and basis <= sources.keys(), "missing coverage source: " + str(key))
        if key[0] == "requirements":
            require(any(sources[x]["kind"] in ("spec", "contract", "history", "policy") for x in basis),
                    "requirement needs authoritative source: " + str(key))
        scope[key] = ids
    require(set(scope) == set(obligations), "omitted requirement, scenario or regression")
    candidates = index(data.get("candidates"), "candidate")
    counts = dict.fromkeys(sources, 0)
    linked = set()
    for key, candidate in candidates.items():
        source = candidate.get("source_id")
        require(source in sources, "unknown candidate source: " + key)
        counts[source] += 1
        for field in ("locator", "title", "reason"):
            require(text(candidate.get(field)), "missing candidate " + field + ": " + key)
        action = candidate.get("action")
        require(action in ACTIONS, "invalid candidate disposition: " + key)
        require(action != "unresolved", "unresolved candidate: " + key)
        selected = unique_strings(candidate.get("case_ids"), "candidate final case IDs")
        require(selected <= cases.keys(), "unknown replacement case: " + key)
        affected = []
        require(isinstance(candidate.get("obligations"), list), "missing candidate obligation assessment: " + key)
        for entry in candidate["obligations"]:
            require(isinstance(entry, dict), "invalid candidate obligation")
            obligation = entry.get("group"), entry.get("id")
            require(obligation in scope, "unknown candidate obligation: " + key)
            require(bool(selected & scope[obligation]), "candidate drops required coverage: " + key)
            affected.append(obligation)
        if action == "exclude":
            require(candidate.get("exclusion_reason") in ("out-of-scope", "redundant", "invalid"),
                    "explicit exclusion category required: " + key)
            if candidate["exclusion_reason"] != "out-of-scope" or affected:
                require(bool(selected), "excluded in-scope candidate needs replacement: " + key)
        else:
            require(bool(selected), "candidate has no retained/replacement case: " + key)
        if action == "keep":
            require(all(cases[x]["origin"] == "reused" for x in selected), "keep must reference reused cases: " + key)
        if action in ("improve", "replace"):
            require(any(cases[x]["origin"] in ("modified", "new") for x in selected), "redesigned case required: " + key)
        linked.update(selected)
    require(all(counts[k] == source["candidate_count"] for k, source in sources.items()),
            "candidate inventory count mismatch")
    require(all(case["origin"] == "new" or key in linked for key, case in cases.items()),
            "reused or modified case has no reviewed candidate")
    review = data.get("review", {})
    require(isinstance(review, dict) and review.get("decision") == "APPROVED", "independent pre-execution review not approved")
    for key in CHECKS:
        require(review.get(key) is True, "review check missing/failed: " + key)
    require(type(review.get("open_blockers")) is int and review["open_blockers"] == 0, "unresolved design blockers")
    require(text(review.get("designer")) and text(review.get("reviewer")) and
            identity_key(review["designer"]) != identity_key(review["reviewer"])
            and text(review.get("provenance")),
            "separate reviewer and provenance required")
    return hashes, source_hashes, {"sources": len(sources), "candidates": len(candidates),
                    "actions": {action: sum(x["action"] == action for x in candidates.values()) for action in sorted(ACTIONS)},
                    "final_cases": len(cases), "obligations": len(scope),
                    "origins": {origin: sum(x["origin"] == origin for x in cases.values()) for origin in ("reused", "modified", "new")},
                    "decision": "APPROVED"}
