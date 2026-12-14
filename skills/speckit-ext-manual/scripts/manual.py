#!/usr/bin/env python3
"""Deterministic manual source manager; semantic verification is performed by an Agent."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from urllib.parse import unquote
from datetime import datetime, timezone

ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\s]+)(?:\s+[^)]*)?\)")
SECRET = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:\b(?:password|api[_-]?key|access[_-]?token)\s*[:=]\s*['\"]?[^\s'\"<>]{8,})")
DEFAULT = {"root": "docs/manuals", "dist": "docs/manuals/dist", "language": "zh-CN",
           "formats": ["md"], "auto": False, "post_test_auto": False, "post_test_targets": {}, "excluded_specs": [],
           "require_human_review": False, "reference_doc": None,
           "pdf_engine": None, "viewport": {"width": 1440, "height": 900},
           "runtime": {"base_url": None, "accounts": {}}, "mask_selectors": [],
           "required_sections": [], "blocked_hosts": [], "required_review_checks": [],
           "include_modules": [], "exclude_modules": [], "include_roles": [], "exclude_roles": [],
           "include_specs": [], "include_languages": [], "exclude_languages": [],
           "require_test_binding": False, "require_operation_review": True,
           "template_profile": None, "template_profiles": {},
           "sensitive_patterns": {}, "mask_text_patterns": [], "export_languages": []}
FIELDS = ("module", "title", "role", "lang", "specs", "routes", "version", "release", "code_ref")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def stamp():
    return datetime.now(timezone.utc).isoformat()

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def safe(base, value):
    base = base.resolve()
    rel = Path(value)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("unsafe path: " + str(value))
    p = base / rel
    for q in [p, *p.parents]:
        if q == base:
            break
        if q.is_symlink():
            raise ValueError("symlink is not allowed: " + str(value))
    p = p.resolve()
    if not p.is_relative_to(base):
        raise ValueError("path escapes root")
    return p

def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".manual-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def jbytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

def git(project, *args):
    p = subprocess.run(["git", "-C", str(project), *args], capture_output=True, check=True)
    return p.stdout

def inventory(cfg):
    """Probe actual executable availability, not only PATH presence."""
    formats = cfg.get("formats", ["md"])
    specs = [
        ("git", ["git", "--version"], True),
        ("python", [sys.executable, "--version"], True),
        ("node", ["node", "--version"], False),
        ("npx", ["npx", "--version"], False),
        ("pandoc", ["pandoc", "--version"], any(f != "md" for f in formats)),
        ("pdftotext", ["pdftotext", "-v"], False),
        ("mkdocs", ["mkdocs", "--version"], False),
        ("playwright", [sys.executable, "-m", "playwright", "--version"], True),
    ]
    engine = cfg.get("pdf_engine")
    if engine in ("xelatex", "lualatex", "pdflatex"):
        specs.append((engine, [engine, "--version"], "pdf" in formats))
    result = {}
    for name, command, required in specs:
        item = {"required": required, "status": "MISSING", "version": None}
        if name == "playwright":
            try:
                importlib.metadata.version("playwright")
            except importlib.metadata.PackageNotFoundError:
                result[name] = item
                continue
        if shutil.which(command[0]):
            try:
                proc = subprocess.run(command, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace", timeout=10)
                output = (proc.stdout or proc.stderr).strip().splitlines()
                item.update(status="INSTALLED" if proc.returncode == 0 else "UNUSABLE",
                            version=output[0][:300] if output and proc.returncode == 0 else None)
            except (OSError, subprocess.TimeoutExpired):
                item["status"] = "UNUSABLE"
        result[name] = item
    # Probe Chromium separately: the Playwright package alone is insufficient.
    browser = {"required": True, "status": "MISSING", "version": None}
    if result["playwright"]["status"] == "INSTALLED":
        probe = ("from playwright.sync_api import sync_playwright\n"
                 "with sync_playwright() as p:\n"
                 " b=p.chromium.launch(headless=True); print(b.version); b.close()\n")
        try:
            proc = subprocess.run([sys.executable, "-c", probe], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=20)
            browser.update(status="INSTALLED" if proc.returncode == 0 else "UNUSABLE",
                           version=proc.stdout.strip()[:300] if proc.returncode == 0 else None)
        except (OSError, subprocess.TimeoutExpired):
            browser["status"] = "UNUSABLE"
    result["chromium"] = browser
    if "pdf" in formats and not engine:
        result["pdf_engine"] = {"required": True, "status": "MISSING", "version": None}
    return result

# ATX headings outside fenced code; stable explicit anchors avoid collisions
# between identically named sections in different chapters.
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
FENCE = re.compile(r"^\s{0,3}(\x60{3,}|~{3,})")
EXPLICIT = re.compile(r"\s+\{#([A-Za-z][A-Za-z0-9_-]*)\}$")
MD_LINK = re.compile(r"(!?\[[^\]\n]*\]\()([^) \t\n]+)([^)\n]*\))")

HUMAN_START = re.compile(r"^<!-- manual:human ([a-z0-9][a-z0-9-]{0,79}) -->\s*$")
HUMAN_END = re.compile(r"^<!-- /manual:human ([a-z0-9][a-z0-9-]{0,79}) -->\s*$")

def human_blocks(content):
    """Explicit protected Markdown ranges, including marker lines and original bytes."""
    blocks = {}
    active = None
    lines = content.splitlines(keepends=True)
    for i, line in enumerate(lines):
        start, end = HUMAN_START.fullmatch(line.rstrip("\r\n")), HUMAN_END.fullmatch(line.rstrip("\r\n"))
        if start:
            ident = start.group(1)
            if active or ident in blocks:
                raise ValueError("nested or duplicate protected human block")
            active = (ident, i)
        elif end:
            if not active or end.group(1) != active[0]:
                raise ValueError("unmatched protected human block")
            ident, begin = active
            blocks[ident] = "".join(lines[begin:i+1])
            active = None
    if active:
        raise ValueError("unterminated protected human block")
    return blocks

def heading_rows(content):
    fence = None
    used = set()
    for index, line in enumerate(content.splitlines()):
        match = FENCE.match(line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
            continue
        if fence:
            continue
        match = HEADING.match(line)
        if not match:
            continue
        level, title = len(match.group(1)), match.group(2)
        explicit = EXPLICIT.search(title)
        if explicit:
            title = title[:explicit.start()]
            key = explicit.group(1)
            if key in used:
                raise ValueError("duplicate explicit heading anchor")
        else:
            key = re.sub(r"[^\w\- ]", "", title.lower(), flags=re.UNICODE).replace(" ", "-")
            key = key.strip("-_") or "section"
            base, n = key, 1
            while key in used:
                key = base + "-" + str(n)
                n += 1
        used.add(key)
        yield index, level, title, key

def combined_source(selected, sources, markdown_anchors=True):
    """Build one ordered, numbered manual with chapter-scoped links."""
    anchors = {}
    all_rows = {}
    for ident, content in sources.items():
        rows = list(heading_rows(content))
        if not rows or rows[0][1] != 1:
            raise ValueError("missing chapter heading: " + ident)
        all_rows[ident] = rows
        anchors[ident] = {key: "chapter-" + ident + "-h" + str(i)
                          for i, (_, _, _, key) in enumerate(rows, 1)}
    toc, chunks = [], []
    for number, (ident, entry) in enumerate(selected.items(), 1):
        content = sources[ident]
        rows = {i: (level, title, key) for i, level, title, key in all_rows[ident]}
        toc.append(str(number) + ". [" + entry["title"].replace("[", "").replace("]", "") +
                   "](#chapter-" + ident + ")")
        lines = []
        fence = None
        for i, line in enumerate(content.splitlines()):
            match = FENCE.match(line)
            if match:
                marker = match.group(1)
                if fence is None:
                    fence = marker
                elif marker[0] == fence[0] and len(marker) >= len(fence):
                    fence = None
                lines.append(line)
                continue
            if fence:
                lines.append(line)
                continue
            if i in rows:
                level, title, key = rows[i]
                anchor = anchors[ident][key]
                first = i == all_rows[ident][0][0]
                if first:
                    anchor = "chapter-" + ident
                    anchors[ident][key] = anchor
                # Pandoc needs blank lines around ATX headings; otherwise a heading
                # adjacent to a paragraph may become literal paragraph text.
                if lines and lines[-1].strip():
                    lines.append("")
                if markdown_anchors:
                    lines.append('<a id="' + anchor + '"></a>')
                    lines.append("")
                    lines.append("#" * level + " " + (str(number) + ". " if first else "") + title)
                else:
                    lines.append("#" * level + " " + title + " {#" + anchor + "}")
                lines.append("")
                continue
            def rewrite(m):
                target = m.group(2)
                if target.startswith("#"):
                    chapter, fragment = ident, target[1:]
                elif target.startswith("chapters/"):
                    path, _, fragment = target.partition("#")
                    chapter = Path(path).stem
                else:
                    return m.group(0)
                if chapter not in anchors:
                    raise ValueError("cross-chapter reference outside selection")
                anchor = "chapter-" + chapter
                if fragment:
                    fragment = unquote(fragment)
                    first_key = all_rows[chapter][0][3]
                    if fragment == first_key:
                        anchor = "chapter-" + chapter
                    elif fragment in anchors[chapter]:
                        anchor = anchors[chapter][fragment]
                    else:
                        raise ValueError("unknown chapter anchor: " + chapter)
                return m.group(1) + "#" + anchor + m.group(3)
            lines.append(MD_LINK.sub(rewrite, line))
        chunks.append("\n".join(lines))
    return ("## 目录 / Contents\n\n" + "\n".join(toc) + "\n\n" if markdown_anchors else "") + "\n\n".join(chunks) + "\n"

class Manual:
    def __init__(self, project):
        self.project = Path(project).resolve()
        self.meta = safe(self.project, ".specify/manual")
        self.cfg_path = safe(self.meta, "config.json")
        self.cfg = json.loads(json.dumps(DEFAULT))
        global_cfg = Path.home() / ".config" / "speckit-ext-manual" / "config.json"
        if global_cfg.is_file():
            self.cfg.update(read_json(global_cfg))
        if self.cfg_path.is_file():
            self.cfg.update(read_json(self.cfg_path))
        self.root = safe(self.project, self.cfg["root"])
        self.dist = safe(self.project, self.cfg["dist"])
        if self.root == self.project or self.dist == self.project or self.root == self.dist:
            raise ValueError("manual and delivery roots must be distinct project subdirectories")
        if self.dist in self.root.parents or self.dist == self.meta or self.meta in self.dist.parents or self.root == self.meta or self.meta in self.root.parents or self.root in self.meta.parents or self.dist in self.meta.parents:
            raise ValueError("overlapping source, internal and delivery roots")
        if self.dist == safe(self.root,"registry.json"):
            raise ValueError("delivery cannot overlap registry")
        if any(self.dist == safe(self.root, x) or safe(self.root, x) in self.dist.parents for x in ('chapters', 'assets', 'templates')):
            raise ValueError('delivery cannot overlap source folders')
        self.reg = safe(self.root, "registry.json")

    def init(self):
        tools = inventory(self.cfg)
        print(json.dumps({"tool_inventory": tools}, ensure_ascii=False), flush=True)
        if not self.cfg_path.exists():
            atomic(self.cfg_path, jbytes(self.cfg))
        if not self.reg.exists():
            atomic(self.reg, jbytes({"schema": 1, "chapters": {}, "history": []}))
        for directory in ["chapters", "assets", "templates"]:
            safe(self.root, directory).mkdir(parents=True, exist_ok=True)
        safe(self.meta, "evidence").mkdir(parents=True, exist_ok=True)
        template = safe(self.root, "templates/chapter.md")
        if not template.exists():
            atomic(template, "# 功能名称\n\n## 功能介绍\n\n## 前置条件\n\n## 操作步骤\n\n## 字段与规则\n\n## 操作结果\n\n## 常见问题与注意事项\n".encode("utf-8"))
        return {"status": "INITIALIZED", "root": str(self.root), "config": str(self.cfg_path),
                "tools": tools}

    def registry(self):
        obj = read_json(self.reg)
        if obj.get("schema") != 1 or not isinstance(obj.get("chapters"), dict):
            raise ValueError("invalid registry")
        for ident, entry in obj["chapters"].items():
            if not ID.fullmatch(ident) or entry.get("source") != "chapters/" + ident + ".md":
                raise ValueError("invalid chapter registry entry: " + ident)
        return obj

    def snapshot(self):
        # Track current contents, including unstaged and untracked non-ignored files.
        # Exclude generated manual source, delivery and test/manual evidence.
        raw = git(self.project, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        exclude = [self.root, self.dist, self.meta, safe(self.project, ".specify/verification/runs")]
        digest = hashlib.sha256()
        for name in sorted(set(os.fsdecode(x) for x in raw.split(b"\0") if x)):
            path = self.project / name
            if any(path == e or e in path.parents for e in exclude):
                continue
            digest.update(os.fsencode(name) + b"\0")
            if path.is_symlink():
                digest.update(os.fsencode(os.readlink(path)))
            elif path.is_file():
                with path.open("rb") as f:
                    for chunk in iter(lambda: f.read(1048576), b""):
                        digest.update(chunk)
            else:
                digest.update(b"MISSING_OR_NONFILE")
            digest.update(b"\0")
        return digest.hexdigest()

    def in_scope(self, entry):
        """Project scope policy applies to both generation and delivery."""
        for field, suffix in (("module", "modules"), ("role", "roles"), ("lang", "languages")):
            included = self.cfg.get("include_" + suffix, [])
            excluded = self.cfg.get("exclude_" + suffix, [])
            if (included and entry.get(field) not in included) or entry.get(field) in excluded:
                return False
        specs = set(entry.get("specs", []))
        included = set(self.cfg.get("include_specs", []))
        excluded = set(self.cfg.get("excluded_specs", []))
        return (not included or bool(specs & included)) and not bool(specs & excluded)

    def select(self, ids=None, module=None, role=None, lang=None, apply_scope=False, spec=None):
        entries = self.registry()["chapters"]
        ids = ids or []
        if set(ids) - set(entries):
            raise ValueError("unknown chapter ID")
        result = {k: v for k, v in entries.items() if
                  (not ids or k in ids) and (not module or v["module"] == module)
                  and (not role or v["role"] == role) and (not lang or v["lang"] == lang)
                  and (not spec or spec in v.get("specs", []))}
        if apply_scope:
            result = {k: v for k, v in result.items() if self.in_scope(v)}
            if ids and set(ids) - set(result):
                raise ValueError("explicit chapter selection outside requested or configured scope")
        return result

    def apply(self, plan, assets=None):
        original_registry_sha = sha(self.reg.read_bytes())
        reg = self.registry()
        changes = plan.get("changes")
        if not isinstance(changes, list) or not changes:
            raise ValueError("empty change plan")
        writes = {}
        # Only content-addressed, reviewed images may join the chapter transaction.
        asset_writes = {}
        for rel, data in (assets or {}).items():
            from manual_assets import reviewed_asset_name
            if not isinstance(data, bytes) or rel != reviewed_asset_name(data, Path(rel).suffix):
                raise ValueError("invalid content-addressed asset")
            target = safe(self.root, rel)
            if target.exists():
                if not target.is_file() or target.read_bytes() != data:
                    raise ValueError("asset collision")
            else:
                asset_writes[target] = data
        writes.update(asset_writes)
        seen = set()
        unchanged = []
        for change in changes:
            ident, action = change["id"], change["action"]
            if not ID.fullmatch(ident) or ident in seen:
                raise ValueError("invalid or duplicate chapter ID")
            seen.add(ident)
            prior = reg["chapters"].get(ident)
            if prior is not None and not self.in_scope(prior):
                raise ValueError("existing chapter outside configured scope: " + ident)
            path = safe(self.root, "chapters/" + ident + ".md")
            before = path.read_bytes() if path.is_file() else None
            if action == "add":
                if prior or path.exists():
                    raise ValueError("chapter already exists: " + ident)
            elif action in ("update", "remove"):
                if not prior or before is None:
                    raise ValueError("chapter not found: " + ident)
                if change.get("expected_sha256") != sha(before):
                    raise ValueError("unexpected source hash: " + ident)
                if sha(before) != prior.get("sha256") and change.get("human_edit_reviewed") is not True:
                    raise ValueError("human edit requires explicit review: " + ident)
                protected = human_blocks(before.decode("utf-8"))
                if action == "remove" and protected and change.get("protected_removal_approved") is not True:
                    raise ValueError("protected human content removal requires separate approval: " + ident)
            else:
                raise ValueError("unknown action")
            if action == "remove":
                if change.get("approved_removal") is not True or not change.get("reason"):
                    raise ValueError("removal requires reviewed reason")
                del reg["chapters"][ident]
                writes[path] = None
            else:
                entry = dict(change["entry"])
                if any(not entry.get(k) for k in FIELDS if k not in ("specs", "routes")) or any(not isinstance(entry.get(k), list) for k in ("specs", "routes")):
                    raise ValueError("incomplete entry: " + ident)
                if not self.in_scope(entry):
                    raise ValueError("proposed chapter outside configured scope: " + ident)
                content = change["markdown"].encode("utf-8")
                proposed_blocks = human_blocks(content.decode("utf-8"))
                if action == "update" and any(proposed_blocks.get(k) != v for k,v in protected.items()):
                    raise ValueError("protected human content must be preserved verbatim: " + ident)
                if not content.strip() or SECRET.search(content.decode("utf-8")):
                    raise ValueError("empty or potentially sensitive source: " + ident)
                entry.update({"source": "chapters/" + ident + ".md", "sha256": sha(content)})
                if action == "update" and before == content and prior == entry:
                    unchanged.append(ident)
                    continue
                reg["chapters"][ident] = entry
                writes[path] = content
            reg["history"].append({"id": ident, "action": action, "at": stamp(), "reason": change.get("reason", ""), "before": sha(before) if before is not None else None, "after": sha(writes[path]) if writes[path] is not None else None})
        if not writes:
            return {"status": "NO_CHANGES", "changes": [], "unchanged": unchanged}
        writes[self.reg] = jbytes(reg)
        # A project-local lock prevents simultaneous helper writes. It does not lock human editors.
        lock = safe(self.meta, "apply.lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise ValueError("another apply may be running; inspect lock before recovery")
        os.close(fd)
        try:
            old = {p: p.read_bytes() if p.is_file() else None for p in writes}
            # Recheck preconditions while locked; registry edits by another process must be detected.
            for change in changes:
                if change["id"] in unchanged:
                    continue
                p = safe(self.root, "chapters/" + change["id"] + ".md")
                expected = change.get("expected_sha256")
                if change["action"] == "add" and old[p] is not None:
                    raise ValueError("concurrent add")
                if change["action"] != "add" and (old[p] is None or sha(old[p]) != expected):
                    raise ValueError("concurrent source change")
            if sha(self.reg.read_bytes()) != original_registry_sha:
                raise ValueError("registry changed during apply")
            if any(old[p] is not None for p in asset_writes):
                raise ValueError("concurrent asset creation; retry reviewed transaction")
            try:
                for p, content in writes.items():
                    if content is None:
                        p.unlink()
                    else:
                        atomic(p, content)
            except Exception:
                for p, content in old.items():
                    if content is None:
                        p.unlink(missing_ok=True)
                    else:
                        atomic(p, content)
                raise
        finally:
            lock.unlink(missing_ok=True)
        return {"status": "APPLIED", "changes": sorted(seen - set(unchanged)), "unchanged": unchanged}

    def inspect(self, selected):
        issues = []
        if not selected:
            issues.append({"id": "*", "issue": "no chapters selected"})
        referenced = set()
        for ident, entry in selected.items():
            path = safe(self.root, entry["source"])
            if not path.is_file():
                issues.append({"id": ident, "issue": "missing source"})
                continue
            data = path.read_bytes()
            if sha(data) != entry["sha256"]:
                issues.append({"id": ident, "issue": "source hash differs from registry"})
            content = data.decode("utf-8")
            from quality import privacy_issues, unsupported_markdown
            for finding in unsupported_markdown(content):
                issues.append({"id":ident,"issue":finding})
            from manual_assets import image_targets, asset_name
            for finding in privacy_issues(content,self.cfg.get("sensitive_patterns",{})):
                issues.append({"id":ident,"issue":finding})
            for target in image_targets(content):
                try:
                    if not target.startswith("assets/"):
                        raise ValueError("image must be local")
                    path=safe(self.root,target)
                    asset_name(path.read_bytes(),path.suffix)
                except (OSError,ValueError):
                    issues.append({"id":ident,"issue":"invalid or missing local image"})
            if not re.search(r"(?m)^#\s+\S", content):
                issues.append({"id": ident, "issue": "missing chapter title"})
            if re.search(r'<\s*(?:script|iframe|img|object|embed)\b', content, re.I):
                issues.append({'id': ident, 'issue': 'raw active content or unmanaged image'})
            if SECRET.search(content) or re.search(
                    r"(?i)(?:\bBearer\s+[A-Za-z0-9_.-]{16,}|https?://[^/\s:@]+:[^/\s@]+@|"
                    r"\b(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{16,})", content):
                issues.append({"id": ident, "issue": "possible credential; inspect manually"})
            try:
                human_blocks(content)
            except ValueError:
                issues.append({"id": ident, "issue": "invalid protected human content markers"})
            try:
                headings = list(heading_rows(content))
                titles = {h[2].strip().casefold() for h in headings}
                for required in self.cfg.get("required_sections", []):
                    if required.casefold() not in titles:
                        issues.append({"id": ident, "issue": "missing required section: " + required})
            except ValueError:
                issues.append({"id": ident, "issue": "invalid heading anchors"})
            from urllib.parse import urlsplit
            import ipaddress
            for url in re.findall(r"https?://[^\s<>()\]]+", content):
                try:
                    host = (urlsplit(url).hostname or "").lower().rstrip(".")
                    try:
                        addr = ipaddress.ip_address(host)
                        private = not addr.is_global
                    except ValueError:
                        private = host == "localhost" or host.endswith((".local", ".internal", ".localhost"))
                    blocked = any(host == h.lower() or host.endswith("." + h.lower())
                                  for h in self.cfg.get("blocked_hosts", []))
                    if private or blocked:
                        issues.append({"id": ident, "issue": "internal or disallowed URL"})
                except ValueError:
                    issues.append({"id": ident, "issue": "invalid URL"})
            if re.search(r'!\[[^\]]*\]\((?:https?://|//)', content, re.I):
                issues.append({'id': ident, 'issue': 'remote images must be imported and reviewed locally'})
            for target in LINK.findall(content):
                if target.startswith("#"):
                    try:
                        if unquote(target[1:]) not in {h[3] for h in heading_rows(content)}:
                            raise ValueError("unknown local anchor")
                    except ValueError:
                        issues.append({"id": ident, "issue": "missing or invalid local anchor"})
                    continue
                if target.startswith(("https://", "http://", "mailto:")):
                    continue
                # Source uses root-relative asset references, not arbitrary filesystem paths.
                raw = target.split("#", 1)[0]
                try:
                    asset = safe(self.root, raw)
                    if not asset.is_file():
                        raise ValueError("missing target")
                    if raw.startswith("assets/"):
                        referenced.add(raw)
                    elif raw.startswith("chapters/"):
                        if asset.stem not in selected:
                            raise ValueError("cross-chapter reference outside selection")
                        if "#" in target and unquote(target.split("#", 1)[1]) not in {
                                h[3] for h in heading_rows(asset.read_text(encoding="utf-8"))}:
                            raise ValueError("unknown cross-chapter anchor")
                    else:
                        raise ValueError("only assets/ and chapters/ links allowed")
                except ValueError:
                    issues.append({"id": ident, "issue": "missing or unsafe local reference", "target": raw})
        return issues, referenced

    def verify(self, selected, test_scope=None):
        issues, assets = self.inspect(selected)
        try:
            snapshot = self.snapshot()
        except (OSError, subprocess.CalledProcessError):
            snapshot = None
        for ident, entry in selected.items():
            if any(x["id"] in (ident,"*") for x in issues):
                continue
            evpath = safe(self.meta, "evidence/" + ident + ".json")
            if not evpath.is_file() or snapshot is None:
                issues.append({"id": ident, "issue": "missing evidence or Git snapshot"})
                continue
            try:
                ev = read_json(evpath)
                if not isinstance(ev, dict):
                    raise ValueError("invalid evidence")
            except (OSError, ValueError):
                issues.append({"id": ident, "issue": "invalid evidence file"})
                continue
            good = (ev.get("id") == ident and ev.get("status") == "PASS" and
                    ev.get("reviewed") is True and ev.get("source_sha256") == entry["sha256"] and
                    ev.get("snapshot") == snapshot and ev.get("code_ref") == entry["code_ref"])
            _, chapter_assets = self.inspect({ident: entry})
            # Source bytes alone do not protect screenshots or other linked assets.
            expected_assets = {name: sha(safe(self.root, name).read_bytes()) for name in chapter_assets}
            good = good and ev.get("asset_hashes") == expected_assets
            if self.cfg.get("require_human_review"):
                good = good and ev.get("human_approved") is True
            checks = ev.get("review_checks", {})
            good = good and isinstance(checks, dict) and all(
                checks.get(name) == "PASS" for name in self.cfg.get("required_review_checks", []))
            if self.cfg.get("require_test_binding") or test_scope or "test_binding" in ev:
                try:
                    from test_evidence import chapter_binding
                    bound = chapter_binding(self, ev)
                    if test_scope and (bound["run_id"], bound["target"]) != test_scope:
                        raise ValueError("chapter belongs to a different test scope")
                except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, subprocess.SubprocessError):
                    issues.append({"id": ident, "issue": "test binding missing, stale or invalid"})
            # External links need exact, reviewed, hash-bound evidence. The helper
            # never probes arbitrary URLs or trusts a status without an artifact.
            text = safe(self.root,entry["source"]).read_text(encoding="utf-8")
            urls={u for u in LINK.findall(text) if u.startswith(("https://","http://"))}
            link_review=ev.get("external_link_review",{})
            if urls:
                if not isinstance(link_review,dict) or set(link_review)!=urls:
                    good=False
                else:
                    for u,item in link_review.items():
                        try:
                            proof=safe(self.project,item["evidence_path"])
                            good=good and item.get("status")=="PASS" and proof.is_file() and sha(proof.read_bytes())==item["sha256"]
                        except (OSError,ValueError,KeyError,TypeError,AttributeError):
                            good=False
            evidence = ev.get("runtime_evidence")
            if not isinstance(evidence, list) or not evidence:
                good = False
            else:
                for item in evidence:
                    try:
                        f = safe(self.project, item["path"])
                        good = good and f.is_file() and sha(f.read_bytes()) == item["sha256"]
                    except (ValueError, OSError, KeyError, TypeError):
                        good = False
            if self.cfg.get("require_operation_review") or "operation_review" in ev:
                try:
                    from operation_review import check as review_operations
                    review_operations(self,entry,ev,snapshot)
                except (OSError,ValueError,KeyError,TypeError,AttributeError,ImportError,subprocess.SubprocessError):
                    issues.append({"id":ident,"issue":"operation mapping or semantic review missing, stale or invalid"})
            if not good:
                issues.append({"id": ident, "issue": "runtime evidence/review missing, stale or invalid"})
        return {"status": "BLOCKED" if issues else "EVIDENCE_PRESENT", "issues": issues, "snapshot": snapshot, "chapters": list(selected)}, assets

    def orphan_assets(self):
        entries = self.registry()["chapters"]
        # Unknown chapter sources may still reference assets; never quarantine until resolved.
        if any(p.is_file() and p.relative_to(self.root).as_posix() not in
               {v["source"] for v in entries.values()}
               for p in safe(self.root,"chapters").rglob("*.md")):
            raise ValueError("resolve unregistered chapter sources before pruning assets")
        issues, referenced = self.inspect(entries)
        if issues:
            raise ValueError("resolve structural issues before pruning assets")
        result = {}
        for path in safe(self.root, "assets").rglob("*"):
            if path.is_symlink():
                raise ValueError("symlink in asset directory")
            if path.is_file():
                rel = path.relative_to(self.root).as_posix()
                if rel not in referenced:
                    result[rel] = sha(path.read_bytes())
        return result

    def prune_assets(self, plan):
        """Quarantine only explicitly reviewed, unchanged, unreferenced assets."""
        approved = plan.get("assets")
        if plan.get("approved") is not True or not isinstance(approved, dict) or not approved:
            raise ValueError("asset pruning requires explicit reviewed path/hash list")
        lock = safe(self.meta, "apply.lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        moved = []
        stage = None
        try:
            candidates = self.orphan_assets()
            if any(candidates.get(name) != digest for name, digest in approved.items()):
                raise ValueError("asset is referenced, missing or changed since review")
            root = safe(self.meta, "quarantine")
            root.mkdir(parents=True, exist_ok=True)
            stage = Path(tempfile.mkdtemp(prefix="assets-", dir=root))
            atomic(stage / "manifest.json", jbytes({"assets": approved, "at": stamp()}))
            for name in approved:
                source = safe(self.root, name)
                dest = safe(stage, name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if sha(source.read_bytes()) != approved[name]:
                    raise ValueError("asset changed during quarantine")
                os.replace(source, dest)
                moved.append((source, dest))
            return {"status": "QUARANTINED", "assets": sorted(approved), "path": str(stage)}
        except Exception:
            for source, dest in reversed(moved):
                # Never overwrite a file created by a concurrent human editor.
                if not source.exists():
                    os.replace(dest, source)
            raise
        finally:
            lock.unlink(missing_ok=True)

    def revisions(self, selected):
        """Customer-facing revision list; exclude internal reasons and commit identifiers."""
        rows = ["## 版本信息 / Version information", "",
                "| 功能 / Feature | 版本 / Version | 发布版本 / Release |",
                "|---|---|---|"]
        def cell(value):
            return str(value).replace("|", "/").replace("\n", " ").replace("\r", " ")
        for ident, entry in selected.items():
            rows.append("| " + " | ".join(cell(entry[k]) for k in ("title", "version", "release")) + " |")
        history = [h for h in self.registry()["history"] if h.get("id") in selected]
        if history:
            rows += ["", "## 修订记录 / Revision history", "",
                     "| 日期 / Date | 功能 / Feature | 类型 / Change |",
                     "|---|---|---|"]
            for record in history:
                rows.append("| " + " | ".join(cell(v) for v in (
                    record["at"][:10], selected[record["id"]]["title"], record["action"])) + " |")
        return "\n".join(rows) + "\n\n"

    def report(self, selected, test_scope=None):
        """Persist an internal check report; never equate hash checks with semantic PASS."""
        result, _ = self.verify(selected, test_scope)
        rows = []
        for ident in selected:
            problems = [x["issue"] for x in result["issues"] if x["id"] in (ident, "*")]
            evpath = safe(self.meta, "evidence/" + ident + ".json")
            declared = None
            reviewed_operations = False
            if evpath.is_file():
                try:
                    ev=read_json(evpath)
                    declared=ev.get("status")
                    reviewed_operations=isinstance(ev.get("operation_review"),dict)
                except (ValueError,OSError,AttributeError):
                    pass
            status = ("PASS" if reviewed_operations else "BLOCKED") if not problems else (
                declared if declared in ("FAIL","PARTIAL","BLOCKED") else "BLOCKED")
            rows.append({"id":ident,"status":status,"issues":problems})
        statuses={row["status"] for row in rows}
        semantic_status=("FAIL" if "FAIL" in statuses else "BLOCKED" if "BLOCKED" in statuses or not rows
                         else "PARTIAL" if "PARTIAL" in statuses else "PASS")
        report = dict(result,at=stamp(),chapter_results=rows,semantic_status=semantic_status,
                      note="PASS reflects the reviewed operation mapping and bound evidence; final rendered delivery still requires review.")
        directory = safe(self.meta, "reports")
        directory.mkdir(parents=True, exist_ok=True)
        dest = Path(tempfile.mkdtemp(prefix="check-", dir=directory))
        atomic(dest / "report.json", jbytes(report))
        lines = ["# Manual quality check", "", "Evidence gate: " + report["status"], "Semantic review: " + report["semantic_status"], "",
                 report["note"], "", "| Chapter | Status | Issues |", "|---|---|---|"]
        for row in rows:
            lines.append("| " + row["id"] + " | " + row["status"] + " | " +
                         "; ".join(row["issues"]).replace("|", "/").replace("\n", " ") + " |")
        atomic(dest / "report.md", ("\n".join(lines) + "\n").encode("utf-8"))
        report["report_path"] = str(dest)
        return report

    def export(self, selected, fmt, package=False, test_scope=None):
        result, assets = self.verify(selected, test_scope)
        if result["status"] != "EVIDENCE_PRESENT":
            return result
        if fmt not in ("md", "html", "docx", "pdf", "site"):
            raise ValueError("unsupported format")
        if fmt != "md" and not shutil.which("pandoc"):
            raise ValueError("Pandoc missing")
        if fmt == "pdf" and not self.cfg.get("pdf_engine"):
            raise ValueError("configure trusted PDF engine first")
        # Freeze exact reviewed inputs before reading/copying files; recheck after conversion.
        frozen_snapshot=result["snapshot"]
        frozen_config=sha(jbytes(self.cfg))
        frozen_revisions=self.revisions(selected)
        frozen_evidence={k:sha(safe(self.meta,"evidence/"+k+".json").read_bytes()) for k in selected}
        frozen_assets={name:sha(safe(self.root,name).read_bytes()) for name in assets}
        # New delivery directory per export; never replace previous deliveries.
        self.dist.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix="manual-", dir=self.dist))
        try:
            chunks = []
            for ident, entry in selected.items():
                raw=safe(self.root,entry["source"]).read_bytes()
                if sha(raw)!=entry["sha256"]:
                    raise ValueError("chapter changed during export")
                chunks.append((ident,raw.decode("utf-8")))
            from delivery_templates import profile
            template_args, cover = profile(self, fmt, stage)
            combined = cover + frozen_revisions + combined_source(selected, dict(chunks))
            md = stage / "manual.md"
            atomic(md, combined.encode("utf-8"))
            for name in assets:
                target = safe(stage, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                raw=safe(self.root,name).read_bytes()
                if sha(raw)!=frozen_assets[name]:
                    raise ValueError("asset changed during export")
                if target.exists() and target.read_bytes()!=raw:
                    raise ValueError("delivery asset collision")
                atomic(target,raw)
            render_check = {"status":"NOT_APPLICABLE","visual_review":"REQUIRED"}
            if fmt != "md":
                out = stage / ("index.html" if fmt == "site" else "manual." + fmt)
                # Use explicit Pandoc heading attributes for converted formats.
                pandoc_input = stage / ".conversion.md"
                conversion=cover + frozen_revisions + combined_source(selected, dict(chunks), False)
                from layout import page_style,fit_images,pdf_page_args,apply_docx
                delivery_profile=self.cfg.get("template_profiles",{}).get(self.cfg.get("template_profile"),{})
                style=page_style(delivery_profile)
                if delivery_profile.get("image_layout") is not None and fmt in ("docx","pdf"):
                    conversion=fit_images(conversion,stage,**delivery_profile.get("image_layout",{}))
                atomic(pandoc_input,conversion.encode("utf-8"))
                from render_checks import source_inventory
                expected_render=source_inventory(pandoc_input)
                # Only URLs explicitly present in reviewed chapter link evidence may be rendered.
                reviewed_urls={u for _,source in chunks for u in LINK.findall(source)
                               if u.startswith(("https://","http://"))}
                if any(u.startswith(("https://","http://")) and u not in reviewed_urls for u in expected_render["links"]):
                    raise ValueError("normalize external links to reviewed inline Markdown references")
                page_header=None
                args = ["pandoc", str(pandoc_input), "--from=markdown-raw_html", "--standalone", "--toc", "--number-sections", "--resource-path=" + str(stage), "-o", str(out)]
                if fmt in ("html", "site"):
                    args.append("--embed-resources")
                if fmt == "docx" and self.cfg.get("reference_doc") and "--reference-doc" not in template_args:
                    args.extend(["--reference-doc", str(safe(self.project, self.cfg["reference_doc"]))])
                if fmt == "pdf":
                    engine = self.cfg["pdf_engine"]
                    if engine not in ("xelatex", "lualatex", "pdflatex"):
                        raise ValueError("unsupported PDF engine")
                    args.extend(["--pdf-engine", engine])
                    page_args,page_header=pdf_page_args(style,stage)
                    args.extend(page_args)
                args.extend(template_args)
                subprocess.run(args, cwd=stage, check=True, timeout=180)
                pandoc_input.unlink()
                if page_header:
                    page_header.unlink()
                if fmt=="docx":
                    apply_docx(out,style)
                if not out.is_file() or out.stat().st_size == 0:
                    raise ValueError("empty conversion output")
                from render_checks import check_output
                render_check=check_output(out,fmt,expected_render)
            archive = None
            if package:
                archive = stage / "manual.zip"
                with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
                    for file in sorted(stage.rglob("*")):
                        if file.is_file() and file != archive:
                            z.write(file, file.relative_to(stage).as_posix())
            current=self.select(ids=list(selected),apply_scope=True)
            verified,current_assets=self.verify(current,test_scope)
            if (current!=selected or verified["status"]!="EVIDENCE_PRESENT" or
                verified["snapshot"]!=frozen_snapshot or sha(jbytes(self.cfg))!=frozen_config or
                self.revisions(current)!=frozen_revisions or
                current_assets!=assets or any(sha(safe(self.meta,"evidence/"+k+".json").read_bytes())!=v
                                              for k,v in frozen_evidence.items()) or
                any(sha(safe(self.root,k).read_bytes())!=v or sha(safe(stage,k).read_bytes())!=v
                    for k,v in frozen_assets.items())):
                raise ValueError("reviewed inputs changed during export")
            from delivery_review import record as record_delivery
            manifest=record_delivery(self,stage,fmt,selected,render_check,test_scope)
            return {"manifest":manifest,"status": "EXPORTED_PENDING_RENDER_REVIEW", "path": str(stage), "format": fmt, "archive": str(archive) if archive else None, "chapters": list(selected), "render_check":render_check}
        except Exception:
            shutil.rmtree(stage)
            raise

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".")
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("init", "status", "diff", "snapshot", "orphan-assets", "history", "audit-assets"):
        sub.add_parser(cmd)
    for cmd in ("test-bind", "test-check"):
        c = sub.add_parser(cmd)
        c.add_argument("--run-id", required=True)
        c.add_argument("--target", required=True)
    prune = sub.add_parser("prune-assets")
    prune.add_argument("--plan", required=True)
    apply = sub.add_parser("apply")
    apply.add_argument("--plan", required=True)
    for cmd in ("check", "export"):
        c = sub.add_parser(cmd)
        c.add_argument("--id", action="append")
        c.add_argument("--module")
        c.add_argument("--role")
        c.add_argument("--lang")
        c.add_argument("--spec")
        c.add_argument("--test-run")
        c.add_argument("--test-target")
        if cmd == "export":
            c.add_argument("--format", action="append", choices=["md", "html", "docx", "pdf", "site"])
            c.add_argument("--package", action="store_true")
            c.add_argument("--run-id", help="resume a frozen multi-format export run")
    a = parser.parse_args(argv)
    journal = None
    try:
        m = Manual(a.project)
        if a.command in ("init","apply","check","export","prune-assets"):
            from runlog import RunLog
            journal=RunLog(m,a.command)
        if a.command == "init":
            result = m.init()
        elif a.command == "status":
            entries = m.registry()["chapters"]
            issues, refs = m.inspect(entries)
            orphan = [p.relative_to(m.root).as_posix() for p in safe(m.root, "assets").rglob("*") if p.is_file() and p.relative_to(m.root).as_posix() not in refs]
            result = {"chapters": entries, "structural_issues": issues, "unreferenced_assets_review_only": orphan}
        elif a.command == "diff":
            result = {"working_tree": git(m.project, "status", "--short", "--", str(m.root.relative_to(m.project))).decode("utf-8", "replace"), "diff_stat": git(m.project, "diff", "--stat", "HEAD", "--", str(m.root.relative_to(m.project))).decode("utf-8", "replace")}
        elif a.command in ("test-bind", "test-check"):
            from test_evidence import bind, check
            result = (bind if a.command == "test-bind" else check)(m, a.run_id, a.target)
            # A log written before binding would alter the upstream exact Git snapshot.
            if a.command == "test-bind":
                from runlog import RunLog
                journal=RunLog(m,a.command)
        elif a.command == "snapshot":
            result = {"snapshot": m.snapshot()}
        elif a.command == "history":
            result = {"history": m.registry()["history"]}
        elif a.command == "audit-assets":
            from quality import asset_audit
            result = asset_audit(m)
        elif a.command == "orphan-assets":
            result = {"assets": m.orphan_assets(), "status": "REVIEW_REQUIRED"}
        elif a.command == "prune-assets":
            result = m.prune_assets(read_json(Path(a.plan)))
        elif a.command == "apply":
            result = m.apply(read_json(Path(a.plan)))
        else:
            selected = m.select(a.id, a.module, a.role, a.lang, apply_scope=True, spec=a.spec)
            if a.command=="export" and not a.lang and m.cfg.get("export_languages"):
                languages=m.cfg["export_languages"]
                if not isinstance(languages,list) or any(not isinstance(v,str) or not v for v in languages):
                    raise ValueError("invalid export_languages")
                filtered={k:v for k,v in selected.items() if v["lang"] in languages}
                if a.id and set(selected)!=set(filtered):
                    raise ValueError("explicit chapters outside configured export languages")
                selected=filtered
            if bool(a.test_run) != bool(a.test_target):
                raise ValueError("--test-run and --test-target must be used together")
            test_scope = (a.test_run, a.test_target) if a.test_run else None
            if a.command == "check":
                result = m.report(selected, test_scope)
            else:
                formats = a.format or m.cfg["formats"]
                if not isinstance(formats, list) or not formats or any(f not in ("md", "html", "docx", "pdf", "site") for f in formats):
                    raise ValueError("invalid configured formats")
                formats=list(dict.fromkeys(formats))
                if a.run_id:
                    from export_batch import run
                    result=run(m,selected,formats,a.package,test_scope,a.run_id)
                else:
                    outputs = [m.export(selected, f, a.package, test_scope) for f in formats]
                    result = outputs[0] if len(outputs) == 1 else {
                        "status": "BLOCKED" if any(o["status"] == "BLOCKED" for o in outputs) else "EXPORTED_PENDING_RENDER_REVIEW",
                        "outputs": outputs}
        if journal:
            result["execution_log"]=journal.finish(result.get("status","COMPLETED"),result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2 if result.get("status") in ("BLOCKED","FAIL","PARTIAL") else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, subprocess.SubprocessError) as e:
        if journal:
            journal.finish("BLOCKED",error=e)
        print(json.dumps({"status": "BLOCKED", "reason": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
