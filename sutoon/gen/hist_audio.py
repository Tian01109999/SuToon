"""Âm thanh tự tổng hợp (numpy, không mẫu ngoài -> không vướng giấy phép): trống trận, cồng chiêng, chuông chùa,
mõ, vó ngựa, tên bay, sấm, tiếng phòng (room tone) và vài bản nhạc ngũ cung (đàn tranh Karplus-Strong + sáo).

Chỉ dùng khi dựng kho (tools/build_audio.py); lúc chạy app chỉ đọc file .ogg trong assets/sfx, assets/music.
Mọi hàm trả về float32 mono 48 kHz, đỉnh ~1.0 (người gọi tự chuẩn hoá).
"""
from __future__ import annotations

import numpy as np

SR = 48000


# ------------------------------------------------------------------ tiện ích
def _t(dur: float) -> np.ndarray:
    return np.arange(int(dur * SR)) / SR


def _noise(dur: float, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(int(dur * SR)).astype(np.float64)


def band(x: np.ndarray, lo: float = 0.0, hi: float = SR / 2, soft: float = 0.25) -> np.ndarray:
    """Lọc dải bằng FFT (mặt nạ mềm theo octave)."""
    n = len(x)
    if n == 0:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR) + 1e-3
    m = np.ones_like(f)
    if lo > 0:
        m *= 1 / (1 + (lo / f) ** (2 / soft))
    if hi < SR / 2:
        m *= 1 / (1 + (f / hi) ** (2 / soft))
    return np.fft.irfft(X * m, n)


def env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / max(decay, 1e-4))


def norm(x: np.ndarray, peak: float = 0.98) -> np.ndarray:
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return (x / m * peak).astype(np.float32) if m > 0 else x.astype(np.float32)


def place(dst: np.ndarray, src: np.ndarray, at: float, gain: float = 1.0) -> None:
    a = int(at * SR)
    if a >= len(dst) or a < 0:
        return
    n = min(len(src), len(dst) - a)
    dst[a:a + n] += src[:n] * gain


def fades(x: np.ndarray, fin: float = 0.005, fout: float = 0.05) -> np.ndarray:
    x = x.copy()
    a, b = int(fin * SR), int(fout * SR)
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b)
    return x


def loop_seamless(x: np.ndarray, dur: float, xf: float = 3.0) -> np.ndarray:
    """Cắt `dur` giây có thể lặp liền: phần đuôi (xf giây sau điểm cắt) hoà vào đầu (equal-power)."""
    n, k = int(dur * SR), int(xf * SR)
    if len(x) < n + k:
        x = np.concatenate([x] * (int((n + k) / max(len(x), 1)) + 1))
    out = x[:n].copy()
    w = np.linspace(0, np.pi / 2, k)
    out[:k] = x[:k] * np.sin(w) + x[n:n + k] * np.cos(w)
    return out


# ------------------------------------------------------------------ bộ gõ
def drum_hit(rng: np.random.Generator, pitch: float = 62.0, size: float = 1.0) -> np.ndarray:
    """Trống trận (trống cái da trâu): thân trầm giảm cao độ + tiếng da + tiếng dùi."""
    dur = 1.6 * size
    t = _t(dur)
    f = pitch * (1 + 0.9 * np.exp(-t / 0.05))
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.45 * size))
    skin = np.sin(2 * np.pi * np.cumsum(f * 1.58) / SR) * np.exp(-t / 0.18) * 0.35
    n = _noise(dur, rng)
    stick = band(n, 200, 2500) * np.exp(-t / 0.018) * 0.6
    thud = band(n, 30, 180) * np.exp(-t / 0.12) * 0.8
    return norm(body + skin + stick + thud)


def drum_roll(rng: np.random.Generator, dur: float = 3.2) -> np.ndarray:
    """Hồi trống dồn: nhịp nhanh dần, mạnh dần rồi một tiếng chốt."""
    out = np.zeros(int((dur + 1.6) * SR))
    t, gap = 0.0, 0.32
    while t < dur - 0.4:
        h = drum_hit(rng, 60 + rng.uniform(-3, 3), 0.7)
        place(out, h, t, 0.45 + 0.4 * t / dur)
        t += gap
        gap = max(0.09, gap * 0.9)
    place(out, drum_hit(rng, 56, 1.2), dur - 0.2, 1.0)
    return norm(out)


