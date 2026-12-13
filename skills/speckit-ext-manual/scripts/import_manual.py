#!/usr/bin/env python3
"""Prepare a reviewable conversion of an existing manual without altering source chapters."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from manual import Manual, safe, atomic, jbytes, stamp, sha
from manual_assets import asset_name, image_targets, rewrite_images

def prepare(m, source):
    source=Path(source).resolve(strict=True)
    ext=source.suffix.lower()
    if ext not in (".md",".markdown",".docx",".html",".htm",".pdf"):
        raise ValueError("supported inputs: Markdown, DOCX, HTML, PDF")
    imports=safe(m.meta,"imports")
    imports.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(prefix="import-",dir=imports))
    try:
        original=dest/("original"+ext)
        shutil.copyfile(source,original)
        draft=dest/"draft.md"
        notes=["Review headings, tables, images, links, permissions and operation accuracy before importing into registry."]
        if ext in (".md",".markdown"):
            shutil.copyfile(original,draft)
            notes.append("Relative local images are staged as review candidates; remote and unsupported references require manual resolution.")
        elif ext in (".docx",".html",".htm"):
            if not shutil.which("pandoc"):
                raise ValueError("Pandoc required for DOCX/HTML conversion")
            fmt="docx" if ext==".docx" else "html"
            # HTML may contain external media. Disable remote resource fetching by restricting
            # the conversion to text; extract DOCX embedded media only.
            args=["pandoc",str(original),"--from="+fmt,"--to=markdown","--wrap=none","-o",str(draft)]
            if ext==".docx":
                args+=["--extract-media="+str(dest/"media")]
            subprocess.run(args,cwd=dest,check=True)
            notes.append("Conversion may lose layout and style; verify embedded images and external links.")
        else:
            if not shutil.which("pdftotext"):
                raise ValueError("pdftotext required for PDF text extraction")
            subprocess.run(["pdftotext","-layout",str(original),str(draft)],check=True)
            notes.append("PDF text layout and image positions need review and reconstruction; scanned PDFs require separate OCR.")
            if shutil.which("pdfimages"):
                media = dest/"media"
                media.mkdir(exist_ok=True)
                subprocess.run(["pdfimages","-png",str(original),str(media/"image")],check=True,timeout=120)
                notes.append("Extracted PDF images are candidates; assign them to reviewed Markdown steps explicitly.")
        if not draft.read_bytes().strip():
            raise ValueError("no extracted text")
        candidates = {}
        unresolved = []
        for link in set(image_targets(draft.read_text(encoding="utf-8"))):
            try:
                # DOCX extraction paths may be absolute, but must stay inside the prepared folder.
                if ext == ".docx" and Path(link).is_absolute():
                    rel = Path(link).relative_to(dest).as_posix()
                    path = safe(dest,rel)
                elif ext == ".docx":
                    path = safe(dest,link)
                elif ext in (".md",".markdown",".html",".htm"):
                    path = safe(source.parent,link)
                else:
                    raise ValueError("manual image mapping required")
                data = path.read_bytes()
                target = asset_name(data,path.suffix)
                staged = safe(dest,"candidates/"+Path(target).name)
                atomic(staged,data)
                candidates[link]={"path":staged.relative_to(dest).as_posix(),"sha256":sha(data),"target":target}
            except (OSError,ValueError):
                unresolved.append(link)
        if (dest/"media").is_dir():
            for path in sorted((dest/"media").rglob("*")):
                if not path.is_file() or path.is_symlink():
                    continue
                try:
                    data=path.read_bytes()
                    target=asset_name(data,path.suffix)
                except (OSError,ValueError):
                    continue
                key=path.relative_to(dest).as_posix()
                candidates.setdefault(key,{"path":key,"sha256":sha(data),"target":target})
        result={"status":"REVIEW_REQUIRED","source_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
                "image_candidates":candidates,"unresolved_images":sorted(unresolved),
                "original":str(original),"draft":str(draft),"notes":notes,"at":stamp()}
        atomic(dest/"import.json",jbytes(result))
        return result
    except Exception:
        shutil.rmtree(dest)
        raise

def commit_import(m, plan):
    """Register reviewed text chapters from a prepared import; never overwrite existing IDs."""
    if plan.get("reviewed") is not True:
        raise ValueError("import requires review of conversion losses and chapter mapping")
    draft = safe(m.meta, plan["draft"])
    if not draft.is_relative_to(safe(m.meta, "imports")) or draft.name != "draft.md":
        raise ValueError("draft must be a prepared import")
    data = draft.read_bytes()
    if hashlib.sha256(data).hexdigest() != plan.get("draft_sha256"):
        raise ValueError("draft changed since review")
    records = plan.get("chapters")
    if not isinstance(records, list) or not records:
        raise ValueError("reviewed chapter mapping required")
    lines = data.decode("utf-8").splitlines(keepends=True)
    changes = []
    assets = {}
    manifest = json.loads(safe(draft.parent,"import.json").read_text(encoding="utf-8"))
    approved = plan.get("approved_images", {})
    if not isinstance(approved,dict):
        raise ValueError("approved_images must map exact references to reviewed hashes")
    mapping = {}
    for key,digest in approved.items():
        candidate = manifest.get("image_candidates",{}).get(key)
        if not candidate or candidate["sha256"] != digest:
            raise ValueError("unreviewed image candidate")
        path = safe(draft.parent,candidate["path"])
        raw = path.read_bytes()
        target = asset_name(raw,path.suffix)
        if sha(raw)!=digest or target!=candidate["target"]:
            raise ValueError("image candidate changed since review")
        mapping[key]=target
        assets[target]=raw
    if assets and plan.get("image_privacy_reviewed") is not True:
        raise ValueError("image privacy review required")
    previous_end = 0
    for record in records:
        first, end = record["first_line"], record["last_line"]
        if type(first) is not int or type(end) is not int or not previous_end < first <= end <= len(lines):
            raise ValueError("invalid or overlapping chapter ranges")
        previous_end = end
        content = "".join(lines[first-1:end]).strip() + "\n"
        content = rewrite_images(record.get("reviewed_markdown", content),mapping)
        for target in image_targets(content):
            if not target.startswith("assets/") or (target not in assets and not safe(m.root,target).is_file()):
                raise ValueError("unresolved or unapproved image reference")
        changes.append({"id":record["id"],"action":"add","entry":record["entry"],
                        "markdown":content,"reason":"reviewed existing manual import"})
    return m.apply({"changes":changes},assets=assets)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",default=".")
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source")
    mode.add_argument("--commit-plan")
    args=parser.parse_args()
    journal=None
    try:
        m=Manual(args.project)
        from runlog import RunLog
        journal=RunLog(m,"import-prepare" if args.source else "import-commit")
        result=prepare(m,args.source) if args.source else commit_import(m,json.loads(Path(args.commit_plan).read_text(encoding="utf-8")))
        result["execution_log"]=journal.finish(result.get("status","COMPLETED"),result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        if journal:
            journal.finish("BLOCKED",error=exc)
        print(json.dumps({"status":"BLOCKED","reason":str(exc)},ensure_ascii=False),file=sys.stderr)
        sys.exit(2)
