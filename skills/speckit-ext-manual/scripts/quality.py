"""Deterministic checks; semantic review and real execution remain required."""
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote

from manual import safe, sha, read_json

class RenderedHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids=set()
        self.duplicates=set()
        self.links=[]
    def handle_starttag(self, tag, attrs):
        values=dict(attrs)
        if values.get("id"):
            key=values["id"]
            if key in self.ids:
                self.duplicates.add(key)
            self.ids.add(key)
        if tag=="a" and values.get("href","").startswith("#"):
            self.links.append(unquote(values["href"][1:]))

def verify_rendered_html(path):
    parser=RenderedHTML()
    parser.feed(path.read_text(encoding="utf-8"))
    missing={x for x in parser.links if x and x not in parser.ids}
    if missing or parser.duplicates:
        raise ValueError("rendered HTML has missing or duplicate anchors")

def asset_audit(m):
    """Identify candidates for review; never remove chapters or assets automatically."""
    entries=m.registry()["chapters"]
    groups=defaultdict(list)
    issues=[]
    for ident,entry in entries.items():
        path=safe(m.root,entry["source"])
        if not path.is_file():
            issues.append({"id":ident,"issue":"missing chapter source"})
            continue
        text=path.read_text(encoding="utf-8")
        # Exact normalized duplicates within a role and language, not semantic equivalence.
        normalized=re.sub(r"\s+"," ",text).strip().casefold()
        groups[(entry["role"],entry["lang"],sha(normalized.encode("utf-8")))].append(ident)
        if not entry.get("routes") and not entry.get("specs"):
            issues.append({"id":ident,"issue":"no route or Spec association; review legacy applicability"})
    duplicates=[sorted(ids) for ids in groups.values() if len(ids)>1]
    unregistered=[]
    for path in sorted(safe(m.root,"chapters").glob("*.md")):
        if path.stem not in entries:
            unregistered.append(path.relative_to(m.root).as_posix())
    return {"status":"REVIEW_REQUIRED","duplicate_candidates":duplicates,
            "association_issues":issues,"unregistered_chapters":unregistered}

def privacy_issues(text, patterns):
    """Report rule IDs only, never detected secret values."""
    if not isinstance(patterns,dict):
        raise ValueError("sensitive_patterns must be a map of IDs to regexes")
    findings=[]
    for ident,pattern in patterns.items():
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",ident) or not isinstance(pattern,str) or len(pattern)>500:
            raise ValueError("invalid sensitive pattern configuration")
        try:
            matched=re.search(pattern,text)
        except re.error as exc:
            raise ValueError("invalid sensitive regex: "+ident) from exc
        if matched:
            findings.append("configured sensitive pattern: "+ident)
    return findings