def war_drums(rng: np.random.Generator, dur: float = 8.0, bpm: float = 96) -> np.ndarray:
    """Trống trận theo nhịp (ostinato) — dùng làm sfx ngắn hoặc lớp nền."""
    out = np.zeros(int((dur + 1.6) * SR))
    beat = 60 / bpm
    pat = [1.0, 0, 0.55, 0.4, 0.9, 0, 0.55, 0]   # nhịp 8 phách
    i, t = 0, 0.0
    while t < dur:
        g = pat[i % len(pat)]
        if g:
            place(out, drum_hit(rng, 58 + rng.uniform(-2, 2), 0.9), t + rng.uniform(-0.006, 0.006), g)
        i += 1
        t += beat / 2
    return norm(out[: int(dur * SR) + SR])


def rim_click(rng: np.random.Generator, f0: float = 1450.0) -> np.ndarray:
    """Tiếng "cắc": dùi gõ tang (vành gỗ) trống — cộng hưởng gỗ rất ngắn + tiếng gõ khô."""
    dur = 0.22
    t = _t(dur)
    p = sum(np.sin(2 * np.pi * f0 * r * t + rng.uniform(0, 6.28)) * a * np.exp(-t / d)
            for r, a, d in ((1, 1.0, 0.03), (2.3, 0.45, 0.015), (3.9, 0.2, 0.008)))
    click = band(_noise(dur, rng), 2000, 9000) * np.exp(-t / 0.003) * 0.7
    return norm(fades(p + click, 0, 0.02))


def festival_drums(rng: np.random.Generator, dur: float = 7.0, bpm: float = 126) -> np.ndarray:
    """Trống hội làng: trống cái nhịp vui "tùng tùng cắc tùng", thêm trống con đệm."""
    out = np.zeros(int((dur + 1.6) * SR))
    step = 60 / bpm / 2
    pat = ["T", "", "t", "c", "T", "c", "t", "c", "T", "", "t", "c", "T", "t", "c", "c"]
    i, t = 0, 0.0
    while t < dur:
        p = pat[i % len(pat)]
        j = t + rng.uniform(-0.005, 0.005)
        if p == "T":
            place(out, drum_hit(rng, 70 + rng.uniform(-2, 2), 0.75), j, 0.95)
        elif p == "t":
            place(out, drum_hit(rng, 120 + rng.uniform(-4, 4), 0.4), j, 0.5)
        elif p == "c":
            place(out, rim_click(rng, 1450 + rng.uniform(-40, 40)), j, 0.45)
        i += 1
        t += step
    place(out, drum_hit(rng, 64, 1.1), t, 1.0)          # tiếng chốt cuối hồi
    return norm(out[: int((t + 1.4) * SR)])


def chau_drum(rng: np.random.Generator) -> np.ndarray:
    """Trống chầu (hát chầu, đình làng): tiếng "tùng" thưa xen "cắc" khen thưởng."""
    out = np.zeros(int(6.0 * SR))
    for at, kind in ((0.0, "T"), (0.9, "c"), (1.2, "c"), (2.0, "T"), (2.9, "c"), (3.5, "T"), (3.8, "T")):
        if kind == "T":
            place(out, drum_hit(rng, 92 + rng.uniform(-3, 3), 0.6), at, 0.9)
        else:
            place(out, rim_click(rng, 1600 + rng.uniform(-50, 50)), at, 0.55)
    return norm(out)


def watch_drum(rng: np.random.Generator, n: int = 3) -> np.ndarray:
    """Trống điểm canh (đêm, thành quách): vài tiếng trống cái thưa, vọng xa (cắt bớt dải cao)."""
    out = np.zeros(int((1.8 * n + 2.0) * SR))
    for i in range(n):
        place(out, drum_hit(rng, 55 + rng.uniform(-2, 2), 1.4), i * 1.8, 1.0 - 0.08 * i)
    x = band(out, 0, 1200)
    echo = np.zeros_like(x)          # vọng lại từ tường thành
    place(echo, x, 0.23, 0.25)
    return norm(x + echo)


def bronze_drum(rng: np.random.Generator, f0: float = 128.0) -> np.ndarray:
    """Một tiếng trống đồng (nghi lễ cổ): tiếng thịch trầm + mặt đồng ngân không hài."""
    dur = 3.0
    t = _t(dur)
    ring = _partials(dur, f0, [(1, 1.0, 0.9), (1.59, 0.6, 0.7), (2.14, 0.45, 0.5), (2.65, 0.3, 0.35),
                               (3.16, 0.2, 0.25), (4.3, 0.1, 0.15)], rng, beat=1.3)
    thud = band(_noise(dur, rng), 40, 220) * np.exp(-t / 0.09) * 1.2
    hit = band(_noise(dur, rng), 400, 5000) * np.exp(-t / 0.01) * 0.5
    return norm(fades(ring * 0.7 + thud + hit, 0, 0.3))


