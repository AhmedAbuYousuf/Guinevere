"""Guinevere: choosing a moved data folder, the window icon, and the new name."""
import sys
import types
from pathlib import Path

import pytest

from val.app import api as api_mod
from val.app import winicon
from val import config


@pytest.fixture(autouse=True)
def fake_webview(monkeypatch):
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(FOLDER_DIALOG=20))


class FakeWindow:
    def __init__(self, answer):
        self.answer = answer

    def create_file_dialog(self, kind, **kw):
        return self.answer


def test_pick_data_folder_points_guinevere_at_it(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    a = api_mod.Api()
    moved = tmp_path / "Moved data"
    a._window = FakeWindow([str(moved)])
    r = a.pick_data_folder()
    assert r["ok"] and r["restart"] and Path(r["folder"]) == moved.resolve()
    assert config.pointer_file().read_text(encoding="utf-8") == str(moved.resolve())
    assert config.app_home() == moved.resolve()          # used from the next start


def test_pick_data_folder_cancelled(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    a = api_mod.Api()
    a._window = FakeWindow(None)
    assert a.pick_data_folder() == {"ok": False}


def test_icon_file_ships_and_is_harmless_off_windows(monkeypatch):
    assert winicon.ICON.exists() and winicon.ICON.suffix == ".ico"
    monkeypatch.setattr(winicon.sys, "platform", "linux")
    winicon.set_app_id()
    winicon.apply_icon(object())                           # does nothing, raises nothing


def test_new_name_everywhere_but_real_paths():
    root = Path(__file__).resolve().parent.parent
    html = (root / "val" / "webui" / "index.html").read_text(encoding="utf-8")
    assert "<title>Guinevere</title>" in html
    # Dec 19: no logo inside the app (the moon icon is only on the taskbar and window); a breadcrumb bar instead
    assert "brand-logo" not in html and 'id="crumbPage"' in html and 'class="side side-rail"' in html
    for f in list((root / "val").rglob("*.py")) + list((root / "val" / "webui").glob("*.js")):
        text = f.read_text(encoding="utf-8")
        leftover = text.replace("E:\\\\V.A.L", "").replace("E:\\V.A.L", "")
        assert "V.A.L" not in leftover, f


def test_home_page_and_corner_card_actions():
    """Dec 19: Home (one text bar) is the first rail icon and the start page; the corner card has Pause, Stop, Open folder."""
    from pathlib import Path
    web = Path(__file__).resolve().parents[1] / "val" / "webui"
    html = (web / "index.html").read_text(encoding="utf-8")
    assert 'id="page-home"' in html and 'data-page="home"' in html and "home.js" in html
    assert html.index('data-page="home"') < html.index('data-page="projects"')
    assert (web / "guinevere-icon.png").stat().st_size > 1000
    app = (web / "app.js").read_text(encoding="utf-8")
    assert 'navigate("home")' in app and 'home: "Home"' in app
    home = (web / "home.js").read_text(encoding="utf-8")
    assert "call(\"look_up\", url)" in home and "openLookup()" in home and "PG.open(url, true)" in home
    assert "HM.started" in app and "HM.onJobs" in app
    more = (web / "more.js").read_text(encoding="utf-8")
    for act in ('"pause"', '"resume"', '"stop"', '"folder"'):
        assert act in more
    css = (web / "flat.css").read_text(encoding="utf-8")
    assert "Starlight hover" in css and "--acc-hi-rgb" in css and ".gv-dock.home" in css
