"""The new API methods: Save page jobs, Papers downloads, ChatGPT permissions, Faceclaims favourites, Share text."""
import sys
import time
import types
from pathlib import Path

import pytest

from val import net
from val.app import api as api_mod
from val.modules.chatgpt import auth

from tests.test_webpage_papers import PAGE, png


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace())
    monkeypatch.setattr(api_mod.Api, "PROCESS_DOWNLOADS", False)
    monkeypatch.setattr(api_mod.Api, "AUTO_START_SHARE", False)
    monkeypatch.setattr(api_mod.Api, "AUTO_CHECK", False)
    a = api_mod.Api()
    a.set_setting("download_dir", str(tmp_path / "dl"))
    return a


def wait(cond, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_page_preview_and_save(api, tmp_path, monkeypatch):
    files = {"https://en.wikipedia.org/wiki/Bengal_tiger": (PAGE.encode(), "text/html"),
             "https://en.wikipedia.org/img/tiger-1200.jpg": (png(900, 600), "image/png"),
             "https://en.wikipedia.org/img/lazy.png": (png(640, 480), "image/png")}
    monkeypatch.setattr(net, "get", lambda url, **kw: net.Reply(files[url][0], url, files[url][1]) if url in files else (_ for _ in ()).throw(net.NetError("404")))
    assert not api.page_preview("not a link")["ok"]
    pv = api.page_preview("https://en.wikipedia.org/wiki/Bengal_tiger")
    assert pv["ok"] and pv["folder"] == "wikipedia_Bengal_tiger" and pv["small"] == 1 and pv["page"]["pictures"] == 3
    assert pv["parent"].endswith(str(Path("dl") / "Pages"))
    r = api.page_save({"url": "https://en.wikipedia.org/wiki/Bengal_tiger", "text": True, "pictures": True, "summary": True})
    assert r["ok"]
    assert wait(lambda: api._page_jobs[r["id"]].state != "Saving")
    j = api.poll()["pages"][0]
    assert j["state"] == "Done" and j["pictures"] == 2 and j["docx"].endswith("Bengal tiger.docx")
    assert "summary" not in j["detail"]            # not signed in: saved without a summary
    assert Path(j["folder"]).parent == tmp_path / "dl" / "Pages"
    assert not api.page_save({"url": "https://x.com", "text": False, "pictures": False})["ok"]


def test_chatgpt_buttons_need_sign_in_and_permission(api):
    st = api.gpt_status()
    assert not st["signed_in"] and not any(st["allowed"].values()) and len(st["features"]) == 7
    r = api.gpt_tasks("buy milk")
    assert not r["ok"] and "Sign in" in r["error"]
    auth._write(auth.folder() / "credentials.json", {"access_token": "A", "refresh_token": "R", "client_id": "oaiapp_1",
                                                     "scopes": auth.SCOPES.split(), "saved_at": time.time(), "expires_in": 3600})
    assert api.gpt_status()["allowed"]["kb"]
    api.gpt_set_feature("kb", False)
    st = api.gpt_status()
    assert not st["allowed"]["kb"] and st["allowed"]["pp"]
    assert "switched off" in api.gpt_tasks("buy milk")["error"]
    auth._write(auth.folder() / "credentials.json", {"access_token": "A", "refresh_token": "R", "client_id": "oaiapp_1",
                                                     "scopes": ["openid"], "saved_at": time.time(), "expires_in": 3600})
    assert "allowed" in api.gpt_explain("t", "a")["error"]


def test_papers_download_only_free(api, tmp_path, monkeypatch):
    from val.modules.papers import openalex
    monkeypatch.setattr(openalex, "fetch_pdf", lambda p: b"%PDF-1")
    assert not api.papers_download([{"title": "x", "free": False}], "t")["ok"]
    r = api.papers_download([{"title": "Good", "free": True, "authors": ["A B"], "year": 2021}], "sleep and memory")
    assert wait(lambda: api._paper_jobs[r["id"]].state != "Downloading")
    assert (tmp_path / "dl" / "Papers" / "sleep and memory" / "2021 - B - Good.pdf").exists()


def test_faceclaims_favourites(api):
    p = {"name": "X", "wikidata": "Q1", "age": 30, "photo": "", "traits": []}
    assert api.fc_toggle_save(p)[0]["wikidata"] == "Q1"
    assert api.fc_saved()[0]["name"] == "X"
    assert api.fc_toggle_save(p) == []


def test_share_text_becomes_word_file(api):
    assert not api.share_add_text("  ")["ok"]
    r = api.share_add_text("Meeting at 5 pm tomorrow\nbring the forms")
    assert r["ok"] and r["name"] == "Meeting at 5 pm tomorrow.docx"
    assert api._share_items and api._share_items[-1]["path"].endswith(".docx")


def test_settings_know_the_new_pages(api):
    assert api.set_setting("settings_section", "ai")["ok"]
    assert api.init()["settings"]["settings_section"] == "ai"
    assert "gpt" in api.init() and api.set_setting("papers_ui", {"years": "Since 2020"})["ok"]


def test_finish_sound_file_and_setting(api):
    import wave
    from val.app.api_more import ding_file
    f = ding_file()
    with wave.open(str(f)) as w:
        assert w.getframerate() == 44100 and 1.2 < w.getnframes() / 44100 < 1.5
    assert api.init()["settings"]["finish_sound"] is True
    api.set_setting("finish_sound", False)
    assert api.play_ding().get("muted")


def test_steps_show_in_status_and_stop(api, monkeypatch):
    import threading
    auth._write(auth.folder() / "credentials.json", {"access_token": "A", "refresh_token": "R", "client_id": "oaiapp_1",
                                                     "scopes": auth.SCOPES.split(), "saved_at": time.time(), "expires_in": 3600})
    gate, seen = threading.Event(), {}

    def slow_find(gpt, crit, count, progress=None, stop=None):
        progress("names", 0, 4)
        progress("check", 1, 4)
        gate.wait(3)
        if stop():
            raise InterruptedError
        return []
    from val.modules.chatgpt import faceclaims
    monkeypatch.setattr(faceclaims, "find", slow_find)
    out = {}
    t = threading.Thread(target=lambda: out.update(api.fc_find({})))
    t.start()
    assert wait(lambda: api.gpt_status()["steps"].get("fc"))
    steps = api.gpt_status()["steps"]["fc"]
    assert steps[0][2] == "done" and steps[1][:3] == ["Checking each name on Wikidata", "Real person, actor, alive, 18 or older · 1 of 4", "now"]
    api.gpt_stop("fc")
    gate.set()
    t.join(3)
    assert out == {"ok": False, "stopped": True, "error": "Stopped."} and not api.gpt_status()["steps"]