def bronze_drum_seq(rng: np.random.Generator) -> np.ndarray:
    """Trống đồng đánh nghi lễ: bốn tiếng chậm rãi, tiếng cuối mạnh nhất."""
    out = np.zeros(int(7.0 * SR))
    for i, (at, g) in enumerate(((0.0, 0.75), (1.1, 0.7), (2.2, 0.8), (3.5, 1.0))):
        place(out, bronze_drum(rng, 128 + rng.uniform(-2, 2) - (6 if i == 3 else 0)), at, g)
    return norm(out)


def command_drums(rng: np.random.Generator) -> np.ndarray:
    """Ba hồi trống lệnh (thăng đường, điểm binh): ba hồi dồn ngắn, mỗi hồi chốt một tiếng lớn."""
    out = np.zeros(int(10.5 * SR))
    for k in range(3):
        place(out, drum_roll(rng, 2.0), k * 3.0, 0.85 + 0.05 * k)
    return norm(out)


def distant_war_drums(rng: np.random.Generator, dur: float = 30.0) -> np.ndarray:
    """Tiếng nền: trống trận vọng từ xa (doanh trại, trước trận) — lặp liền mạch."""
    x = war_drums(rng, dur + 4.0, bpm=84)
    x = band(x, 0, 700) + band(_noise(len(x) / SR, rng), 80, 400) * 0.02
    sw = 0.75 + 0.25 * np.sin(2 * np.pi * _t(len(x) / SR) / 9.0)     # gió đưa tiếng lúc to lúc nhỏ
    return loop_seamless(x * sw, dur)


def _partials(dur: float, f0: float, parts: list[tuple[float, float, float]], rng: np.random.Generator,
              beat: float = 0.0) -> np.ndarray:
    t = _t(dur)
    out = np.zeros_like(t)
    for ratio, amp, dec in parts:
        f = f0 * ratio
        ph = rng.uniform(0, 2 * np.pi)
        x = np.sin(2 * np.pi * f * t + ph)
        if beat:
            x += np.sin(2 * np.pi * (f + beat * ratio) * t + ph) * 0.6
        out += x * amp * np.exp(-t / dec)
    return out


def gong(rng: np.random.Generator, f0: float = 170.0) -> np.ndarray:
    """Cồng/chiêng có núm: âm cơ bản rõ, partial không hài, ngân dài."""
    dur = 5.5
    p = _partials(dur, f0, [(1, 1.0, 2.6), (2.0, 0.35, 1.6), (2.76, 0.25, 1.1), (3.42, 0.18, 0.8),
                            (4.1, 0.12, 0.5), (5.3, 0.08, 0.3)], rng, beat=0.9)
    t = _t(dur)
    hit = band(_noise(dur, rng), 300, 4000) * np.exp(-t / 0.02) * 0.4
    return norm(fades(p * np.clip(t / 0.004, 0, 1) + hit, 0, 0.3))


def temple_bell(rng: np.random.Generator, f0: float = 110.0) -> np.ndarray:
    """Chuông chùa (đại hồng chung): hum + partial chuông, phách chậm, ngân rất dài."""
    dur = 9.0
    p = _partials(dur, f0, [(0.5, 0.7, 6.0), (1.0, 1.0, 4.5), (1.19, 0.45, 3.2), (1.5, 0.35, 2.6),
                            (2.0, 0.3, 2.0), (2.52, 0.2, 1.3), (2.66, 0.18, 1.1), (3.1, 0.12, 0.8),
                            (4.2, 0.08, 0.5)], rng, beat=0.45)
    t = _t(dur)
    thump = band(_noise(dur, rng), 60, 500) * np.exp(-t / 0.05) * 0.6
    return norm(fades(p * np.clip(t / 0.006, 0, 1) + thump, 0, 0.5))


def wood_block(rng: np.random.Generator, f0: float = 820.0) -> np.ndarray:
    """Mõ gỗ: cộng hưởng ngắn + tiếng gõ."""
    dur = 0.35
    p = _partials(dur, f0, [(1, 1.0, 0.06), (2.71, 0.35, 0.03), (4.9, 0.12, 0.015)], rng)
    t = _t(dur)
    click = band(_noise(dur, rng), 1500, 8000) * np.exp(-t / 0.004) * 0.5
    return norm(fades(p + click, 0, 0.02))


