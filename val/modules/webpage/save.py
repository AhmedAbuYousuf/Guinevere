"""Save page: keeps a web page's text (as a Word file) and its pictures (in a folder) on this PC.

    downloads\\Pages\\wikipedia_Bengal_tiger\\
        Bengal tiger.docx
        pictures\\picture 01.jpg …

One page only: nothing else on the site is followed.
"""
from __future__ import annotations

import io
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, unquote

from val import net
from val.config import safe_name
from val.docx_simple import write_docx
from val.modules.webpage.extract import Page, extract

MIN_SIZES = {"Under 100 px": 100, "Under 300 px": 300, "Keep all": 0}
_SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "go", "or", "ne", "gob", "nic"}
_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "image/avif": ".avif",
        "image/bmp": ".bmp", "image/tiff": ".tif"}


def site_label(url: str) -> str:
    """en.wikipedia.org -> wikipedia, bbc.co.uk -> bbc, www.threads.net -> threads."""
    host = (urlsplit(url).hostname or "page").lower()
    parts = [p for p in host.split(".") if p and p != "www"]
    if len(parts) >= 3 and parts[-2] in _SECOND_LEVEL:
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else (parts[0] if parts else "page")


def folder_name(url: str, title: str) -> str:
    page = title.strip()
    if not page:
        path = [p for p in urlsplit(url).path.split("/") if p]
        page = unquote(path[-1]) if path else "home"
        page = re.sub(r"\.(html?|php|aspx?)$", "", page, flags=re.I)
    page = re.sub(r"[\s\-–—]+", "_", safe_name(page, 70)).strip("_.") or "page"
    return safe_name(f"{site_label(url)}_{page}", 90)


def unique_folder(parent: Path, name: str) -> Path:
    p = parent / name
    n = 2
    while p.exists():
        p = parent / f"{name}_{n}"
        n += 1
    return p


def image_size(data: bytes) -> tuple[int, int]:
    """Width and height without decoding the whole picture. (0, 0) when unknown."""
    try:
        from PIL import Image  # Pillow, installed with the Extractor
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:  # noqa: BLE001
        pass
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return 0, 0


def too_small(w: int, h: int, minimum: int) -> bool:
    if not minimum or not (w and h):
        return False
    return max(w, h) < minimum or min(w, h) < minimum // 2


@dataclass
class SaveJob:
    id: int
    url: str
    title: str = ""
    state: str = "Saving"            # Saving, Done, Failed, Cancelled
    detail: str = ""
    folder: str = ""
    docx: str = ""
    pictures: int = 0
    words: int = 0
    frac: float | None = None
    error: str = ""
    summary_note: str = ""
    cancel: threading.Event = field(default_factory=threading.Event)

    def snapshot(self) -> dict:
        return {"id": self.id, "url": self.url, "title": self.title, "state": self.state, "detail": self.detail,
                "folder": self.folder, "docx": self.docx, "pictures": self.pictures, "words": self.words,
                "frac": self.frac, "error": self.error, "kind": "page"}


def fetch_page(url: str, rendered_html: str | None = None) -> Page:
    if rendered_html:
        return extract(rendered_html, url)
    r = net.get(url, timeout=30, max_bytes=15 * 1024 * 1024)
    ctype = r.content_type.lower()
    if "html" not in ctype and "xml" not in ctype and ctype:
        raise net.NetError("That link is a file, not a web page." if not ctype.startswith("image/")
                           else "That link is a picture, not a web page.")
    return extract(r.text(), r.url)


def _download_images(page: Page, folder: Path, minimum: int, job: SaveJob | None) -> dict[int, str]:
    """Downloads the pictures 4 at a time. Returns {picture number on the page: saved file name}."""
    results: dict[int, tuple[bytes, str]] = {}

    def one(n_img):
        n, img = n_img
        if job and job.cancel.is_set():
            return
        if too_small(img.get("width", 0), img.get("height", 0), minimum):
            return
        try:
            r = net.get(img["url"], timeout=25, max_bytes=25 * 1024 * 1024,
                        headers={"Referer": page.url, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
        except net.NetError:
            return
        ctype = r.content_type.split(";")[0].strip().lower()
        if not ctype.startswith("image/") or ctype == "image/svg+xml":
            return
        w, h = image_size(r.data)
        if too_small(w, h, minimum):
            return
        results[n] = (r.data, _EXT.get(ctype) or Path(urlsplit(r.url).path).suffix.lower()[:5] or ".jpg")

    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(one, enumerate(page.images, start=1)):
            done += 1
            if job and page.images:
                job.frac = 0.2 + 0.7 * done / len(page.images)
                job.detail = f"Pictures {done} of {len(page.images)}"
    saved: dict[int, str] = {}
    if results:
        pics = folder / "pictures"
        pics.mkdir(parents=True, exist_ok=True)
        width = max(2, len(str(len(results))))
        for k, n in enumerate(sorted(results), start=1):
            data, ext = results[n]
            name = f"picture {k:0{width}d}{ext}"
            (pics / name).write_bytes(data)
            saved[n] = name
    return saved


def save_page(url: str, dest_parent: Path, *, keep_text: bool = True, keep_pictures: bool = True,
              min_size: str = "Under 100 px", mark_pictures: bool = True, folder: str = "",
              rendered_html: str | None = None, page: Page | None = None, summary: str = "",
              job: SaveJob | None = None) -> dict:
    if not (keep_text or keep_pictures):
        raise ValueError("Choose the text, the pictures, or both.")
    if page is None:
        if job:
            job.detail = "Reading the page"
            job.frac = 0.05
        page = fetch_page(url, rendered_html)
    if job:
        job.title = page.title
    name = safe_name(folder) or folder_name(page.url, page.title)
    target = unique_folder(Path(dest_parent), name)
    target.mkdir(parents=True, exist_ok=True)
    saved = _download_images(page, target, MIN_SIZES.get(min_size, 100), job) if keep_pictures else {}
    if job and job.cancel.is_set():
        return {"folder": str(target), "cancelled": True}
    docx = ""
    if keep_text:
        if job:
            job.detail, job.frac = "Writing the Word file", 0.95
        order = {n: k for k, n in enumerate(sorted(saved), start=1)}
        blocks = [("title", page.title), ("meta", f"{page.url}\nSaved by Guinevere on {datetime.now():%d %B %Y, %H:%M}")]
        if summary.strip():
            blocks += [("h2", "Summary (written by ChatGPT)"), ("p", summary.strip()), ("h2", "The page")]
        for kind, text in page.blocks:
            if kind == "img":
                n = int(text)
                if mark_pictures and n in saved:
                    blocks.append(("meta", f"[picture {order[n]}]"))
            else:
                blocks.append((kind, text))
        fname = safe_name(page.title, 100) or "page"
        docx = str(write_docx(target / f"{fname}.docx", blocks, page.title))
    return {"folder": str(target), "docx": docx, "pictures": len(saved), "words": page.words, "title": page.title}
