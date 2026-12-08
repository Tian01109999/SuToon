"""Tạo giọng đọc -> wav 48 kHz mono (cache theo bộ đọc + giọng + tốc độ + nội dung).

CapCut: gọi module Node `vendor/capcut_tts/bridge.js` bằng runtime/node (JSON qua stdin, giữ nguyên Unicode).
Edge: thư viện edge-tts. Tốc độ đọc chỉnh bằng FFmpeg atempo (CapCut bỏ qua tham số tốc độ phía máy chủ).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import subprocess
import threading
from pathlib import Path

from ..paths import ROOT, RUNTIME
from . import audio_io, voices

log = logging.getLogger("sutoon.tts")
CACHE = ROOT / "cache" / "tts"
PREVIEWS = ROOT / "cache" / "voice-previews"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


class TTSError(RuntimeError):
    pass


def _rate(rate: str) -> float:
    m = re.fullmatch(r"\s*([+-]?\d+)\s*%\s*", rate or "+0%")
    pct = int(m.group(1)) if m else 0
    return max(0.5, min(2.0, 1 + pct / 100))


def _capcut(text: str, voice: str, mp3: Path) -> None:
    node = RUNTIME / "node" / "node.exe"
    if not node.is_file():
        raise TTSError("Thiếu runtime/node/node.exe (bộ đọc CapCut).")
    payload = {"text": text, "voice": voice, "lang": "vi", "outPath": str(mp3.resolve())}
    try:
        r = subprocess.run([str(node), str(voices.VENDOR / "bridge.js")], input=json.dumps(payload, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                           creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        raise TTSError("CapCut quá thời gian trả lời.") from e
    if r.returncode or not mp3.is_file() or mp3.stat().st_size < 200:
        raise TTSError("CapCut không tạo được giọng: " + (r.stderr.strip()[-300:] or "tệp rỗng"))


def _edge(text: str, voice: str, mp3: Path) -> None:
    import edge_tts
    try:
        asyncio.run(edge_tts.Communicate(text, voice).save(str(mp3)))
    except Exception as e:  # noqa: BLE001
        raise TTSError(f"Edge TTS lỗi: {e}") from e
    if not mp3.is_file() or mp3.stat().st_size < 200:
        raise TTSError("Edge TTS trả về tệp rỗng.")


def synth(text: str, voice: str, rate: str = "+0%", gender: str = "male", fresh: bool = False) -> Path:
    """Trả về wav đã cache. CapCut lỗi -> thử giọng Edge cùng giới (ghi log), để việc dựng không dừng giữa chừng.
    fresh=True: bỏ bản cache, đọc lại từ đầu (nút "Lồng lại tiếng")."""
    text = " ".join((text or "").split())
    if not text:
        raise TTSError("Câu đọc rỗng.")
    if voices.get(voice) is None:
        voice = voices.fallback(gender)
    key = hashlib.sha1(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:20]
    wav = CACHE / f"{key}.wav"
    if wav.is_file() and not fresh:
        return wav
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:
        if fresh:
            wav.unlink(missing_ok=True)
        if wav.is_file():
            return wav
        CACHE.mkdir(parents=True, exist_ok=True)
        mp3 = CACHE / f"{key}.src.mp3"
        try:
            try:
                (_capcut if voices.engine_of(voice) == "capcut" else _edge)(text, voice, mp3)
            except TTSError as e:
                if voices.engine_of(voice) != "capcut":
                    raise
                alt = voices.fallback(voices.get(voice)["gender"])
                log.warning("%s — dùng tạm giọng Edge %s", e, alt)
                _edge(text, alt, mp3)
            speed = _rate(rate)
            af = ["silenceremove=start_periods=1:start_threshold=-50dB",   # bỏ khoảng lặng đầu
                  "areverse", "silenceremove=start_periods=1:start_threshold=-50dB", "areverse"]
            if abs(speed - 1) > 1e-3:
                af.append(f"atempo={speed:.4f}")
            tmp = wav.with_suffix(".part.wav")
            audio_io.run_ffmpeg(["-i", str(mp3), "-af", ",".join(af), "-ac", "1", "-ar", str(audio_io.SR),
                                 "-c:a", "pcm_s16le", str(tmp)])
            tmp.replace(wav)
        finally:
            mp3.unlink(missing_ok=True)
    return wav


def preview(voice: str, rate: str = "+0%") -> Path:
    """Câu nghe thử cho trang Cài đặt -> mp3 (nhẹ, phát được trong app)."""
    v = voices.get(voice)
    if v is None:
        raise TTSError("Không có giọng này.")
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    out = PREVIEWS / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', voice)}_{_rate(rate):.2f}.mp3"
    if not out.is_file():
        wav = synth(voices.SAMPLE, voice, rate, "female" if v["gender"] == "nu" else "male")
        audio_io.run_ffmpeg(["-i", str(wav), "-c:a", "libmp3lame", "-q:a", "4", str(out)])
    return out
