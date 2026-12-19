"""The JavaScript API for Save page, Papers, ChatGPT (with its buttons in each module) and Faceclaims.

Mixed into `Api` (val/app/api.py), so every public method here is callable from the web UI too.
"""
from __future__ import annotations

import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from val import net
from val.config import app_home, download_dir, safe_name
from val.docx_simple import text_to_blocks, write_docx
from val.modules.chatgpt import faceclaims, tasks
from val.modules.chatgpt.auth import USAGE_URL, AuthError, ChatGPTAccount
from val.modules.chatgpt.client import ChatGPT, GPTError
from val.modules.papers import openalex
from val.modules.webpage import save as pagesave


def ding_file() -> Path:
    """Makes the finish sound once (a .wav in the data folder): two sine notes, A5 then E6, fading out."""
    import math
    import struct
    import wave
    f = app_home() / "cache" / "ding.wav"
    if f.exists():
        return f
    f.parent.mkdir(parents=True, exist_ok=True)
    rate, frames = 44100, []
    total = int(rate * 1.35)
    for i in range(total):
        t = i / rate
        v = 0.0
        for freq, start in ((880.0, 0.0), (1318.5, 0.13)):
            if t >= start:
                u = t - start
                env = min(1.0, u / 0.015) * math.exp(-u * 4.2)
                v += 0.28 * env * (math.sin(2 * math.pi * freq * u) + 0.12 * math.sin(4 * math.pi * freq * u))
        frames.append(struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32000)))
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(frames))
    return f


def play_wav(path: Path) -> bool:
    try:
        import sys
        if sys.platform != "win32":
            return False
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception:  # noqa: BLE001
        return False


