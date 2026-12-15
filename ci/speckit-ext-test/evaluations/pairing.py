#!/usr/bin/env python3
"""Validate that old/new benchmark captures form a genuinely matched pair.

This tool checks recorded identities only. It does not prove that a host loaded
the recorded Skill, that sessions were isolated, or that evidence is authentic.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

OLD = "ad7790e5978661207e2986b7c0093c4012bac589"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical_sha(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def read_capture(path, expected_arm):
    path = Path(path).resolve(strict=True)
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict), "capture manifest must be an object")
    require(data.get("schema_version") == 1, "unsupported capture schema")
    require(data.get("status") == "CAPTURED_NOT_RUN",
            "capture must be a frozen pre-run manifest")
    require(data.get("arm") == expected_arm, f"expected {expected_arm} arm")
    skill = data.get("skill")
    project = data.get("project")
    require(isinstance(skill, dict) and isinstance(project, dict),
            "skill and project identities are required")
    skill_commit = skill.get("commit")
    project_commit = project.get("commit")
    require(isinstance(skill_commit, str) and HEX40.fullmatch(skill_commit),
            "invalid Skill commit")
    require(isinstance(project_commit, str) and HEX40.fullmatch(project_commit),
            "invalid project commit")
    require(isinstance(skill.get("content_sha256"), str)
            and HEX64.fullmatch(skill["content_sha256"]),
            "invalid Skill content digest")
    require(isinstance(project.get("content_sha256"), str)
            and HEX64.fullmatch(project["content_sha256"]),
            "invalid project content digest")
    require(type(skill.get("tracked_files")) is int and skill["tracked_files"] > 0,
            "invalid Skill tracked-file count")
    require(type(project.get("tracked_files")) is int and project["tracked_files"] > 0,
            "invalid project tracked-file count")
    require(isinstance(skill.get("scope"), str) and skill["scope"],
            "missing Skill capture scope")
    require(isinstance(project.get("scope"), str) and project["scope"],
            "missing project capture scope")
    if expected_arm == "old":
        require(skill_commit == OLD, "old arm is not the pinned baseline commit")
    else:
        require(skill_commit != OLD, "new arm must differ from old baseline")
    for field in ("host", "host_version", "model", "environment", "case_id"):
        require(isinstance(data.get(field), str) and data[field].strip(),
                f"missing {field}")
    require(type(data.get("replicate")) is int and data["replicate"] > 0,
            "replicate must be a positive integer")
    task_digest = data.get("task_sha256")
    require(isinstance(task_digest, str) and HEX64.fullmatch(task_digest),
            "invalid task digest")
    return data, path


def validate_pair(old_path, new_path):
    old, old_file = read_capture(old_path, "old")
    new, new_file = read_capture(new_path, "new")
    fields = ("host", "host_version", "model", "environment",
              "case_id", "replicate", "task_sha256")
    mismatches = [field for field in fields if old[field] != new[field]]
    if old["skill"]["scope"] != new["skill"]["scope"]:
        mismatches.append("skill.scope")
    for field in ("commit", "content_sha256", "tracked_files", "scope"):
        if old["project"][field] != new["project"][field]:
            mismatches.append("project." + field)
    require(not mismatches,
            "old/new captures are not matched: " + ", ".join(mismatches))
    require(old_file != new_file, "old/new manifests must be separate files")
    context = {
        "host": old["host"], "host_version": old["host_version"],
        "model": old["model"], "environment": old["environment"],
        "case_id": old["case_id"], "replicate": old["replicate"],
        "project_commit": old["project"]["commit"],
        "project_content_sha256": old["project"]["content_sha256"],
        "task_sha256": old["task_sha256"],
    }
    return {
        "schema_version": 1,
        "status": "MATCHED_CAPTURE_ONLY",
        "pair_id": canonical_sha({
            "context": context,
            "old_skill": {"commit": old["skill"]["commit"], "content_sha256": old["skill"]["content_sha256"]},
            "new_skill": {"commit": new["skill"]["commit"], "content_sha256": new["skill"]["content_sha256"]},
        }),
        "context": context,
        "old": {
            "skill_commit": old["skill"]["commit"],
            "skill_content_sha256": old["skill"]["content_sha256"],
            "manifest_sha256": canonical_sha(old),
        },
        "new": {
            "skill_commit": new["skill"]["commit"],
            "skill_content_sha256": new["skill"]["content_sha256"],
            "manifest_sha256": canonical_sha(new),
        },
        "limitations": [
            "Capture matching does not prove the host loaded these Skill bytes.",
            "Capture matching does not prove session, memory, cache, or tool isolation.",
            "Capture matching does not authenticate task, project, or usage evidence.",
            "This record is not an Agent execution result or release authorization."
        ],
        "release_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", required=True, type=Path)
    parser.add_argument("--new", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = validate_pair(args.old, args.new)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.exit(2, "pair blocked: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