def wood_block_seq(rng: np.random.Generator) -> np.ndarray:
    out = np.zeros(int(3.2 * SR))
    for i in range(5):
        place(out, wood_block(rng, 820 + rng.uniform(-8, 8)), i * 0.6, 0.9 if i % 2 == 0 else 0.75)
    return norm(out)


def hoofbeats(rng: np.random.Generator, dur: float = 4.0, gallop: bool = True) -> np.ndarray:
    """Vó ngựa phi trên đất: nhịp ba (ta-ta-tum), vang trầm, gần dần rồi xa."""
    out = np.zeros(int((dur + 0.4) * SR))

    def thump(g: float) -> np.ndarray:
        d = 0.25
        t = _t(d)
        n = _noise(d, rng)
        x = band(n, 50, 900) * np.exp(-t / 0.035) + np.sin(2 * np.pi * (95 + rng.uniform(-10, 10)) * t) \
            * np.exp(-t / 0.05) * 0.8 + band(n, 1500, 5000) * np.exp(-t / 0.006) * 0.25
        return x * g
    t, cyc = 0.0, 0.42 if gallop else 0.6
    while t < dur:
        k = 0.5 + 0.5 * np.sin(np.pi * t / dur)   # gần dần rồi xa
        offs = [0, 0.085, 0.19] if gallop else [0, 0.3]
        for j, o in enumerate(offs):
            place(out, thump(k * (0.75 if j < len(offs) - 1 else 1.0)), t + o + rng.uniform(-0.01, 0.01))
        t += cyc
    return norm(out)


def arrow(rng: np.random.Generator) -> np.ndarray:
    """Tên bay: tiếng vút (nhiễu dải hẹp quét cao độ) + tiếng cắm phập vào gỗ."""
    dur = 1.0
    out = np.zeros(int(dur * SR))
    fl = 0.38
    t = _t(fl)
    n = _noise(fl, rng)
    sweep = np.zeros_like(n)
    for k, (lo, hi) in enumerate([(2200, 3800), (1600, 3000), (1100, 2300)]):
        seg = slice(int(k * len(n) / 3), int((k + 1) * len(n) / 3))
        sweep[seg] = band(n, lo, hi)[seg]
    sweep = band(sweep, 900, 5000)
    whoosh = sweep * np.sin(np.pi * t / fl) ** 2
    place(out, whoosh, 0.0, 0.8)
    th = 0.3
    tt = _t(th)
    thunk = (band(_noise(th, rng), 120, 1600) * np.exp(-tt / 0.025)
             + np.sin(2 * np.pi * 240 * tt) * np.exp(-tt / 0.04) * 0.6
             + np.sin(2 * np.pi * 37 * tt) * np.sin(2 * np.pi * 380 * tt) * np.exp(-tt / 0.12) * 0.25)
    place(out, thunk, fl - 0.02, 1.0)
    return norm(fades(out, 0.01, 0.05))


def arrow_volley(rng: np.random.Generator) -> np.ndarray:
    """Mưa tên: nhiều mũi tên bay lệch nhau."""
    out = np.zeros(int(2.6 * SR))
    for i in range(9):
        place(out, arrow(rng), rng.uniform(0, 1.4), rng.uniform(0.35, 0.8))
    return norm(out)


def thunder(rng: np.random.Generator) -> np.ndarray:
    """Sấm: tiếng nứt cao + rền trầm kéo dài, biên độ dao động."""
    dur = 6.5
    t = _t(dur)
    n = _noise(dur, rng)
    crack = band(n, 800, 7000) * np.exp(-t / 0.07) * 0.6
    mod = band(rng.standard_normal(len(t)), 0, 6) * 3 + 1
    rumble = band(_noise(dur, rng), 25, 260) * np.clip(t / 0.15, 0, 1) * np.exp(-t / 1.8) * np.abs(mod)
    return norm(fades(crack + rumble * 1.2, 0.002, 0.8))


