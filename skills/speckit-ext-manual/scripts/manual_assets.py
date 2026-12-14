"""Immutable reviewed image assets. No network retrieval or shared-file replacement."""
import hashlib
from pathlib import Path
import re

EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

def asset_name(data, suffix):
    suffix = suffix.lower()
    if suffix not in EXTENSIONS or not data or len(data) > 50 * 1024 * 1024:
        raise ValueError("unsupported or oversized image")
    valid = {
        ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"),
        ".jpeg": data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"),
        ".gif": data.startswith((b"GIF87a", b"GIF89a")),
        ".webp": data[:4] == b"RIFF" and data[8:12] == b"WEBP",
    }
    if not valid[suffix]:
        raise ValueError("image signature mismatch")
    # Decode when Pillow is installed; mandatory visual review remains separate.
    try:
        from PIL import Image
    except ImportError:
        pass
    else:
        import io
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 40_000_000:
                raise ValueError("image dimensions exceed limit")
            image.verify()
    return "assets/reviewed/" + hashlib.sha256(data).hexdigest() + (".jpg" if suffix == ".jpeg" else suffix)

IMAGE = re.compile(r"(!\[[^\]\n]*\]\()([^\s)\n]+)([^)\n]*\))")

def rewrite_images(text, mapping):
    """Replace exact approved inline image targets, preserve alt text and attributes."""
    return IMAGE.sub(lambda match: match[1]+mapping.get(match[2],match[2])+match[3],text)

def image_targets(text):
    return [m[2] for m in IMAGE.finditer(text)]

ATTACHMENTS={".txt",".csv",".json",".pdf"}
def reviewed_asset_name(data,suffix):
    suffix=suffix.lower()
    if suffix in EXTENSIONS:
        return asset_name(data,suffix)
    if suffix not in ATTACHMENTS or not data or len(data)>50*1024*1024:
        raise ValueError("unsupported or oversized reviewed attachment")
    if suffix==".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("invalid PDF attachment")
    else:
        text=data.decode("utf-8")
        if "\x00" in text:
            raise ValueError("binary text attachment")
        if suffix==".json":
            import json
            json.loads(text)
    return "assets/reviewed/"+hashlib.sha256(data).hexdigest()+suffix

REFERENCE=re.compile(r"(!?\[[^\]\n]*\]\()([^\s)\n]+)([^)\n]*\))")
def rewrite_references(text,mapping):
    def replace(m):
        target,sep,fragment=m[2].partition("#")
        return m[1]+mapping.get(target,target)+sep+fragment+m[3]
    return REFERENCE.sub(replace,text)
