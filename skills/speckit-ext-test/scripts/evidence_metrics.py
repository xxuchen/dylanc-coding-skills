#!/usr/bin/env python3
"""Deterministic evidence helpers: changed-line/branch coverage, PIT mutation, and JUnit merging.

Pure standard library. Computes honest numerators/denominators from raw tool outputs
and Git diffs; never alters thresholds, fabricates coverage, or grants PASS.
"""
import argparse
import glob
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import knowledge as k

HUNK_RE = re.compile(r"\+(\d+)(?:,(\d+))?")
SAFE_RUN_FILE = re.compile(r"^[A-Za-z0-9._-]+$")
KILLED_STATUSES = {"KILLED", "TIMED_OUT", "MEMORY_ERROR"}
JVM_SOURCES = {".java", ".kt", ".scala", ".groovy"}
LCOV_SOURCES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue",
                ".c", ".cc", ".cpp", ".cxx", ".rs", ".dart", ".py"}


def _changed_lines_by_file(root, base, path_prefixes=()):
    """Map paths to changed line numbers. None means all executable lines in a new file."""
    if not base or base.startswith("-"):
        raise ValueError("invalid base ref")
    scope = ["--", *path_prefixes]
    # Separate additions so large new files need neither a patch nor a line-number set.
    # NUL-delimited paths preserve spaces and non-ASCII names before and after git add.
    diff = ["--no-optional-locks", "-c", "core.quotePath=false", "diff",
            "--no-ext-diff", "--no-textconv", "--no-color", "--dst-prefix=b/"]
    try:
        patch = k.git(root, *diff, "--diff-filter=a", "--unified=0", base, *scope)
        added = k.git(root, *diff, "--diff-filter=A", "--name-only", "-z", base, *scope)
        untracked = k.git(root, "ls-files", "--others", "--exclude-standard", "-z", *scope)
    except (ValueError, subprocess.SubprocessError) as exc:
        raise ValueError("git diff failed for base ref or working tree") from exc
    changed = {}
    cur = None
    for line in patch.split(b"\n"):
        if line.startswith(b"diff --git "):
            cur = None
        elif line.startswith(b"+++ b/") and cur is None:
            cur = os.fsdecode(line[6:].rstrip(b"\t"))
            changed.setdefault(cur, set())
        elif line.startswith(b"@@ ") and cur:
            match = HUNK_RE.search(line.decode("utf-8", errors="replace"))
            if not match:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            for nr in range(start, start + count):
                changed[cur].add(nr)
    result = {path: lines for path, lines in changed.items() if lines}
    for raw in (added, untracked):
        for name in raw.split(b"\0"):
            if name and not name.startswith(b".specify/verification/"):
                result[os.fsdecode(name)] = None
    return result


def _require_new_sources(changed, measured, extensions):
    """An absent file has an unknown denominator. Never infer full coverage from its peers."""
    missing = [path for path, lines in changed.items()
               if lines is None and path not in measured and Path(path).suffix.lower() in extensions
               and not k.TEST_NAME.search(path) and not path.endswith((".d.ts", ".d.mts", ".d.cts"))]
    if missing:
        raise ValueError(f"missing coverage for {len(missing)} new source file(s). "
                         "Check instrumentation and the approved --path-prefix scope")


def _match_source_path(changed, suffix):
    suffix = suffix.replace("\\", "/").lstrip("/")
    matches = [p for p in changed if p == suffix or p.endswith("/" + suffix)]
    return matches[0] if len(matches) == 1 else None


