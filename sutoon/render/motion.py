"""Chuyển động mượt (bật theo dự án: Storyboard.motion >= 1; dự án cũ giữ cách cũ để không phải dựng lại).

1. Nội suy cong (Hermite đơn điệu): đi qua các keyframe trung gian không bị dừng khựng như ease từng đoạn;
   không vọt quá giá trị key (đoạn giữ nguyên vẫn giữ nguyên), vòng lặp nối mượt qua điểm cuối.
2. Trễ / vung theo: góc xoay của bắp tay, cẳng tay, bàn tay, đầu đi qua một "lò xo" (đáp ứng bậc 2 hơi
   thiếu cản) -> khâu ngoài theo sau khâu trong một nhịp và vung quá rất nhẹ rồi dừng.
3. Nối tiếp giữa các shot: cùng nhân vật, cùng động tác ở shot liền trước -> động tác chạy tiếp (không giật
   về tư thế đầu); không thì các nhân vật trong shot bắt đầu lệch nhau 0,1–0,4 giây cho tự nhiên.
"""
from __future__ import annotations

import math
import random
from bisect import bisect_right

LEVEL = 1          # mức chuyển động của dự án mới

# xương -> (tần số riêng ω, hệ số cản ζ): khâu càng xa thân càng mềm (ω nhỏ) -> càng trễ, vung nhiều hơn chút
LAG = {
    "arm_l_up": (16.0, 0.75), "arm_r_up": (16.0, 0.75),
    "arm_l_low": (11.0, 0.62), "arm_r_low": (11.0, 0.62),
    "hand_l": (9.0, 0.55), "hand_r": (9.0, 0.55),
    "head": (12.0, 0.7),
}
_DT = 1.0 / 60.0
_SPAN = 0.5
STAGGER = (0.1, 0.4)


def enabled(sb) -> bool:
    return int(getattr(sb, "motion", 0) or 0) >= 1


# ------------------------------------------------------------ nội suy
def _prep(keys: list[tuple[float, float]], loop: bool, dur: float):
    ts = [float(k[0]) for k in keys]
    vs = [float(k[1]) for k in keys]
    n = len(ts)
    ms = [0.0] * n
    if n < 2:
        return ts, vs, ms
    h = [max(1e-6, ts[i + 1] - ts[i]) for i in range(n - 1)]
    d = [(vs[i + 1] - vs[i]) / h[i] for i in range(n - 1)]

    def tan(d0: float, d1: float, h0: float, h1: float) -> float:
        if d0 * d1 <= 0:
            return 0.0              # đỉnh / đáy / đoạn giữ: tiếp tuyến 0 -> không vọt quá key
        w1, w2 = 2 * h1 + h0, h1 + 2 * h0
        return (w1 + w2) / (w1 / d0 + w2 / d1)

    for i in range(1, n - 1):
        ms[i] = tan(d[i - 1], d[i], h[i - 1], h[i])
    if loop and n >= 3 and abs(ts[0]) < 1e-6 and abs(ts[-1] - dur) < 1e-6 and abs(vs[0] - vs[-1]) < 1e-9:
        ms[0] = ms[-1] = tan(d[-1], d[0], h[-1], h[0])   # vòng lặp: nối mượt qua điểm cuối -> điểm đầu
    return ts, vs, ms


def _eval(p, t: float) -> float:
    ts, vs, ms = p
    if not ts:
        return 0.0
    if t <= ts[0]:
        return vs[0]
    if t >= ts[-1]:
        return vs[-1]
    i = bisect_right(ts, t) - 1
    t0, t1 = ts[i], ts[i + 1]
    hh = t1 - t0
    u = (t - t0) / hh
    u2, u3 = u * u, u * u * u
    return ((2 * u3 - 3 * u2 + 1) * vs[i] + (u3 - 2 * u2 + u) * hh * ms[i]
            + (-2 * u3 + 3 * u2) * vs[i + 1] + (u3 - u2) * hh * ms[i + 1])


