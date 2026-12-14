"""Conservative, delivery-only image fitting and optional Word page furniture."""
import re
from pathlib import Path
from manual import safe,FENCE
from manual_assets import IMAGE

def fit_images(text,stage,max_width=5.8,max_height=6.5):
    """Fit local images at 96 dpi, preserve aspect ratio and avoid upscaling."""
    if not (0.5<=max_width<=8 and 0.5<=max_height<=10):
        raise ValueError("invalid image layout limits")
    from PIL import Image
    result=[]
    fence=None
    for line in text.splitlines(keepends=True):
        f=FENCE.match(line)
        if f:
            marker=f.group(1)
            if fence is None:
                fence=marker
            elif marker[0]==fence[0] and len(marker)>=len(fence):
                fence=None
            result.append(line)
            continue
        if fence:
            result.append(line)
            continue
        def adjust(match):
            target=match[2]
            if not target.startswith("assets/"):
                return match[0]
            # Keep explicitly reviewed image attributes rather than silently replace them.
            if re.match(r"\s*\{",line[match.end():]):
                return match[0]
            path=safe(stage,target)
            with Image.open(path) as image:
                w,h=image.size
            scale=min(1,max_width*96/w,max_height*96/h)
            return match[0]+"{width="+format(w*scale/96,".3f")+"in}"
        result.append(IMAGE.sub(adjust,line))
    return "".join(result)

def page_style(profile):
    p=profile.get("page_style",{})
    if not isinstance(p,dict) or set(p)-{"header","footer","page_numbers","cover_page","watermark"}:
        raise ValueError("invalid page_style")
    for k in ("header","footer","watermark"):
        if k in p and (not isinstance(p[k],str) or len(p[k])>160 or any(c in p[k] for c in "\r\n<>")):
            raise ValueError("invalid page style text")
    for k in ("page_numbers","cover_page"):
        if k in p and type(p[k]) is not bool:
            raise ValueError("invalid page style switch")
    return p

def apply_docx(path,style):
    if not style:
        return
    try:
        from docx import Document
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError as exc:
        raise ValueError("install python-docx for configured Word page style") from exc
    doc=Document(path)
    seen_headers=set()
    seen_footers=set()
    for sec in doc.sections:
        header=sec.header
        footer=sec.footer
        # Materialize parts before obtaining their IDs; linked sections share the same part.
        header_key=str(header.part.partname)
        footer_key=str(footer.part.partname)
        if "header" in style and header_key not in seen_headers:
            header.paragraphs[0].add_run(style["header"])
        if ("footer" in style or style.get("page_numbers")) and footer_key not in seen_footers:
            p=sec.footer.paragraphs[0]
            if "footer" in style:
                p.add_run(style["footer"])
            if style.get("page_numbers"):
                p.add_run("  ")
                field=OxmlElement("w:fldSimple")
                field.set(qn("w:instr"),"PAGE")
                p._p.append(field)
        if style.get("watermark") and header_key not in seen_headers:
            add_word_watermark(header,style["watermark"])
        seen_headers.add(header_key)
        seen_footers.add(footer_key)
    if style.get("cover_page"):
        # Add a page break immediately before the first body heading.
        heading=next((p for p in doc.paragraphs if p.style.name=="Heading 1"),None)
        if heading is None:
            raise ValueError("Word cover requires a body heading")
        heading.paragraph_format.page_break_before=True
    doc.save(path)

def add_word_watermark(header,text):
    """Preserve a matching template text watermark; otherwise add a VML text shape."""
    from docx.oxml import parse_xml
    from xml.sax.saxutils import quoteattr
    import uuid
    V="{urn:schemas-microsoft-com:vml}"
    if any(e.get("string")==text for e in header._element.iter(V+"textpath")):
        return
    ident="ManualWatermark"+uuid.uuid4().hex
    shape_type=ident+"Type"
    # VML WordArt shape 136: text on a straight path, anchored behind body text.
    markup=(
        '<w:pict xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">'
        '<v:shapetype id="'+shape_type+'" coordsize="21600,21600" o:spt="136" adj="10800" '
        'path="m@7,l@8,m@5,21600l@6,21600e">'
        '<v:formulas><v:f eqn="sum #0 0 10800"/><v:f eqn="prod #0 2 1"/>'
        '<v:f eqn="sum 21600 0 @1"/><v:f eqn="sum 0 0 @2"/>'
        '<v:f eqn="sum 21600 0 @3"/><v:f eqn="if @0 @3 0"/>'
        '<v:f eqn="if @0 21600 @1"/><v:f eqn="if @0 0 @2"/>'
        '<v:f eqn="if @0 @4 21600"/><v:f eqn="mid @5 @6"/>'
        '<v:f eqn="mid @8 @5"/><v:f eqn="mid @7 @8"/>'
        '<v:f eqn="mid @6 @7"/><v:f eqn="sum @6 0 @5"/></v:formulas>'
        '<v:path textpathok="t"/><v:textpath on="t" fitshape="t"/>'
        '</v:shapetype><v:shape id="'+ident+'" type="#'+shape_type+'" '
        'style="position:absolute;width:420pt;height:100pt;rotation:315;z-index:-251654144;'
        'mso-position-horizontal:center;mso-position-horizontal-relative:margin;'
        'mso-position-vertical:center;mso-position-vertical-relative:margin" '
        'fillcolor="#BFBFBF" stroked="f" o:allowincell="f">'
        '<v:fill opacity="0.35"/><v:textpath on="t" fitshape="t" '
        'style="font-family:Arial;font-size:1pt" string='+quoteattr(text)+'/>'
        '</v:shape></w:pict>')
    header.paragraphs[0].add_run()._r.append(parse_xml(markup))

def latex_escape(text):
    return "".join({"\\":r"\textbackslash{}","{":r"\{","}":r"\}","$":r"\$",
        "&":r"\&","#":r"\#","%":r"\%","_":r"\_","~":r"\textasciitilde{}",
        "^":r"\textasciicircum{}"}.get(c,c) for c in text)

def pdf_page_args(style,stage):
    from manual import atomic
    if not style:
        return [],None
    lines=[]
    args=[]
    if any(k in style for k in ("header","footer","page_numbers")):
        lines.extend([r"\usepackage{fancyhdr}",r"\pagestyle{fancy}",r"\fancyhf{}",
                      r"\setlength{\headheight}{16pt}"])
        if style.get("header"):
            lines.append(r"\fancyhead[L]{"+latex_escape(style["header"])+"}")
        if style.get("footer"):
            lines.append(r"\fancyfoot[L]{"+latex_escape(style["footer"])+"}")
        if style.get("page_numbers"):
            lines.append(r"\fancyfoot[R]{\thepage}")
    if style.get("watermark"):
        lines.extend([r"\usepackage{draftwatermark}",
                      r"\SetWatermarkText{"+latex_escape(style["watermark"])+"}",
                      r"\SetWatermarkScale{0.8}"])
    if style.get("cover_page"):
        args.extend(["--variable","classoption=titlepage"])
    if not lines:
        return args,None
    path=safe(stage,".page-style.tex")
    atomic(path,("\n".join(lines)+"\n").encode("utf-8"))
    args.extend(["--include-in-header",str(path)])
    return args,path
