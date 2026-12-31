"""Build an installable ZIP from the skill alone. Run from the repository root."""
import hashlib
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    name = "speckit-ext-rules"
    root = Path("skills") / name
    entry = (root / "SKILL.md").read_text(encoding="utf-8")
    version = re.search(r"^# 业务规则库 · (\d+\.\d+\.\d+)$", entry, re.MULTILINE)
    if not version or f"\nname: {name}\n" not in entry:
        raise SystemExit("Invalid skill entry or version")
    tag = f"{name}-v{version[1]}"
    names = {"SKILL.md", "LICENSE", "agents/openai.yaml", "assets/icon.svg",
             "references/protocol.md", "references/review.md", "references/tracing.md",
             "scripts/inventory.py", "scripts/project_link.py", "scripts/review.py", "scripts/rules.py",
             "tests/test_review.py"}
    paths = list(root.rglob("*"))
    if root.is_symlink() or any(p.is_symlink() for p in paths):
        raise SystemExit("Refusing symlinks")
    if {p.relative_to(root).as_posix() for p in paths if p.is_file()} != names:
        raise SystemExit("Unexpected package contents")
    files = {p: (root / p).read_bytes() for p in sorted(names)}
    manifest = {"name": name, "version": version[1], "source_commit": os.environ["GITHUB_SHA"],
                "files": [{"path": p, "sha256": sha(data)} for p, data in files.items()]}
    files["BUILD-MANIFEST.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    output = Path("dist") / (tag + ".zip")
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w") as archive:
        for p, data in files.items():
            info = ZipInfo(f"{name}/{p}", date_time=(2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with ZipFile(output) as archive:
        if archive.testzip() or any(archive.read(f"{name}/{p}") != data for p, data in files.items()):
            raise SystemExit("ZIP verification failed")
    print(sha(output.read_bytes()), output)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as env:
            print(f"tag={tag}", file=env)


if __name__ == "__main__":
    main()