def jacoco_changed_coverage(jacoco_xml, changed):
    """Compute changed-line and changed-branch coverage from a raw JaCoCo XML report."""
    tree = ET.parse(jacoco_xml)
    root = tree.getroot()
    line_cov = line_miss = branch_cov = branch_miss = 0
    missed_samples = []
    matched_files = set()
    for pkg in root.iter("package"):
        pname = pkg.attrib.get("name", "").strip("/")
        for sf in pkg.findall("sourcefile"):
            sname = sf.attrib.get("name", "")
            rel = f"{pname}/{sname}" if pname else sname
            matched = _match_source_path(changed, rel)
            if not matched:
                continue
            target_lines = changed[matched]
            for row in sf.findall("line"):
                nr = int(row.attrib["nr"])
                if target_lines is not None and nr not in target_lines:
                    continue
                ci = int(row.attrib.get("ci", 0))
                mi = int(row.attrib.get("mi", 0))
                cb = int(row.attrib.get("cb", 0))
                mb = int(row.attrib.get("mb", 0))
                if ci or mi:
                    matched_files.add(matched)
                if ci > 0:
                    line_cov += 1
                elif mi > 0:
                    line_miss += 1
                    if len(missed_samples) < 20:
                        missed_samples.append(f"{matched}:{nr}")
                branch_cov += cb
                branch_miss += mb
    _require_new_sources(changed, matched_files, JVM_SOURCES)
    return {
        "changed_line": {"numerator": line_cov, "denominator": line_cov + line_miss},
        "changed_branch": {"numerator": branch_cov, "denominator": branch_cov + branch_miss},
        "matched_files": sorted(matched_files),
        "missed_line_samples": missed_samples,
    }


def lcov_changed_coverage(lcov_path, changed):
    """Compute changed-line and changed-branch coverage from an LCOV info file."""
    line_cov = line_miss = branch_cov = branch_miss = 0
    missed_samples = []
    matched_files = set()
    cur_file = None
    cur_lines = set()
    for raw in Path(lcov_path).read_text(encoding="utf-8", errors="replace").splitlines():
        if raw.startswith("SF:"):
            sf = raw[3:].strip().replace("\\", "/")
            cur_file = _match_source_path(changed, sf)
            if not cur_file:
                # An absolute LCOV path can match both x.ts and src/x.ts.
                cur_file = max((p for p in changed if sf.endswith("/" + p) or sf == p),
                               key=len, default=None)
            cur_lines = changed.get(cur_file, set()) if cur_file else set()
        elif raw == "end_of_record":
            cur_file = None
            cur_lines = set()
        elif cur_file and raw.startswith("DA:"):
            parts = raw[3:].split(",")
            if len(parts) >= 2:
                nr, hits = int(parts[0]), int(parts[1])
                if cur_lines is None or nr in cur_lines:
                    matched_files.add(cur_file)
                    if hits > 0:
                        line_cov += 1
                    else:
                        line_miss += 1
                        if len(missed_samples) < 20:
                            missed_samples.append(f"{cur_file}:{nr}")
        elif cur_file and raw.startswith("BRDA:"):
            parts = raw[5:].split(",")
            if len(parts) >= 4:
                nr = int(parts[0])
                taken = parts[3].strip()
                if cur_lines is None or nr in cur_lines:
                    if taken not in ("-", "0"):
                        branch_cov += 1
                    else:
                        branch_miss += 1
    _require_new_sources(changed, matched_files, LCOV_SOURCES)
    return {
        "changed_line": {"numerator": line_cov, "denominator": line_cov + line_miss},
        "changed_branch": {"numerator": branch_cov, "denominator": branch_cov + branch_miss},
        "matched_files": sorted(matched_files),
        "missed_line_samples": missed_samples,
    }


def pit_mutation_score(pit_xml):
    """Compute core mutation score from a raw PIT mutations.xml report."""
    root = ET.parse(pit_xml).getroot()
    muts = root.findall("mutation")
    killed = sum(1 for m in muts if m.attrib.get("status") in KILLED_STATUSES)
    return {"numerator": killed, "denominator": len(muts)}


def merge_junit_xml(input_paths, output_path):
    """Merge one or more native JUnit XML files into a single <testsuites> document."""
    if not input_paths:
        raise ValueError("no JUnit XML inputs matched")
    container = ET.Element("testsuites")
    for path in sorted(input_paths):
        root = ET.parse(path).getroot()
        tag = root.tag.rsplit("}", 1)[-1]
        if tag == "testsuite":
            container.append(root)
        elif tag == "testsuites":
            # A setup error may exist only on the wrapper. Preserve its outcome
            # when flattening, including reports without a single test case.
            for key in ("errors", "failures", "skipped", "disabled"):
                value = int(root.get(key, "0"))
                if value < 0:
                    raise ValueError("invalid JUnit outcome count")
                if value:
                    container.set(key, str(int(container.get(key, "0")) + value))
            container.extend(root)
        else:
            raise ValueError(f"unsupported JUnit root tag: {root.tag}")
    suite_count = sum(node.tag.rsplit("}", 1)[-1] == "testsuite" for node in container.iter())
    # Native Node reports can put test cases directly under <testsuites>.
    direct = {"testcase", "error", "failure", "skipped", "disabled"}
    if not suite_count and not container.attrib and not any(
            child.tag.rsplit("}", 1)[-1] in direct for child in container):
        raise ValueError("no suites, test cases or outcomes in JUnit inputs")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(container).write(output_path, encoding="utf-8", xml_declaration=True)
    return {"suites": suite_count, "output": Path(output_path).name}


