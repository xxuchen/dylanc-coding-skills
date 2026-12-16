#!/usr/bin/env python3
"""Local benchmark capture. No Agent invocation or inferred Token counts."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

OLD = "ad7790e5978661207e2986b7c0093c4012bac589"
SKILL = "skills/speckit-ext-test"
HEX = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, check=False, timeout=60)
    require(p.returncode == 0, "Git command failed: " + args[0])
    return p.stdout


def checkout_identity(root, expected, scope=None):
    root = Path(root).resolve(strict=True)
    require(HEX.fullmatch(expected or ""), "full commit hash required")
    top = Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    require(top == root, "root must be the exact checkout root")
    head = git(root, "rev-parse", "HEAD").decode().strip()
    require(head == expected, "checkout does not match frozen commit")
    require(not git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all"),
            "checkout has tracked or untracked changes")
    entries = git(root, "ls-files", "-v", "-z").split(b"\0")
    require(all(e[:1] == b"H" for e in entries if e),
            "unsupported index flags or unmerged entries")
    require(not git(root, "ls-files", "--stage", "-z").startswith(b"160000 "),
            "submodules require separate identity review")
    require(not any(e.startswith(b"160000 ") for e in
                    git(root, "ls-files", "--stage", "-z").split(b"\0")),
            "submodules require separate identity review")
    args = ["ls-files", "-z"]
    ignored = ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"]
    if scope:
        args += ["--", scope]
        ignored += ["--", scope]
    require(not git(root, *ignored), "ignored inputs exist; use a fresh evaluation checkout")
    paths = [p.decode("utf-8") for p in git(root, *args).split(b"\0") if p]
    require(paths, "no tracked inputs in evaluation scope")
    h = hashlib.sha256()
    for name in sorted(paths):
        path = root / name
        require(not path.is_symlink() and path.is_file() and
                path.resolve().is_relative_to(root), "unsupported tracked input: " + name)
        h.update(json.dumps([name, sha(path)], ensure_ascii=False).encode("utf-8") + b"\n")
    require(git(root, "rev-parse", "HEAD").decode().strip() == head and
            not git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all"),
            "checkout changed during capture")
    return {"commit": head, "tracked_files": len(paths), "content_sha256": h.hexdigest(),
            "scope": scope or "."}


def nonempty(v):
    return isinstance(v, str) and bool(v.strip())


def normalize_usage(data, evidence_root):
    """Validate evaluator-normalized per-call records; completeness is externally reviewed."""
    require(isinstance(data, dict), "usage record must be an object")
    require(data.get("schema_version") == 1, "unsupported usage schema")
    require(type(data.get("complete")) is bool, "explicit completeness flag required")
    require(nonempty(data.get("review_ref")), "independent usage review reference required")
    expected = data.get("expected_call_ids")
    require(isinstance(expected, list) and all(nonempty(x) for x in expected),
            "expected call IDs required")
    require(len(set(expected)) == len(expected), "duplicate expected call ID")
    rows = data.get("events")
    require(isinstance(rows, list), "events array required")
    root = Path(evidence_root).resolve(strict=True)
    seen = set()
    subtotal = 0
    evidence_hashes = {}
    for event in rows:
        require(isinstance(event, dict), "invalid usage event")
        key = event.get("call_id")
        require(nonempty(key) and key not in seen and key in expected,
                "duplicate or unexpected usage call")
        seen.add(key)
        require(nonempty(event.get("session_id")), "missing session ID")
        for field in ("input_tokens", "output_tokens"):
            require(type(event.get(field)) is int and event[field] >= 0,
                    "actual nonnegative token counts required")
        require(nonempty(event.get("raw_ref")), "raw usage evidence required")
        ref = Path(event["raw_ref"])
        require(not ref.is_absolute() and not ref.drive and ".." not in ref.parts,
                "raw usage reference must stay in evidence root")
        raw = root / ref
        require(raw.is_file() and not raw.is_symlink() and raw.resolve().is_relative_to(root),
                "raw usage evidence missing or unsafe")
        if raw not in evidence_hashes:
            evidence_hashes[raw] = sha(raw)
        require(event.get("raw_sha256") == evidence_hashes[raw], "raw usage evidence hash mismatch")
        subtotal += event["input_tokens"] + event["output_tokens"]
    missing = sorted(set(expected) - seen)
    measured = data["complete"] and bool(expected) and not missing
    return {"status": "RECORDED_REQUIRES_REVIEW" if measured else "INCOMPLETE",
            "tokens": subtotal if measured else None, "recorded_subtotal": subtotal,
            "observed_calls": len(seen), "expected_calls": len(expected),
            "missing_call_ids": missing, "review_ref": data["review_ref"],
            "release_authorized": False}


def capture(args):
    skill = Path(args.skill_root).resolve()
    project = Path(args.project_root).resolve()
    require(not (skill == project or skill.is_relative_to(project) or project.is_relative_to(skill)),
            "skill and evaluation project must use separate checkouts")
    require(args.replicate > 0, "replicate must be positive")
    for value in (args.host, args.host_version, args.model, args.environment, args.case_id):
        require(nonempty(value), "frozen host/model/environment/case fields required")
    task = Path(args.task).resolve(strict=True)
    return {"schema_version": 1, "status": "CAPTURED_NOT_RUN", "arm": args.arm,
            "skill": checkout_identity(skill, OLD if args.arm == "old" else args.skill_commit, SKILL),
            "project": checkout_identity(project, args.project_commit),
            "host": args.host, "host_version": args.host_version, "model": args.model,
            "environment": args.environment, "case_id": args.case_id,
            "replicate": args.replicate, "task_sha256": sha(task), "tokens": None,
            "release_authorized": False}



def verify_install(source_root, install_root, manifest):
    """Compare every installed Skill file with the captured, clean Git checkout."""
    source = Path(source_root).resolve(strict=True)
    require(isinstance(manifest, dict), "capture manifest must be a JSON object")
    identity = manifest.get("skill")
    require(manifest.get("schema_version") == 1 and isinstance(identity, dict),
            "valid capture manifest with skill identity required")
    frozen = checkout_identity(source, identity.get("commit", ""), SKILL)
    require(frozen["content_sha256"] == identity.get("content_sha256")
            and frozen["tracked_files"] == identity.get("tracked_files"),
            "source checkout does not match capture manifest")
    prefix = SKILL + "/"
    names = [p.decode("utf-8") for p in git(source, "ls-files", "-z", "--", SKILL).split(b"\0") if p]
    expected = {name[len(prefix):] for name in names if name.startswith(prefix)}
    require(expected and len(expected) == len(names), "captured Skill file list is empty or invalid")

    raw_install = Path(install_root)
    require(not raw_install.is_symlink(), "installed Skill root must not be a symlink")
    installed = raw_install.resolve(strict=True)
    require(installed.is_dir(), "installed Skill root must be a directory")
    actual = set()
    for path in installed.rglob("*"):
        require(not path.is_symlink(), "installed Skill contains a symlink: " + str(path))
        if path.is_dir():
            continue
        require(path.is_file(), "installed Skill contains a non-regular file: " + str(path))
        actual.add(path.relative_to(installed).as_posix())
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    require(not missing and not extra,
            "installed Skill file set differs; missing=" + repr(missing[:10])
            + "; extra=" + repr(extra[:10]))
    mismatched = [name for name in sorted(expected)
                  if sha(source / prefix / name) != sha(installed / name)]
    require(not mismatched, "installed Skill bytes differ: " + repr(mismatched[:10]))
    return {"schema_version": 1, "status": "MATCHED_NOT_HOST_LOAD_PROVEN",
            "host": manifest.get("host"), "host_version": manifest.get("host_version"),
            "source_commit": frozen["commit"], "files": len(expected),
            "content_sha256": frozen["content_sha256"], "installed_path": str(installed),
            "host_load_proven": False, "release_authorized": False}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("capture")
    for key in ("skill-root", "project-root", "project-commit", "host", "host-version",
                "model", "environment", "case-id", "task"):
        cap.add_argument("--" + key, required=True)
    cap.add_argument("--arm", choices=["old", "new"], required=True)
    cap.add_argument("--skill-commit")
    cap.add_argument("--replicate", type=int, required=True)
    cap.add_argument("--output", type=Path, required=True)
    use = sub.add_parser("usage")
    use.add_argument("input", type=Path)
    use.add_argument("--evidence-root", type=Path, required=True)
    use.add_argument("--output", type=Path, required=True)
    installed = sub.add_parser("verify-install")
    installed.add_argument("--source-root", type=Path, required=True)
    installed.add_argument("--install-root", type=Path, required=True)
    installed.add_argument("--manifest", type=Path, required=True)
    installed.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        if args.command == "capture":
            require(args.arm != "new" or args.skill_commit != OLD,
                    "candidate must differ from the old commit")
            result = capture(args)
        elif args.command == "usage":
            result = normalize_usage(json.loads(args.input.read_text(encoding="utf-8")),
                                     args.evidence_root)
        else:
            manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
            result = verify_install(args.source_root, args.install_root, manifest)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
        p.exit(2, "evaluation command blocked: " + str(e) + "\n")


if __name__ == "__main__":
    main()