def horn(rng: np.random.Generator, f0: float = 98.0, dur: float = 4.0) -> np.ndarray:
    """Tù và (sừng trâu): răng cưa lọc ấm, vào chậm, rung nhẹ, hơi lên giọng cuối câu."""
    t = _t(dur)
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5 * t) * np.clip((t - 0.6) / 0.6, 0, 1)
    glide = 1 + 0.03 * np.clip((t - dur + 1.2) / 1.0, 0, 1) - 0.04 * np.exp(-t / 0.15)
    ph = np.cumsum(f0 * vib * glide) / SR
    saw = sum(np.sin(2 * np.pi * k * ph) / k ** 1.3 for k in range(1, 18))
    x = band(saw, 60, 1400) + band(_noise(dur, rng), 300, 2000) * 0.04
    e = np.clip(t / 0.45, 0, 1) ** 1.5 * np.clip((dur - t) / 0.6, 0, 1)
    return norm(x * e)


def room_tone(rng: np.random.Generator, dur: float = 40.0) -> np.ndarray:
    """Không khí trong điện/nhà gỗ: nhiễu nâu rất trầm, dao động chậm (không có nguồn âm rõ)."""
    n = np.cumsum(_noise(dur, rng))
    n -= band(n, 0, 8)                 # bỏ trôi DC
    x = band(n, 40, 400) + band(_noise(dur, rng), 400, 3000) * 0.004
    slow = 1 + 0.25 * band(rng.standard_normal(len(x)), 0, 0.3) * 40
    return norm(x * slow)


# ------------------------------------------------------------------ nhạc ngũ cung
def pluck(rng: np.random.Generator, freq: float, dur: float, bright: float = 0.6, decay: float = 0.996) -> np.ndarray:
    """Đàn tranh: Karplus-Strong (khối theo chu kỳ để chạy nhanh bằng numpy) + nhấn nhá luyến nhẹ."""
    N = max(2, int(round(SR / freq)))
    n = int(dur * SR)
    buf = band(rng.uniform(-1, 1, N * 4), 0, 1500 + 6000 * bright)[:N]
    out = np.zeros(n + N + 1)
    out[1:N + 1] = buf          # out[0] = 0 đứng trước để có mẫu y[k-N-1]
    k = N + 1
    while k < n + N + 1:        # y[k] = (y[k-N] + y[k-N-1]) / 2 * decay, tính cả khối N mẫu một lần
        m = min(N, n + N + 1 - k)
        out[k:k + m] = 0.5 * (out[k - N:k - N + m] + out[k - N - 1:k - N - 1 + m]) * decay
        k += m
    x = out[N + 1:N + 1 + n]
    return fades(x, 0.002, min(0.3, dur / 3))


def flute(rng: np.random.Generator, freq: float, dur: float, vib: float = 0.012) -> np.ndarray:
    """Sáo trúc: sin + bồi âm nhẹ + hơi thở, vào luyến lên, rung trễ."""
    t = _t(dur)
    v = 1 + vib * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.25) / 0.4, 0, 1)
    scoop = 1 - 0.03 * np.exp(-t / 0.08)
    ph = np.cumsum(freq * v * scoop) / SR
    x = np.sin(2 * np.pi * ph) + 0.22 * np.sin(4 * np.pi * ph) + 0.06 * np.sin(6 * np.pi * ph)
    breath = band(_noise(dur, rng), freq * 1.5, freq * 6) * 0.05
    e = np.clip(t / 0.09, 0, 1) * np.clip((dur - t) / 0.18, 0, 1)
    return (x + breath) * e