def _jest_count(data, key):
    count = data.get(key, 0)
    if type(count) is not int or count < 0:
        raise ValueError("invalid Jest " + key)
    return count


def jest_json_to_junit(jest_json_path, output_path):
    """Convert Jest --json output to a native JUnit XML <testsuites> file."""
    data = json.loads(Path(jest_json_path).read_text(encoding="utf-8"))
    container = ET.Element("testsuites")
    suite_count = 0
    case_count = 0
    failed_suites = 0
    total_failures = total_errors = 0
    for suite_res in data.get("testResults", []):
        rel_name = Path(suite_res.get("name", "jest")).name
        assertions = suite_res.get("assertionResults", [])
        failures = sum(1 for a in assertions if a.get("status") == "failed")
        skipped = sum(1 for a in assertions if a.get("status") not in ("passed", "failed"))
        failures = max(failures, _jest_count(suite_res, "numFailingTests"))
        status = suite_res.get("status")
        # Import, setup and teardown errors can occur outside any assertion.
        suite_failed = status in ("failed", "error") or bool(suite_res.get("failureMessage"))
        errors = int(suite_res.get("testExecError") is not None or (not failures and suite_failed))
        if status in ("pending", "skipped", "disabled"):
            skipped = max(skipped, 1)
        failed_suites += int(bool(failures or errors))
        total_failures += failures
        total_errors += errors
        ts = ET.SubElement(
            container,
            "testsuite",
            name=rel_name,
            tests=str(len(assertions)),
            failures=str(failures),
            errors=str(errors),
            skipped=str(skipped),
        )
        suite_count += 1
        for a in assertions:
            case_count += 1
            tc = ET.SubElement(
                ts,
                "testcase",
                classname=rel_name,
                name=a.get("fullName") or a.get("title") or "unnamed",
                time=f"{(a.get('duration') or 0) / 1000.0:.3f}",
            )
            if a.get("status") == "failed":
                fail = ET.SubElement(tc, "failure", message="Jest assertion failed")
                fail.text = "\n".join(a.get("failureMessages") or [])
            elif a.get("status") != "passed":
                ET.SubElement(tc, "skipped")
    # Preserve run-level failures (e.g. failed global setup or a snapshot check)
    # without synthesizing passing or failing test cases.
    total_failures = max(total_failures, _jest_count(data, "numFailedTests"))
    total_errors = max(total_errors, _jest_count(data, "numRuntimeErrorTestSuites"))
    unreported = _jest_count(data, "numFailedTestSuites") - failed_suites
    total_errors = max(total_errors, unreported)
    if data.get("wasInterrupted"):
        container.set("skipped", "1")
    elif data.get("success") is False and not (total_failures or total_errors):
        total_errors = 1
    container.set("errors", str(total_errors))
    container.set("failures", str(total_failures))
    if not suite_count and not (total_errors or total_failures or data.get("wasInterrupted")):
        raise ValueError("no Jest testResults found")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(container).write(output_path, encoding="utf-8", xml_declaration=True)
    return {"suites": suite_count, "cases": case_count, "output": Path(output_path).name}


def _pct(num, den):
    return round(num / den * 100.0, 2) if den > 0 else None


