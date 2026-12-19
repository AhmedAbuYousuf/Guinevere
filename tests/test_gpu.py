"""Whisper on the graphics card: library detection, the setting, setup, and falling back to the processor."""
from pathlib import Path

import pytest

from val.app import api as api_mod
from val.modules.downloader import transcribe
from val.tools import components, gpu


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(components, "find_tool", lambda name: None)
    import val.modules.downloader.options as opts_mod
    monkeypatch.setattr(opts_mod, "find_tool", lambda name: None)
    monkeypatch.setattr(gpu, "_gpu_cache", {"gpu": {"name": "NVIDIA GeForce RTX 5060", "memory": "8 GB"}})
    monkeypatch.setattr(gpu, "_added", set())


def fake_libs(platform="win32"):
    home = gpu.cuda_home()
    for pkg, f in (("cublas", "cublas64_12.dll" if platform == "win32" else "libcublas.so.12"),
                   ("cudnn", "cudnn64_9.dll" if platform == "win32" else "libcudnn.so.9")):
        d = home / "nvidia" / pkg / ("bin" if platform == "win32" else "lib")
        d.mkdir(parents=True, exist_ok=True)
        (d / f).write_bytes(b"x")


def test_libs_live_in_the_data_folder_and_are_found(monkeypatch):
    monkeypatch.setattr(gpu.sys, "platform", "win32")
    assert gpu.cuda_home().parent.name == "tools"
    assert "home" in gpu.cuda_home().parts            # inside Guinevere's data folder, not C:\
    assert not gpu.libs_ready()
    fake_libs()
    assert gpu.libs_ready()
    gpu.add_dll_dirs()
    assert str(gpu.cuda_home() / "nvidia" / "cudnn" / "bin") in gpu.os.environ["PATH"]


def test_device_setting_defaults_to_processor_and_is_cleaned():
    a = api_mod.Api()
    assert a.init()["settings"]["whisper_device"] == "cpu"
    a.set_setting("whisper_device", "something odd")
    assert a._settings_dict()["whisper_device"] == "cpu"
    a.set_setting("whisper_device", "gpu")
    assert a._settings_dict()["whisper_device"] == "gpu"
    st = a.gpu_status()
    assert st["card"]["name"].endswith("RTX 5060") and not st["libs"] and not st["verified"]


def test_setup_installs_tests_and_marks_ready(monkeypatch):
    monkeypatch.setattr(gpu.sys, "platform", "win32")
    calls = []
    monkeypatch.setattr(gpu, "install", lambda progress, cancel=None: (calls.append("install"),
                                                                        progress("Collecting nvidia-cudnn-cu12"),
                                                                        fake_libs()))
    monkeypatch.setattr(gpu, "verify", lambda path: calls.append("verify"))
    a = api_mod.Api()
    r = a.gpu_setup()
    assert r["ok"] and calls == ["install", "verify"]
    assert r["settings"]["whisper_device"] == "gpu"
    assert r["gpu"]["libs"] and r["gpu"]["verified"]
    assert "gpu" not in a._activity


def test_failed_setup_goes_back_to_processor(monkeypatch):
    monkeypatch.setattr(gpu, "install", lambda progress, cancel=None: None)

    def broken(path):
        raise RuntimeError("Library cudnn_ops64_9.dll is not found")
    monkeypatch.setattr(gpu, "verify", broken)
    a = api_mod.Api()
    r = a.gpu_setup()
    assert not r["ok"] and "cudnn" in r["error"]
    assert r["settings"]["whisper_device"] == "cpu"
    assert r["gpu"]["error"] and not r["gpu"]["verified"]


def test_no_card_means_no_setup(monkeypatch):
    monkeypatch.setattr(gpu, "_gpu_cache", {"gpu": None})
    monkeypatch.setattr(gpu, "_nvidia_smi", lambda: None)
    r = api_mod.Api().gpu_setup()
    assert not r["ok"] and "No NVIDIA" in r["error"]


def test_remove_deletes_libraries(monkeypatch):
    monkeypatch.setattr(gpu.sys, "platform", "win32")
    fake_libs()
    a = api_mod.Api()
    a.set_setting("whisper_device", "gpu")
    r = a.gpu_remove()
    assert r["ok"] and not gpu.cuda_home().exists() and r["settings"]["whisper_device"] == "cpu"


class Seg:
    def __init__(self, a, b, t):
        self.start, self.end, self.text = a, b, t


class FakeModel:
    def __init__(self, fail=False):
        self.fail = fail

    def transcribe(self, path, **kw):
        def segs():
            if self.fail:          # like CTranslate2: the libraries only load once work starts
                raise RuntimeError("CUDA failed with error out of memory")
            yield Seg(0, 1, " hello ")
        return segs(), type("I", (), {"duration": 1})()


def test_graphics_card_failure_finishes_on_processor(tmp_path, monkeypatch):
    media = tmp_path / "talk.mp3"
    media.write_bytes(b"")
    used = []
    monkeypatch.setattr(transcribe, "_wants_gpu", lambda prefer: prefer == "gpu")
    monkeypatch.setattr(transcribe, "_load", lambda name, device="cpu": (used.append(device), FakeModel(device == "cuda"))[1])
    notes = []
    txt, srt = transcribe.transcribe_file(str(media), "small", prefer="gpu", notice=notes.append)
    assert used == ["cuda", "cpu"]
    assert "Finishing on the processor" in notes[0] and "out of memory" in notes[0]
    assert Path(txt).read_text(encoding="utf-8").strip() == "hello"


def test_processor_is_used_when_libraries_are_missing(tmp_path, monkeypatch):
    media = tmp_path / "talk.mp3"
    media.write_bytes(b"")
    used = []
    monkeypatch.setattr(transcribe, "_load", lambda name, device="cpu": (used.append(device), FakeModel())[1])
    transcribe.transcribe_file(str(media), "small", prefer="gpu")
    assert used == ["cpu"]                      # no libraries set up yet: straight to the processor


def test_downloads_carry_the_device_choice():
    from val.modules.downloader.options import DownloadOptions
    o = DownloadOptions.from_dict({"output_dir": "d", "whisper_device": "gpu"})
    assert o.whisper_device == "gpu"
    assert DownloadOptions.from_dict(o.to_dict()).whisper_device == "gpu"
    assert DownloadOptions(output_dir="d").whisper_device == "cpu"
