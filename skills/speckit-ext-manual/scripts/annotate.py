#!/usr/bin/env python3
"""Annotate a reviewed PNG without changing the original screenshot."""
import argparse
import json
from pathlib import Path
import sys

def annotate(source,target,marks):
    from PIL import Image,ImageDraw,ImageFont
    source=Path(source).resolve(strict=True)
    target=Path(target).resolve()
    if source==target or target.exists() or target.suffix.lower()!=".png":
        raise ValueError("new PNG target required; original must be preserved")
    with Image.open(source) as img:
        if img.format!="PNG":
            raise ValueError("PNG input required")
        out=img.convert("RGB")
    draw=ImageDraw.Draw(out)
    font=ImageFont.load_default()
    for i,mark in enumerate(marks,1):
        x,y,w,h=[mark[k] for k in ("x","y","width","height")]
        if not all(isinstance(v,int) for v in (x,y,w,h)) or min(x,y)<0 or min(w,h)<=0 or x+w>out.width or y+h>out.height:
            raise ValueError("annotation outside screenshot bounds")
        draw.rectangle((x,y,x+w-1,y+h-1),outline="#d00000",width=3)
        label=str(i)
        lx=min(max(x,0),max(0,out.width-28))
        ly=min(max(y-28,0),max(0,out.height-28))
        draw.ellipse((lx,ly,lx+26,ly+26),fill="#d00000")
        box=draw.textbbox((0,0),label,font=font)
        draw.text((lx+13-(box[2]-box[0])/2,ly+13-(box[3]-box[1])/2-box[1]),label,fill="white",font=font)
    target.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive open prevents accidental overwrite.
    with target.open("xb") as stream:
        out.save(stream,format="PNG")
    return {"status":"PENDING_VISUAL_REVIEW","file":str(target),"marks":len(marks)}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True)
    p.add_argument("--target",required=True)
    p.add_argument("--marks",required=True,help="JSON file containing a list of x,y,width,height rectangles")
    a=p.parse_args()
    try:
        print(json.dumps(annotate(a.source,a.target,json.loads(Path(a.marks).read_text(encoding="utf-8"))),ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}),file=sys.stderr)
        sys.exit(2)
