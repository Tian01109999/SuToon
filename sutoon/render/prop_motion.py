"""Chuyển động của đồ vật đặt trong bối cảnh (ShotProp.motion): đung đưa, lắc treo, nhấp nhô, lơ lửng, xoay tròn,
rung, phập phồng, trôi ngang, rơi xuống, bay lên.

`apply(c, motion, t, dur, x, floor, u, bounds)` đổi ma trận canvas trước khi vẽ đồ vật (đã save; người gọi restore).
bounds = (l, t, r, b) theo đơn vị u quanh (x, sàn) — từ furniture.prop_bounds; thiếu thì coi đồ vật cao 300u."""
from __future__ import annotations

import math

import skia

MOTIONS: dict[str, str] = {
    "sway": "Đung đưa (gốc dưới)",
    "swing": "Lắc lư kiểu treo (gốc trên)",
    "bob": "Nhấp nhô (trên mặt nước)",
    "float": "Lơ lửng lên xuống",
    "spin": "Xoay tròn",
    "shake": "Rung lắc",
    "pulse": "Phập phồng (to nhỏ)",
    "drift_r": "Trôi sang phải",
    "drift_l": "Trôi sang trái",
    "fall": "Rơi xuống chạm đất",
    "rise": "Bay lên",
}


def clean(v) -> str | None:
    v = str(v or "").strip()
    return v if v in MOTIONS else None


def apply(c: skia.Canvas, motion: str | None, t: float, dur: float, x: float, floor: float, u: float,
          bounds: tuple[float, float, float, float] | None) -> None:
    if not motion or motion not in MOTIONS:
        return
    l, tp, r, b = ((v * u) for v in bounds) if bounds else (-60 * u, -300 * u, 60 * u, 0.0)
    w, h = max(1.0, r - l), max(1.0, b - tp)
    cx, cy = x + (l + r) / 2, floor + (tp + b) / 2
    dur = max(0.5, dur)
    p = max(0.0, min(1.0, t / dur))

    def rot_about(deg: float, px: float, py: float) -> None:
        c.translate(px, py)
        c.rotate(deg)
        c.translate(-px, -py)

    if motion == "sway":
        rot_about(6.0 * math.sin(2 * math.pi * t / 2.2), cx, floor + b)
    elif motion == "swing":
        rot_about(10.0 * math.sin(2 * math.pi * t / 1.8), cx, floor + tp)
    elif motion == "bob":
        c.translate(0, 0.05 * h * math.sin(2 * math.pi * t / 2.4))
        rot_about(3.0 * math.sin(2 * math.pi * t / 2.4 + 1.2), cx, floor + b)
    elif motion == "float":
        c.translate(0, -0.12 * h - 0.08 * h * math.sin(2 * math.pi * t / 2.6))
    elif motion == "spin":
        rot_about(360.0 * t / 3.0, cx, cy)
    elif motion == "shake":
        a = 0.025 * w
        c.translate(a * math.sin(t * 47.0) * math.cos(t * 13.0), 0.4 * a * math.sin(t * 61.0))
        rot_about(2.0 * math.sin(t * 39.0), cx, floor + b)
    elif motion == "pulse":
        s = 1.0 + 0.07 * math.sin(2 * math.pi * t / 1.6)
        c.translate(cx, floor + b)
        c.scale(s, s)
        c.translate(-cx, -(floor + b))
    elif motion in ("drift_r", "drift_l"):
        d = 1 if motion == "drift_r" else -1
        c.translate(d * (p - 0.5) * 2.5 * w, 0.03 * h * math.sin(2 * math.pi * t / 2.0))
    elif motion == "fall":
        T = min(0.9, dur * 0.4)                      # rơi trong T giây rồi nảy nhẹ
        if t < T:
            q = t / T
            c.translate(0, -(1 - q * q) * 2.5 * h)
        else:
            k = t - T
            c.translate(0, -0.12 * h * abs(math.sin(k * 9.0)) * math.exp(-k * 6.0))
    elif motion == "rise":
        e = p * p * (3 - 2 * p)
        c.translate(0.1 * w * math.sin(2 * math.pi * t / 2.0), -e * 3.0 * h)
