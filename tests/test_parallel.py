"""Using more of the PC: two downloads at once, several images at once, more Whisper threads."""
import threading
import time
import types

import pytest

from val.app import api as api_mod
from val.modules.downloader import options as opts_mod
from val.modules.downloader.engine import JobState
from val.modules.extractor import engine as ex_engine
from val.tools import components, gpu

RUNNING = []
GATE = threading.Event()


def slow_runner(job, on_change, on_log, transcriber=None):
    RUNNING.append(job.id)
    GATE.wait(5)
    job.state = JobState.DONE


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(components, "find_tool", lambda name: None)
    monkeypatch.setattr(opts_mod, "find_tool", lambda name: None)


def test_two_downloads_run_at_once():
    RUNNING.clear(); GATE.clear()
    a = api_mod.Api()
    assert len(a._download_pool) == 2
    for w in a._download_pool:
        w.runner = "tests.test_parallel:slow_runner"
    jobs = [types.SimpleNamespace(id=i, cancelled=False, state=JobState.QUEUED, title=f"v{i}", detail="") for i in (1, 2, 3)]
    for j in jobs:
        a._work.put(j)
    deadline = time.time() + 3
    while len(RUNNING) < 2 and time.time() < deadline:
        time.sleep(0.02)
    time.sleep(0.2)
    assert sorted(RUNNING) == [1, 2]            # the third waits for a free slot
    GATE.set()
    deadline = time.time() + 3
    while len(RUNNING) < 3 and time.time() < deadline:
        time.sleep(0.02)
    assert RUNNING[-1] == 3


def test_more_connections_per_download():
    from val.modules.downloader.options import DownloadOptions, build_args
    argv = build_args(DownloadOptions(output_dir="x"))
    assert argv[argv.index("--concurrent-fragments") + 1] == "8"


def test_whisper_uses_more_processor_threads(monkeypatch):
    assert 1 <= gpu.CPU_THREADS <= 8
    import importlib
    monkeypatch.setattr("os.cpu_count", lambda: 20)
    g = importlib.reload(gpu)
    try:
        assert g.CPU_THREADS == 8                # i5-14600K: 20 threads -> 8, not faster-whisper's 4
    finally:
        monkeypatch.undo()
        importlib.reload(gpu)


def test_extractor_reads_images_side_by_side(tmp_path, monkeypatch):
    monkeypatch.setattr(ex_engine, "PARALLEL", 3)
    reading, gate = [], threading.Event()

    def fake_read(self, job):
        reading.append(job.id)
        gate.wait(5)
    monkeypatch.setattr(ex_engine.Extractor, "_read", fake_read)
    monkeypatch.setattr(ex_engine.Extractor, "_save_meta", lambda self, job: None)
    ex = ex_engine.Extractor(tmp_path / "ex", lambda: None)
    ids = [ex.add_bytes(f"p{i}.png", b"x", ["eng"])["id"] for i in range(4)]
    deadline = time.time() + 3
    while len(reading) < 3 and time.time() < deadline:
        time.sleep(0.02)
    time.sleep(0.2)
    assert len(reading) == 3 and ids[3] not in reading
    gate.set()
    deadline = time.time() + 3
    while not all(j["state"] == "done" for j in ex.jobs()) and time.time() < deadline:
        time.sleep(0.02)
    assert all(j["state"] == "done" for j in ex.jobs())
    assert ex._workers == 0                       # threads end when the queue is empty


def test_each_tesseract_gets_a_share_of_the_cores():
    assert 1 <= ex_engine.PARALLEL <= 3
    assert 1 <= int(ex_engine.TESS_THREADS) <= 4
