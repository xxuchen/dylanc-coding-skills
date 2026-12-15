"""Synthetic review metadata for testing mechanics, not a real independent reviewer."""
import json
import hashlib


def prepare_design(root, run, plan, spec_path):
    """Create consistent synthetic design artifacts for gate fixtures."""
    sources = [{"id": "S1", "path": spec_path, "kind": "spec",
                "locator": "fixture specification", "candidate_count": 1}]
    groups = ("requirements", "scenarios", "regressions")
    pairs = sorted({(r["job"], r["case"]) for g in groups for refs in plan[g].values() for r in refs}
                   | ({(r["job"], r["case"]) for r in plan["browser"].get("cases", [])}
                      if plan["browser"]["required"] else set()))
    ids = {pair: "TC-" + str(i + 1) for i, pair in enumerate(pairs)}
    cases = [{"id": ids[pair], "job": pair[0], "case": pair[1],
              "title": pair[1], "steps": "synthetic fixture steps", "expected": "fixture expected value",
              "assertion": "synthetic fixture assertion", "reason": "fixture gate mechanics",
              "origin": "new", "source_ids": ["S1"]} for pair in pairs]
    coverage = [{"group": g, "id": key, "source_ids": ["S1"],
                 "case_ids": sorted({ids[(r["job"], r["case"])] for r in refs})}
                for g in groups for key, refs in plan[g].items()]
    candidates = [{"id": "C1", "source_id": "S1", "locator": "fixture candidate",
                   "title": "weak candidate", "action": "replace", "reason": "synthetic weak assertion",
                   "obligations": [{"group": row["group"], "id": row["id"]} for row in coverage],
                   "case_ids": list(ids.values())}]
    review = dict.fromkeys(("inventory_complete", "business_expectations_valid", "scope_complete",
                           "assertions_effective", "dispositions_justified", "executable",
                           "regression_complete", "browser_scope_valid", "independent_review"), True)
    review.update(decision="APPROVED", open_blockers=0, designer="fixture-designer",
                  reviewer="fixture-reviewer", provenance="SYNTHETIC fixture only")
    data = {"version": 1, "sources": sources, "candidates": candidates, "cases": cases,
            "coverage": coverage, "review": review}
    for name in ("test-case-review.md", "test-plan.md", "test-plan-review.md"):
        (run / name).write_text("SYNTHETIC fixture only; not independent agent evidence.\n", encoding="utf-8")
    (run / "test-matrix.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def approve_fixture_quality(run,plan):
    """Synthetic omission approval for deliberately tiny mechanism fixtures.
    Never used by production or Agent workflows.
    """
    floors={"changed_line":90,"changed_branch":85,"core_mutation":80}
    metrics=plan.get("metrics",{})
    ev=run/"quality-fixture.md"
    ev.write_text("SYNTHETIC fixture only; this mechanism fixture does not measure coverage or mutation.",encoding="utf-8")
    review={"schema_version":1,"decision":"APPROVED","reviewer":"fixture","provenance":"synthetic",
            "target":plan["target"],"baseline":plan["baseline"],"reason":"mechanism fixture only",
            "exceptions":{name:{"default":floor,"minimum":metrics[name]["minimum"]}
                          for name,floor in floors.items() if name in metrics and metrics[name]["minimum"]<floor},
            "omissions":{name:"SYNTHETIC mechanism fixture does not assess this metric" for name in floors if name not in metrics},
            "evidence":ev.name,"evidence_sha256":hashlib.sha256(ev.read_bytes()).hexdigest()}
    path=run/"quality-fixture.review.json"
    path.write_text(json.dumps(review),encoding="utf-8")
    plan["quality_policy"]={"review":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
