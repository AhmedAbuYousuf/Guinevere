"""Tool check results survive a restart, and Guinevere checks by itself in the background."""
from datetime import datetime, timedelta

import pytest

from val.app import api as api_mod
from val.tools.components import CheckResult, Installed, Status


class FakeTool:
    def __init__(self, key, version, latest):
        self.key, self.name, self.description = key, key.title(), ""
        self.version, self.latest_v = version, latest
        self.checks = 0

    def installed(self):
        return Installed(self.version, path="x")

    def check(self):
        self.checks += 1
        status = Status.UPDATE_AVAILABLE if self.version != self.latest_v else Status.UP_TO_DATE
        return CheckResult(self.installed(), self.latest_v, status)

    def update_supported(self):
        return True, ""


@pytest.fixture
def tools(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    made = {"ytdlp": FakeTool("ytdlp", "2026.11.30", "2026.12.12"), "deno": FakeTool("deno", "2.9.9", "2.9.9")}
    monkeypatch.setattr(api_mod, "default_components", lambda settings: list(made.values()))
    return made


def test_results_are_back_after_a_restart(tools):
    a = api_mod.Api()
    assert a.init()["tools"] == {}                   # first run ever: nothing saved yet
    a.check_tools()
    assert (api_mod.app_home() / "tools" / "status.json").exists()
    b = api_mod.Api()                                 # "run it again from VS Code"
    saved = b.init()["tools"]
    assert saved["ytdlp"]["status"] == "update_available" and saved["deno"]["installed"] == "2.9.9"
    assert b.poll(0)["last_checked"]


def test_update_and_single_check_are_saved_too(tools):
    a = api_mod.Api()
    a.check_tools()
    tools["deno"].version = "3.0.0"
    tools["deno"].latest_v = "3.0.0"
    a.check_one("deno")
    assert api_mod.Api().init()["tools"]["deno"]["installed"] == "3.0.0"


def test_background_check_runs_when_the_last_one_is_old(tools, monkeypatch):
    a = api_mod.Api()
    a.check_tools()
    a._settings.set("last_checked", (datetime.now() - timedelta(hours=7)).isoformat(timespec="minutes"))
    calls = []
    monkeypatch.setattr(a, "check_tools", lambda background=False: calls.append(background))
    monkeypatch.setattr(api_mod.time, "sleep", lambda s: (_ for _ in ()).throw(StopIteration) if s > 60 else None)
    with pytest.raises(StopIteration):
        a._auto_check_loop()
    assert calls == [True]


def test_recent_check_only_rechecks_tools_that_changed(tools, monkeypatch):
    a = api_mod.Api()
    a.check_tools()
    before = {k: t.checks for k, t in tools.items()}
    tools["ytdlp"].version = "2026.12.12"           # updated outside Guinevere since the last check
    monkeypatch.setattr(api_mod.time, "sleep", lambda s: (_ for _ in ()).throw(StopIteration) if s > 60 else None)
    with pytest.raises(StopIteration):
        a._auto_check_loop()
    assert tools["ytdlp"].checks == before["ytdlp"] + 1
    assert tools["deno"].checks == before["deno"]   # unchanged: no network call
    assert a._tool_results["ytdlp"]["status"] == "up_to_date"


def test_a_broken_status_file_is_ignored(tools):
    f = api_mod.app_home() / "tools" / "status.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("{not json", encoding="utf-8")
    assert api_mod.Api().init()["tools"] == {}