class MoreApi:
    # ------------------------------------------------------------------ set-up (called from Api.__init__)
    def _more_init(self) -> None:
        self._page_cache: dict[str, tuple[float, object]] = {}
        self._page_jobs: dict[int, pagesave.SaveJob] = {}
        self._page_seq = 0
        self._paper_jobs: dict[int, openalex.PaperDownload] = {}
        self._paper_seq = 0
        self._gpt_account = ChatGPTAccount()
        self._gpt = ChatGPT(self._gpt_account, self._settings)
        self._summaries: dict[int, str] = {}      # download job id -> summary Word file
        self._gpt_busy: dict[str, str] = {}       # what's waiting on ChatGPT, for the UI
        self._gpt_steps: dict[str, list] = {}     # key -> [[name, detail, "done"|"now"|"wait", fraction or None], …]
        self._gpt_stop: dict[str, threading.Event] = {}
        self._has_transcript: dict[int, bool] = {}  # finished download -> has a transcript or subtitles

    def _more_poll(self) -> dict:
        return {"pages": [j.snapshot() for j in sorted(self._page_jobs.values(), key=lambda j: -j.id)],
                "papers_dl": [j.snapshot() for j in sorted(self._paper_jobs.values(), key=lambda j: -j.id)],
                "gpt": self.gpt_status(), "summaries": {str(k): v for k, v in self._summaries.items()},
                "transcripts": self._transcripts()}

    def _transcripts(self) -> dict:
        out = {}
        for jid, job in list(self._jobs.items()):
            if getattr(job.state, "name", "") != "DONE" or not job.files or getattr(job, "entries", None):
                continue
            if jid not in self._has_transcript:
                media = Path(job.files[0])
                self._has_transcript[jid] = bool(tasks.find_transcript(media) or media.with_suffix(".txt").exists())
            out[str(jid)] = self._has_transcript[jid]
        return out

    # ================================================================== Save page
    def _rendered_html(self, url: str, wait: float = 7.0) -> str | None:
        """Loads the page in a hidden browser window so sites that build themselves with JavaScript
        (Threads, Instagram…) are complete, scrolls to load lazy pictures, then reads the HTML."""
        try:
            import webview
        except ImportError:
            return None
        win = None
        try:
            loaded = threading.Event()
            win = webview.create_window("Guinevere page loader", url, hidden=True, width=1280, height=900)
            win.events.loaded += lambda *a: loaded.set()
            if not loaded.wait(40):
                return None
            end = time.time() + wait
            while time.time() < end:
                try:
                    win.evaluate_js("window.scrollBy(0, Math.max(800, window.innerHeight))")
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.7)
            return win.evaluate_js("document.documentElement.outerHTML")
        except Exception as e:  # noqa: BLE001
            self._say(f"Couldn't load the page fully ({e}). Saving what the plain page holds.")
            return None
        finally:
            if win is not None:
                try:
                    win.destroy()
                except Exception:  # noqa: BLE001
                    pass

    def _get_page(self, url: str, full: bool):
        key = f"{url}|{int(bool(full))}"
        hit = self._page_cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        html = self._rendered_html(url) if full else None
        page = pagesave.fetch_page(url, html)
        self._page_cache[key] = (time.time(), page)
        return page

    def page_preview(self, url: str, full: bool = False) -> dict:
        url = (url or "").strip()
        if not net.is_web_url(url):
            return {"ok": False, "error": "That isn't a web address (it should start with http:// or https://)."}
        try:
            page = self._get_page(url, full)
        except (net.NetError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        small = sum(1 for i in page.images if pagesave.too_small(i.get("width", 0), i.get("height", 0), 100))
        return {"ok": True, "page": page.to_dict(), "small": small, "folder": pagesave.folder_name(page.url, page.title),
                "parent": str(download_dir(self._settings, "Pages")),
                "docx": (safe_name(page.title, 100) or "page") + ".docx", "first_letter": (page.site[:1] or "W").upper()}

    def page_save(self, req: dict) -> dict:
        url = (req.get("url") or "").strip()
        if not net.is_web_url(url):
            return {"ok": False, "error": "That isn't a web address."}
        keep_text, keep_pics = bool(req.get("text", True)), bool(req.get("pictures", True))
        if not (keep_text or keep_pics):
            return {"ok": False, "error": "Choose the text, the pictures, or both."}
        want_summary = bool(req.get("summary")) and keep_text
        if want_summary and not self._gpt_allowed("pg"):
            want_summary = False
        self._page_seq += 1
        job = pagesave.SaveJob(id=self._page_seq, url=url, title=req.get("title") or url)
        self._page_jobs[job.id] = job
        full = bool(req.get("full"))

        def run():
            try:
                job.detail = "Loading the page fully" if full else "Reading the page"
                page = self._get_page(url, full)
                job.title = page.title
                summary = ""
                if want_summary:
                    job.detail = "Asking ChatGPT for a summary"
                    try:
                        text = "\n".join(t for k, t in page.blocks if k != "img")
                        summary = tasks.page_summary(self._gpt, page.title, text)
                    except GPTError as e:
                        job.summary_note = f"No summary: {e}"
                res = pagesave.save_page(url, download_dir(self._settings, "Pages"), keep_text=keep_text,
                                         keep_pictures=keep_pics, min_size=req.get("min_size") or "Under 100 px",
                                         mark_pictures=bool(req.get("mark", True)), folder=req.get("folder") or "",
                                         page=page, summary=summary, job=job)
                if res.get("cancelled"):
                    job.state, job.detail = "Cancelled", "Stopped"
                    return
                job.folder, job.docx, job.pictures, job.words = res["folder"], res.get("docx", ""), res["pictures"], res["words"]
                bits = []
                if job.docx:
                    bits.append("Text in a Word file")
                if keep_pics:
                    bits.append(f"{job.pictures} picture{'s' if job.pictures != 1 else ''}")
                if summary:
                    bits.append("summary at the top")
                job.detail = " and ".join(bits[:2]) + (", " + bits[2] if len(bits) > 2 else "")
                if job.summary_note:
                    job.detail += f" · {job.summary_note}"
                job.state, job.frac = "Done", 1.0
                self._say(f"Saved the page {job.title} to {job.folder}")
            except Exception as e:  # noqa: BLE001
                job.state, job.error, job.detail = "Failed", str(e), str(e)
                self._say(f"Couldn't save {url}: {e}")

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": job.id}

    def page_cancel(self, jid: int) -> None:
        j = self._page_jobs.get(int(jid))
        if j:
            j.cancel.set()

    def page_show(self, jid: int) -> None:
        j = self._page_jobs.get(int(jid))
        if j and j.folder:
            from val.app.api import open_path
            open_path(Path(j.folder))

    def page_clear(self) -> None:
        for k in [k for k, j in self._page_jobs.items() if j.state in ("Done", "Failed", "Cancelled")]:
            self._page_jobs.pop(k, None)

    # ================================================================== Papers
    def papers_search(self, query: str, years: str = "Any year", sort: str = "Most relevant",
                      free_only: bool = False, page: int = 1) -> dict:
        try:
            res = openalex.search(query, years, sort, bool(free_only), int(page or 1))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except net.NetError as e:
            return {"ok": False, "error": f"Couldn't search: {e}"}
        for p in res["papers"]:
            p["citation"] = openalex.citation(p)
        return {"ok": True, **res}

    def papers_download(self, papers: list, topic: str) -> dict:
        papers = [p for p in (papers or []) if isinstance(p, dict) and p.get("free")]
        if not papers:
            return {"ok": False, "error": "Select papers that have a free copy."}
        self._paper_seq += 1
        folder = download_dir(self._settings, "Papers") / (safe_name(topic, 80) or "Papers")
        job = openalex.PaperDownload(id=self._paper_seq, topic=topic, papers=papers, folder=str(folder))
        self._paper_jobs[job.id] = job

        def run():
            openalex.run_download(job)
            self._say(f"Papers: {len(job.done)} of {len(job.papers)} downloaded to {folder}")
        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": job.id, "folder": str(folder)}

    def papers_cancel(self, jid: int) -> None:
        j = self._paper_jobs.get(int(jid))
        if j:
            j.cancel.set()

    def papers_show(self, jid: int | None = None) -> None:
        from val.app.api import open_path
        j = self._paper_jobs.get(int(jid)) if jid else None
        open_path(Path(j.folder) if j else download_dir(self._settings, "Papers"))

    def papers_clear(self) -> None:
        for k in [k for k, j in self._paper_jobs.items() if j.state != "Downloading"]:
            self._paper_jobs.pop(k, None)

    def copy_text(self, text: str) -> dict:
        try:
            import tkinter
            r = tkinter.Tk()
            r.withdraw()
            r.clipboard_clear()
            r.clipboard_append(str(text or ""))
            r.update()
            r.destroy()
            return {"ok": True}
        except Exception:  # noqa: BLE001
            return {"ok": False, "text": text}

    def open_link(self, url: str) -> dict:
        if not net.is_web_url(url):
            return {"ok": False, "error": "That isn't a web address."}
        webbrowser.open(url)
        return {"ok": True}

    # ================================================================== ChatGPT
    def gpt_status(self) -> dict:
        st = self._gpt_account.status()
        off = self._settings.get("gpt_off") or {}
        st["features"] = [{"key": k, "name": n, "desc": d, "on": not off.get(k)} for k, (n, d) in tasks.FEATURES.items()]
        st["allowed"] = {k: bool(st["plan_usage"] and not off.get(k)) for k in tasks.FEATURES}
        st["busy"] = dict(self._gpt_busy)
        st["steps"] = {k: [list(x) for x in v] for k, v in self._gpt_steps.items()}
        return st

    def _gpt_allowed(self, key: str) -> bool:
        return self.gpt_status()["allowed"].get(key, False)

    def gpt_sign_in(self) -> dict:
        try:
            st = self._gpt_account.sign_in()
        except (AuthError, net.NetError) as e:
            return {"ok": False, "error": str(e)}
        self._gpt._model = ""
        if not st.get("plan_usage"):
            return {"ok": True, "status": self.gpt_status(),
                    "note": "Signed in, but Guinevere wasn't allowed to use your plan. Sign in again and allow it to use features."}
        self._say(f"Signed in with ChatGPT as {st.get('email') or 'your account'}")
        return {"ok": True, "status": self.gpt_status()}

    def gpt_cancel_sign_in(self) -> None:
        self._gpt_account.cancel()

    def gpt_sign_out(self) -> dict:
        res = self._gpt_account.sign_out()
        self._gpt._model = ""
        return {"ok": True, "confirmed": res.get("confirmed", True), "status": self.gpt_status()}

    def gpt_set_feature(self, key: str, on: bool) -> dict:
        off = dict(self._settings.get("gpt_off") or {})
        if key in tasks.FEATURES:
            off[key] = not on
            self._settings.set("gpt_off", off)
        return {"ok": True, "status": self.gpt_status()}

    def gpt_open_usage(self) -> None:
        webbrowser.open(USAGE_URL)

    def _gpt_call(self, key: str, label: str, fn):
        if not self._gpt_allowed(key):
            st = self._gpt_account.status()
            why = "Sign in with ChatGPT first (Settings › ChatGPT)." if not st["signed_in"] else \
                "Guinevere isn't allowed to use your ChatGPT plan. Sign in again and allow it." if not st["plan_usage"] else \
                f"ChatGPT is switched off for {tasks.FEATURES[key][0]} in Settings › ChatGPT."
            return {"ok": False, "error": why}
        self._gpt_busy[key] = label
        stop = self._gpt_stop[key] = threading.Event()
        try:
            out = fn()
            if stop.is_set():
                return {"ok": False, "stopped": True, "error": "Stopped."}
            return {"ok": True, **out}
        except InterruptedError:
            return {"ok": False, "stopped": True, "error": "Stopped."}
        except (GPTError, AuthError) as e:
            if stop.is_set():
                return {"ok": False, "stopped": True, "error": "Stopped."}
            return {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: BLE001
            self._say(f"ChatGPT ({key}) failed: {e}")
            return {"ok": False, "error": f"Something went wrong: {e}"}
        finally:
            self._gpt_busy.pop(key, None)
            self._gpt_steps.pop(key, None)
            self._gpt_stop.pop(key, None)

    def gpt_stop(self, key: str) -> None:
        """Stop button: ends the work between steps, and drops an answer that arrives afterwards."""
        ev = self._gpt_stop.get(key)
        if ev:
            ev.set()

    def _steps(self, key: str, steps: list) -> None:
        self._gpt_steps[key] = steps

    # --- Downloader: summary and chapters
    def gpt_summary(self, job_id: int) -> dict:
        job = self._jobs.get(int(job_id))
        if not job or not job.files:
            return {"ok": False, "error": "That download isn't finished."}
        media = Path(job.files[0])

        def work():
            seg = []
            sub = tasks.find_transcript(media)
            if sub:
                seg = tasks.read_subtitles(sub)
            elif media.with_suffix(".txt").exists():
                seg = [(0.0, ln) for ln in media.with_suffix(".txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not seg:
                raise GPTError("This video has no transcript or subtitles. Download it again with Transcribe or Subtitles on.")
            md = tasks.summary_and_chapters(self._gpt, job.title or media.stem, seg)
            dest = media.with_name(f"{media.stem} - summary.docx")
            write_docx(dest, [("title", f"{job.title or media.stem}"), ("meta", "Summary and chapters written by ChatGPT from the transcript")]
                       + text_to_blocks(md), job.title or media.stem)
            self._summaries[int(job_id)] = str(dest)
            return {"path": str(dest), "text": md}
        return self._gpt_call("dl", "Summarising", work)

    def open_file(self, path: str) -> dict:
        p = Path(path)
        if not p.exists():
            return {"ok": False, "error": "That file isn't there any more."}
        import os
        import sys
        if sys.platform == "win32":
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            webbrowser.open(p.as_uri())
        return {"ok": True}

    # --- Save page: nothing extra (the summary is asked for inside page_save)

    # --- Splitter: suggested cut points
    def gpt_cut_points(self, path: str, duration: float) -> dict:
        media = Path(path)
        if not media.exists():
            return {"ok": False, "error": "The video isn't there any more."}

        def work():
            stop = self._gpt_stop["sp"]
            find = ["Finding where the topic changes", "ChatGPT reads the transcript", "wait", None]
            sub = tasks.find_transcript(media)
            if not sub:
                self._gpt_busy["sp"] = "Transcribing the video first"
                started = time.time()
                step = ["Transcribing with Whisper", "No transcript next to this video yet", "now", 0.0]
                self._steps("sp", [step, find])

                def prog(frac):
                    if frac is None:
                        return
                    step[3] = frac
                    if frac > 0.03:
                        left = (time.time() - started) * (1 - frac) / frac
                        step[1] = f"No transcript next to this video yet · {int(left // 60)}:{int(left % 60):02d} left"
                from val.modules.downloader.transcribe import transcribe_file
                transcribe_file(str(media), self._settings.get("whisper_model", "small"), progress=prog,
                                should_stop=stop.is_set, prefer=self._settings.get("whisper_device") or "cpu", notice=self._say)
                step[1:] = ["Transcript written next to the video", "done", 1.0]
                sub = tasks.find_transcript(media)
            else:
                self._steps("sp", [["Using the transcript next to the video", sub.name, "done", 1.0], find])
            if stop.is_set():
                raise InterruptedError
            seg = tasks.read_subtitles(sub) if sub else []
            if not seg:
                raise GPTError("Couldn't get a transcript of this video (is there speech in it?).")
            self._gpt_busy["sp"] = "Finding where the topic changes"
            find[2] = "now"
            return {"points": tasks.cut_points(self._gpt, seg, float(duration or 0))}
        return self._gpt_call("sp", "Getting the transcript", work)

    # --- Extractor: read again with ChatGPT
    def gpt_read_picture(self, jid: str) -> dict:
        job = self._extractor._jobs.get(str(jid))        # noqa: SLF001
        if not job:
            return {"ok": False, "error": "That image isn't in the list any more."}
        src = next(iter(job.folder.glob("source.*")), None)
        if not src:
            return {"ok": False, "error": "The image file is missing."}

        def work():
            text = tasks.read_picture(self._gpt, src, ", ".join(getattr(job, "lang_names", []) or []))
            return {"text": text}
        return self._gpt_call("ex", "Reading the picture", work)

    # --- Projects: tasks from text
    def gpt_tasks(self, text: str) -> dict:
        if not (text or "").strip():
            return {"ok": False, "error": "Paste the message or notes first."}
        return self._gpt_call("kb", "Making tasks", lambda: {"tasks": tasks.tasks_from_text(self._gpt, text)})

    # --- Papers
    def gpt_explain(self, title: str, abstract: str) -> dict:
        return self._gpt_call("pp", "Explaining", lambda: {"text": tasks.explain_abstract(self._gpt, title, abstract)})

    def gpt_search_words(self, query: str) -> dict:
        if not (query or "").strip():
            return {"ok": False, "error": "Search for something first."}
        return self._gpt_call("pp", "Thinking of searches", lambda: {"words": tasks.search_words(self._gpt, query)})

    # ================================================================== finish sound
    def play_ding(self) -> dict:
        """Two soft rising notes, played by Windows itself (so it works whatever the window is doing)."""
        if self._settings.get("finish_sound", True) is False:
            return {"ok": True, "muted": True}
        return {"ok": play_wav(ding_file())}

    def test_ding(self) -> dict:
        return {"ok": play_wav(ding_file())}

    # ================================================================== Faceclaims
    def fc_find(self, crit: dict) -> dict:
        count = 20 if str((crit or {}).get("count")) == "20" else 10
        def work():
            ask = ["Asking ChatGPT for names", "", "now", None]
            check = ["Checking each name on Wikidata", "Real person, actor, alive, 18 or older", "wait", None]
            self._steps("fc", [ask, check])

            def prog(stage, done, total):
                if stage == "names":
                    ask[1:] = [f"{total} suggestions", "done", 1.0]
                    check[2], check[3] = "now", 0.0
                else:
                    check[1] = f"Real person, actor, alive, 18 or older · {done} of {total}"
                    check[3] = done / total if total else 1.0
            people = faceclaims.find(self._gpt, crit or {}, count, progress=prog, stop=self._gpt_stop["fc"].is_set)
            return {"people": people}
        return self._gpt_call("fc", "Finding faceclaims", work)

    def fc_saved(self) -> list:
        return list(self._settings.get("fc_saved") or [])

    def fc_toggle_save(self, person: dict) -> list:
        saved = list(self._settings.get("fc_saved") or [])
        qid = (person or {}).get("wikidata")
        if not qid:
            return saved
        if any(p.get("wikidata") == qid for p in saved):
            saved = [p for p in saved if p.get("wikidata") != qid]
        else:
            keep = {k: person.get(k) for k in ("name", "age", "born", "photo", "wikidata", "known_for", "traits", "search")}
            saved.insert(0, keep)
        self._settings.set("fc_saved", saved[:200])
        return saved

    # ================================================================== Share: text as a Word file
    def share_add_text(self, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            return {"ok": False, "error": "Type or paste something first."}
        words = " ".join(text.split()[:5])
        name = safe_name(words, 40) or "Text note"
        folder = app_home() / "share" / "texts" / datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = write_docx(folder / f"{name}.docx", text_to_blocks(text), name)
        self._add_share_paths([str(dest)])
        return {"ok": True, "name": dest.name, **self.share_state()}
