#!/usr/bin/env python3
"""Deterministic evidence helpers: changed-line/branch coverage, PIT mutation, and JUnit merging.

Pure standard library. Computes honest numerators/denominators from raw tool outputs
and Git diffs; never alters thresholds, fabricates coverage, or grants PASS.
"""
import argparse
import glob
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import knowledge as k

HUNK_RE = re.compile(r"\+(\d+)(?:,(\d+))?")
SAFE_RUN_FILE = re.compile(r"^[A-Za-z0-9._-]+$")
KILLED_STATUSES = {"KILLED", "TIMED_OUT", "MEMORY_ERROR"}


def _changed_lines_by_file(root, base, path_prefixes=()):
    """Return {posix_rel_path: set(line_numbers)} for added/modified lines since base."""
    cmd = ["git", "-C", str(root), "diff", "--unified=0", base]
    if path_prefixes:
        cmd.append("--")
        cmd.extend(path_prefixes)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if proc.returncode != 0:
        raise ValueError("git diff failed for base ref")
    changed = {}
    cur = None
    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:].replace("\\", "/")
            changed.setdefault(cur, set())
        elif line.startswith("@@ ") and cur:
            match = HUNK_RE.search(line)
            if not match:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            for nr in range(start, start + count):
                changed[cur].add(nr)
    return {path: lines for path, lines in changed.items() if lines}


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
    matched_files = []
    for pkg in root.findall("package"):
        pname = pkg.attrib.get("name", "").strip("/")
        for sf in pkg.findall("sourcefile"):
            sname = sf.attrib.get("name", "")
            rel = f"{pname}/{sname}" if pname else sname
            matched = _match_source_path(changed, rel)
            if not matched:
                continue
            matched_files.append(matched)
            target_lines = changed[matched]
            for row in sf.findall("line"):
                nr = int(row.attrib["nr"])
                if nr not in target_lines:
                    continue
                ci = int(row.attrib.get("ci", 0))
                mi = int(row.attrib.get("mi", 0))
                cb = int(row.attrib.get("cb", 0))
                mb = int(row.attrib.get("mb", 0))
                if ci > 0:
                    line_cov += 1
                elif mi > 0:
                    line_miss += 1
                    if len(missed_samples) < 20:
                        missed_samples.append(f"{matched}:{nr}")
                branch_cov += cb
                branch_miss += mb
    return {
        "changed_line": {"numerator": line_cov, "denominator": line_cov + line_miss},
        "changed_branch": {"numerator": branch_cov, "denominator": branch_cov + branch_miss},
        "matched_files": sorted(set(matched_files)),
        "missed_line_samples": missed_samples,
    }


def lcov_changed_coverage(lcov_path, changed):
    """Compute changed-line and changed-branch coverage from an LCOV info file."""
    line_cov = line_miss = branch_cov = branch_miss = 0
    missed_samples = []
    matched_files = []
    cur_file = None
    cur_lines = set()
    for raw in Path(lcov_path).read_text(encoding="utf-8", errors="replace").splitlines():
        if raw.startswith("SF:"):
            sf = raw[3:].strip().replace("\\", "/")
            cur_file = _match_source_path(changed, sf)
            if not cur_file:
                for p in changed:
                    if sf.endswith("/" + p) or sf == p:
                        cur_file = p
                        break
            cur_lines = changed.get(cur_file, set()) if cur_file else set()
            if cur_file:
                matched_files.append(cur_file)
        elif raw == "end_of_record":
            cur_file = None
            cur_lines = set()
        elif cur_file and raw.startswith("DA:"):
            parts = raw[3:].split(",")
            if len(parts) >= 2:
                nr, hits = int(parts[0]), int(parts[1])
                if nr in cur_lines:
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
                if nr in cur_lines:
                    if taken not in ("-", "0"):
                        branch_cov += 1
                    else:
                        branch_miss += 1
    return {
        "changed_line": {"numerator": line_cov, "denominator": line_cov + line_miss},
        "changed_branch": {"numerator": branch_cov, "denominator": branch_cov + branch_miss},
        "matched_files": sorted(set(matched_files)),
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
    suite_count = 0
    for path in sorted(input_paths):
        root = ET.parse(path).getroot()
        if root.tag == "testsuite":
            container.append(root)
            suite_count += 1
        elif root.tag == "testsuites":
            for child in list(root):
                if child.tag == "testsuite":
                    container.append(child)
                    suite_count += 1
        else:
            raise ValueError(f"unsupported JUnit root tag: {root.tag}")
    if suite_count == 0:
        raise ValueError("no <testsuite> elements found in JUnit inputs")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(container).write(output_path, encoding="utf-8", xml_declaration=True)
    return {"suites": suite_count, "output": Path(output_path).name}


def jest_json_to_junit(jest_json_path, output_path):
    """Convert Jest --json output to a native JUnit XML <testsuites> file."""
    data = json.loads(Path(jest_json_path).read_text(encoding="utf-8"))
    container = ET.Element("testsuites")
    suite_count = 0
    case_count = 0
    for suite_res in data.get("testResults", []):
        rel_name = Path(suite_res.get("name", "jest")).name
        assertions = suite_res.get("assertionResults", [])
        failures = sum(1 for a in assertions if a.get("status") == "failed")
        skipped = sum(1 for a in assertions if a.get("status") not in ("passed", "failed"))
        ts = ET.SubElement(
            container,
            "testsuite",
            name=rel_name,
            tests=str(len(assertions)),
            failures=str(failures),
            errors="0",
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
    if suite_count == 0:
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