def _midi(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


SCALES = {   # bậc ngũ cung (nửa cung so với chủ âm)
    "bac": [0, 2, 5, 7, 9],       # điệu Bắc: tươi sáng
    "oan": [0, 3, 5, 7, 10],      # điệu Oán: buồn, sâu lắng
    "nam": [0, 3, 5, 7, 8],       # điệu Nam ai (gần đúng): bi ai
}


def _melody(rng: np.random.Generator, scale: list[int], root: int, bars: int, notes_per_bar: int,
            lo: int = 0, hi: int = 9) -> list[int]:
    deg, mel = 4, []
    for b in range(bars):
        for i in range(notes_per_bar):
            if i == 0 and b % 4 == 3:
                deg = 0 if rng.random() < 0.6 else 5
            else:
                deg += int(rng.choice([-2, -1, -1, 0, 1, 1, 2]))
            deg = int(np.clip(deg, lo, hi))
            mel.append(root + 12 * (deg // 5) + scale[deg % 5])
    return mel


def piece(kind: str, seed: int, dur: float = 56.0) -> np.ndarray:
    """Một bản nhạc nền ngắn, lặp được: thanh_binh | bi_thuong | trang_nghiem | cang_thang | hung_trang."""
    rng = np.random.default_rng(seed)
    out = np.zeros(int((dur + 6) * SR))
    if kind == "thanh_binh":
        bpm, scale, root, npb = 76, SCALES["bac"], 62, 4
    elif kind == "bi_thuong":
        bpm, scale, root, npb = 58, SCALES["nam"], 62, 2
    elif kind == "trang_nghiem":
        bpm, scale, root, npb = 54, SCALES["bac"], 55, 2
    elif kind == "cang_thang":
        bpm, scale, root, npb = 84, SCALES["oan"], 50, 4
    else:  # hung_trang
        bpm, scale, root, npb = 104, SCALES["bac"], 55, 4
    beat = 60 / bpm
    bar = beat * 4
    bars = int(dur / bar)
    mel = _melody(rng, scale, root + 12, bars, npb)
    step = bar / npb
    # giai điệu
    for i, m in enumerate(mel):
        t = i * step
        if kind in ("bi_thuong", "trang_nghiem") or (kind == "thanh_binh" and (i // (npb * 4)) % 2 == 1):
            if rng.random() < 0.85:
                ln = step * (2 if rng.random() < 0.25 and kind != "trang_nghiem" else 1) * 0.98
                place(out, flute(rng, _midi(m + (12 if kind == "trang_nghiem" else 0)), ln), t, 0.35)
        else:
            if rng.random() < 0.9:
                place(out, pluck(rng, _midi(m), min(2.5, step * 3), 0.6), t, 0.5)
                if kind != "cang_thang" and rng.random() < 0.3:   # nhấn láy
                    place(out, pluck(rng, _midi(m + scale[1]), 0.5, 0.5), t + step * 0.5, 0.22)
    # bè trầm / nhịp
    for b in range(bars):
        t = b * bar
        r = root - 12 if kind != "trang_nghiem" else root - 12
        if kind == "cang_thang":
            for k in range(8):   # nảy đều, trầm, có nửa cung nghịch
                place(out, pluck(rng, _midi(r + (1 if k % 8 == 7 else 0)), beat * 0.6, 0.3, 0.99), t + k * beat / 2,
                      0.35)
            place(out, drum_hit(rng, 52, 0.8), t, 0.5)
            place(out, drum_hit(rng, 52, 0.7), t + beat * 2.5, 0.35)
        elif kind == "hung_trang":
            for k, g in enumerate([1, 0.5, 0.7, 0.5]):
                place(out, drum_hit(rng, 58, 0.8), t + k * beat, 0.55 * g)
            place(out, drum_hit(rng, 70, 0.5), t + 3.5 * beat, 0.3)
            place(out, pluck(rng, _midi(r), bar, 0.4, 0.997), t, 0.45)
            place(out, pluck(rng, _midi(r + 7), bar / 2, 0.4, 0.997), t + 2 * beat, 0.35)
            if b % 4 == 0:
                place(out, horn(rng, _midi(r - 5), bar * 1.6), t, 0.25)
        elif kind == "trang_nghiem":
            if b % 2 == 0:
                place(out, gong(rng, _midi(r + 12)), t, 0.35)
            place(out, drum_hit(rng, 64, 0.9), t + beat * 2, 0.35)
            place(out, wood_block(rng, 900), t + beat * 3, 0.15)
            place(out, pluck(rng, _midi(r), bar * 1.5, 0.3, 0.998), t, 0.35)
        elif kind == "bi_thuong":
            place(out, pluck(rng, _midi(r), bar * 1.4, 0.35, 0.998), t, 0.4)
            place(out, pluck(rng, _midi(r + scale[3]), bar, 0.35, 0.998), t + beat * 2, 0.3)
        else:  # thanh_binh
            place(out, pluck(rng, _midi(r), bar, 0.4, 0.997), t, 0.4)
            place(out, pluck(rng, _midi(r + 7), bar / 2, 0.4, 0.997), t + beat * 2, 0.3)
            if b % 2 == 1:
                place(out, wood_block(rng, 1000), t + beat * 3.5, 0.08)
    # vang nhẹ (vài tiếng dội)
    rev = out.copy()
    for d, g in [(0.083, 0.28), (0.137, 0.22), (0.211, 0.16), (0.293, 0.11), (0.41, 0.07)]:
        k = int(d * SR)
        rev[k:] += out[:-k] * g
    return norm(loop_seamless(band(rev, 40, 12000), bars * bar, 2.5), 0.95)
