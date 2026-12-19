"""Running Whisper on an NVIDIA graphics card.

faster-whisper (CTranslate2) needs NVIDIA's cuBLAS and cuDNN 9 libraries to use the
graphics card. Guinevere keeps its own copy in <data>/tools/cuda, installed from PyPI with
pip --target, so nothing lands on C: and nothing system-wide changes. The NVIDIA
driver itself is the only thing that must already be on the PC.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from val.config import tools_dir

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# cuBLAS 12.8+ is the first with kernels for RTX 50-series (Blackwell) cards.
PACKAGES = ["nvidia-cublas-cu12>=12.8", "nvidia-cudnn-cu12>=9,<10"]
APPROX_SIZE = "about 1.2 GB"
# The RTX 50 series can't use int8_float16 in CTranslate2; float16 works on every card that runs it.
GPU_COMPUTE = "float16"
CPU_COMPUTE = "int8"
# faster-whisper uses only 4 threads unless told otherwise. 8 suits a 14-core i5-14600K and leaves
# room for a second transcript or the rest of the PC; small PCs keep what they have.
CPU_THREADS = max(1, min(8, (os.cpu_count() or 4) - 2))

_added: set[str] = set()
_gpu_cache: dict = {}


def cuda_home() -> Path:
    """<data>/tools/cuda, beside Guinevere's other tools."""
    return tools_dir().parent / "cuda"


def _bin_dirs() -> list[Path]:
    home = cuda_home()
    dirs = [Path(p) for p in glob.glob(str(home / "nvidia" / "*" / "bin"))]
    dirs += [Path(p) for p in glob.glob(str(home / "nvidia" / "*" / "lib"))]
    return [d for d in dirs if d.is_dir()]


def _have(pattern: str) -> bool:
    return any(glob.glob(str(d / pattern)) for d in _bin_dirs())


def libs_ready() -> bool:
    """True when cuBLAS and cuDNN 9 are in Guinevere's cuda folder."""
    if sys.platform == "win32":
        return _have("cublas64_12.dll") and _have("cudnn64_9.dll")
    return _have("libcublas.so.12*") and _have("libcudnn.so.9*")


def add_dll_dirs() -> None:
    """Let CTranslate2 find the NVIDIA libraries. Safe to call more than once."""
    for d in _bin_dirs():
        s = str(d)
        if s in _added:
            continue
        _added.add(s)
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(s)
            except OSError:
                pass
        # CTranslate2 also loads some libraries by name, which goes through PATH.
        os.environ["PATH"] = s + os.pathsep + os.environ.get("PATH", "")


def _nvidia_smi() -> str | None:
    found = shutil.which("nvidia-smi")
    if found:
        return found
    if sys.platform == "win32":
        for p in (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe"),
                  os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                               "NVIDIA Corporation", "NVSMI", "nvidia-smi.exe")):
            if os.path.exists(p):
                return p
    return None


def find_gpu(refresh: bool = False) -> dict | None:
    """The first NVIDIA card: {"name": ..., "memory": "8 GB"}, or None. Asks the driver once."""
    if "gpu" in _gpu_cache and not refresh:
        return _gpu_cache["gpu"]
    gpu = None
    smi = _nvidia_smi()
    if smi:
        try:
            out = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW).stdout
            line = next((ln for ln in out.splitlines() if ln.strip()), "")
            if line:
                name, _, mem = line.partition(",")
                try:
                    gb = round(int(mem.strip()) / 1024)
                    memory = f"{gb} GB"
                except ValueError:
                    memory = ""
                gpu = {"name": name.strip(), "memory": memory}
        except (OSError, subprocess.SubprocessError):
            gpu = None
    _gpu_cache["gpu"] = gpu
    return gpu


def install(progress, cancel: threading.Event | None = None) -> None:
    """Download cuBLAS and cuDNN 9 into <data>/tools/cuda (about 1.2 GB)."""
    from val.tools.components import pip_install
    home = cuda_home()
    home.mkdir(parents=True, exist_ok=True)
    # --no-cache-dir: the wheels are big, keep one copy, not two.
    pip_install(["--upgrade", "--no-cache-dir", "--target", str(home), *PACKAGES], progress, cancel=cancel)
    # Older CTranslate2 builds have no kernels for new cards; 4.5+ is built for CUDA 12 / cuDNN 9.
    try:
        from importlib.metadata import version
        major, minor = (int(x) for x in version("ctranslate2").split(".")[:2])
        if (major, minor) < (4, 5):
            pip_install(["--upgrade", "--upgrade-strategy", "only-if-needed", "ctranslate2>=4.5"],
                        progress, cancel=cancel)
    except Exception:  # noqa: BLE001 - not installed yet: faster-whisper's install brings a new one
        pass
    add_dll_dirs()


def remove() -> None:
    shutil.rmtree(cuda_home(), ignore_errors=True)


def verify(model_path: str | None) -> None:
    """Prove the card works: load a model on it and transcribe one second of silence.
    Raises with the reason when it doesn't."""
    add_dll_dirs()
    import ctranslate2
    if ctranslate2.get_cuda_device_count() < 1:
        raise RuntimeError("Whisper can't see the graphics card. Updating the NVIDIA driver usually fixes this.")
    if not model_path:
        return                      # no model yet: the device count is all we can check
    import numpy as np
    from faster_whisper import WhisperModel
    model = WhisperModel(model_path, device="cuda", compute_type=GPU_COMPUTE)
    segs, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language="en")
    list(segs)                       # cuDNN and cuBLAS are only loaded once work starts
