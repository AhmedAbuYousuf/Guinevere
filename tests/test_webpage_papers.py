"""Save page and Papers, with the network faked."""
import io
import struct
import zipfile
import zlib
from pathlib import Path

import pytest

from val import net
from val.docx_simple import text_to_blocks, write_docx
from val.modules.papers import openalex
from val.modules.webpage import extract as ex
from val.modules.webpage import save as ps

PAGE = """<!doctype html><html><head><title>Bengal tiger - Wikipedia</title>
<meta property="og:site_name" content="Wikipedia"><meta name="description" content="A big cat.">
<script>var junk = "<p>not text</p>";</script><style>p{color:red}</style></head>
<body>
<div id="cookie-banner"><p>We use cookies to make this site better, please accept them all now ok.</p></div>
<header class="site-header"><a href="/">Home</a><a href="/x">Other</a></header>
<nav class="menu"><ul><li><a href="/a">Animals link one</a></li><li><a href="/b">Animals link two</a></li></ul></nav>
<form id="aspnetForm"><div id="content" class="mw-parser-output">
<h1>Bengal tiger</h1>
<p>The Bengal tiger is a population of the Panthera tigris tigris subspecies and the nominate tiger subspecies.</p>
<figure><img src="/img/tiger-small.jpg" srcset="/img/tiger-400.jpg 400w, /img/tiger-1200.jpg 1200w" alt="A tiger"><figcaption>A tiger resting</figcaption></figure>
<h2>Habitat</h2>
<p>It lives in India, Bangladesh, Nepal and Bhutan, mostly in tropical moist forests and mangroves like the Sundarbans.</p>
<ul><li>Sundarbans mangrove forest</li><li>Terai grasslands</li></ul>
<img data-src="/img/lazy.png" src="data:image/gif;base64,R0lGOD" width="640" height="480">
<img src="/icons/star.png" width="16" height="16"><img src="/logo.svg">
<svg><path d="M0 0"/></svg>
<table><tr><th>Country</th><th>Tigers</th></tr><tr><td>India</td><td>3,167</td></tr></table>
</div></form>
<aside class="sidebar"><p>Related articles about other big cats that are not the main content at all here.</p></aside>
<footer><p>Copyright notice and other footer text that should never be kept in the saved document.</p></footer>
</body></html>"""


