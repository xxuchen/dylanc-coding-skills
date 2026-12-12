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

from manual import Manual, safe, atomic, jbytes, stamp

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
            notes.append("Referenced assets are not copied automatically; review and import referenced resources separately.")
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
            notes.append("PDF extraction is text only. Reconstruct headings, tables and screenshots manually; scanned PDFs require separate OCR.")
        if not draft.read_bytes().strip():
            raise ValueError("no extracted text")
        result={"status":"REVIEW_REQUIRED","source_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
                "original":str(original),"draft":str(draft),"notes":notes,"at":stamp()}
        atomic(dest/"import.json",jbytes(result))
        return result
    except Exception:
        shutil.rmtree(dest)
        raise

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",default=".")
    parser.add_argument("--source",required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(prepare(Manual(args.project),args.source),ensure_ascii=False,indent=2))
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        print(json.dumps({"status":"BLOCKED","reason":str(exc)},ensure_ascii=False),file=sys.stderr)
        sys.exit(2)
