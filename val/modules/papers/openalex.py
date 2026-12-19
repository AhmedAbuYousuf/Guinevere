"""Papers: search research papers by topic, title, author or DOI, and download the free, legal copies.

Searches OpenAlex (https://openalex.org), a free catalogue of hundreds of millions of papers.
Its "best open access location" points at free copies on arXiv, PubMed Central, publishers'
open-access pages and authors' own copies. Nothing is downloaded from shadow libraries.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin

from val import net
from val.config import safe_name

API = "https://api.openalex.org/works"
FIELDS = ("id,doi,display_name,publication_year,authorships,primary_location,best_oa_location,open_access,"
          "cited_by_count,abstract_inverted_index,type")
YEARS = {"Any year": None, "Since 2015": 2015, "Since 2020": 2020}
SORTS = {"Most relevant": "relevance_score:desc", "Most cited": "cited_by_count:desc", "Newest": "publication_date:desc"}
DOI_RE = re.compile(r"(10\.\d{4,9}/\S+)", re.I)
PER_PAGE = 20
MAILTO = "guinevere-app@users.noreply.github.com"   # OpenAlex's "polite pool": faster, steadier replies


def abstract_from_index(inv: dict | None) -> str:
    if not inv:
        return ""
    words: dict[int, str] = {}
    for word, places in inv.items():
        for p in places:
            words[p] = word
    return " ".join(words[i] for i in sorted(words))


def _authors(work: dict) -> list[str]:
    return [((a.get("author") or {}).get("display_name") or "").strip() for a in work.get("authorships") or []
            if (a.get("author") or {}).get("display_name")]


def _by_line(names: list[str]) -> str:
    if not names:
        return "Unknown authors"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    if len(names) == 3:
        return f"{names[0]}, {names[1]} and {names[2]}"
    return f"{names[0]}, {names[1]} and {len(names) - 2} others"


def _free_label(loc: dict | None) -> str:
    if not loc:
        return ""
    src = ((loc.get("source") or {}).get("display_name") or "")
    low = src.lower()
    if "arxiv" in low:
        return "arXiv"
    if "pubmed central" in low or "europe pmc" in low or (loc.get("landing_page_url") or "").find("ncbi.nlm.nih.gov/pmc") >= 0:
        return "PubMed Central"
    if loc.get("version") in ("submittedVersion", "acceptedVersion") and "repository" in ((loc.get("source") or {}).get("type") or ""):
        return "author’s copy"
    return src or "free copy"


def paper_from_work(w: dict) -> dict:
    names = _authors(w)
    venue = (((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "")
    year = w.get("publication_year")
    best = w.get("best_oa_location") or {}
    pdf = best.get("pdf_url") or ""
    oa_url = (w.get("open_access") or {}).get("oa_url") or best.get("landing_page_url") or ""
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    free = bool(pdf or (w.get("open_access") or {}).get("is_oa") and oa_url)
    title = " ".join(re.sub(r"<[^>]+>", "", w.get("display_name") or "Untitled").split())
    return {
        "id": (w.get("id") or "").rsplit("/", 1)[-1], "title": title, "authors": names, "by": _by_line(names),
        "venue": venue, "year": year, "cites": w.get("cited_by_count") or 0, "doi": doi,
        "free": free, "pdf_url": pdf, "oa_url": oa_url, "free_label": _free_label(best) if free else "",
        "abstract": abstract_from_index(w.get("abstract_inverted_index")),
        "link": f"https://doi.org/{doi}" if doi else (w.get("id") or ""),
    }


def citation(p: dict) -> str:
    """APA-like: Authors (Year). Title. Venue. https://doi.org/…"""
    names = p.get("authors") or []
    who = ", ".join(names[:6]) + (", et al." if len(names) > 6 else "") if names else "Unknown authors"
    parts = [f"{who} ({p.get('year') or 'n.d.'}).", f"{p.get('title', '').rstrip('.')}."]
    if p.get("venue"):
        parts.append(f"{p['venue']}.")
    parts.append(p.get("link") or "")
    return " ".join(x for x in parts if x).strip()


