"""Turn downloaded files into .txt transcripts and .srt subtitles with faster-whisper."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from val.tools import gpu, whisper_models

_models: dict[str, object] = {}
_lock = threading.Lock()

MEDIA_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".mp3", ".m4a", ".opus", ".ogg", ".wav", ".flac", ".aac"}


def _load(name: str, device: str = "cpu"):
    """The model on the processor ("cpu") or the NVIDIA graphics card ("cuda")."""
    if not whisper_models.is_downloaded(name):
        raise RuntimeError(f"The Whisper '{name}' model isn't downloaded. Get it in Settings > Tools & updates.")
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError("Whisper isn't installed. Install it in Settings > Tools & updates.") from e
    key = f"{name}@{device}"
    with _lock:
        if key not in _models:
            if device == "cuda":
                gpu.add_dll_dirs()
                _models[key] = WhisperModel(str(whisper_models.model_path(name)), device="cuda",
                                            compute_type=gpu.GPU_COMPUTE)
            else:
                _models[key] = WhisperModel(str(whisper_models.model_path(name)), device="cpu",
                                            compute_type=gpu.CPU_COMPUTE, cpu_threads=gpu.CPU_THREADS)
        return _models[key]


def _wants_gpu(prefer: str) -> bool:
    return prefer == "gpu" and gpu.libs_ready()


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_outputs(media: Path, segments: list[tuple[float, float, str]]) -> tuple[Path, Path]:
    """Write <name>.txt and <name>.whisper.srt next to the media file."""
    txt = media.with_suffix(".txt")
    srt = media.with_name(media.stem + ".whisper.srt")
    txt.write_text("\n".join(text for _, _, text in segments) + "\n", encoding="utf-8")
    blocks = [f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{text}\n" for i, (a, b, text) in enumerate(segments, 1)]
    srt.write_text("\n".join(blocks), encoding="utf-8")
    return txt, srt


def _run(model, path, language, progress, should_stop):
    segments_iter, info = model.transcribe(path, language=language or None, vad_filter=True)
    duration = getattr(info, "duration", None) or 0
    segments: list[tuple[float, float, str]] = []
    for seg in segments_iter:            # transcription happens as this is consumed
        if should_stop():
            raise InterruptedError("Cancelled")
        segments.append((seg.start, seg.end, seg.text.strip()))
        if progress:
            progress(min(seg.end / duration, 1.0) if duration else None)
    return segments


def transcribe_file(path: str, model_name: str, language: str = "",
                    progress: Callable[[float | None], None] | None = None,
                    should_stop: Callable[[], bool] = lambda: False,
                    prefer: str = "cpu", notice: Callable[[str], None] | None = None) -> tuple[Path, Path]:
    """prefer="gpu" uses the graphics card when its libraries are set up. Any failure there
    (driver, libraries, memory) starts the file again on the processor."""
    if _wants_gpu(prefer):
        try:
            segments = _run(_load(model_name, "cuda"), path, language, progress, should_stop)
            return write_outputs(Path(path), segments)
        except InterruptedError:
            raise
        except Exception as e:  # noqa: BLE001
            with _lock:
                _models.pop(f"{model_name}@cuda", None)
            reason = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
            if notice:
                notice(f"The graphics card couldn't transcribe ({reason}). Finishing on the processor.")
            if progress:
                progress(0.0)
    segments = _run(_load(model_name, "cpu"), path, language, progress, should_stop)
    return write_outputs(Path(path), segments)


def transcribe_job(job, on_change, on_log) -> None:
    """Transcriber hook for engine.run_job: transcribes each media file the job saved."""
    from val.modules.downloader.engine import Cancelled  # avoid import cycle

    media = [f for f in job.files if Path(f).suffix.lower() in MEDIA_EXTS]
    for i, f in enumerate(media, 1):
        job.detail = f"Transcribing {i} of {len(media)}" if len(media) > 1 else "Transcribing"
        job.fraction = 0.0
        on_change(job)

        def prog(frac, _i=i):
            job.fraction = frac
            on_change(job)
        try:
            txt, srt = transcribe_file(f, job.options.whisper_model, job.options.whisper_language,
                                       prog, lambda: job.cancelled,
                                       prefer=getattr(job.options, "whisper_device", "cpu"), notice=on_log)
        except InterruptedError:
            raise Cancelled()
        job.files += [str(txt), str(srt)]
        on_log(f"Transcript: {txt}")
