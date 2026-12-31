"""Local, content-based project snapshots. Never execute project code."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
from collections import Counter
from pathlib import Path, PurePosixPath

from project_link import GUIDES, source_bytes

META = ".speckit-ext-rules"
REPORT = "RULES.generated.md"
SCHEMA = 2
SKIP = {".git", ".hg", ".svn", ".idea", ".gradle", ".next", ".nuxt", ".tox", ".venv",
        ".mypy_cache", "__pycache__", ".pytest_cache", ".cache", ".turbo", ".pnpm-store",
        "node_modules", "bower_components", "site-packages", ".terraform"}
BINARY = set("png jpeg jpg gif bmp ico webp heic tif tiff pdf doc docx xls xlsx ppt pptx mp3 mp4 wav mov woff woff2 ttf eot otf gz bz2 xz zip 7z tar rar jar war ear class pyc so lib dll bin a o exe obj parquet avro orc db sqlite sqlite3 wasm".split())
SENSITIVE = {".netrc", ".npmrc", ".pypirc", ".git-credentials", "id_rsa", "id_ed25519", ".env", "credentials", "secrets"}
LIMIT = 8 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stamp(obj):
    return digest(json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode())


def file_stamp(raw, stage=None):
    """原始摘要保护落盘及证据校验，附加的 LF 摘要只用于比较纯文本换行差异。"""
    value = digest(raw) + (':' + stage if stage else '')
    if b'\r\n' in raw and b'\r' not in raw.replace(b'\r\n', b''):
        value += '~' + digest(raw.replace(b'\r\n', b'\n'))
    return value


def equivalent(before, after):
    old, _, old_lf = before.partition('~')
    new, _, new_lf = after.partition('~')
    first, _, staged = old.partition(':')
    second, _, current = new.partition(':')
    return old == new or (staged == current and (old_lf or first) == (new_lf or second))


def canonical(name):
    require(isinstance(name, str) and name and not any(ord(c)<32 or c in ':\\' for c in name),
            "invalid relative path: " + repr(name))
    p = PurePosixPath(name)
    require(not p.is_absolute() and '..' not in p.parts and name != '.' and str(p) == name,
            "unsafe relative path: " + repr(name))
    return name


def linked(p):
    return p.is_symlink() or getattr(p, "is_junction", lambda: False)() or (
        os.name == 'nt' and p.exists() and
        bool(getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def safe(root, name):
    p = root
    for part in canonical(name).split('/'):
        p = p / part
        require(not linked(p), f"link or reparse point: {name}")
    require(p.resolve().is_relative_to(root), f"outside project: {name}")
    return p


def outdir(root, out):
    choices = ['docs/业务规则', 'docs/business-rules', 'business-rules']
    if out is None:
        found = [d for d in choices if (root/d).is_dir()]
        managed = [d for d in found if (root/d/META).exists()]
        choices = managed or found or [choices[0]]
        require(len(choices) == 1, "multiple libraries, select --out explicitly")
        out = choices[0]
    out = canonical(out)
    require(not any(d.lower() in SKIP | {META} or d.startswith('.env') for d in out.split('/')), 'unsafe output path')
    p = safe(root, out)
    require(not p.exists() or p.is_dir(), 'output must be a directory')
    for tail in [META, META+'/state.json', REPORT]:
        safe(root, out+'/'+tail)
    return out


def git(root, *args):
    return subprocess.run(['git','--no-optional-locks','-c','core.fsmonitor=false','-C',str(root),*args],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)


def git_names(data):
    return [os.fsdecode(n) for n in data.split(b'\0') if n]


def deduce_source(root, skipped):
    try:
        top = git(root, 'rev-parse', '--show-toplevel')
    except FileNotFoundError:
        top = None
    if top is not None and top.returncode == 0:
        require(Path(os.fsdecode(top.stdout.rstrip(b'\r\n'))).resolve() == root, 'run at repository root')
        listing = git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z')
        index = git(root, 'ls-files','--stage','-z')
        staged = git(root, 'diff','--cached','--no-ext-diff','--no-textconv','--name-only','-z')
        require(all(r.returncode == 0 for r in [listing,index,staged]), 'incomplete Git inventory')
        ids = {}
        for line in index.stdout.split(b'\0'):
            if not line:
                continue
            head, name = line.split(b'\t',1)
            mode, oid, stage = head.split()
            require(stage == b'0', 'resolve unmerged files first')
            if mode == b'160000':
                skipped['submodule'] += 1
            ids[os.fsdecode(name)] = oid.decode()
        rev = git(root, 'rev-parse','--verify','HEAD')
        return 'git', (rev.stdout.decode().strip() or 'unborn'), set(git_names(listing.stdout)), {
            n:ids.get(n, 'deleted') for n in git_names(staged.stdout)}
    require(not (root/'.git').exists(), 'Git project unavailable. Check Git and repository access.')
    names = set()
    def fail(err):
        raise err
    for here, dirs, files in os.walk(root, onerror=fail, followlinks=False):
        for d in list(dirs):
            path = Path(here)/d
            if d.lower() in SKIP or linked(path) or (path/'.git').exists():
                skipped['excluded-tree'] += 1
                dirs.remove(d)
        for f in files:
            names.add((Path(here)/f).relative_to(root).as_posix())
    return 'tree', None, names, {}


def scan(root, out):
    skipped = Counter()
    kind, rev, names, staged = deduce_source(root, skipped)
    files = {}
    for name in sorted(names):
        if name.split('/')[-1] == REPORT or META in name.split('/')[:-1]:
            continue
        parts = name.lower().split('/')
        last = parts[-1]
        ext = last.rsplit('.',1)[-1] if '.' in last else ''
        if any(d in SKIP for d in parts[:-1]) or ext in BINARY or last.endswith(('.min.js','.min.css','.map')):
            skipped['binary-or-dependency'] += 1
            continue
        if (last in SENSITIVE or last.startswith(('.env.', 'credentials.', 'secrets.', 'id_rsa.', 'id_ed25519.'))
            or ext in {'pfx','key','pem','p12','jks','keystore','kdbx'} or '.ssh' in parts):
            skipped['sensitive'] += 1
            continue
        if any(0xD800<=ord(c)<=0xDFFF for c in name):
            skipped['encoding'] += 1
            continue
        try:
            p = safe(root, name)
        except ValueError:
            skipped['link-or-unsafe-path'] += 1
            continue
        if not p.exists() or not p.is_file():
            continue
        if p.stat().st_size > LIMIT:
            skipped['large'] += 1
            continue
        raw = source_bytes(name, p.read_bytes())
        if name in GUIDES and not raw:
            continue
        if b'\0' in raw[:8192]:
            skipped['binary-content'] += 1
            continue
        files[name] = file_stamp(raw, staged.get(name))
    return {'source':kind, 'revision':rev, 'files':files, 'excluded':dict(skipped)}


def changed(old, now):
    return {n: ('A' if n not in old else 'D' if n not in now else 'M')
            for n in sorted(set(old)|set(now)) if n not in old or n not in now or not equivalent(old[n], now[n])}
