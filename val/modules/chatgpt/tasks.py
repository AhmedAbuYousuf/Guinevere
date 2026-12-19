"""What each module asks ChatGPT. Each function takes a ChatGPT client and returns plain data.

Nothing here runs on its own: every call starts from a button the person pressed.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from val.modules.chatgpt.client import ChatGPT, GPTError, image_part

# Which modules may use ChatGPT (Settings › ChatGPT › What may use it). All on by default;
# nothing is sent until a button is pressed.
FEATURES = {
    "fc": ("Faceclaims", "Finds actors and actresses who match a look you describe. Needs ChatGPT to work at all."),
    "dl": ("Downloader", "A summary and chapter list from a video’s transcript or subtitles."),
    "pg": ("Save page", "An optional short summary at the top of the saved Word file."),
    "sp": ("Splitter", "Suggests cut points where the topic changes, using the transcript."),
    "ex": ("Extractor", "Reads a picture again when Tesseract struggles: handwriting, Bangla, tables, form fields. The picture is sent."),
    "kb": ("Projects", "Turns pasted messages or notes into tasks with names, descriptions and due dates."),
    "pp": ("Papers", "Explains abstracts in plain words and suggests other search words."),
}

_TIME = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})")


def _secs(t: str) -> float:
    m = _TIME.search(t)
    if not m:
        return 0.0
    h, mi, s, ms = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def read_subtitles(path: Path) -> list[tuple[float, str]]:
    """(start seconds, text) from an .srt or .vtt file."""
    out: list[tuple[float, str]] = []
    start, lines = None, []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines() + [""]:
        line = raw.strip()
        if "-->" in line:
            start, lines = _secs(line.split("-->")[0]), []
        elif not line:
            if start is not None and lines:
                text = re.sub(r"<[^>]+>", "", " ".join(lines)).strip()
                if text and (not out or out[-1][1] != text):
                    out.append((start, text))
            start, lines = None, []
        elif start is not None and not line.isdigit():
            lines.append(line)
    return out


def find_transcript(media: Path) -> Path | None:
    """The best timed transcript next to a video: Whisper's, then downloaded subtitles."""
    media = Path(media)
    cands = [media.with_name(media.stem + ".whisper.srt")]
    cands += sorted(media.parent.glob(glob_escape(media.stem) + "*.srt")) + sorted(media.parent.glob(glob_escape(media.stem) + "*.vtt"))
    return next((c for c in cands if c.exists()), None)