def _evidence_name(path):
    name = Path(path).name
    if not SAFE_RUN_FILE.fullmatch(name) or name in (".", ".."):
        raise ValueError("invalid evidence filename")
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    cov = sub.add_parser("changed-coverage", help="Compute changed-line/branch coverage and optional PIT score")
    cov.add_argument("--root", default=".")
    cov.add_argument("--base", required=True, help="Confirmed Git base ref (e.g. HEAD~1 or commit SHA)")
    cov.add_argument("--path-prefix", action="append", default=[], help="Optional path filter for git diff")
    cov.add_argument("--jacoco", help="Path to raw JaCoCo XML report")
    cov.add_argument("--lcov", help="Path to raw LCOV info report")
    cov.add_argument("--pit", help="Path to raw PIT mutations.xml report")
    cov.add_argument("--write-metrics", help="Optional output path for verify.py metrics.json")

    mj = sub.add_parser("merge-junit", help="Merge native JUnit XML files or convert Jest JSON to JUnit XML")
    mj.add_argument("--input-glob", action="append", default=[], help="Glob pattern for JUnit XML files")
    mj.add_argument("--jest-json", help="Path to Jest --json output file")
    mj.add_argument("--output", required=True, help="Output JUnit XML path")

    args = parser.parse_args()
    try:
        if args.cmd == "changed-coverage":
            root = k.project(args.root)
            if not args.jacoco and not args.lcov and not args.pit:
                raise ValueError("supply at least one of --jacoco, --lcov, or --pit")
            changed = _changed_lines_by_file(root, args.base, args.path_prefix) if (args.jacoco or args.lcov) else {}
            metrics = {}
            summary = {"base": args.base, "metrics": {}, "matched_files": [], "missed_line_samples": []}
            if args.jacoco:
                res = jacoco_changed_coverage(args.jacoco, changed)
                ev = _evidence_name(args.jacoco)
                for key in ("changed_line", "changed_branch"):
                    num, den = res[key]["numerator"], res[key]["denominator"]
                    metrics[key] = {"numerator": num, "denominator": den, "evidence": ev}
                    summary["metrics"][key] = {"numerator": num, "denominator": den, "percent": _pct(num, den), "evidence": ev}
                summary["matched_files"].extend(res["matched_files"])
                summary["missed_line_samples"].extend(res["missed_line_samples"])
            if args.lcov:
                res = lcov_changed_coverage(args.lcov, changed)
                ev = _evidence_name(args.lcov)
                for key in ("changed_line", "changed_branch"):
                    num, den = res[key]["numerator"], res[key]["denominator"]
                    if key in metrics:
                        metrics[key]["numerator"] += num
                        metrics[key]["denominator"] += den
                    else:
                        metrics[key] = {"numerator": num, "denominator": den, "evidence": ev}
                    m = metrics[key]
                    summary["metrics"][key] = {"numerator": m["numerator"], "denominator": m["denominator"], "percent": _pct(m["numerator"], m["denominator"]), "evidence": m["evidence"]}
                summary["matched_files"].extend(res["matched_files"])
                summary["missed_line_samples"].extend(res["missed_line_samples"])
            if args.pit:
                res = pit_mutation_score(args.pit)
                ev = _evidence_name(args.pit)
                num, den = res["numerator"], res["denominator"]
                metrics["core_mutation"] = {"numerator": num, "denominator": den, "evidence": ev}
                summary["metrics"]["core_mutation"] = {"numerator": num, "denominator": den, "percent": _pct(num, den), "evidence": ev}
            summary["matched_files"] = sorted(set(summary["matched_files"]))
            summary["missed_line_samples"] = summary["missed_line_samples"][:20]
            if args.write_metrics:
                out = Path(args.write_metrics)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
                summary["metrics_written"] = out.name
            print(json.dumps(summary, ensure_ascii=True, indent=2))
            return 0

        if args.cmd == "merge-junit":
            if bool(args.input_glob) == bool(args.jest_json):
                raise ValueError("specify either --input-glob or --jest-json")
            if args.jest_json:
                res = jest_json_to_junit(args.jest_json, args.output)
            else:
                matched = []
                for pattern in args.input_glob:
                    matched.extend(glob.glob(pattern))
                res = merge_junit_xml(matched, args.output)
            print(json.dumps(res, ensure_ascii=True, indent=2))
            return 0
    except (OSError, ValueError, ET.ParseError, json.JSONDecodeError) as exc:
        detail = "invalid JSON" if isinstance(exc, json.JSONDecodeError) else (" ".join(str(exc).split())[:160] if isinstance(exc, ValueError) else "")
        payload = {"status": "ERROR", "error_type": type(exc).__name__}
        if detail:
            payload["detail"] = detail
        print(json.dumps(payload, ensure_ascii=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