def search(query: str, years: str = "Any year", sort: str = "Most relevant", free_only: bool = False, page: int = 1) -> dict:
    q = " ".join((query or "").split())
    if not q:
        raise ValueError("Type a topic, a title, an author or a DOI.")
    m = DOI_RE.search(q)
    if m and len(q) - len(m.group(1)) < 25:          # the box holds (mostly) a DOI: look that one paper up
        w = net.get_json(f"{API}/doi:{quote(m.group(1).rstrip('.'), safe='/')}?mailto={MAILTO}")
        p = paper_from_work(w)
        return {"count": 1, "papers": [p], "page": 1, "more": False}
    filters = []
    y = YEARS.get(years)
    if y:
        filters.append(f"from_publication_date:{y}-01-01")
    if free_only:
        filters.append("is_oa:true")
    params = {"search": q, "per-page": PER_PAGE, "page": max(1, int(page)), "select": FIELDS, "mailto": MAILTO}
    if filters:
        params["filter"] = ",".join(filters)
    s = SORTS.get(sort)
    if s and s != SORTS["Most relevant"]:
        params["sort"] = s
    data = net.get_json(f"{API}?{urlencode(params)}", timeout=30)
    papers = [paper_from_work(w) for w in data.get("results") or []]
    count = int((data.get("meta") or {}).get("count") or len(papers))
    return {"count": count, "papers": papers, "page": int(page), "more": int(page) * PER_PAGE < count}


class _PdfLink(HTMLParser):
    def __init__(self):
        super().__init__()
        self.url = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if not self.url and tag == "meta" and (a.get("name") or "").lower() == "citation_pdf_url" and a.get("content"):
            self.url = a["content"]


def file_name(p: dict) -> str:
    first = (p.get("authors") or ["Unknown"])[0].split()[-1]
    title = p.get("title") or "paper"
    return safe_name(f"{p.get('year') or 'n.d.'} - {first} - {title}", 140) + ".pdf"


def fetch_pdf(p: dict) -> bytes:
    """The free PDF. When the free copy's link is a web page, follow the PDF link that page names."""
    tried = []
    for url in [p.get("pdf_url"), p.get("oa_url")]:
        if not url or url in tried:
            continue
        tried.append(url)
        r = net.get(url, timeout=60, max_bytes=120 * 1024 * 1024, headers={"Accept": "application/pdf,*/*;q=0.8"})
        if r.data[:5] == b"%PDF-":
            return r.data
        if "html" in r.content_type.lower():
            finder = _PdfLink()
            try:
                finder.feed(r.text())
            except Exception:  # noqa: BLE001
                pass
            if finder.url:
                r2 = net.get(urljoin(r.url, finder.url), timeout=60, max_bytes=120 * 1024 * 1024,
                             headers={"Accept": "application/pdf,*/*;q=0.8", "Referer": r.url})
                if r2.data[:5] == b"%PDF-":
                    return r2.data
    raise net.NetError("The free copy is a web page, not a PDF. Open it in your browser instead.")


@dataclass
class PaperDownload:
    id: int
    topic: str
    papers: list
    folder: str
    done: list = field(default_factory=list)       # file paths
    failed: list = field(default_factory=list)     # (title, reason, link)
    current: str = ""
    state: str = "Downloading"
    cancel: threading.Event = field(default_factory=threading.Event)

    def snapshot(self) -> dict:
        n = len(self.papers)
        return {"id": self.id, "topic": self.topic, "count": n, "done": len(self.done), "failed": [list(f) for f in self.failed],
                "current": self.current, "state": self.state, "folder": self.folder,
                "frac": (len(self.done) + len(self.failed)) / n if n else 1}


def run_download(job: PaperDownload) -> None:
    folder = Path(job.folder)
    folder.mkdir(parents=True, exist_ok=True)
    for p in job.papers:
        if job.cancel.is_set():
            job.state = "Cancelled"
            return
        job.current = p.get("title", "")
        try:
            data = fetch_pdf(p)
            dest = folder / file_name(p)
            n = 2
            while dest.exists():
                dest = folder / f"{dest.stem.rsplit(' (', 1)[0]} ({n}).pdf"
                n += 1
            dest.write_bytes(data)
            job.done.append(str(dest))
        except Exception as e:  # noqa: BLE001
            job.failed.append((p.get("title", ""), str(e), p.get("oa_url") or p.get("link") or ""))
    job.current = ""
    job.state = "Done" if job.done else "Failed"