def png(w, h):
    raw = b"".join(b"\x00" + b"\x80" * (w * 3) for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def test_extract_keeps_article_drops_boilerplate():
    p = ex.extract(PAGE, "https://en.wikipedia.org/wiki/Bengal_tiger")
    text = "\n".join(t for k, t in p.blocks if k != "img")
    assert p.title == "Bengal tiger" and p.site == "Wikipedia"
    assert "Panthera tigris" in text and "Sundarbans mangrove forest" in text
    assert "India\t3,167" in text
    for junk in ("cookies", "Animals link", "Copyright", "Related articles", "not text", "color:red"):
        assert junk not in text
    urls = [i["url"] for i in p.images]
    assert urls[0] == "https://en.wikipedia.org/img/tiger-1200.jpg"         # biggest from srcset
    assert "https://en.wikipedia.org/img/lazy.png" in urls                    # lazy-loaded picture
    assert not any(u.endswith(".svg") for u in urls)
    assert ("h2", "Habitat") in p.blocks and ("meta", "A tiger resting") in p.blocks


def test_folder_names():
    assert ps.site_label("https://en.wikipedia.org/wiki/X") == "wikipedia"
    assert ps.site_label("https://www.bbc.co.uk/news") == "bbc"
    assert ps.site_label("https://www.threads.net/@a/post/1") == "threads"
    assert ps.folder_name("https://en.wikipedia.org/wiki/Bengal_tiger", "Bengal tiger") == "wikipedia_Bengal_tiger"
    assert ps.folder_name("https://site.com/blog/my-post.html", "") == "site_my_post"
    assert ps.folder_name("https://a.com/", 'What? A "quote": yes') == "a_What_A_quote_yes"


def test_unique_folder_adds_a_number(tmp_path):
    (tmp_path / "x_y").mkdir()
    assert ps.unique_folder(tmp_path, "x_y").name == "x_y_2"


def test_image_size_without_pillow_paths():
    assert ps.image_size(png(30, 20)) == (30, 20)
    assert ps.too_small(16, 16, 100) and not ps.too_small(640, 480, 100) and ps.too_small(728, 40, 100)
    assert not ps.too_small(16, 16, 0)


@pytest.fixture
def fake_site(monkeypatch):
    files = {"https://en.wikipedia.org/wiki/Bengal_tiger": (PAGE.encode(), "text/html; charset=utf-8"),
             "https://en.wikipedia.org/img/tiger-1200.jpg": (png(1200, 800), "image/png"),
             "https://en.wikipedia.org/img/lazy.png": (png(640, 480), "image/png"),
             "https://en.wikipedia.org/icons/star.png": (png(16, 16), "image/png")}

    def get(url, **kw):
        if url not in files:
            raise net.NetError("404", 404)
        data, ct = files[url]
        return net.Reply(data, url, ct)
    monkeypatch.setattr(net, "get", get)
    return files


def test_save_page_writes_word_file_and_pictures(tmp_path, fake_site):
    res = ps.save_page("https://en.wikipedia.org/wiki/Bengal_tiger", tmp_path, summary="Tigers live in Bangladesh.")
    folder = Path(res["folder"])
    assert folder.name == "wikipedia_Bengal_tiger"
    pics = sorted(p.name for p in (folder / "pictures").iterdir())
    assert pics == ["picture 01.png", "picture 02.png"]                # the 16 px icon was left out
    with zipfile.ZipFile(res["docx"]) as z:
        doc = z.read("word/document.xml").decode()
        assert "word/styles.xml" in z.namelist()
    assert "[picture 1]" in doc and "[picture 2]" in doc and "Panthera tigris" in doc
    assert "Summary (written by ChatGPT)" in doc and "Tigers live in Bangladesh." in doc
    again = ps.save_page("https://en.wikipedia.org/wiki/Bengal_tiger", tmp_path, keep_pictures=False, mark_pictures=False)
    assert Path(again["folder"]).name == "wikipedia_Bengal_tiger_2" and again["pictures"] == 0


def test_save_page_pictures_only_and_keep_all(tmp_path, fake_site):
    res = ps.save_page("https://en.wikipedia.org/wiki/Bengal_tiger", tmp_path, keep_text=False, min_size="Keep all")
    assert res["docx"] == "" and res["pictures"] == 3


def test_non_html_link_is_refused(monkeypatch):
    monkeypatch.setattr(net, "get", lambda url, **kw: net.Reply(b"%PDF", url, "application/pdf"))
    with pytest.raises(net.NetError):
        ps.fetch_page("https://x.com/a.pdf")


def test_docx_text_blocks(tmp_path):
    blocks = text_to_blocks("# Title\nfirst line\nsecond\n\n- one\n* two\n\nlast & <ok>")
    assert blocks == [("h1", "Title"), ("p", "first line\nsecond"), ("li", "one"), ("li", "two"), ("p", "last & <ok>")]
    f = write_docx(tmp_path / "a.docx", blocks, "T")
    with zipfile.ZipFile(f) as z:
        assert "last &amp; &lt;ok&gt;" in z.read("word/document.xml").decode()


# ------------------------------------------------------------------ Papers
WORK = {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1/abc", "display_name": "Sleep <i>and</i> memory",
        "publication_year": 2019, "cited_by_count": 1204,
        "authorships": [{"author": {"display_name": n}} for n in ("Ann Lee", "Bo Kim", "Cy Dee", "Di Fox")],
        "primary_location": {"source": {"display_name": "Nature Reviews Neuroscience"}},
        "best_oa_location": {"pdf_url": "https://pmc.example/1.pdf", "landing_page_url": "https://www.ncbi.nlm.nih.gov/pmc/articles/1",
                             "source": {"display_name": "PubMed Central", "type": "repository"}},
        "open_access": {"is_oa": True, "oa_url": "https://pmc.example/1.pdf"},
        "abstract_inverted_index": {"Sleep": [0], "helps": [1], "memory": [2], "a": [3], "lot": [4]}}
PAID = {**WORK, "id": "W2", "best_oa_location": None, "open_access": {"is_oa": False, "oa_url": None}, "doi": None}


def test_paper_from_work():
    p = openalex.paper_from_work(WORK)
    assert p["title"] == "Sleep and memory" and p["by"] == "Ann Lee, Bo Kim and 2 others"
    assert p["free"] and p["free_label"] == "PubMed Central" and p["abstract"] == "Sleep helps memory a lot"
    assert openalex.citation(p).startswith("Ann Lee, Bo Kim, Cy Dee, Di Fox (2019). Sleep and memory. Nature Reviews")
    q = openalex.paper_from_work(PAID)
    assert not q["free"] and q["free_label"] == ""
    assert openalex.file_name(p) == "2019 - Lee - Sleep and memory.pdf"


def test_search_builds_filters(monkeypatch):
    seen = {}

    def get_json(url, **kw):
        seen["url"] = url
        return {"meta": {"count": 41}, "results": [WORK, PAID]}
    monkeypatch.setattr(net, "get_json", get_json)
    r = openalex.search("sleep and memory", "Since 2015", "Most cited", True, 2)
    assert r["count"] == 41 and len(r["papers"]) == 2 and r["more"] is True
    assert "from_publication_date%3A2015-01-01%2Cis_oa%3Atrue" in seen["url"] and "sort=cited_by_count%3Adesc" in seen["url"]
    assert "page=2" in seen["url"]
    openalex.search("10.1038/nrn2762", "Any year")
    assert "/works/doi:10.1038/nrn2762" in seen["url"]
    with pytest.raises(ValueError):
        openalex.search("  ")


def test_fetch_pdf_follows_citation_pdf_url(monkeypatch):
    def get(url, **kw):
        if url == "https://land.example/p":
            return net.Reply(b'<html><head><meta name="citation_pdf_url" content="/files/p.pdf"></head></html>', url, "text/html")
        if url == "https://land.example/files/p.pdf":
            return net.Reply(b"%PDF-1.7 data", url, "application/pdf")
        raise net.NetError("404", 404)
    monkeypatch.setattr(net, "get", get)
    assert openalex.fetch_pdf({"pdf_url": "", "oa_url": "https://land.example/p"}).startswith(b"%PDF-")
    with pytest.raises(net.NetError):
        openalex.fetch_pdf({"pdf_url": "", "oa_url": "https://nothing.example/"})


def test_run_download_saves_and_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(openalex, "fetch_pdf", lambda p: b"%PDF-1" if p["title"] != "Bad" else (_ for _ in ()).throw(net.NetError("nope")))
    job = openalex.PaperDownload(1, "sleep", [{"title": "Good", "authors": ["A B"], "year": 2020},
                                             {"title": "Good", "authors": ["A B"], "year": 2020},
                                             {"title": "Bad", "authors": [], "year": None}], str(tmp_path / "sleep"))
    openalex.run_download(job)
    names = sorted(p.name for p in (tmp_path / "sleep").iterdir())
    assert names == ["2020 - B - Good (2).pdf", "2020 - B - Good.pdf"]
    assert job.state == "Done" and len(job.failed) == 1 and job.snapshot()["frac"] == 1
