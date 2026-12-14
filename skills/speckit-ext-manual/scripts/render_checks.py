"""Inspect generated document structures. Visual review remains mandatory."""
import posixpath
import json
import subprocess
from collections import Counter
import base64
import io
from html.parser import HTMLParser
from pathlib import Path
import xml.etree.ElementTree as ET
from urllib.parse import unquote,urlsplit
from manual import safe
import zipfile

W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL="{http://schemas.openxmlformats.org/package/2006/relationships}"

def require(ok,message):
    if not ok:
        raise ValueError(message)

def package_target(target):
    return posixpath.normpath(target.lstrip("/") if target.startswith("/") else "word/"+target)

def check_uri(path,target):
    parsed=urlsplit(target)
    if parsed.scheme in ("http","https","mailto"):
        return
    require(not parsed.scheme and not parsed.netloc,"unsupported external link scheme")
    # Relative customer attachment links must resolve inside the delivery directory.
    require(bool(parsed.path) and safe(path.parent,unquote(parsed.path)).is_file(),
            "missing delivered link target")

def decode_raster(data):
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("install Pillow for image decoding") from exc
    with Image.open(io.BytesIO(data)) as image:
        require(0<image.width*image.height<=40_000_000,"image dimensions exceed limits")
        image.verify()
    with Image.open(io.BytesIO(data)) as image:
        image.load()

def source_inventory(source):
    """Use the converter's Markdown parser, including reference-style links."""
    proc=subprocess.run(["pandoc",str(source),"--from=markdown-raw_html","--to=json"],
                        cwd=source.parent,capture_output=True,check=True,timeout=60)
    ast=json.loads(proc.stdout)
    links=[]
    images=[]
    def walk(node):
        if isinstance(node,dict):
            kind=node.get("t")
            if kind in ("Link","Image"):
                target=node["c"][-1][0]
                (links if kind=="Link" else images).append(target)
            for child in node.values():
                walk(child)
        elif isinstance(node,list):
            for child in node:
                walk(child)
    walk(ast)
    for target in images:
        require(target.startswith("assets/"),"all expected images must be reviewed local assets")
        decode_raster(safe(source.parent,unquote(target)).read_bytes())
    return {"links":links,"images":images}

def check_coverage(expected,links,images,fmt):
    if expected is None:
        return {}
    norm=lambda value:unquote(value)
    source=Counter(norm(x) for x in expected["links"] if not x.startswith("#"))
    actual=Counter(norm(x) for x in links if not x.startswith("#"))
    require(all(actual[k]>=v for k,v in source.items()),"rendered document lost expected external or attachment links")
    internal=sum(x.startswith("#") for x in expected["links"])
    actual_internal=sum(x.startswith("#") for x in links)
    require(actual_internal>=internal,"rendered document lost expected internal links")
    if fmt=="html":
        anchors=Counter(norm(x) for x in expected["links"] if x.startswith("#"))
        observed=Counter(norm(x) for x in links if x.startswith("#"))
        require(all(observed[k]>=v for k,v in anchors.items()),"rendered HTML lost expected internal destinations")
    if fmt=="html":
        require(images>=len(expected["images"]),"rendered HTML lost expected images")
    elif fmt=="docx":
        require(images>=len(expected["images"]),"rendered Word lost expected images")
    else:
        # PDF converters may reuse image objects or flatten graphics.
        require(not expected["images"] or images>0,"rendered PDF contains no expected images")
    return {"expected_links":len(expected["links"]),"expected_images":len(expected["images"]),
            "coverage":"COUNTS_AND_EXTERNAL_TARGETS_CHECKED",
            "internal_destination_review":"REQUIRED" if internal else "NOT_APPLICABLE"}

class HTMLAssets(HTMLParser):
    def __init__(self,path):
        super().__init__()
        self.path=path
        self.links=[]
        self.images=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a" and a.get("href"):
            self.links.append(a["href"])
            if not a["href"].startswith("#"):
                check_uri(self.path,a["href"])
        if tag=="img":
            src=a.get("src","")
            if src.startswith("data:image/"):
                head,sep,data=src.partition(",")
                require(sep and head.endswith(";base64"),"unsupported embedded image")
                decode_raster(base64.b64decode("".join(data.split()),validate=True))
            else:
                require(src.startswith("assets/"),"external rendered image prohibited")
                decode_raster(safe(self.path.parent,unquote(src)).read_bytes())
            self.images+=1

