"""Finds the main text and pictures of a web page, leaving out menus, footers, ads and cookie banners.

Standard library only. The page is parsed into a small tree, every block is scored by how much
real text it holds (long paragraphs score, link lists don't), and the best block is kept.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "math", "iframe", "canvas", "object", "embed",
             "select", "option", "button", "input", "textarea", "dialog"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
DROP_TAGS = {"nav", "footer", "aside", "menu"}
BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre", "figcaption", "td", "th", "dt", "dd"}
JUNK = re.compile(r"(^|[\s_-])(nav|navbar|menu|footer|sidebar|side-bar|comment|comments|share|sharing|social|related|"
                  r"recommend|promo|advert|advertisement|ads?|sponsor|cookie|consent|banner|subscribe|newsletter|"
                  r"breadcrumbs?|popup|modal|signup|login|paywall|toolbar|skip|masthead|widget|outbrain|taboola)"
                  r"($|[\s_-])", re.I)
GOOD = re.compile(r"(article|content|post|entry|story|main|body|text|blog|prose|markdown|mw-parser-output)", re.I)


@dataclass
class Node:
    tag: str
    attrs: dict
    parent: "Node | None" = None
    kids: list = field(default_factory=list)   # Node or str

    def attr(self, k: str) -> str:
        return self.attrs.get(k) or ""


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.cur = self.root
        self.skip = 0
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False
        self.jsonld: list[str] = []
        self._ld = None

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"])
            return
        if tag == "title":
            self._in_title = True
        if tag == "script" and "ld+json" in a.get("type", ""):
            self._ld = []
        if self.skip or tag in SKIP_TAGS:
            if tag not in VOID:
                self.skip += 1
            return
        node = Node(tag, a, self.cur)
        self.cur.kids.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        if self.skip:
            return
        if tag in SKIP_TAGS and tag not in VOID:
            return                     # <iframe/>, <svg/>: nothing inside to skip
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.cur.tag == tag:
            self.cur = self.cur.parent or self.root

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._ld is not None:
            self.jsonld.append("".join(self._ld))
            self._ld = None
        if self.skip:
            if tag in SKIP_TAGS or tag not in VOID:
                self.skip -= 1
            return
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent or self.root

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._ld is not None:
            self._ld.append(data)
            return
        if not self.skip and data:
            self.cur.kids.append(data)


def _text(n: Node) -> str:
    out = []
    stack = [n]
    while stack:
        x = stack.pop()
        if isinstance(x, str):
            out.append(x)
        elif x.tag == "br":
            out.append("\n")
        else:
            stack.extend(reversed(x.kids))
    return re.sub(r"[ \t\r\f\v]+", " ", "".join(out)).strip()


def _junk(n: Node) -> bool:
    if n.tag in DROP_TAGS:
        return True
    if n.attr("aria-hidden") == "true" or "display:none" in n.attr("style").replace(" ", ""):
        return True
    if n.attr("role") in ("navigation", "banner", "contentinfo", "complementary", "dialog", "alert"):
        return True
    if n.tag == "header" and not (n.parent and n.parent.tag == "article"):
        return True
    ident = f"{n.attr('id')} {n.attr('class')}"
    return bool(JUNK.search(ident)) and not GOOD.search(n.attr("id"))


def _walk(n: Node):
    for k in n.kids:
        if isinstance(k, Node):
            yield k
            yield from _walk(k)


def _score(n: Node) -> float:
    """Text in real paragraphs, less what sits inside links."""
    para = link = 0
    for d in _walk(n):
        if d.tag in ("p", "pre", "blockquote", "li", "td", "dd") and not any(isinstance(k, Node) and k.tag == "p" for k in d.kids):
            t = len(_text(d))
            if d.tag == "p" and t > 40:
                para += t
            elif t > 80:
                para += t * 0.5
        elif d.tag == "a":
            link += len(_text(d))
    score = para - link * 0.6
    ident = f"{n.attr('id')} {n.attr('class')} {n.tag}"
    if n.tag in ("article", "main") or n.attr("role") == "main" or n.attr("itemprop") == "articleBody":
        score *= 1.4
    elif GOOD.search(ident):
        score *= 1.15
    return score


def _best_src(img: Node, base: str) -> str:
    cands = []
    for key in ("srcset", "data-srcset"):
        for part in img.attr(key).split(","):
            bits = part.strip().split()
            if not bits:
                continue
            w = 0
            if len(bits) > 1 and bits[1][:-1].replace(".", "", 1).isdigit():
                n = float(bits[1][:-1])
                w = n * (1000 if bits[1].endswith("x") else 1)
            cands.append((w, bits[0]))
    if cands:
        return urljoin(base, max(cands)[1])
    for key in ("data-src", "data-original", "data-lazy-src", "data-url", "src"):
        v = img.attr(key).strip()
        if v and not v.startswith("data:"):
            return urljoin(base, v)
    return ""


def _num(v: str) -> int:
    m = re.match(r"\s*(\d+)", v or "")
    return int(m.group(1)) if m else 0


@dataclass
class Page:
    url: str
    title: str
    site: str
    blocks: list = field(default_factory=list)      # (kind, text) or ("img", index)
    images: list = field(default_factory=list)      # dicts: url, alt, width, height
    description: str = ""

    @property
    def words(self) -> int:
        return sum(len(t.split()) for k, t in self.blocks if k != "img")

    def to_dict(self) -> dict:
        return {"url": self.url, "title": self.title, "site": self.site, "words": self.words,
                "pictures": len(self.images), "description": self.description}


def _clean_title(title: str, site: str) -> str:
    t = " ".join(html.unescape(title or "").split())
    for sep in (" | ", " - ", " — ", " – ", " · ", " :: "):
        if sep in t:
            head, _, tail = t.rpartition(sep)
            if head and (site.lower() in tail.lower() or len(tail) < 30 and len(head) > len(tail)):
                t = head
    return t.strip()


def extract(markup: str, url: str) -> Page:
    p = _Tree()
    try:
        p.feed(markup)
        p.close()
    except Exception:  # noqa: BLE001 — broken HTML: keep what was parsed
        pass
    host = (urlsplit(url).hostname or "").lower()
    base = url
    for d in _walk(p.root):
        if d.tag == "base" and d.attr("href"):
            base = urljoin(url, d.attr("href"))
            break
    site = p.meta.get("og:site_name") or host.removeprefix("www.")
    title = p.meta.get("og:title") or p.title
    h1 = next((d for d in _walk(p.root) if d.tag == "h1"), None)
    if not title and h1 is not None:
        title = _text(h1)
    title = _clean_title(title, site) or host
    desc = " ".join((p.meta.get("og:description") or p.meta.get("description") or "").split())

    # strip boilerplate, then pick the block with the most real text
    def prune(n: Node):
        n.kids = [k for k in n.kids if isinstance(k, str) or not _junk(k)]
        for k in n.kids:
            if isinstance(k, Node):
                prune(k)
    body = next((d for d in _walk(p.root) if d.tag == "body"), p.root)
    prune(body)
    best, best_score = body, _score(body) * 0.85
    for d in _walk(body):
        if d.tag in ("article", "main", "section", "div", "td") or d.attr("role") == "main":
            s = _score(d)
            if s > best_score:
                best, best_score = d, s

    page = Page(url=url, title=title, site=site, description=desc)
    seen_img: set[str] = set()

    def add_img(n: Node):
        src = _best_src(n, base)
        low = src.lower().split("?")[0]
        if not src or src in seen_img or low.endswith((".svg", ".ico")) or "pixel" in low or "spacer" in low:
            return
        seen_img.add(src)
        page.images.append({"url": src, "alt": " ".join(n.attr("alt").split()),
                            "width": _num(n.attr("width")), "height": _num(n.attr("height"))})
        page.blocks.append(("img", str(len(page.images))))

    def emit(n: Node):
        for k in n.kids:
            if isinstance(k, str):
                continue
            tag = k.tag
            if tag == "img":
                add_img(k)
            elif tag in ("picture", "figure"):
                img = next((d for d in _walk(k) if d.tag == "img"), None)
                if img is not None:
                    if tag == "picture" and not img.attr("srcset"):
                        src = next((d for d in _walk(k) if d.tag == "source" and d.attr("srcset")), None)
                        if src is not None:
                            img.attrs["srcset"] = src.attr("srcset")
                    add_img(img)
                cap = next((d for d in _walk(k) if d.tag == "figcaption"), None)
                if cap is not None and _text(cap):
                    page.blocks.append(("meta", _text(cap)))
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                t = _text(k)
                if t:
                    page.blocks.append((tag, t))
            elif tag in ("p", "dd", "dt", "figcaption"):
                imgs = [d for d in _walk(k) if d.tag == "img"]
                t = _text(k)
                if t:
                    page.blocks.append(("p", t))
                for i in imgs:
                    add_img(i)
            elif tag == "li":
                t = _text(k)
                if t:
                    page.blocks.append(("li", t))
            elif tag == "blockquote":
                t = _text(k)
                if t:
                    page.blocks.append(("quote", t))
            elif tag == "pre":
                t = "".join(x if isinstance(x, str) else _text(x) for x in k.kids).strip("\n")
                if t:
                    page.blocks.append(("pre", t))
            elif tag == "table":
                for row in (d for d in _walk(k) if d.tag == "tr"):
                    cells = [_text(c) for c in row.kids if isinstance(c, Node) and c.tag in ("td", "th")]
                    if any(cells):
                        page.blocks.append(("p", "\t".join(cells)))
            else:
                has_block = any(d.tag in BLOCKS or d.tag in ("img", "table", "picture", "figure") for d in _walk(k))
                if has_block:
                    emit(k)
                else:
                    t = _text(k)
                    if len(t) > 60:
                        page.blocks.append(("p", t))

    emit(best)
    # the page title goes on top once; drop a repeat of it as the first heading
    if page.blocks and page.blocks[0][0] in ("h1", "h2") and page.blocks[0][1].strip().lower() == page.title.lower():
        page.blocks.pop(0)
    # thin pages (apps that build themselves with JavaScript): fall back to the description
    if page.words < 30 and desc:
        page.blocks.insert(0, ("p", desc))
    og = p.meta.get("og:image") or p.meta.get("twitter:image")
    if og and not page.images:
        page.images.append({"url": urljoin(base, og), "alt": "", "width": 0, "height": 0})
        page.blocks.append(("img", "1"))
    # article text in JSON-LD (common on news sites) when the HTML held almost nothing
    if page.words < 30:
        for raw in p.jsonld:
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            for d in (data if isinstance(data, list) else [data]):
                body_txt = isinstance(d, dict) and d.get("articleBody")
                if body_txt:
                    page.blocks.extend(("p", s.strip()) for s in str(body_txt).split("\n") if s.strip())
                    break
    return page
