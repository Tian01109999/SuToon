"""Bộ tổng hợp âm thanh theo "công thức" (numpy, không mẫu ngoài): nhạc cụ hiện đại + truyền thống, bộ trống,
bản nhạc theo hợp âm / điệu trống, và hiệu ứng ghép từ các lớp âm cơ bản.

Dùng ở hai chỗ:
- tools/build_audio.py --themes: dựng sẵn kho chủ đề hiện đại (đời thường, tình yêu, học đường, hài hước...).
- sutoon/ai_sound.py: AI (Claude / ChatGPT / Gemini) chỉ trả về CÔNG THỨC JSON (nhịp, giọng, hợp âm, nhạc cụ,
  các lớp âm…), app tự tổng hợp ra âm thanh — không chạy mã lạ, không cần mẫu âm có bản quyền.

Mọi hàm trả về float64 mono 48 kHz; người gọi tự chuẩn hoá.
"""
from __future__ import annotations

import numpy as np

from . import hist_audio as H

SR = H.SR
band, env, place, fades, norm, loop_seamless = H.band, H.env, H.place, H.fades, H.norm, H.loop_seamless


def midi(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _t(dur: float) -> np.ndarray:
    return np.arange(max(1, int(dur * SR))) / SR


def _osc(ph: np.ndarray, wave: str) -> np.ndarray:
    """ph = pha tính theo chu kỳ (cycles)."""
    p = ph % 1.0
    if wave == "square":
        return np.sign(np.sin(2 * np.pi * ph)) * 0.6
    if wave == "saw":
        return (2 * p - 1) * 0.6
    if wave == "triangle":
        return 2 * np.abs(2 * p - 1) - 1
    return np.sin(2 * np.pi * ph)


def _adsr(n: int, a: float, d: float, s: float, r: float, hold: float) -> np.ndarray:
    t = np.arange(n) / SR
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rel = np.clip(1 - (t - hold) / max(r, 1e-4), 0, 1)
    return e * np.where(t > hold, rel, 1.0)


# ------------------------------------------------------------------ nhạc cụ (mỗi hàm: tần số, độ dài nốt -> mảng)
def piano(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    ln = min(dur + 1.2, 4.0)
    t = _t(ln)
    B = 0.0004
    x = np.zeros_like(t)
    for k, g in enumerate((1.0, 0.55, 0.32, 0.22, 0.12, 0.08, 0.05, 0.03), 1):
        fk = f * k * np.sqrt(1 + B * k * k)
        if fk > SR / 2.3:
            break
        dec = 2.6 / (1 + 0.35 * k) * (220 / max(f, 60)) ** 0.35
        x += g * np.sin(2 * np.pi * fk * t + rng.uniform(0, 6.28)) * np.exp(-t / dec)
    ham = band(rng.standard_normal(len(t)), f, f * 8) * np.exp(-t / 0.012) * 0.25
    x = (x + ham) * np.clip(t / 0.003, 0, 1)
    x *= np.clip(1 - (t - dur) / 0.25, 0, 1)        # thả phím
    return x * vel


def epiano(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    ln = min(dur + 0.8, 4.0)
    t = _t(ln)
    mod = np.sin(2 * np.pi * f * 2 * t) * (1.2 * np.exp(-t / 0.25) + 0.15)   # FM kiểu Rhodes
    x = np.sin(2 * np.pi * f * t + mod) * np.exp(-t / 1.6)
    x += 0.25 * np.sin(2 * np.pi * f * 4.01 * t) * np.exp(-t / 0.08)
    x *= 1 + 0.12 * np.sin(2 * np.pi * 4.5 * t)                                    # tremolo nhẹ
    x *= np.clip(t / 0.002, 0, 1) * np.clip(1 - (t - dur) / 0.2, 0, 1)
    return x * vel


def guitar(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    x = H.pluck(rng, f, min(dur + 0.6, 3.0), 0.45, 0.997)
    return band(x, 70, 5000) * vel


def ukulele(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    x = H.pluck(rng, f, min(dur + 0.3, 1.6), 0.7, 0.993)
    return band(x, 150, 7000) * vel


def dan_tranh(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    return H.pluck(rng, f, min(dur * 2 + 0.5, 2.6), 0.6) * vel


def bell(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    """Chuông nhỏ / glockenspiel / hộp nhạc."""
    t = _t(min(2.2, dur + 1.5))
    x = sum(g * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d) for r, g, d in
            ((1, 1.0, 0.9), (2.76, 0.35, 0.25), (5.4, 0.18, 0.1), (8.93, 0.08, 0.05)))
    return x * np.clip(t / 0.001, 0, 1) * vel


def marimba(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(min(1.4, dur + 0.6))
    x = np.sin(2 * np.pi * f * t) * np.exp(-t / 0.45) + 0.3 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.05)
    return x * np.clip(t / 0.002, 0, 1) * vel


def strings(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    ln = dur + 0.5
    t = _t(ln)
    x = np.zeros_like(t)
    for det in (-0.08, 0.0, 0.07):        # 3 dây hơi lệch -> dày
        ph = np.cumsum(f * 2 ** (det / 12) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t + rng.uniform(0, 6)))) / SR
        x += _osc(ph, "saw")
    x = band(x, 120, 3200)
    return x * _adsr(len(t), 0.18, 0.4, 0.85, 0.45, dur) * 0.5 * vel


def pad(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    ln = dur + 0.8
    t = _t(ln)
    x = sum(np.sin(2 * np.pi * f * 2 ** (d / 12) * t + rng.uniform(0, 6)) for d in (-0.12, 0, 0.11))
    x += 0.3 * sum(np.sin(2 * np.pi * 2 * f * 2 ** (d / 12) * t) for d in (-0.1, 0.1))
    return x * _adsr(len(t), 0.5, 0.8, 0.8, 0.8, dur) * 0.35 * vel


def organ(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(dur + 0.15)
    x = sum(g * np.sin(2 * np.pi * f * r * t) for r, g in ((0.5, 0.5), (1, 1), (2, 0.6), (3, 0.3), (4, 0.2)))
    return x * _adsr(len(t), 0.01, 0.1, 1.0, 0.12, dur) * 0.35 * vel


def lead(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(dur + 0.15)
    v = 1 + 0.006 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.15) / 0.3, 0, 1)
    ph = np.cumsum(f * v) / SR
    x = band(_osc(ph, "square") + 0.5 * _osc(ph * 1.003, "saw"), 0, 3500)
    return x * _adsr(len(t), 0.01, 0.15, 0.7, 0.12, dur) * 0.5 * vel


def flute(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    return H.flute(rng, f, dur) * vel


def whistle(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(dur)
    ph = np.cumsum(f * (1 + 0.01 * np.sin(2 * np.pi * 6 * t))) / SR
    x = np.sin(2 * np.pi * ph) + band(rng.standard_normal(len(t)), f * 0.9, f * 1.2) * 0.04
    return x * _adsr(len(t), 0.04, 0.2, 0.85, 0.08, dur - 0.08) * 0.6 * vel


def bass_finger(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(dur + 0.1)
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t / 0.2) + \
        0.12 * np.sin(6 * np.pi * f * t) * np.exp(-t / 0.08)
    return x * _adsr(len(t), 0.005, 0.5, 0.55, 0.08, dur) * vel


def bass_synth(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(dur + 0.08)
    ph = f * t
    x = band(_osc(ph, "saw") + _osc(ph * 1.005, "saw"), 0, 600 + 1800 * np.exp(-1))
    return x * _adsr(len(t), 0.004, 0.2, 0.7, 0.06, dur) * 0.9 * vel


def bass_upright(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    x = H.pluck(rng, f, min(dur + 0.3, 2.0), 0.15, 0.995)
    t = _t(len(x) / SR)
    return (x + 0.5 * np.sin(2 * np.pi * f * t) * np.exp(-t / 0.6)) * vel


def cello(rng, f: float, dur: float, vel: float = 1.0) -> np.ndarray:
    t = _t(dur + 0.3)
    ph = np.cumsum(f * (1 + 0.005 * np.sin(2 * np.pi * 5 * t) * np.clip((t - 0.2) / 0.3, 0, 1))) / SR
    x = band(_osc(ph, "saw"), 60, 2200)
    return x * _adsr(len(t), 0.12, 0.3, 0.85, 0.3, dur) * 0.7 * vel


INSTRUMENTS = {
    "piano": (piano, "Dương cầm"), "epiano": (epiano, "Piano điện (ấm, lofi)"),
    "guitar": (guitar, "Guitar dây nylon"), "ukulele": (ukulele, "Ukulele (vui, tươi)"),
    "bell": (bell, "Chuông nhỏ / hộp nhạc"), "marimba": (marimba, "Marimba (gỗ gõ, hài hước, trẻ em)"),
    "strings": (strings, "Dàn dây (cảm động, điện ảnh)"), "pad": (pad, "Nền synth êm"),
    "organ": (organ, "Organ"), "lead": (lead, "Synth lead (game, năng động)"),
    "flute": (flute, "Sáo"), "whistle": (whistle, "Huýt sáo (vui, đời thường)"),
    "dan_tranh": (dan_tranh, "Đàn tranh (truyền thống)"), "cello": (cello, "Cello (sâu lắng)"),
}
BASSES = {"bass_finger": (bass_finger, "Bass điện ngón"), "bass_synth": (bass_synth, "Bass synth"),
          "bass_upright": (bass_upright, "Contrabass (jazz, cổ điển)"), "cello": (cello, "Cello")}


# ------------------------------------------------------------------ bộ trống
def kick(rng, gain: float = 1.0) -> np.ndarray:
    t = _t(0.45)
    f = 45 + 110 * np.exp(-t / 0.03)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.16)
    x += band(rng.standard_normal(len(t)), 1500, 6000) * np.exp(-t / 0.004) * 0.3
    return x * gain


def snare(rng, gain: float = 1.0) -> np.ndarray:
    t = _t(0.3)
    x = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.05) * 0.6
    x += band(rng.standard_normal(len(t)), 1200, 9000) * np.exp(-t / 0.09)
    return x * gain


def hihat(rng, gain: float = 1.0, open_: bool = False) -> np.ndarray:
    t = _t(0.35 if open_ else 0.08)
    return band(rng.standard_normal(len(t)), 7000, 16000) * np.exp(-t / (0.12 if open_ else 0.018)) * 0.5 * gain


def clap(rng, gain: float = 1.0) -> np.ndarray:
    t = _t(0.3)
    n = band(rng.standard_normal(len(t)), 900, 5000)
    e = np.zeros_like(t)
    for d in (0.0, 0.011, 0.022):
        e += np.exp(-np.maximum(t - d, 0) / 0.007) * (t >= d)
    e += np.exp(-np.maximum(t - 0.03, 0) / 0.08) * (t >= 0.03) * 0.6
    return n * e * gain


def rim(rng, gain: float = 1.0) -> np.ndarray:
    return H.rim_click(rng, 1700) * 0.6 * gain


def shaker(rng, gain: float = 1.0) -> np.ndarray:
    t = _t(0.09)
    return band(rng.standard_normal(len(t)), 5000, 14000) * np.sin(np.pi * t / 0.09) * 0.35 * gain


def tom(rng, gain: float = 1.0, f0: float = 110) -> np.ndarray:
    t = _t(0.5)
    f = f0 * (1 + 0.5 * np.exp(-t / 0.04))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.22) * gain


DRUMS = {"k": kick, "s": snare, "h": hihat, "o": lambda r, g=1.0: hihat(r, g, True), "c": clap, "r": rim,
         "x": shaker, "t": tom}

# mẫu trống 16 phách / ô nhịp (4/4) hoặc 12 (3/4). Mỗi dòng: kí hiệu tiếng + chuỗi lực (0-9, "." = nghỉ).
PATTERNS: dict[str, tuple[str, dict[str, str]]] = {
    "none": ("Không trống", {}),
    "pop": ("Pop (đều, tươi)", {"k": "9...9...9...9.5.", "s": "....9.......9...", "h": "5.4.5.4.5.4.5.4."}),
    "ballad": ("Ballad (chậm, nhẹ)", {"k": "8.......6.5.....", "r": "....6.......6...", "h": "4.3.4.3.4.3.4.3."}),
    "lofi": ("Lofi / chill (lắc lư)", {"k": "8......5..8.....", "s": "....7.......7...", "h": "4.34.33.4.34.3.3"}),
    "rock": ("Rock (mạnh)", {"k": "9.5.9.....9.9...", "s": "....9.......9...", "h": "6.6.6.6.6.6.6.6."}),
    "edm": ("EDM / sôi động", {"k": "9...9...9...9...", "c": "....8.......8...", "o": "..6...6...6...6.",
                              "h": "3.3.3.3.3.3.3.3."}),
    "march": ("Hành khúc / thể thao", {"k": "9.......9.......", "s": "8.4.8.448.4.8.44"}),
    "waltz": ("Valse 3/4 (lãng mạn)", {"k": "8...........", "r": "....5...5...", "h": "3.3.3.3.3.3."}),
    "bossa": ("Bossa nova (cà phê)", {"k": "7..57..57..57..5", "r": "6..6..6...6..6..", "x": "4444444444444444"}),
    "funny": ("Hài hước (nhảy nhót)", {"k": "8...7...8...7...", "r": "..6...6...6...6.", "x": "3.3.3.3.3.3.3.3."}),
    "tension": ("Hồi hộp (nhịp tim)", {"k": "9..6............", "t": "........5.......", "h": "..............3."}),
    "tick": ("Đồng hồ / tích tắc", {"r": "5...4...5...4..."}),
}

# ------------------------------------------------------------------ hợp âm / điệu thức
NOTE = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
        "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
MODES = {
    "major": ("Trưởng (vui, sáng)", [0, 2, 4, 5, 7, 9, 11], None),
    "minor": ("Thứ (buồn, sâu)", [0, 2, 3, 5, 7, 8, 10], None),
    "dorian": ("Dorian (chill, lofi)", [0, 2, 3, 5, 7, 9, 10], None),
    "mixolydian": ("Mixolydian (vui kiểu dân gian)", [0, 2, 4, 5, 7, 9, 10], None),
    "harmonic_minor": ("Thứ hoà thanh (kịch tính, huyền bí)", [0, 2, 3, 5, 7, 8, 11], None),
    "pentatonic_major": ("Ngũ cung trưởng", [0, 2, 4, 5, 7, 9, 11], [0, 2, 4, 7, 9]),
    "pentatonic_minor": ("Ngũ cung thứ", [0, 2, 3, 5, 7, 8, 10], [0, 3, 5, 7, 10]),
    "bac": ("Điệu Bắc (dân ca Việt, tươi)", [0, 2, 4, 5, 7, 9, 11], [0, 2, 5, 7, 9]),
    "oan": ("Điệu Oán (Việt, sâu lắng)", [0, 2, 3, 5, 7, 8, 10], [0, 3, 5, 7, 10]),
    "nam": ("Điệu Nam ai (Việt, bi ai)", [0, 2, 3, 5, 7, 8, 10], [0, 3, 5, 7, 8]),
}
STYLES = {   # cách chơi bè hợp âm
    "block": "Nhấn cả hợp âm đầu ô nhịp",
    "pulse": "Nhấn hợp âm theo phách (pop)",
    "arpeggio": "Rải hợp âm (lãng mạn, êm)",
    "strum": "Quạt chả (guitar / ukulele)",
    "offbeat": "Nhấn phách lệch (reggae, ska, vui)",
    "sustain": "Ngân dài (nền, điện ảnh)",
}


def chord_notes(mode: list[int], root: int, degree: int, seventh: bool = False) -> list[int]:
    d = (int(degree) - 1) % 7
    idx = [d, d + 2, d + 4] + ([d + 6] if seventh else [])
    return [root + mode[i % 7] + 12 * (i // 7) for i in idx]


def _clamp(v, lo, hi, d):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return d
    return d if f != f else max(lo, min(hi, f))


def _reverb(x: np.ndarray, amount: float, rng) -> np.ndarray:
    """Vang đơn giản: tiếng dội rải + đuôi nhiễu giảm dần (tích chập FFT)."""
    if amount <= 0.01:
        return x
    ln = 0.4 + 1.8 * amount
    t = _t(ln)
    ir = band(rng.standard_normal(len(t)), 200, 7000) * np.exp(-t / (0.12 + 0.5 * amount)) * 0.08
    ir[0] = 0
    for d, g in [(0.023, 0.5), (0.041, 0.4), (0.067, 0.3), (0.089, 0.25)]:
        ir[int(d * SR)] += g * 0.5
    n = len(x) + len(ir)
    nf = 1 << (n - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nf) * np.fft.rfft(ir, nf), nf)[:len(x)]
    return x + wet * amount * 1.6


# ------------------------------------------------------------------ bản nhạc theo công thức
MUSIC_DEFAULT = {
    "bpm": 96, "key": "C", "scale": "major", "meter": 4, "swing": 0.0, "drums": "pop", "reverb": 0.3,
    "melody": "piano", "chords": "piano", "chord_style": "pulse", "bass": "bass_finger", "pad": "",
    "counter": "", "melody_density": 0.6, "melody_octave": 5, "energy": 0.6,
    "progression": [1, 5, 6, 4], "sections": [{"bars": 8, "energy": 0.6, "melody": True}],
    "motif": [],
}


def clean_music(r: dict) -> dict:
    """Làm sạch công thức nhạc (AI trả về) — giá trị lạ thay bằng mặc định."""
    d = dict(MUSIC_DEFAULT)
    d["bpm"] = int(_clamp(r.get("bpm"), 50, 170, 96))
    d["key"] = r.get("key") if r.get("key") in NOTE else "C"
    d["scale"] = r.get("scale") if r.get("scale") in MODES else "major"
    d["meter"] = 3 if r.get("meter") == 3 else 4
    d["swing"] = _clamp(r.get("swing"), 0, 0.6, 0.0)
    d["drums"] = r.get("drums") if r.get("drums") in PATTERNS else "none"
    if d["meter"] == 3 and d["drums"] not in ("none", "waltz", "tick"):
        d["drums"] = "waltz"
    d["reverb"] = _clamp(r.get("reverb"), 0, 1, 0.3)
    d["melody"] = r.get("melody") if r.get("melody") in INSTRUMENTS else ""
    d["chords"] = r.get("chords") if r.get("chords") in INSTRUMENTS else ""
    d["chord_style"] = r.get("chord_style") if r.get("chord_style") in STYLES else "block"
    d["bass"] = r.get("bass") if r.get("bass") in BASSES else ""
    d["pad"] = r.get("pad") if r.get("pad") in INSTRUMENTS else ""
    d["counter"] = r.get("counter") if r.get("counter") in INSTRUMENTS else ""
    d["melody_density"] = _clamp(r.get("melody_density"), 0.1, 1, 0.6)
    d["melody_octave"] = int(_clamp(r.get("melody_octave"), 4, 6, 5))
    prog = [int(_clamp(p, 1, 7, 1)) for p in (r.get("progression") or []) if isinstance(p, (int, float))][:16]
    d["progression"] = prog or [1, 5, 6, 4]
    secs = []
    for s in (r.get("sections") or [])[:6]:
        if not isinstance(s, dict):
            continue
        p = [int(_clamp(x, 1, 7, 1)) for x in (s.get("progression") or []) if isinstance(x, (int, float))][:16]
        secs.append({"bars": int(_clamp(s.get("bars"), 2, 16, 8)), "energy": _clamp(s.get("energy"), 0, 1, 0.6),
                     "melody": bool(s.get("melody", True)), "progression": p})
    d["sections"] = secs or [{"bars": 8, "energy": 0.6, "melody": True, "progression": []}]
    d["motif"] = [int(_clamp(x, -7, 14, 0)) for x in (r.get("motif") or []) if isinstance(x, (int, float))][:16]
    return d


def render_music(rec: dict, seed: int = 1, target: float = 50.0) -> np.ndarray:
    """Dựng bản nhạc lặp được (~target giây) từ công thức đã làm sạch."""
    r = clean_music(rec)
    rng = np.random.default_rng(seed)
    beat = 60.0 / r["bpm"]
    meter = r["meter"]
    bar = beat * meter
    steps = 4 * meter                    # 16 phách nhỏ / ô 4/4
    st = bar / steps
    parent, penta = MODES[r["scale"]][1], MODES[r["scale"]][2]
    mel_scale = penta or parent
    root = 48 + NOTE[r["key"]]           # C3
    # trải các đoạn tới khi đủ độ dài
    plan: list[tuple[int, dict]] = []    # (hợp âm bậc, đoạn) theo từng ô nhịp
    total = 0
    while total * bar < target or not plan:
        for s in r["sections"]:
            prog = s["progression"] or r["progression"]
            for b in range(s["bars"]):
                plan.append((prog[b % len(prog)], s))
            total += s["bars"]
        if total > 64:
            break
    bars = len(plan)
    dur = bars * bar
    out = np.zeros(int((dur + 4) * SR))

    def sw(t_step: int) -> float:      # thời điểm của phách nhỏ (có swing ở phách lẻ 8th)
        t = t_step * st
        if r["swing"] and (t_step % 2 == 1):
            t += st * r["swing"]
        return t

    def put(fn, m, ln, at, g):
        place(out, fn(rng, midi(m), ln), at, g)

    motif = r["motif"]
    deg = 2
    for bi, (cd, sec) in enumerate(plan):
        t0 = bi * bar
        e = sec["energy"]
        ch = chord_notes(parent, root, cd, seventh=r["scale"] in ("dorian",) or r["drums"] in ("lofi", "bossa"))
        # --- bè hợp âm
        if r["chords"]:
            fn = INSTRUMENTS[r["chords"]][0]
            voice = [n + 12 for n in ch]
            g = 0.16 * (0.6 + 0.6 * e)
            cs = r["chord_style"]
            if cs in ("block", "sustain"):
                for n in voice:
                    put(fn, n, bar * (1.0 if cs == "sustain" else 0.9), t0, g)
            elif cs == "pulse":
                for k in range(meter):
                    for n in voice:
                        put(fn, n, beat * 0.8, t0 + k * beat, g * (1 if k == 0 else 0.7))
            elif cs == "offbeat":
                for k in range(meter):
                    for n in voice:
                        put(fn, n, beat * 0.35, t0 + k * beat + beat / 2, g * 0.8)
            elif cs == "strum":
                pat = [0, 4, 6, 10, 12, 14] if meter == 4 else [0, 4, 8]
                for k, s_ in enumerate(pat):
                    down = k % 2 == 0
                    order = voice if down else voice[::-1]
                    for j, n in enumerate(order + [voice[0] + 12]):
                        put(fn, n, st * 3, t0 + sw(s_) + j * 0.012, g * (0.9 if down else 0.6))
            else:   # arpeggio
                arp = voice + [voice[1] + 12] + [voice[2]] if len(voice) >= 3 else voice
                for k in range(steps // 2):
                    put(fn, arp[k % len(arp)], st * 4, t0 + sw(2 * k), g * 0.9)
        # --- nền
        if r["pad"]:
            for n in ch:
                put(INSTRUMENTS[r["pad"]][0], n + 12, bar, t0, 0.11 * (0.5 + e))
        # --- bass
        if r["bass"] and e > 0.15:
            fn = BASSES[r["bass"]][0]
            b0 = ch[0] - 12 if ch[0] - 12 >= 33 else ch[0]
            if r["drums"] in ("ballad", "none", "tick", "tension") or e < 0.4:
                put(fn, b0, bar * 0.95, t0, 0.42)
            elif meter == 3:
                put(fn, b0, beat * 0.9, t0, 0.42)
            else:
                for k, (off, n) in enumerate([(0, b0), (6, b0), (8, b0 + 7), (12, b0 + (12 if e > 0.6 else 7))]):
                    put(fn, n, st * 3.5, t0 + sw(off), 0.4 if k == 0 else 0.32)
        # --- trống
        pat = PATTERNS[r["drums"]][1]
        if pat and e > 0.1:
            for kk, line in pat.items():
                n = len(line)
                for i, c in enumerate(line):
                    if c.isdigit() and c != "0":
                        v = int(c) / 9
                        if e < 0.45 and kk in ("h", "o", "x") and i % 4:
                            continue
                        hit = DRUMS[kk](rng, v)
                        place(out, hit, t0 + sw(int(i * steps / n)), 0.42 * (0.6 + 0.5 * e))
            if bi % 8 == 7 and e > 0.5 and r["drums"] not in ("tick", "tension", "waltz"):   # dồn trống cuối đoạn
                for i in range(4):
                    place(out, snare(rng, 0.4 + 0.15 * i), t0 + sw(12 + i), 0.35)
        # --- giai điệu
        if r["melody"] and sec["melody"]:
            fn = INSTRUMENTS[r["melody"]][0]
            sustained = r["melody"] in ("strings", "flute", "whistle", "lead", "cello", "organ", "pad")
            mroot = 12 * (r["melody_octave"] + 1) + NOTE[r["key"]]
            dens = r["melody_density"] * (0.7 + 0.5 * e)
            per = 2 if sustained else 1      # nhạc cụ ngân: nốt dài hơn
            k = 0
            while k < steps:
                strong = k % (steps // meter) == 0
                if motif and bi % 4 in (0, 2):
                    mi = (k // 2) % len(motif)
                    if k % 2 == 0:
                        dg = motif[mi]
                        m = mroot + 12 * (dg // len(mel_scale)) + mel_scale[dg % len(mel_scale)]
                        put(fn, m, st * 2 * per * 0.95, t0 + sw(k), 0.32)
                    k += 2
                    continue
                if rng.random() < (dens if not strong else min(1, dens + 0.35)):
                    if strong:          # phách mạnh: rơi vào nốt hợp âm
                        tones = [(n - mroot) % 12 for n in ch]
                        cands = [i for i in range(len(mel_scale) * 2) if mel_scale[i % len(mel_scale)] in tones]
                        if cands:
                            deg = min(cands, key=lambda i: abs(i - deg) + rng.random())
                    else:
                        deg += int(rng.choice([-2, -1, -1, 1, 1, 2]))
                    deg = int(np.clip(deg, 0, len(mel_scale) * 2 - 1))
                    m = mroot + 12 * (deg // len(mel_scale)) + mel_scale[deg % len(mel_scale)]
                    ln = st * (4 if strong and rng.random() < 0.4 else 2) * per
                    put(fn, m, ln * 0.95, t0 + sw(k), 0.32)
                k += 2 * per
        # --- bè đối
        if r["counter"] and e > 0.55 and bi % 2 == 1:
            fn = INSTRUMENTS[r["counter"]][0]
            for j, n in enumerate(ch):
                put(fn, n + 24, beat, t0 + j * beat, 0.12)
    out = band(out, 35, 14000)
    out = _reverb(out, r["reverb"], rng)
    return loop_seamless(out, dur, min(2.0, bar))


# ------------------------------------------------------------------ hiệu ứng / tiếng nền theo lớp
LAYERS = {
    "tone": "Âm thuần (sóng sine/square/saw/triangle) ở freq, có thể trượt tới freq2",
    "sweep": "Quét cao độ freq -> freq2 (vút lên/xuống, chuyển cảnh)",
    "noise": "Nhiễu lọc dải lo–hi (gió, xì, sóng, mưa rào, lăn bánh)",
    "click": "Tiếng tách / bấm ngắn (phím, chuột, công tắc) quanh freq",
    "thump": "Tiếng thịch trầm (đập, rơi, bước chân, tim đập) ở freq",
    "ring": "Tiếng ngân kim loại (chuông, ly, ding) gốc freq",
    "chirp": "Tiếng líu lo ngắn (chim, côn trùng) quanh freq",
    "crackle": "Lách tách ngẫu nhiên (lửa, đĩa than, mưa nhỏ) mật độ density tiếng/giây",
    "drops": "Giọt nước rơi ngẫu nhiên, mật độ density",
    "rumble": "Ầm trầm kéo dài (xe, máy, sấm xa, đám đông xa)",
    "hum": "Ù đều có bồi âm (quạt, tủ lạnh, động cơ) ở freq",
    "buzz": "Tiếng rè / còi chói (sai, báo động) ở freq",
    "babble": "Tiếng người nói lao xao không rõ chữ (quán cà phê, lớp học, chợ)",
    "note": "Một nốt nhạc cụ (instrument) cao độ freq",
    "chord": "Hợp âm nhạc cụ (instrument) gốc freq: trưởng (freq2=0) hoặc thứ (freq2=1)",
    "drum": "Tiếng trống trong bộ (instrument = kick/snare/hihat/clap/rim/shaker/tom)",
}
WAVES = ["sine", "square", "saw", "triangle"]
DRUM_NAMES = {"kick": kick, "snare": snare, "hihat": hihat, "clap": clap, "rim": rim, "shaker": shaker, "tom": tom}


def _layer(rng, L: dict, total: float) -> tuple[np.ndarray, float]:
    typ = L.get("type")
    at = _clamp(L.get("at"), 0, total, 0)
    room = max(0.02, total - at)
    dur = _clamp(L.get("dur"), 0.01, room, room)
    f = _clamp(L.get("freq"), 20, 16000, 440)
    f2 = _clamp(L.get("freq2"), 0, 16000, 0)
    a = _clamp(L.get("attack"), 0.0005, 5, 0.005)
    held = typ in ("tone", "sweep", "buzz", "noise", "rumble", "hum", "babble")
    dc = _clamp(L.get("decay"), 0.005, 30, 1000.0 if held else 0.4)
    if typ == "ring" and L.get("dur") is None:
        dur = min(room, dc * 5 + 0.05)
    trem = _clamp(L.get("tremolo"), 0, 40, 0)
    lo, hi = _clamp(L.get("lo"), 0, 20000, 0), _clamp(L.get("hi"), 0, 22000, 0)
    dens = _clamp(L.get("density"), 0.1, 80, 5)
    t = _t(dur)
    n = len(t)
    ev = np.clip(t / a, 0, 1) * np.exp(-np.maximum(t - a, 0) / dc)
    if typ in ("tone", "sweep", "buzz"):
        fe = f2 if f2 >= 20 else (f * (0.5 if typ == "sweep" else 1))
        curve = f * (fe / f) ** (t / max(dur, 1e-3)) if typ == "sweep" or f2 >= 20 else np.full(n, f)
        ph = np.cumsum(curve) / SR
        x = _osc(ph, L.get("wave") if L.get("wave") in WAVES else ("square" if typ == "buzz" else "sine"))
        if typ == "buzz":
            x = band(np.sign(x) + 0.5 * _osc(ph * 1.01, "saw"), 0, 4000)
        x = x * ev
    elif typ == "noise":
        x = rng.standard_normal(n)
        x = band(x, lo or 0, hi or SR / 2) * ev
        if f2:   # dao động mềm -> gió/sóng
            x *= 0.6 + 0.4 * np.sin(2 * np.pi * (f2 / 100) * t + rng.uniform(0, 6))
    elif typ == "click":
        k = _t(0.02)
        x = np.zeros(n)
        x[:len(k)] = (band(rng.standard_normal(len(k)), f * 0.6, f * 2.5) * np.exp(-k / 0.002))[:n]
    elif typ == "thump":
        k = _t(min(dur, 0.6))
        ff = f * (1 + 1.2 * np.exp(-k / 0.02))
        x = np.zeros(n)
        x[:len(k)] = np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-k / min(dc, 0.25))
        x[:len(k)] += band(rng.standard_normal(len(k)), 200, 2000) * np.exp(-k / 0.006) * 0.3
    elif typ == "ring":
        x = sum(g * np.sin(2 * np.pi * f * rr * t) * np.exp(-t / (dc * dd)) for rr, g, dd in
                ((1, 1, 1), (2.32, 0.5, 0.6), (4.25, 0.3, 0.35), (6.63, 0.15, 0.2)))
        x = x * np.clip(t / 0.0015, 0, 1)
    elif typ in ("chirp", "crackle", "drops"):
        x = np.zeros(n)
        cnt = max(1, int(dens * dur)) if typ != "chirp" or dens > 0 else 1
        for _ in range(cnt):
            p0 = rng.uniform(0, max(dur - 0.05, 0.01))
            if typ == "chirp":
                ln = rng.uniform(0.05, 0.14)
                k = _t(ln)
                ff = f * rng.uniform(0.85, 1.2) * (1 + 0.4 * np.sin(np.pi * k / ln))
                s = np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.sin(np.pi * k / ln) ** 2
            elif typ == "crackle":
                k = _t(rng.uniform(0.002, 0.012))
                s = band(rng.standard_normal(len(k)), lo or 1500, hi or 9000) * rng.uniform(0.2, 1)
            else:
                k = _t(0.06)
                fd = rng.uniform(f * 0.7, f * 1.5)
                s = np.sin(2 * np.pi * np.cumsum(fd * (1 + 1.5 * k / 0.06)) / SR) * np.exp(-k / 0.015) * rng.uniform(0.3, 1)
            place(x, s, p0, 1.0)
        x *= np.clip(t / a, 0, 1)
    elif typ == "rumble":
        x = band(rng.standard_normal(n), 20, max(60, f if f < 400 else 160)) * 3 * ev
    elif typ == "hum":
        x = sum(g * np.sin(2 * np.pi * f * k * t) for k, g in ((1, 1), (2, 0.4), (3, 0.2), (4, 0.1)))
        x = (x + band(rng.standard_normal(n), 100, 1500) * 0.15) * np.clip(t / a, 0, 1)
    elif typ == "babble":
        x = np.zeros(n)
        for v in range(6):   # các "giọng" = nhiễu lọc formant, biên độ nhấp nhô như nhịp nói
            fv = rng.uniform(120, 260)
            s = band(rng.standard_normal(n), 300, 3200)
            vib = np.clip(np.sin(2 * np.pi * rng.uniform(2.5, 5) * t + rng.uniform(0, 6)), 0, 1) ** 1.5
            gate = np.clip(np.sin(2 * np.pi * rng.uniform(0.08, 0.25) * t + rng.uniform(0, 6)) + 0.3, 0, 1)
            tone = np.sin(2 * np.pi * fv * t) * 0.2
            x += (s * 0.6 + tone) * vib * gate
        x = band(x, 200, 3500) * np.clip(t / a, 0, 1)
    elif typ in ("note", "chord"):
        ins = L.get("instrument")
        fn = INSTRUMENTS.get(ins, (bell, ""))[0]
        if typ == "note":
            x = fn(rng, f, dur)
        else:
            m0 = 69 + 12 * np.log2(f / 440)
            iv = (0, 3, 7) if f2 >= 1 else (0, 4, 7)
            x = sum(fn(rng, midi(m0 + i), dur) for i in iv)
        x = x[:n] if len(x) >= n else np.pad(x, (0, n - len(x)))
    elif typ == "drum":
        fn = DRUM_NAMES.get(L.get("instrument"), kick)
        k = fn(rng, 1.0)
        x = np.zeros(n)
        x[:min(n, len(k))] = k[:n]
    else:
        x = np.zeros(n)
    if trem:
        x = x * (0.55 + 0.45 * np.sin(2 * np.pi * trem * t))
    if lo or hi:
        if typ not in ("noise", "crackle"):
            x = band(x, lo or 0, hi or SR / 2)
    rel = min(0.02, dur / 4)
    x = fades(x, 0.0005, rel) if typ not in ("click", "thump", "drum") else x
    return x * _clamp(L.get("gain"), 0, 1.5, 0.6), at


def clean_sfx(r: dict, kind: str = "sfx") -> dict:
    total = _clamp(r.get("dur"), 0.1, 10, 1.5) if kind == "sfx" else _clamp(r.get("dur"), 12, 40, 24)
    layers = []
    for L in (r.get("layers") or [])[:24]:
        if isinstance(L, dict) and L.get("type") in LAYERS:
            one = {k: L.get(k) for k in ("type", "at", "dur", "freq", "freq2", "wave", "lo", "hi", "attack", "decay",
                                         "gain", "repeat", "every", "jitter", "density", "tremolo", "instrument")}
            for k in ("dur", "freq", "attack", "decay", "gain", "every", "density", "wave", "instrument"):
                if one[k] in (0, 0.0, "", None):     # AI điền 0 / "" cho trường không dùng -> mặc định
                    one[k] = None
            layers.append({k: v for k, v in one.items() if v is not None})
    return {"dur": total, "reverb": _clamp(r.get("reverb"), 0, 1, 0.1), "layers": layers}


def render_sfx(rec: dict, kind: str = "sfx", seed: int = 1) -> np.ndarray:
    r = clean_sfx(rec, kind)
    rng = np.random.default_rng(seed)
    total = r["dur"]
    tail = 1.5 if kind == "sfx" else 4.0
    out = np.zeros(int((total + tail) * SR))
    for L in r["layers"]:
        rep = int(_clamp(L.get("repeat"), 1, 64, 1))
        every = _clamp(L.get("every"), 0.02, 30, 0.5)
        jit = _clamp(L.get("jitter"), 0, 1, 0)
        for i in range(rep):
            x, at = _layer(rng, L, total + tail)
            at += i * every + (rng.uniform(-0.5, 0.5) * every * jit if jit else 0)
            g = 1.0 if not jit else rng.uniform(1 - 0.5 * jit, 1)
            place(out, x, max(0.0, at), g)
    out = _reverb(out, r["reverb"], rng)
    if kind == "ambience":
        return loop_seamless(out, total, 3.0)
    return out
