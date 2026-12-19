#!/usr/bin/env python3
"""Parse saved research pages (HTML snapshots or live-page HTML) into a
structure-aware, zone-tagged, block-anchored page model.

Python 3 stdlib only. Writes:
  <work>/pages.json      list of page records (one per HTML file)
  <work>/page_index.json page_id -> summary (title, meta, counts, signals)

Design goals (scientific browser capture):
  * current paper metadata is separated from reference lists / related-article
    sidebars / navigation / footers (zone tagging + DOM path for every block);
  * every extracted text block has a stable id, section, DOM path and text hash;
  * figures/tables form input fields / iframes / permission signals are recorded
    so the Agent can locate, operate and explain failures;
  * no network access, no external packages, no invented content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

sys.dont_write_bytecode = True
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from srclib import jdump, jload, norm_ws, sha256_file, walk_files

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr"}
SKIP_TEXT = {"script", "style", "noscript", "template", "svg", "canvas"}
BLOCK_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "figcaption",
              "caption", "dt", "dd", "pre", "td", "th", "tr", "div", "section", "article",
              "table", "figure", "aside", "nav", "footer", "header", "main", "body", "ul", "ol"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
REGEX_REFS = re.compile(r"(^|[\s_-])(references?|bibliography|ref[-_ ]?list|literature[-_ ]?cited|"
                        r"cited[-_ ]?by|works[-_ ]?cited|参考文献)($|[\s_-])", re.I)
REGEX_EXCLUDE = re.compile(r"(^|[\s_-])(sidebar|aside|related|recommend\w*|footer|nav|navbar|menu|"
                           r"breadcrumb|advert\w*|promo\w*|share|sharing|cookie|banner|toolbar|"
                           r"toc|metrics|altmetric|funding|supplement\w*|popup|modal|newsletter|"
                           r"social|search|login|paywall)([\s_-]|$)", re.I)
REGEX_MAIN = re.compile(r"(article[-_ ]?body|articleBody|full[-_ ]?text|fulltext|main[-_ ]?content|"
                        r"article[-_ ]?content|paper[-_ ]?body|manuscript|content[-_ ]?body|"
                        r"entry[-_ ]?content|post[-_ ]?content)", re.I)
ACCESS_PATTERNS = {
    "login_wall": re.compile(r"(sign in|log in|login|登录|注册).{0,40}(to continue|to view|required|"
                             r"access|下载|查看)", re.I),
    "paywall": re.compile(r"(purchase (pdf|article)|rent this article|buy (article|pdf)|subscribe to "
                          r"(read|view|continue)|access through your institution|查看全文|购买)", re.I),
    "captcha": re.compile(r"(captcha|verify you are human|cloudflare|are you a robot|人机验证)", re.I),
    "forbidden": re.compile(r"(403 forbidden|access denied|not authorised|not authorized|无权限|拒绝访问)", re.I),
    "rate_limited": re.compile(r"(429 too many requests|rate limit exceeded|too many requests)", re.I),
    "timeout": re.compile(r"(504 gateway time-?out|request timed out|timed out)", re.I),
    "js_required": re.compile(r"(enable javascript|javascript is required|需要启用 javascript)", re.I),
}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "line")

    def __init__(self, tag, attrs=None, parent=None, line=0):
        self.tag = (tag or "").lower()
        self.attrs = {k.lower(): (v if v is not None else "") for k, v in (attrs or [])}
        self.children = []
        self.parent = parent
        self.line = line


class DomBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack = [self.root]

    def _close_to(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return True
        return False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        top = self.stack[-1]
        if tag in {"p", "h1", "h2", "h3", "h4", "h5", "h6", "div", "section", "article", "ul", "ol",
                   "table", "figure", "main", "aside", "nav", "footer", "header", "blockquote", "pre"}:
            while len(self.stack) > 1 and self.stack[-1].tag == "p":
                self.stack.pop()
        if tag in {"li"}:
            while len(self.stack) > 1 and self.stack[-1].tag in {"li"}:
                self.stack.pop()
        if tag in {"td", "th"}:
            while len(self.stack) > 1 and self.stack[-1].tag in {"td", "th"}:
                self.stack.pop()
        if tag in {"dt", "dd"}:
            while len(self.stack) > 1 and self.stack[-1].tag in {"dt", "dd"}:
                self.stack.pop()
        node = Node(tag, attrs, parent=self.stack[-1], line=self.getpos()[0])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag.lower(), attrs, parent=self.stack[-1], line=self.getpos()[0])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


# ------------------------------------------------------------------ tree helpers
def text_of(node, skip=SKIP_TEXT, limit=2_000_000):
    parts = []

    def rec(n):
        if isinstance(n, str):
            parts.append(n)
            return
        if n.tag in skip:
            return
        if n.tag in {"br", "hr"}:
            parts.append("\n")
            return
        for c in n.children:
            rec(c)
        if n.tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section",
                     "article", "figcaption", "caption", "blockquote", "pre", "td", "th"}:
            parts.append(" ")

    rec(node)
    s = unescape("".join(parts))
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s[:limit].strip()


def iter_nodes(node, skip=None):
    skip = skip or set()
    if isinstance(node, str):
        return
    if node.tag in skip:
        return
    yield node
    for c in node.children:
        yield from iter_nodes(c, skip)


def kids(node, tag=None):
    out = []
    for c in node.children:
        if isinstance(c, Node) and (tag is None or c.tag == tag):
            out.append(c)
    return out


def classes(n):
    return n.attrs.get("class", "") + " " + n.attrs.get("id", "")


def dom_path(node):
    chain = []
    cur = node
    while cur is not None and cur.tag != "#document":
        par = cur.parent
        idx = 1
        if par is not None:
            same = [c for c in par.children if isinstance(c, Node) and c.tag == cur.tag]
            try:
                idx = same.index(cur) + 1
            except ValueError:
                idx = 1
        seg = cur.tag
        if cur.attrs.get("id"):
            seg += "#" + re.sub(r"[^\w\-.:]", "", cur.attrs["id"])[:60]
        else:
            seg += f":nth-of-type({idx})"
        chain.append(seg)
        cur = par
    return " > ".join(reversed(chain))


def attr(node, name):
    return node.attrs.get(name, "") if isinstance(node, Node) else ""


# ------------------------------------------------------------------ zones
def node_zone(node, main_node):
    """Zone = references | sidebar | nav | footer | main | body."""
    cur = node
    refs = None
    side = None
    nav = None
    footer = None
    while cur is not None and cur.tag != "#document":
        tag = cur.tag
        ident = classes(cur)
        role = attr(cur, "role").lower()
        if refs is None and (REGEX_REFS.search(" " + ident + " ") or
                             (tag == "section" and "ref" in ident.lower())):
            refs = cur
        if side is None and (tag == "aside" or role == "complementary" or
                             REGEX_EXCLUDE.search(" " + ident + " ")):
            side = cur
        if nav is None and (tag == "nav" or role == "navigation"):
            nav = cur
        if footer is None and (tag == "footer" or role == "contentinfo"):
            footer = cur
        cur = cur.parent
    if refs is not None:
        return "references"
    if footer is not None:
        return "footer"
    if nav is not None:
        return "nav"
    if side is not None:
        return "sidebar"
    if main_node is not None:
        cur = node
        while cur is not None:
            if cur is main_node:
                return "main"
            cur = cur.parent
    return "body"


def choose_main(root):
    """Pick the article/main container; never a references/sidebar container."""
    body = None
    for n in iter_nodes(root, {"script", "style"}):
        if n.tag == "body":
            body = n
            break
    if body is None:
        body = root
    candidates = []
    for n in iter_nodes(body, {"script", "style", "nav", "footer"}):
        z = node_zone(n, None)
        if z in {"references", "sidebar", "nav", "footer"}:
            continue
        score = 0.0
        if n.tag == "article":
            score += 40
        if n.tag == "main" or attr(n, "role").lower() == "main":
            score += 35
        if REGEX_MAIN.search(" " + classes(n) + " "):
            score += 30
        if n.tag in {"body", "html"}:
            score -= 10
        txt = text_of(n)
        score += min(len(txt) / 200.0, 60)
        if any(k.tag in {"h1", "h2", "h3"} for k in iter_nodes(n, {"script", "style"})):
            score += 5
        if re.search(r"\babstract\b|摘要", txt[:3000], re.I):
            score += 8
        candidates.append((score, len(txt), n))
    if not candidates:
        return body
    candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)
    best = candidates[0][2]
    if text_of(best).strip() == "" and text_of(body).strip():
        return body
    return best


# ------------------------------------------------------------------ blocks
def collect_blocks(main_node):
    """Collect leaf block-level chunks in document order (no duplication)."""
    blocks = []

    def has_block_child(n):
        for c in n.children:
            if isinstance(c, Node) and c.tag in BLOCK_TAGS and text_of(c).strip():
                return True
        return False

    def rec(n, section):
        if isinstance(n, str):
            return
        if n.tag in SKIP_TEXT:
            return
        if n.tag in {"nav", "footer", "aside"}:
            return
        if n is not main_node:
            ident = " " + classes(n) + " "
            if REGEX_REFS.search(ident) or REGEX_EXCLUDE.search(ident):
                return
        if n.tag in HEADING_TAGS:
            t = norm_ws(text_of(n))
            if t:
                blocks.append({"node": n, "tag": n.tag, "text": t, "section": section,
                               "heading": bool(re.match(r"^\d+(\.\d+)*\s", t)) or n.tag in {"h1", "h2", "h3"}})
                return
            return
        if n.tag in {"script", "style", "noscript", "template", "svg", "button", "select",
                     "option", "textarea", "input", "label", "form"}:
            return
        if n.tag == "li" and has_block_child(n):
            # a list item with paragraph children: recurse into children rather than duplicate
            cur = section
            for c in n.children:
                if isinstance(c, Node):
                    rec(c, cur)
            return
        if n.tag in BLOCK_TAGS and not has_block_child(n):
            t = norm_ws(text_of(n))
            if t:
                blocks.append({"node": n, "tag": n.tag, "text": t, "section": section})
            return
        for c in n.children:
            rec(c, section)

    rec(main_node, "")
    # assign ids/section tracking in order
    out = []
    cur_section = ""
    for i, b in enumerate(blocks, start=1):
        text = b["text"]
        if b["tag"] in HEADING_TAGS:
            cur_section = text
        bid = f"b{i:04d}"
        out.append({
            "block_id": bid,
            "tag": b["tag"],
            "section": cur_section if b["tag"] not in HEADING_TAGS else text,
            "text": text,
            "dom_path": dom_path(b["node"]),
            "classes": (" ".join(x for x in (attr(b["node"], "class"), attr(b["node"], "id")) if x))[:120],
            "line": b["node"].line,
            "text_sha1": hashlib.sha1(norm_ws(text).encode("utf-8")).hexdigest()[:16],
            "heading": b["tag"] in HEADING_TAGS,
        })
    return out


def build_figure_table(blocks):
    figs, tables = [], []
    fig_re = re.compile(r"^(?:supplementary\s+)?(fig(?:ure)?\.?|scheme|chart)\s*([A-Za-z]?\d+[A-Za-z]?)"
                        r"[\s:.\-–—]", re.I)
    tab_re = re.compile(r"^(?:supplementary\s+)?(tab(?:le)?\.?)\s*([A-Za-z]?\d+[A-Za-z]?)"
                        r"[\s:.\-–—]", re.I)
    for b in blocks:
        t = b["text"]
        m = fig_re.match(t) or tab_re.match(t)
        if not m:
            continue
        kind = "figure" if fig_re.match(t) else "table"
        label_kind = "Figure" if kind == "figure" else "Table"
        label = f"{label_kind} {m.group(2).upper()}"
        rec = {
            "label": label,
            "kind": kind,
            "caption": t[:600],
            "section": b["section"],
            "locator": f"{b['block_id']}@{0}-{min(len(t), 120)}",
            "quote": t[:220],
            "dom_path": b["dom_path"],
            "figure_label": m.group(1),
            "number": m.group(2),
            "anchor_fingerprint": {"prefix": norm_ws(t)[:60],
                                   "sha1": hashlib.sha1(norm_ws(t).encode("utf-8")).hexdigest()[:16]},
        }
        (figs if kind == "figure" else tables).append(rec)
    return figs, tables


# ------------------------------------------------------------------ metadata
def get_meta(root):
    meta = {"name": {}, "property": {}, "http-equiv": {}, "itemprop": {}, "raw": []}
    for n in iter_nodes(root, {"script", "style"}):
        if n.tag == "meta":
            key = (attr(n, "name") or attr(n, "property") or attr(n, "itemprop") or "").strip().lower()
            val = attr(n, "content")
            if key and val:
                meta["raw"].append({"key": key, "value": val, "dom_path": dom_path(n)})
                bucket = "property" if attr(n, "property") else ("itemprop" if attr(n, "itemprop") else "name")
                meta[bucket].setdefault(key, []).append(val)
        elif n.tag == "link":
            rel = attr(n, "rel").lower()
            if rel in {"canonical", "alternate", "citation_pdf_url", "license", "stylesheet"}:
                meta.setdefault("links", []).append({
                    "rel": rel, "type": attr(n, "type"), "href": attr(n, "href"),
                    "title": attr(n, "title"), "dom_path": dom_path(n)})
    return meta


def get_jsonld(root):
    out = []
    for idx, n in enumerate(iter_nodes(root, {"script", "style"})):
        if n.tag == "script" and "ld+json" in attr(n, "type").lower():
            raw = text_of(n, skip=set())
            try:
                data = json.loads(raw)
            except Exception:
                continue
            items = [data]
            if isinstance(data, dict) and "@graph" in data:
                items = data["@graph"] if isinstance(data["@graph"], list) else [data["@graph"]]
            elif isinstance(data, list):
                items = data
            for j, it in enumerate(items):
                if isinstance(it, dict):
                    out.append({"index": len(out), "script_index": idx, "json_path": f"$[{j}]",
                                "types": it.get("@type"), "data": it,
                                "dom_path": dom_path(n), "bytes": len(raw)})
    return out


def extract_references(root, main_node):
    """Reference list entries with container evidence. Never merged into main."""
    entries = []
    containers = []
    for n in iter_nodes(root, {"script", "style"}):
        zone = node_zone(n, main_node)
        ident = (attr(n, "id") + " " + attr(n, "class")).strip()
        is_ref_container = zone == "references" or bool(REGEX_REFS.search(" " + ident + " "))
        if not is_ref_container:
            continue
        if n.tag not in {"section", "div", "ol", "ul", "aside", "article", "main"}:
            continue
        # only top-level-ish containers (avoid nested duplicates)
        parent_zone_ref = n.parent is not None and node_zone(n.parent, main_node) == "references"
        if parent_zone_ref:
            continue
        lis = [x for x in iter_nodes(n, {"script", "style"}) if x.tag == "li"]
        raws = []
        if lis:
            raws = [(li, norm_ws(text_of(li))) for li in lis]
        else:
            for p in iter_nodes(n, {"script", "style"}):
                if p.tag in {"p", "div"} and p.children and not any(
                        isinstance(c, Node) and c.tag in {"p", "div"} and text_of(c).strip()
                        for c in p.children):
                    t = norm_ws(text_of(p))
                    if t:
                        raws.append((p, t))
        raws = [(node, t) for node, t in raws if t]
        if len(raws) < 1:
            continue
        containers.append({"tag": n.tag, "id": attr(n, "id"), "class": attr(n, "class"),
                           "dom_path": dom_path(n), "n_entries": len(raws),
                           "detected_by": "zone/regex"})
        for node, t in raws:
            if len(t) < 15 or len(t) > 3000:
                continue
            entries.append({"index": len(entries) + 1, "raw": t,
                            "dom_path": dom_path(node), "container": dom_path(n)})
    return entries, containers


def extract_figures(root, main_node, blocks):
    """Figure/table captions inside the main zone (plus their DOM paths)."""
    figs, tables = build_figure_table(blocks)
    labels = {(f["label"], f["quote"]) for f in figs + tables}
    for n in iter_nodes(root, {"script", "style"}):
        if n.tag in {"figcaption", "caption"}:
            t = norm_ws(text_of(n))
            if not t:
                continue
            m = re.match(r"^(?:(supplementary)\s+)?(fig(?:ure)?\.?|table|scheme|chart|tab\.?)\s*"
                         r"([A-Za-z]?\d+[A-Za-z]?)[\s:.\-–—]", t, re.I)
            if not m:
                continue
            kind = "table" if m.group(2).lower().startswith("tab") else "figure"
            label = ("Table " if kind == "table" else "Figure ") + m.group(3).upper()
            if any(x[0] == label and norm_ws(t[:220]) == x[1] for x in labels):
                continue
            rec = {"label": label, "kind": kind, "caption": t[:600], "section": "",
                   "locator": "", "quote": t[:220], "dom_path": dom_path(n),
                   "figure_label": m.group(2), "number": m.group(3),
                   "anchor_fingerprint": {"prefix": norm_ws(t)[:60],
                                          "sha1": hashlib.sha1(norm_ws(t).encode("utf-8")).hexdigest()[:16]}}
            (tables if kind == "table" else figs).append(rec)
    return figs, tables


def extract_forms(root):
    forms = []
    for n in iter_nodes(root, {"script", "style"}):
        if n.tag != "form":
            continue
        fields = []
        for f in iter_nodes(n, {"script", "style", "form"}):
            if f.tag in {"input", "textarea", "select"}:
                fields.append({"tag": f.tag, "name": attr(f, "name"), "id": attr(f, "id"),
                               "type": attr(f, "type") or ("textarea" if f.tag == "textarea" else "select"),
                               "value": attr(f, "value"), "required": "required" in f.attrs,
                               "placeholder": attr(f, "placeholder"), "dom_path": dom_path(f),
                               "options": [norm_ws(text_of(o)) for o in iter_nodes(f) if o.tag == "option"][:30]
                               if f.tag == "select" else []})
        buttons = [{"text": norm_ws(text_of(b)), "type": attr(b, "type"), "name": attr(b, "name"),
                    "value": attr(b, "value"), "dom_path": dom_path(b)}
                   for b in iter_nodes(n, {"script", "style"}) if b.tag == "button"]
        forms.append({"action": attr(n, "action"), "method": attr(n, "method") or "get",
                      "id": attr(n, "id"), "class": attr(n, "class"), "dom_path": dom_path(n),
                      "fields": fields, "buttons": buttons})
    return forms


def extract_iframes(root):
    frames = []
    for n in iter_nodes(root, {"script", "style"}):
        if n.tag == "iframe":
            src = attr(n, "src")
            same = (not src) or src.startswith("#") or src.startswith("/") and not src.startswith("//")
            frames.append({"src": src, "title": attr(n, "title"), "name": attr(n, "name"),
                           "sandbox": attr(n, "sandbox"), "srcdoc_present": "srcdoc" in n.attrs,
                           "dom_path": dom_path(n), "same_origin_likely": bool(same),
                           "access_note": "same-origin/srcdoc: readable from parent page" if same
                           else "cross-origin: content not readable from parent DOM; must be fetched "
                                "separately or reported as inaccessible"})
    return frames


def extract_actions(root, limit=200):
    out = []
    for n in iter_nodes(root, {"script", "style"}):
        if n.tag in {"a", "button", "input"} and len(out) < limit:
            t = norm_ws(text_of(n)) if n.tag != "input" else attr(n, "value")
            if n.tag == "a":
                out.append({"tag": "a", "text": t[:120], "href": attr(n, "href")[:500],
                            "rel": attr(n, "rel"), "target": attr(n, "target"),
                            "aria_label": attr(n, "aria-label"), "dom_path": dom_path(n)})
            else:
                out.append({"tag": n.tag, "text": t[:120], "type": attr(n, "type"),
                            "name": attr(n, "name"), "id": attr(n, "id"),
                            "aria_label": attr(n, "aria-label"), "dom_path": dom_path(n)})
    return out


def detect_signals(root, page_text):
    hay = page_text[:20000]
    sig = {}
    for k, rx in ACCESS_PATTERNS.items():
        m = rx.search(hay)
        if m:
            sig[k] = {"matched": m.group(0)[:120], "offset": m.start()}
    if not sig:
        sig = {"ok": {"matched": "no access-blocking pattern in visible text"}}
    return sig


def parse_page(path: Path, page_id: str):
    raw = path.read_text(encoding="utf-8", errors="replace")
    parser = DomBuilder()
    try:
        parser.feed(raw)
        parser.close()
    except Exception:
        pass
    root = parser.root
    main_node = choose_main(root)
    blocks = collect_blocks(main_node)
    main_text = "\n".join(b["text"] for b in blocks)
    refs, ref_containers = extract_references(root, main_node)
    figs, tables = extract_figures(root, main_node, blocks)
    page = {
        "page_id": page_id,
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "title_tag": norm_ws(text_of(next((n for n in iter_nodes(root) if n.tag == "title"), Node("title")))),
        "lang": attr(next((n for n in iter_nodes(root) if n.tag == "html"), Node("html")), "lang"),
        "canonical": next((l["href"] for l in get_meta(root).get("links", []) if l["rel"] == "canonical"), ""),
        "meta": get_meta(root),
        "jsonld": get_jsonld(root),
        "main_dom_path": dom_path(main_node),
        "main_tag": main_node.tag,
        "blocks": blocks,
        "n_blocks": len(blocks),
        "headings": [{"text": b["text"], "level": b["tag"], "block_id": b["block_id"],
                      "dom_path": b["dom_path"]} for b in blocks if b["heading"]],
        "references": refs,
        "reference_containers": ref_containers,
        "figures": figs,
        "tables": tables,
        "forms": extract_forms(root),
        "iframes": extract_iframes(root),
        "actions": extract_actions(root),
        "zones": {"references_entries": len(refs), "main_blocks": len(blocks),
                  "excluded_sidebar_blocks": sum(1 for n in iter_nodes(root)
                                                 if n.tag in BLOCK_TAGS and node_zone(n, main_node) == "sidebar"
                                                 and not any(isinstance(c, Node) and c.tag in BLOCK_TAGS
                                                             for c in n.children))},
        "signals": detect_signals(root, main_text),
        "main_text_chars": len(main_text),
    }
    return page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--html", action="append", default=[], help="explicit HTML files (repeatable)")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    if a.html:
        files = [Path(x) for x in a.html]
    else:
        files = [p for p in walk_files(inp) if p.suffix.lower() in {".html", ".htm"}]
        # prefer live-captured snapshots in work/pages if present
        pages_dir = work / "pages"
        if pages_dir.is_dir():
            extra = [p for p in sorted(pages_dir.glob("*.html"))]
            if extra:
                files = extra
    pages = []
    for i, p in enumerate(files, start=1):
        label = a.label if a.label and len(files) == 1 else (p.stem[:40] or f"page{i}")
        pid = f"P{i}"
        try:
            page = parse_page(p, pid)
            page["label"] = label
            pages.append(page)
        except Exception as e:  # noqa: BLE001
            pages.append({"page_id": pid, "path": str(p), "label": label, "parse_error": f"{type(e).__name__}: {e}"})
    old = jload(work / "pages.json", []) or []
    by_hash = {x.get("sha256"): x for x in old if isinstance(x, dict) and x.get("sha256")}
    for p in pages:
        if p.get("sha256") and p["sha256"] in by_hash:
            p["page_id"] = by_hash[p["sha256"]].get("page_id", p["page_id"])
    # rebuild ids consistently (avoid duplicates across runs)
    seen = {}
    out = []
    for p in pages:
        key = p.get("sha256") or p.get("path")
        if key in seen:
            continue
        seen[key] = True
        out.append(p)
    jdump(work / "pages.json", out)
    index = [{"page_id": p.get("page_id"), "label": p.get("label"), "path": p.get("path"),
              "sha256": (p.get("sha256") or "")[:16],
              "title": next((b["text"] for b in p.get("blocks", []) if b.get("tag") == "h1"), ""),
              "main_tag": p.get("main_tag"), "main_chars": p.get("main_text_chars"),
              "blocks": p.get("n_blocks"), "references": len(p.get("references", [])),
              "figures": [f["label"] for f in p.get("figures", [])],
              "tables": [t["label"] for t in p.get("tables", [])],
              "forms": len(p.get("forms", [])), "iframes": len(p.get("iframes", [])),
              "signals": sorted(p.get("signals", {}).keys()),
              "parse_error": p.get("parse_error", "")}
             for p in out]
    jdump(work / "page_index.json", index)
    print(f"PAGES {len(out)}")
    for x in index:
        print(f"  {x['page_id']} {x['label']} main={x['main_tag']} chars={x['main_chars']} "
              f"blocks={x['blocks']} refs={x['references']} figs={x['figures']} forms={x['forms']} "
              f"iframes={x['iframes']} signals={x['signals']}" + (f" ERROR={x['parse_error']}" if x['parse_error'] else ""))
    print("WROTE", work / "pages.json", work / "page_index.json")


if __name__ == "__main__":
    main()
