"""Inspect generated document structures. Visual review remains mandatory."""
import posixpath
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL="{http://schemas.openxmlformats.org/package/2006/relationships}"

def require(ok,message):
    if not ok:
        raise ValueError(message)

def check_docx(path):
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
        for link in root.iter(W+"hyperlink"):
            anchor=link.get(W+"anchor")
            rid=link.get(R+"id")
            if anchor and not rid:
                require(anchor in anchors,"Word hyperlink refers to missing bookmark")
                internal+=1
            if rid:
                rel=rels.get(rid)
                require(rel is not None and rel.get("Type","").endswith("/hyperlink"),"Word hyperlink relationship missing")
                target=rel.get("Target","")
                require(bool(target),"empty Word hyperlink")
                if rel.get("TargetMode")=="External":
                    external+=1
                else:
                    require(posixpath.normpath("word/"+target) in names,"missing Word hyperlink target")
        for rel in rels.values():
            if rel.get("Type","").endswith("/image") and rel.get("TargetMode")!="External":
                target=rel.get("Target","")
                require(posixpath.normpath("word/"+target) in names,"missing embedded Word image")
            elif rel.get("Type","").endswith("/image"):
                raise ValueError("external Word image is not permitted")
        return {"status":"STRUCTURE_PRESENT","internal_links":internal,"external_links":external,
                "visual_review":"REQUIRED"}

def check_pdf(path):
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
    for page in reader.pages:
        for ref in page.get("/Annots",[]):
            annot=ref.get_object()
            if annot.get("/Subtype")!="/Link":
                continue
            if "/Dest" in annot:
                destination(annot["/Dest"])
                internal+=1
            elif "/A" in annot:
                action=annot["/A"].get_object()
                if action.get("/S")=="/GoTo":
                    destination(action["/D"])
                    internal+=1
                elif action.get("/S")=="/URI":
                    require(bool(action.get("/URI")),"empty PDF external link")
                    external+=1
                else:
                    raise ValueError("unsupported PDF link action")
            else:
                raise ValueError("PDF link has no destination")
    return {"status":"STRUCTURE_PRESENT","pages":len(reader.pages),"internal_links":internal,
            "external_links":external,"visual_review":"REQUIRED"}

def check_output(path,fmt):
    if fmt=="docx":
        return check_docx(path)
    if fmt=="pdf":
        return check_pdf(path)
    if fmt in ("html","site"):
        from quality import verify_rendered_html
        verify_rendered_html(path)
        return {"status":"STRUCTURE_PRESENT","visual_review":"REQUIRED"}
    return {"status":"NOT_APPLICABLE","visual_review":"REQUIRED"}
