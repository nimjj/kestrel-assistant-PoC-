"""Speech to text with faster-whisper, running on CPU. Model is loaded on first use."""
from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path

from . import config

_model = None
_model_name = None
_lock = threading.Lock()


def _load():
    global _model, _model_name
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel

            _model_name = config.WHISPER_MODEL
            _model = WhisperModel(_model_name, device="cpu", compute_type="int8")
    return _model


def transcribe_bytes(data: bytes, suffix: str = ".wav") -> dict:
    model = _load()
    with tempfile.NamedTemporaryFile(suffix=suffix or ".wav", delete=False) as f:
        f.write(data)
        path = Path(f.name)
    try:
        t0 = time.time()
        segments, info = model.transcribe(str(path), language="en", beam_size=1, vad_filter=True)
        text = " ".join(s.text.strip() for s in segments).strip()
        return {"text": text, "model": _model_name, "seconds": round(time.time() - t0, 1),
                "audio_seconds": round(info.duration, 1)}
    finally:
        path.unlink(missing_ok=True)
