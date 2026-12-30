#!/usr/bin/env python3
"""Read-only inventory/doctor and non-overwriting draft init. Python 3.10+, Git."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1]
CONFIG = ".specify/verification/config.json"
MANIFESTS = {"pom.xml": "java-maven", "build.gradle": "jvm-gradle",
             "build.gradle.kts": "jvm-gradle", "package.json": "node",
             "pyproject.toml": "python", "requirements.txt": "python",
             "go.mod": "go", "Cargo.toml": "rust", "composer.json": "php",
             "Gemfile": "ruby"}
LOCKS = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock",
         "bun.lockb", "uv.lock", "poetry.lock", "Pipfile.lock",
         "gradlew", "gradlew.bat", "mvnw", "mvnw.cmd"}
TOOLS = ("git", "java", "mvn", "gradle", "node", "npm", "pnpm", "yarn",
         "python", "python3", "dotnet", "go", "docker", "k6", "jmeter")
KINDS = {"version", "dependency", "compatibility", "health", "smoke"}
IGNORED = {"node_modules", "vendor", ".venv", "venv", "target", "build",
           "dist", ".git", ".specify", ".agents", "bin", "obj"}


def safe(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError("relative path required")
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError("path escapes project")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL, timeout=30)


def check_root(root):
    actual = Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").strip())).resolve()
    if actual != root:
        raise ValueError("--root must be Git project root")


def tool_catalog():
    """Catalog entries with discovery hints only; no installation claim."""
    catalog = read(SKILL / "assets/tool-catalog.json")
    for item in catalog:
        item["path_hits"] = {cmd: bool(shutil.which(cmd)) for cmd in item["path_commands"]}
        item["installation_status"] = "UNKNOWN"
    return catalog


def inventory(root):
    raw = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    modules, locks = [], []
    for name in sorted({os.fsdecode(x) for x in raw.split(b"\0") if x}):
        rel = Path(name)
        if set(rel.parts[:-1]) & IGNORED:
            continue
        path = safe(root, name)
        if not path.is_file():
            continue
        stack = MANIFESTS.get(rel.name)
        if rel.suffix.lower() in (".csproj", ".fsproj"):
            stack = "dotnet"
        if stack:
            entry = {"path": name, "stack": stack}
            if rel.name == "package.json":
                try:
                    if path.stat().st_size > 2 * 1024 * 1024:
                        raise ValueError("manifest too large")
                    manifest = read(path)
                    deps = set()
                    for key in ("dependencies", "devDependencies", "optionalDependencies"):
                        deps.update(manifest.get(key, {}))
                    entry["test_dependencies_declared"] = sorted(
                        deps & {"@playwright/test", "playwright", "vitest", "jest",
                                "@vitest/coverage-v8", "@vitest/coverage-istanbul",
                                "cypress", "@stryker-mutator/core"})
                except (ValueError, TypeError, OSError, AttributeError):
                    entry["manifest_warning"] = "unable to inspect package manifest"
            modules.append(entry)
        if rel.name in LOCKS:
            locks.append(name)
    return {"python_version": sys.version.split()[0], "manifests": modules,
            "lockfiles_and_wrappers": locks,
            "path_tools": {tool: bool(shutil.which(tool)) for tool in TOOLS},
            "tool_catalog": tool_catalog(),
            "note": "Presence only; versions, installed dependencies, applicability and safety require review."}


def init(root):
    path = safe(root, CONFIG)
    if path.exists():
        return {"status": "EXISTS", "config": CONFIG, "version": read(path).get("version"),
                "note": "Preserved; review/migrate explicitly."}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(read(SKILL / "assets/project-config.example.json"), handle, indent=2)
        handle.write("\n")
    return {"status": "DRAFT_CREATED", "config": CONFIG,
            "note": "Agent must complete configuration and smoke checks."}


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise ValueError("invalid capability/probe ID")
    return value


def inspect_config(root, config=None):
    if config is None:
        config = read(safe(root, CONFIG))
    blockers, probes, required = [], {}, set()
    if config.get("version") != 2:
        raise ValueError("explicit v2 config migration required")
    environment = config.get("environment", {})
    # Legacy v2 configurations without mode use the development policy.
    # The old approval fields are advisory in development mode, not a gate.
    if not isinstance(environment, dict):
        raise ValueError("environment must be an object")
    mode = environment.get("mode", "development")
    name = str(environment.get("name", "")).strip().lower()
    if mode not in ("development", "isolated-test"):
        blockers.append("unsupported or production environment mode")
    if name in ("prod", "production", "live"):
        blockers.append("production environment is not supported")
    if mode == "isolated-test" and (environment.get("approved") is not True
                                    or not str(environment.get("approval_reference", "")).strip()):
        blockers.append("explicit isolated-test policy approval missing")
    readiness = config.get("readiness", {})
    if readiness.get("assessment_complete") is not True:
        blockers.append("applicability assessment incomplete")
    for item in readiness.get("probes", []):
        key = identifier(item["id"])
        if key in probes or item.get("kind") not in KINDS:
            raise ValueError("duplicate probe or invalid kind: " + key)
        argv = item["argv"]
        if not isinstance(argv, list) or not argv or any(
                not isinstance(a, str) or not a or "REPLACE_WITH" in a for a in argv):
            raise ValueError("invalid or placeholder probe argv: " + key)
        cwd = safe(root, item.get("cwd", "."))
        if not cwd.is_dir():
            raise ValueError("missing probe directory: " + key)
        timeout = item.get("timeout", 60)
        if type(timeout) is not int or not 1 <= timeout <= 300:
            raise ValueError("probe timeout must be 1..300 seconds")
        probes[key] = item
    ids = set()
    for item in readiness.get("capabilities", []):
        key = identifier(item["id"])
        if key in ids or type(item.get("required")) is not bool or not str(item.get("reason", "")).strip():
            raise ValueError("invalid capability: " + key)
        ids.add(key)
        refs = item.get("probe_ids", [])
        if not isinstance(refs, list) or any(ref not in probes for ref in refs):
            raise ValueError("unknown probe for: " + key)
        if item["required"]:
            if not refs:
                blockers.append("no required probe: " + key)
            required.update(refs)
    if not ids or not required:
        blockers.append("no required capability/probe inventory")
    return blockers, probes, required


def doctor(root, selected, probe_all=False, config=None):
    blockers, probes, required = inspect_config(root, config)
    result = {"status": "BLOCKED", "config": CONFIG, "blockers": blockers,
              "required_probes": sorted(required), "executed_probe": None}
    if not selected and not probe_all:
        result["blockers"].append("live probes not executed; inventory alone cannot certify readiness")
        return result
    if selected and selected not in required:
        raise ValueError("probe is not in required readiness inventory")
    if blockers:
        return result
    if probe_all:
        outcomes = []
        for key in sorted(required):
            outcome = execute_probe(root, key, probes[key])
            outcomes.append(outcome)
            if outcome["status"] != "PASS":
                result["blockers"].append("required probe failed or unavailable: " + key)
        result["executed_probes"] = outcomes
        if not result["blockers"]:
            result["status"] = "READY"
            result["note"] = "Configured probes passed; actual non-production targets and completeness require agent review. Shared development/test resources are allowed."
        return result
    outcome = execute_probe(root, selected, probes[selected])
    result["executed_probe"] = outcome
    if outcome["status"] == "PASS":
        result["status"] = "PROBE_PASS"
        result["note"] = "One probe passed; aggregate all fresh required results in agent session."
    else:
        result["blockers"].append("required probe failed or unavailable")
    return result


def execute_probe(root, selected, item):
    try:
        proc = subprocess.run(item["argv"], cwd=safe(root, item.get("cwd", ".")),
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=item.get("timeout", 60),
                              shell=False, check=False)
        outcome = {"id": selected, "exit_code": proc.returncode,
                   "status": "PASS" if proc.returncode == 0 else "FAIL"}
    except (OSError, subprocess.TimeoutExpired) as exc:
        outcome = {"id": selected, "status": "BLOCKED", "error": type(exc).__name__}
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "init", "doctor"))
    parser.add_argument("--root", default=".")
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument("--probe", help="execute one explicitly reviewed required probe; doctor only")
    probes.add_argument("--probe-all", action="store_true", help="execute all required probes after reviewing each; doctor only")
    args = parser.parse_args()
    if (args.probe or args.probe_all) and args.action != "doctor":
        parser.error("probe options require doctor")
    root = Path(args.root).resolve()
    check_root(root)
    if args.action == "inventory":
        result = inventory(root)
    elif args.action == "init":
        result = init(root)
    else:
        result = doctor(root, args.probe, args.probe_all)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 2 if result.get("status") == "BLOCKED" else 0


if __name__ == "__main__":
    # Standalone setup is the only CLI that does not load the shared module.
    import knowledge  # applies the same host check before init or doctor
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "BLOCKED", "error": type(exc).__name__,
                          "message": str(exc)}, ensure_ascii=True), file=sys.stderr)
        sys.exit(2)