def glob_escape(s: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def stamp(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def timed_text(segments: list[tuple[float, str]], limit: int = 120_000) -> str:
    text = "\n".join(f"[{stamp(t)}] {s}" for t, s in segments)
    if len(text) > limit:            # very long videos: keep an even spread of the transcript
        step = len(text) / limit
        keep = [ln for i, ln in enumerate(text.splitlines()) if int(i % max(1, round(step))) == 0]
        text = "\n".join(keep)[:limit]
    return text


# ------------------------------------------------------------------ Downloader
def summary_and_chapters(gpt: ChatGPT, title: str, segments: list[tuple[float, str]]) -> str:
    return gpt.ask(
        "You summarise videos from their timed transcript. Write in the transcript's language. Output Markdown with: "
        "'## Summary' (one short paragraph), '## Key points' (3–7 bullets), and '## Chapters' as lines "
        "'- 0:00 Chapter title' using times from the transcript, starting at 0:00, at most 15 chapters. "
        "Don't invent anything that isn't in the transcript.",
        f"Video title: {title}\n\nTranscript:\n{timed_text(segments)}")


# ------------------------------------------------------------------ Save page
def page_summary(gpt: ChatGPT, title: str, text: str) -> str:
    return gpt.ask("Summarise this web page in 3–5 plain sentences, in the page's own language. "
                   "No heading, no bullet points, nothing that isn't on the page.",
                   f"Title: {title}\n\n{text[:100_000]}")


# ------------------------------------------------------------------ Splitter
def cut_points(gpt: ChatGPT, segments: list[tuple[float, str]], duration: float) -> list[dict]:
    data = gpt.ask_json(
        "Find where the topic changes in this video, from its timed transcript. Return a JSON array of "
        '{"time": seconds as a number, "title": short name of the part that starts there}. '
        "Skip 0. Use times that appear in the transcript. Between 2 and 20 points, never closer than 60 seconds apart.",
        f"Video length: {int(duration)} seconds\n\nTranscript:\n{timed_text(segments)}")
    pts = []
    for d in data if isinstance(data, list) else data.get("points", []):
        try:
            t = float(d.get("time"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 < t < (duration or 1e9) - 1:
            pts.append({"time": round(t, 1), "title": str(d.get("title") or "").strip()[:80]})
    pts.sort(key=lambda p: p["time"])
    out: list[dict] = []
    for p in pts:
        if not out or p["time"] - out[-1]["time"] >= 30:
            out.append(p)
    return out


# ------------------------------------------------------------------ Extractor
def read_picture(gpt: ChatGPT, image: Path, languages: str = "") -> str:
    hint = f" The text is probably in: {languages}." if languages else ""
    return gpt.ask(
        "Transcribe all text in this picture exactly as written, including handwriting. Keep the reading order and "
        "line breaks. For forms write 'Label: value' and show ticked boxes as [x] and empty ones as [ ]. "
        "Write tables as rows with cells separated by ' | '. Don't translate, correct or add anything. "
        "Mark words you can't read as [?]." + hint,
        [{"type": "input_text", "text": "Read this picture."}, image_part(image)])


# ------------------------------------------------------------------ Projects
def tasks_from_text(gpt: ChatGPT, text: str, today: date | None = None) -> list[dict]:
    today = today or date.today()
    data = gpt.ask_json(
        f"Today is {today:%A %d %B %Y}. Turn the person's notes or message into separate to-do tasks. "
        'Return a JSON array of {"title": short task name, "description": one or two sentences or "", '
        '"due": "YYYY-MM-DD" or null, "priority": "low" | "medium" | "high"}. '
        "Only include tasks the text asks for. Work out dates like 'next Friday' from today. At most 20 tasks.", text[:40_000])
    out = []
    for d in data if isinstance(data, list) else data.get("tasks", []):
        if not isinstance(d, dict) or not str(d.get("title") or "").strip():
            continue
        due = d.get("due")
        if due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(due)):
            due = None
        pr = str(d.get("priority") or "medium").lower()
        out.append({"title": str(d["title"]).strip()[:140], "description": str(d.get("description") or "").strip()[:1000],
                    "due": due, "priority": pr if pr in ("low", "medium", "high") else "medium"})
    return out[:20]


# ------------------------------------------------------------------ Papers
def explain_abstract(gpt: ChatGPT, title: str, abstract: str) -> str:
    return gpt.ask("Explain this research paper's abstract in plain words for someone outside the field: "
                   "what they studied, how, what they found, and why it matters. 4–6 short sentences. "
                   "Don't add claims that aren't in the abstract.", f"Title: {title}\n\nAbstract: {abstract or '(no abstract)'}")


def search_words(gpt: ChatGPT, query: str) -> list[str]:
    data = gpt.ask_json("Suggest 6 other searches for finding research papers on this topic: synonyms, the field's "
                        "technical terms, and narrower or related topics. Return a JSON array of short strings.", query)
    words = data if isinstance(data, list) else data.get("searches", [])
    seen, out = set(), []
    for w in words:
        w = " ".join(str(w).split())[:80]
        if w and w.lower() not in seen and w.lower() != query.lower():
            seen.add(w.lower())
            out.append(w)
    return out[:8]


__all__ = ["FEATURES", "GPTError", "read_subtitles", "find_transcript", "summary_and_chapters", "page_summary",
           "cut_points", "read_picture", "tasks_from_text", "explain_abstract", "search_words", "stamp"]