def _kernel(w: float, z: float) -> list[tuple[float, float]]:
    """Đáp ứng xung của lò xo bậc 2 thiếu cản, cắt ở _SPAN giây, chuẩn hoá tổng = 1: [(trễ τ, trọng số)]."""
    wd = w * math.sqrt(1 - z * z)
    out = []
    n = int(round(_SPAN / _DT))
    for k in range(n + 1):
        tau = k * _DT
        out.append((tau, math.exp(-z * w * tau) * math.sin(wd * tau) * (0.5 if k in (0, n) else 1.0)))
    s = sum(v for _, v in out) or 1.0
    return [(tau, v / s) for tau, v in out if abs(v) > 1e-6]


_KERNELS = {b: _kernel(*wz) for b, wz in LAG.items()}
# gộp theo độ trễ: [(τ, {xương: trọng số})] -> mỗi τ chỉ tính tư thế quá khứ một lần cho mọi xương
KERNEL_TAPS: list[tuple[float, dict[str, float]]] = sorted(
    {tau: {b: dict(k).get(tau, 0.0) for b, k in _KERNELS.items()} for tau in {tau for k in _KERNELS.values() for tau, _ in k}}.items())


class Sampler:
    """Lấy mẫu một Action theo kiểu mượt. Thời gian động tác < 0 (chưa bắt đầu) -> giữ tư thế đầu."""

    def __init__(self, action, lag: bool = True) -> None:
        self.a = action
        cache = action.__dict__.setdefault("_smooth", {})
        if not cache:
            for key, keys in action.tracks.items():
                cache[key] = _prep(keys, action.loop, action.duration)
        self.tracks = cache
        self.lag = lag

    def _tt(self, t: float) -> float:
        if t <= 0:
            return 0.0
        return (t % self.a.duration) if self.a.loop else min(t, self.a.duration)

    def sample(self, t: float) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        tt = self._tt(t)
        for (bone, ch), p in self.tracks.items():
            ker = _KERNELS.get(bone) if (self.lag and ch == "r") else None
            if ker and len(p[0]) > 1 and max(p[1]) - min(p[1]) > 1e-6:
                v = 0.0
                for tau, wk in ker:
                    v += wk * _eval(p, self._tt(t - tau))
            else:
                v = _eval(p, tt)
            out.setdefault(bone, {})[ch] = v
        return out


# ------------------------------------------------------------ nối tiếp giữa shot / lệch nhịp
def _act(cis) -> str:
    return cis.action or "idle"


def time_offset(sb, shot, cid: str) -> float:
    """Độ lệch thời gian động tác của nhân vật `cid` trong `shot` (giây; cộng vào t khi lấy mẫu động tác).

    > 0: tiếp nối động tác đang làm dở ở các shot liền trước (cùng nhân vật, cùng động tác).
    < 0: bắt đầu trễ một chút (shot có nhiều nhân vật, người đầu tiên không trễ)."""
    from .timing import shot_duration
    shots = list(getattr(sb, "shots", None) or [])
    idx = next((i for i, s in enumerate(shots) if s.id == shot.id), None)
    me = next((c for c in shot.characters if c.id == cid), None)
    if me is None:
        return 0.0
    off = 0.0
    if idx is not None:
        j = idx - 1
        while j >= 0:
            prev = shots[j]
            pc = next((c for c in prev.characters if c.id == cid), None)
            if (pc is None or _act(pc) != _act(me) or (pc.mount or None) != (me.mount or None)
                    or prev.location.startswith("insert:")):
                break
            off += shot_duration(prev)
            j -= 1
    if off > 0:
        return off
    ids = [c.id for c in shot.characters]
    if len(ids) < 2 or ids[0] == cid or me.mount:
        return 0.0
    from .actions import load_action
    if load_action(_act(me)).move_x_per_s:     # đi / chạy: chân phải khớp quãng đường ngay từ đầu (không trượt)
        return 0.0
    rng = random.Random(f"{shot.id}|{cid}|motion")
    return -rng.uniform(*STAGGER)


def hash_info(sb, shot) -> dict | None:
    """Phần thêm vào shot_hash khi dự án bật chuyển động mượt (None = dự án cũ, hash giữ nguyên)."""
    if not enabled(sb) or not shot.characters or shot.location.startswith("insert:"):
        return None          # shot không có nhân vật: chuyển động không đổi gì -> không cần dựng lại
    return {"v": LEVEL, "off": {c.id: round(time_offset(sb, shot, c.id), 3) for c in shot.characters}}
