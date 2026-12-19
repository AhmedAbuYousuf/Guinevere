"""Writes a plain Word file (.docx) with headings, paragraphs, lists and quotes.

No extra packages: a .docx is a zip of a few XML files. Used by Save page, Share's
"send text as a Word file" and the ChatGPT summaries.
"""
from __future__ import annotations

import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""
_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""
_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""


def _style(sid: str, name: str, size: int, bold: bool = False, color: str = "", before: int = 0, after: int = 120,
           italic: bool = False, indent: int = 0, based: str = "Normal") -> str:
    rpr = f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' + ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + \
          (f'<w:color w:val="{color}"/>' if color else "")
    ind = f'<w:ind w:left="{indent}"/>' if indent else ""
    return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="{based}"/>'
            f'<w:qFormat/><w:pPr><w:keepNext w:val="{1 if sid.startswith(("Heading", "Title")) else 0}"/>'
            f'<w:spacing w:before="{before}" w:after="{after}"/>{ind}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>')


_STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/>'
           '<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-GB"/></w:rPr></w:rPrDefault>'
           '<w:pPrDefault><w:pPr><w:spacing w:after="140" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
           '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
           + _style("Title", "Title", 44, True, "1F1A2E", 0, 120)
           + _style("Heading1", "heading 1", 32, True, "2B2340", 280, 100)
           + _style("Heading2", "heading 2", 26, True, "2B2340", 220, 80)
           + _style("Heading3", "heading 3", 23, True, "3A3350", 180, 60)
           + _style("Quote", "Quote", 22, False, "4A4560", 60, 140, True, 567)
           + _style("ListParagraph", "List Paragraph", 22, False, "", 0, 60, False, 567)
           + _style("Meta", "Source", 18, False, "6B6680", 0, 60)
           + _style("Code", "Code", 19, False, "2B2340", 0, 60)
           + '</w:styles>')

HEADINGS = {"title": "Title", "h1": "Heading1", "h2": "Heading2", "h3": "Heading3", "h4": "Heading3",
            "h5": "Heading3", "h6": "Heading3", "quote": "Quote", "li": "ListParagraph", "meta": "Meta", "pre": "Code"}


def _runs(text: str, mono: bool = False) -> str:
    out = []
    for i, line in enumerate(str(text).split("\n")):
        if i:
            out.append("<w:r><w:br/></w:r>")
        rpr = '<w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/></w:rPr>' if mono else ""
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(line)}</w:t></w:r>')
    return "".join(out)


def paragraph(kind: str, text: str) -> str:
    style = HEADINGS.get(kind, "")
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    body = ("• " if kind == "li" else "") + str(text)
    return f"<w:p>{ppr}{_runs(body, kind == 'pre')}</w:p>"


def write_docx(dest: Path, blocks: list[tuple[str, str]], title: str = "") -> Path:
    """blocks: (kind, text) with kind one of title, h1..h6, p, li, quote, pre, meta."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(paragraph(k, t) for k, t in blocks if str(t).strip() or k == "p")
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           f'{body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
           '<w:pgMar w:top="1304" w:right="1304" w:bottom="1304" w:left="1304" w:header="709" w:footer="709" w:gutter="0"/>'
           '</w:sectPr></w:body></w:document>')
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{escape(title)}</dc:title><dc:creator>Guinevere</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')
    tmp = dest.with_name(dest.name + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", _STYLES)
        z.writestr("docProps/core.xml", core)
    tmp.replace(dest)
    return dest


def text_to_blocks(text: str) -> list[tuple[str, str]]:
    """Plain text (blank lines between paragraphs) as Word paragraphs. Lines starting with '# ' or
    '## ' become headings and '- ' or '* ' list items, so simple Markdown reads well too."""
    blocks: list[tuple[str, str]] = []
    para: list[str] = []

    def flush():
        if para:
            blocks.append(("p", "\n".join(para)))
            para.clear()

    for raw in str(text or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        s = line.strip()
        if not s:
            flush()
        elif s.startswith("### "):
            flush(); blocks.append(("h3", s[4:]))
        elif s.startswith("## "):
            flush(); blocks.append(("h2", s[3:]))
        elif s.startswith("# "):
            flush(); blocks.append(("h1", s[2:]))
        elif s[:2] in ("- ", "* ", "• "):
            flush(); blocks.append(("li", s[2:]))
        else:
            para.append(line)
    flush()
    return blocks