def check_docx(path,expected=None):
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        require("word/document.xml" in names,"missing Word document XML")
        require(z.testzip() is None,"corrupt Word package")
        root=ET.fromstring(z.read("word/document.xml"))
        anchors={x.get(W+"name") for x in root.iter(W+"bookmarkStart")}
        rels={}
        name="word/_rels/document.xml.rels"
        if name in names:
            for rel in ET.fromstring(z.read(name)):
                rels[rel.get("Id")]=rel
        internal=external=0
        actual_links=[]
        for link in root.iter(W+"hyperlink"):
            anchor=link.get(W+"anchor")
            rid=link.get(R+"id")
            if anchor and not rid:
                require(anchor in anchors,"Word hyperlink refers to missing bookmark")
                internal+=1
                actual_links.append("#"+anchor)
            if rid:
                rel=rels.get(rid)
                require(rel is not None and rel.get("Type","").endswith("/hyperlink"),"Word hyperlink relationship missing")
                target=rel.get("Target","")
                require(bool(target),"empty Word hyperlink")
                if rel.get("TargetMode")=="External":
                    check_uri(path,target)
                    actual_links.append(target)
                    external+=1
                else:
                    require(package_target(target) in names,"missing Word hyperlink target")
        for rel in rels.values():
            if rel.get("Type","").endswith("/image") and rel.get("TargetMode")!="External":
                target=rel.get("Target","")
                require(package_target(target) in names,"missing embedded Word image")
                if Path(target).suffix.lower() in (".png",".jpg",".jpeg",".gif",".webp",".bmp",".tif",".tiff"):
                    decode_raster(z.read(package_target(target)))
            elif rel.get("Type","").endswith("/image"):
                raise ValueError("external Word image is not permitted")
        images=sum(1 for e in root.iter() if e.tag.endswith("}blip") and e.get(R+"embed"))
        return {"status":"STRUCTURE_PRESENT","internal_links":internal,"external_links":external,
                "visual_review":"REQUIRED",**check_coverage(expected,actual_links,images,"docx")}

def check_pdf(path,expected=None):
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("install pypdf for PDF link verification") from exc
    reader=PdfReader(str(path),strict=False)
    require(not reader.is_encrypted and len(reader.pages)>0,"encrypted or empty PDF")
    named=reader.named_destinations
    page_refs={(p.indirect_reference.idnum,p.indirect_reference.generation)
               for p in reader.pages if p.indirect_reference is not None}
    from pypdf.generic import NameObject, TextStringObject, ArrayObject, IndirectObject, NumberObject
    def destination(dest):
        if isinstance(dest,IndirectObject):
            dest=dest.get_object()
        if isinstance(dest,(NameObject,TextStringObject,str)):
            key=str(dest)
            require(key in named or key.lstrip("/") in named,"missing named PDF destination")
        elif isinstance(dest,ArrayObject):
            require(bool(dest),"empty PDF destination")
            ref=dest.raw_get(0) if hasattr(dest,"raw_get") else dest[0]
            if isinstance(ref,IndirectObject):
                require((ref.idnum,ref.generation) in page_refs,"PDF destination page missing")
            elif isinstance(ref,NumberObject):
                require(0<=int(ref)<len(reader.pages),"PDF page destination out of range")
            else:
                require(any(ref is p or ref == p for p in reader.pages),"invalid PDF destination page")
        else:
            raise ValueError("unsupported PDF destination")
    internal=external=0
    actual_links=[]
    images=0
    for page in reader.pages:
        images+=len(page.images)
        for ref in page.get("/Annots",[]):
            annot=ref.get_object()
            if annot.get("/Subtype")!="/Link":
                continue
            if "/Dest" in annot:
                destination(annot["/Dest"])
                internal+=1
                actual_links.append("#internal")
            elif "/A" in annot:
                action=annot["/A"].get_object()
                if action.get("/S")=="/GoTo":
                    destination(action["/D"])
                    internal+=1
                    actual_links.append("#internal")
                elif action.get("/S")=="/URI":
                    require(bool(action.get("/URI")),"empty PDF external link")
                    check_uri(path,str(action["/URI"]))
                    actual_links.append(str(action["/URI"]))
                    external+=1
                else:
                    raise ValueError("unsupported PDF link action")
            else:
                raise ValueError("PDF link has no destination")
    return {"status":"STRUCTURE_PRESENT","pages":len(reader.pages),"internal_links":internal,
            "external_links":external,"visual_review":"REQUIRED",
            **check_coverage(expected,actual_links,images,"pdf")}

def check_output(path,fmt,expected=None):
    if fmt=="docx":
        return check_docx(path,expected)
    if fmt=="pdf":
        return check_pdf(path,expected)
    if fmt in ("html","site"):
        from quality import verify_rendered_html
        verify_rendered_html(path)
        parsed=HTMLAssets(path)
        parsed.feed(path.read_text(encoding="utf-8"))
        return {"status":"STRUCTURE_PRESENT","visual_review":"REQUIRED",
                **check_coverage(expected,parsed.links,parsed.images,"html")}
    return {"status":"NOT_APPLICABLE","visual_review":"REQUIRED"}
