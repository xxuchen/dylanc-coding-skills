"""Explicit, reviewed project-owned Pandoc delivery profiles."""
from pathlib import Path
import re

from manual import safe, sha, atomic

def reviewed_file(m, record, extensions):
    if not isinstance(record,dict) or set(record)!={"path","sha256"}:
        raise ValueError("template file requires reviewed path and SHA-256")
    path=safe(m.project,record["path"])
    if not path.is_file() or path.suffix.lower() not in extensions:
        raise ValueError("missing or invalid delivery template file")
    data=path.read_bytes()
    if sha(data)!=record["sha256"]:
        raise ValueError("delivery template file changed since approval")
    return path,data

def profile(m, fmt, stage):
    """Return controlled arguments and a cover prefix; never accept arbitrary argv."""
    key=m.cfg.get("template_profile")
    if not key:
        return [],""
    profiles=m.cfg.get("template_profiles",{})
    p=profiles.get(key)
    if not isinstance(p,dict) or p.get("reviewed") is not True:
        raise ValueError("selected template profile must be reviewed")
    supported={"reviewed","title","subtitle","author","lang","logo","reference_doc",
               "html_template","html_css","pdf_template","pdf_mainfont","pdf_geometry",
               "page_style","image_layout"}
    if set(p)-supported:
        raise ValueError("unsupported template profile field")
    from layout import page_style
    page_style(p)
    layout=p.get("image_layout",{})
    if not isinstance(layout,dict) or set(layout)-{"max_width","max_height"}:
        raise ValueError("invalid image layout configuration")
    args=[]
    metadata={}
    for field in ("title","subtitle","author","lang"):
        value=p.get(field)
        if value is not None:
            if not isinstance(value,str) or not value.strip() or any(c in value for c in "\r\n<>"):
                raise ValueError("invalid delivery metadata")
            metadata[field]=value
            args.extend(["--metadata",field+"="+value])
    cover=""
    if fmt=="md" and metadata.get("title"):
        cover="# "+metadata["title"]+"\n\n"
        if metadata.get("subtitle"):
            cover+=metadata["subtitle"]+"\n\n"
    if p.get("logo"):
        from manual_assets import asset_name
        logo,data=reviewed_file(m,p["logo"],{".png",".jpg",".jpeg",".gif",".webp"})
        rel=asset_name(data,logo.suffix)
        atomic(safe(stage,rel),data)
        cover+="![Logo]("+rel+")\n\n"
    if fmt=="docx" and p.get("reference_doc"):
        path,_=reviewed_file(m,p["reference_doc"],{".docx"})
        args.extend(["--reference-doc",str(path)])
    if fmt in ("html","site"):
        if p.get("html_template"):
            path,_=reviewed_file(m,p["html_template"],{".html",".htm"})
            args.extend(["--template",str(path)])
        if p.get("html_css"):
            path,data=reviewed_file(m,p["html_css"],{".css"})
            text=data.decode("utf-8")
            # No external font/image loads or imports through this stylesheet.
            if re.search(r"(?i)@import|url\s*\(",text):
                raise ValueError("stylesheet external resource references are not supported")
            args.extend(["--css",str(path)])
    if fmt=="pdf":
        if p.get("pdf_template"):
            path,_=reviewed_file(m,p["pdf_template"],{".tex",".latex"})
            args.extend(["--template",str(path)])
        if p.get("pdf_mainfont"):
            value=p["pdf_mainfont"]
            if not isinstance(value,str) or not re.fullmatch(r"[\w .-]{1,100}",value):
                raise ValueError("invalid PDF font name")
            args.extend(["--variable","mainfont="+value])
        if p.get("pdf_geometry"):
            value=p["pdf_geometry"]
            if not isinstance(value,str) or not re.fullmatch(r"(?:margin|top|bottom|left|right)=\d+(?:\.\d+)?(?:mm|cm|in)(?:,(?:margin|top|bottom|left|right)=\d+(?:\.\d+)?(?:mm|cm|in))*",value):
                raise ValueError("invalid PDF geometry")
            args.extend(["--variable","geometry="+value])
    return args,cover
