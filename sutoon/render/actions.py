"""Động tác: nội suy keyframe (ease-in-out), cộng thở + chớp mắt (seed theo shot id), khẩu hình, biểu cảm."""
from __future__ import annotations

import json
import logging
import math
import random
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..paths import ACTIONS
from ..schema import CharacterInShot
from . import mounts
from .rig import BonePose, Pose, Rig
from .timing import TimedLine

log = logging.getLogger("storytoon.render")

CHANNELS = ("r", "x", "y", "sx", "sy")
TALK_SHAPES = ["B", "C", "D", "C", "E", "B", "F", "C", "A", "D", "G", "C", "H", "B"]
# Khẩu hình lúc im lặng theo biểu cảm (khi character.json không khai báo "mouth" trong expressions).
# X = cười mỉm nhẹ -> sai với sợ/buồn/giận/ngạc nhiên.
REST_MOUTH = {"scared": "G", "surprised": "F", "angry": "A", "sad": "A"}


@dataclass
class Action:
    name: str
    loop: bool = True
    duration: float = 2.0
    tracks: dict[tuple[str, str], list[tuple[float, float]]] = field(default_factory=dict)
    slots: dict[str, str] = field(default_factory=dict)
    move_x_per_s: float = 0.0
    sit: bool = False
    default_expression: str | None = None
    # IK tay: {"arm_r": {"to": "mouth", "dx": .., "dy": .., "bend": "out|in|down", "hand": "open", "hand_abs": deg,
    #                    "reach": 0.5, "w": [[t, weight], ...]}} — đích tính theo khuôn mặt/thân của TỪNG puppet
    ik: dict = field(default_factory=dict)
    ground: bool = False          # hạ hông để bàn chân chạm sàn sau khi gập chân (quỳ / ngồi xổm)
    hold: str | None = None       # vật cầm ở tay phải: "phone"
    lie: bool = False             # nằm ngang: xoay cả người 90°, lưng chạm mặt sàn/giường (tính theo từng puppet)
    eyes: str | None = None       # ép trạng thái mắt cả shot ("closed": ngủ / bất tỉnh / chết) — không chớp
    still: bool = False           # bất động: không thở, đầu không lắc (bất tỉnh / chết)


def ease(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def eval_keys(keys: list[tuple[float, float]], t: float) -> float:
    if not keys:
        return 0.0
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * ease((t - t0) / (t1 - t0 if t1 > t0 else 1.0))
    return keys[-1][1]


def _parse(name: str, data: dict) -> Action:
    tracks: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for key, keys in (data.get("tracks") or {}).items():
        bone, _, ch = key.partition(".")
        ch = ch or "r"
        if ch not in CHANNELS:
            continue
        tracks[(bone, ch)] = sorted((float(a), float(b)) for a, b in keys)
    return Action(name=data.get("name", name), loop=bool(data.get("loop", True)),
                  duration=float(data.get("duration", 2.0)) or 2.0, tracks=tracks, slots=data.get("slots") or {},
                  move_x_per_s=float((data.get("move") or {}).get("x_per_s", 0.0)), sit=bool(data.get("sit", False)),
                  default_expression=data.get("default_expression"), ik=dict(data.get("ik") or {}),
                  ground=bool(data.get("ground", False)), hold=data.get("hold"),
                  lie=bool(data.get("lie", False)), eyes=data.get("eyes"), still=bool(data.get("still", False)))


LYING_ACTIONS = frozenset({"lie", "sleep", "dead"})
LIFELESS_ACTIONS = frozenset({"dead"})   # mặt vô cảm + nhân vật đen trắng


def lying_root(rig: Rig, pose_wo_root: dict[str, dict[str, float]]) -> dict[str, float]:
    """Xoay root -90° quanh điểm chân để người nằm ngang: thân nằm giữa (theo x) điểm chân và lưng chạm
    đường sàn (y của điểm chân). Tính từ khung bao thật của puppet ở tư thế tay/chân của động tác.

    Xoay -90° quanh (rx, ry): (x, y) -> (rx + (y - ry), ry - (x - rx)).
    """
    pose: Pose = {b: BonePose(d.get("r", 0.0), d.get("x", 0.0), d.get("y", 0.0), d.get("sx", 1.0), d.get("sy", 1.0))
                  for b, d in pose_wo_root.items() if b != "root"}
    l, t, r, b = rig.posed_bbox(pose)
    rx, ry = rig.root_pivot
    # "len"/"thick": dài (đầu→chân) và dày (bề ngang thân) khi nằm — compositor dùng để co vừa giường, khung hình, bóng
    return {"r": -90.0, "x": ry - (t + b) / 2.0, "y": l - rx, "len": b - t, "thick": r - l}


# ------------------------------------------------------------------ IK / chạm sàn (theo tỉ lệ từng puppet)
def _ang(v: tuple[float, float]) -> float:
    return math.degrees(math.atan2(v[1], v[0]))


def _norm(a: float) -> float:
    while a > 180:
        a -= 360
    while a < -180:
        a += 360
    return a


def _rot(v, deg: float, s: float = 1.0):
    a = math.radians(deg)
    x, y = v[0] * s, v[1] * s
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def ik_anchor(rig: Rig, name: str, side: int) -> tuple[float, float]:
    """Điểm đích trên người (toạ độ canvas puppet tư thế nghỉ). side = +1 tay phải ảnh, -1 tay trái ảnh."""
    if rig.head_box:
        l, t, r, b = rig.head_box
    else:
        hx, hy = rig.head_center()
        l, t, r, b = hx - 100, hy - 110, hx + 100, hy + 110
    cx, hw, hh = (l + r) / 2, r - l, b - t
    neck = rig.bones.get("neck")
    hip = rig.bones.get("hip")
    neck_y = neck.pivot[1] if neck else b
    hip_y = hip.pivot[1] if hip else neck_y + rig.height * 0.3
    table = {
        "forehead": (cx, t + 0.3 * hh), "eyes": (cx, t + 0.52 * hh), "mouth": (cx, t + 0.75 * hh),
        "chin": (cx, t + 0.93 * hh), "ear": (cx + side * 0.5 * hw, t + 0.58 * hh),
        "chest": (cx, neck_y + (hip_y - neck_y) * 0.3), "belly": (cx, neck_y + (hip_y - neck_y) * 0.7),
        "head_top": (cx + side * 0.25 * hw, t + 0.05 * hh),
    }
    return table.get(name, table["chest"])


def solve_arm_ik(rig: Rig, side_name: str, spec: dict) -> dict[str, float]:
    """Hai xương (cánh tay trên/dưới) đưa giữa bàn tay tới đích. Trả về {bone: r} tương đối tư thế nghỉ."""
    s = side_name[-1]                     # 'l' | 'r'
    up, low, hand = f"arm_{s}_up", f"arm_{s}_low", f"hand_{s}"
    if not all(b in rig.bones for b in (up, low, hand)):
        return {}
    S, E0, W0 = rig.bones[up].pivot, rig.bones[low].pivot, rig.bones[hand].pivot
    # up_scale < 1: cánh tay trên rút ngắn (phối cảnh — khuỷu chĩa về phía người xem, vd. che miệng); action phải
    # đặt track "<arm>_up.sy" cùng giá trị để hình vẽ khớp với lời giải
    L1 = math.dist(S, E0) * float(spec.get("up_scale", 1.0))
    L2 = math.dist(E0, W0)
    rx = rig.root_pivot[0]
    side = 1 if S[0] >= rx else -1
    if rig.head_box:
        hw, hh = rig.head_box[2] - rig.head_box[0], rig.head_box[3] - rig.head_box[1]
    else:
        hw = hh = 200.0
    ax, ay = ik_anchor(rig, spec.get("to", "chest"), side)
    T = (ax + float(spec.get("dx", 0.0)) * hw * side, ay + float(spec.get("dy", 0.0)) * hh)
    reach = float(spec.get("reach", 0.45)) * L2      # tâm bàn tay nằm cách cổ tay ~ nửa bàn tay
    bend = spec.get("bend", "out")
    W = T
    E = E0
    for _ in range(4):
        d = max(abs(L1 - L2) + 1.0, min(L1 + L2 - 1.0, math.dist(S, W)))
        phi = math.atan2(W[1] - S[1], W[0] - S[0])
        a = math.acos(max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d))))
        cands = [(S[0] + L1 * math.cos(phi + k * a), S[1] + L1 * math.sin(phi + k * a)) for k in (1, -1)]
        if bend == "down":
            E = max(cands, key=lambda e: e[1])
        elif bend == "in":
            E = min(cands, key=lambda e: abs(e[0] - rx))
        else:
            E = max(cands, key=lambda e: abs(e[0] - rx))
        if spec.get("hand_abs") is not None:     # bàn tay hướng cố định: cổ tay lùi ngược hướng bàn tay
            ha = math.radians(float(spec["hand_abs"]) if side > 0 else 180 - float(spec["hand_abs"]))
            W = (T[0] - math.cos(ha) * reach, T[1] - math.sin(ha) * reach)
            continue
        u = (W[0] - E[0], W[1] - E[1])
        n = math.hypot(*u) or 1.0
        W = (T[0] - u[0] / n * reach, T[1] - u[1] / n * reach)
    r_up = _norm(_ang((E[0] - S[0], E[1] - S[1])) - _ang((E0[0] - S[0], E0[1] - S[1])))
    low_new = _ang((W[0] - E[0], W[1] - E[1]))
    low_rest = _ang((W0[0] - E0[0], W0[1] - E0[1]))
    r_low = _norm(low_new - low_rest - r_up)
    out = {up: r_up, low: r_low}
    if spec.get("hand_abs") is not None:
        # góc tuyệt đối của bàn tay (theo ảnh nghỉ: bàn tay rủ xuống = 90°); hand_abs tính cho tay phải ảnh,
        # tay trái lấy đối xứng
        want = float(spec["hand_abs"])
        if side < 0:
            want = 180 - want
        out[hand] = _norm(want - low_new)
    elif spec.get("hand_rel") is not None:
        out[hand] = float(spec["hand_rel"]) * side
    return out


def ground_drop(rig: Rig, ch: dict[str, dict[str, float]]) -> float:
    """Khoảng hạ hông để bàn chân thấp nhất chạm sàn sau khi xoay/co hai chân."""
    ry = rig.root_pivot[1]
    lowest = None
    for s in ("l", "r"):
        up, low = f"leg_{s}_up", f"leg_{s}_low"
        if up not in rig.bones or low not in rig.bones:
            continue
        H, K = rig.bones[up].pivot, rig.bones[low].pivot
        a1, s1 = ch.get(up, {}).get("r", 0.0), ch.get(up, {}).get("sy", 1.0)
        a2, s2 = ch.get(low, {}).get("r", 0.0), ch.get(low, {}).get("sy", 1.0)
        v1 = _rot((K[0] - H[0], K[1] - H[1]), a1, s1)
        v2 = _rot((0.0, ry - K[1]), a1 + a2, s2)
        fy = H[1] + v1[1] + v2[1]
        lowest = fy if lowest is None else max(lowest, fy)
    return max(0.0, ry - lowest) if lowest is not None else 0.0


@lru_cache(maxsize=64)
def load_action(name: str, root: str = str(ACTIONS)) -> Action:
    f = Path(root) / f"{name}.json"
    if not f.exists():
        if name != "idle":
            log.warning("Không có động tác '%s' — dùng 'idle'", name)
            return load_action("idle", root)
        return Action("idle")
    try:
        return _parse(name, json.loads(f.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as e:
        log.warning("Động tác '%s' lỗi: %s — dùng mặc định", name, e)
        return Action(name)


def sample_action(a: Action, t: float) -> dict[str, dict[str, float]]:
    tt = (t % a.duration) if a.loop else min(t, a.duration)
    out: dict[str, dict[str, float]] = {}
    for (bone, ch), keys in a.tracks.items():
        out.setdefault(bone, {})[ch] = eval_keys(keys, tt)
    return out


def blend(a: dict[str, dict[str, float]], b: dict[str, dict[str, float]], w: float) -> dict[str, dict[str, float]]:
    if w <= 0:
        return a
    if w >= 1:
        return b
    out: dict[str, dict[str, float]] = {}
    for bone in set(a) | set(b):
        da, db = a.get(bone, {}), b.get(bone, {})
        out[bone] = {}
        for ch in set(da) | set(db):
            dflt = 1.0 if ch in ("sx", "sy") else 0.0
            out[bone][ch] = da.get(ch, dflt) * (1 - w) + db.get(ch, dflt) * w
    return out


def seed_of(*parts: str) -> int:
    return zlib.crc32("|".join(parts).encode("utf-8"))


def blink_times(seed: int, duration: float) -> list[float]:
    rng = random.Random(seed)
    t = rng.uniform(0.4, 2.0)
    out = []
    while t < duration + 1:
        out.append(t)
        t += rng.uniform(2.2, 5.0) if rng.random() > 0.15 else 0.35  # thỉnh thoảng chớp đúp
    return out


@dataclass
class FrameState:
    pose: Pose
    slots: dict[str, str]
    dx: float = 0.0  # dịch root theo x (đơn vị canvas nhân vật, trước khi lật hướng)


class Animator:
    """Trạng thái động của 1 nhân vật trong 1 shot."""

    def __init__(self, rig: Rig, cis: CharacterInShot, shot_id: str, lines: list[TimedLine], duration: float,
                 *, lie_mode: str = "flat", smooth: bool = False, t_offset: float = 0.0) -> None:
        """lie_mode (chỉ cho động tác nằm): "flat" = nằm ngang trên sàn/giường nhìn ngang;
        "upright" = giường nhìn từ cuối giường (slot có clip_bottom): giữ thân thẳng sau mép chăn, chỉ nhắm mắt."""
        self.rig = rig
        self.cis = cis
        self.action = load_action(cis.action or "idle")
        # thú cưỡi: chân ép tư thế cưỡi, hông nâng lên mặt yên; động tác đi / chạy -> thú bước, người giữ thân trên
        self.mount = mounts.resolve(getattr(cis, "mount", None)) if not self.action.lie else None
        self.gait, self.move_x, self.ride_lift = "idle", self.action.move_x_per_s, 0.0
        if self.mount:
            self.gait = mounts.gait_for(self.action.move_x_per_s)
            self.move_x = self.action.move_x_per_s * mounts.spec(self.mount)["speed"].get(self.gait, 1.0)
            if self.action.name in mounts.LOWER_BODY or self.action.sit or self.action.ground or self.action.move_x_per_s:
                self.action = load_action("idle")
            hb = rig.bones.get("hip")
            if hb is None:
                self.mount = None
            else:
                ry = rig.root_pivot[1]
                self.ride_lift = (ry - mounts.spec(self.mount)["saddle"] * rig.height / 1000.0) - hb.pivot[1]
        self.lie_root: dict[str, float] | None = None
        if self.action.lie and lie_mode == "flat" and "root" in rig.bones:
            self.lie_root = lying_root(rig, sample_action(self.action, 0.0))
        self.talk = load_action("talk")
        # chuyển động mượt (render/motion.py, dự án bật Storyboard.motion): nội suy cong + trễ/vung theo,
        # t_offset = nối tiếp động tác từ shot trước (> 0) hoặc bắt đầu lệch nhịp (< 0)
        self.smooth = bool(smooth)
        self.t_off = float(t_offset) if smooth else 0.0
        if self.smooth:
            from . import motion
            self._samp = motion.Sampler(self.action, lag=False)
            self._talk_samp = motion.Sampler(self.talk, lag=False)
        self.lines = [tl for tl in lines if tl.line.speaker == cis.id]
        self.seed = seed_of(shot_id, cis.id)
        self.blinks = blink_times(self.seed, duration)
        self.phase = (self.seed % 1000) / 1000 * math.tau
        # chết: mặt không biểu cảm (mắt nhắm, mày thường, miệng khép, không chớp, không FX) + vẽ đen trắng
        self.lifeless = self.action.name in LIFELESS_ACTIONS
        expr = "neutral" if self.lifeless else cis.expression
        if expr == "neutral" and self.action.default_expression and not self.lifeless:
            expr = self.action.default_expression
        self.expression = expr
        ex = rig.expressions.get(expr) or rig.expressions.get("neutral") or {}
        self.base_eyes = ex.get("eyes", "open")
        self.base_brows = ex.get("brows", "neutral")
        rest = ex.get("mouth") or REST_MOUTH.get(expr, "X")
        self.rest_mouth = rest if rest in rig.slot_states.get("mouth", []) else "X"
        # FX trên mặt (mồ hôi, nước mắt, gân...) bật theo biểu cảm; slot không có -> bỏ qua
        self.fx_slots = {f"fx_{f}": "on" for f in (ex.get("fx") or []) if f"fx_{f}" in rig.slot_states}
        if self.lifeless:
            self.base_eyes, self.base_brows, self.rest_mouth, self.fx_slots = "closed", "neutral", "X", {}
            self.blinks = []
            self.lines = []
        self.view = getattr(cis, "view", "front") or "front"
        self.sit_drop = 0.0
        if self.action.sit:
            # hông hạ xuống để bàn chân vẫn chạm sàn: đùi xoay góc a (và/hoặc co sy) -> đầu gối nâng lên
            sy = self.action.tracks.get(("leg_l_up", "sy"), [(0, 1.0)])[0][1]
            ang = self.action.tracks.get(("leg_l_up", "r"), [(0, 0.0)])[0][1]
            hb, kb = rig.bones.get("leg_l_up"), rig.bones.get("leg_l_low")
            if hb and kb:
                thigh = kb.pivot[1] - hb.pivot[1]
                self.sit_drop = thigh - thigh * sy * math.cos(math.radians(ang))
        if self.action.ground:
            self.sit_drop = ground_drop(rig, sample_action(self.action, 0.0))
        # IK tay theo tỉ lệ puppet này (tính 1 lần); trọng số theo thời gian ở spec["w"]
        self.ik_pose: list[tuple[dict[str, float], list[tuple[float, float]]]] = []
        for chain, spec in (self.action.ik or {}).items():
            sol = solve_arm_ik(rig, chain, spec or {})
            if sol:
                keys = sorted((float(a), float(b)) for a, b in (spec.get("w") or [[0, 1]]))
                self.ik_pose.append((sol, keys))
        # chỉ tự chuyển sang 'talk' khi động tác gốc là idle
        self.auto_talk = self.action.name == "idle" and bool(self.lines)

    # ------------------------------------------------------------ helpers
    def speaking_weight(self, t: float) -> float:
        w = 0.0
        for tl in self.lines:
            if tl.start - 0.25 <= t <= tl.end + 0.25:
                a = (t - (tl.start - 0.25)) / 0.25
                b = ((tl.end + 0.25) - t) / 0.25
                w = max(w, min(1.0, a, b))
        return ease(w)

    def mouth(self, t: float) -> str:
        for tl in self.lines:
            if tl.start <= t < tl.end:
                lt = t - tl.start
                vis = tl.line.visemes
                if vis:
                    shape = "X"
                    for vt, vs in vis:
                        if vt <= lt:
                            shape = vs
                        else:
                            break
                    return shape if shape in "ABCDEFGHX" else "X"
                # không có viseme: khẩu hình giả theo nhịp ~ 9 lần/giây
                if tl.end - t < 0.08:
                    return "X"
                k = int(lt * 9.0 + (self.seed % 7))
                rng = random.Random(self.seed + k)
                return TALK_SHAPES[rng.randrange(len(TALK_SHAPES))]
        return self.rest_mouth

    @property
    def lying(self) -> bool:
        return self.lie_root is not None

    def eyes(self, t: float) -> str:
        if self.action.eyes in self.rig.slot_states.get("eyes", ()):
            return self.action.eyes
        if self.action.eyes == "closed" or self.base_eyes == "closed":
            return "closed"
        for bt in self.blinks:
            d = t - bt
            if 0 <= d < 0.05 or 0.12 <= d < 0.17:
                return "half"
            if 0.05 <= d < 0.12:
                return "closed"
        return self.base_eyes

    # ------------------------------------------------------------ main
    def _channels(self, t: float) -> dict[str, dict[str, float]]:
        """Kênh xương từ động tác (+ nói, + IK tay) tại thời điểm t của shot."""
        at = t + self.t_off      # thời gian động tác (khác t khi nối tiếp shot trước / bắt đầu lệch nhịp)
        ch = self._samp.sample(at) if self.smooth else sample_action(self.action, t)
        if self.auto_talk:
            w = self.speaking_weight(t)
            if w > 0:
                ch = blend(ch, self._talk_samp.sample(t) if self.smooth else sample_action(self.talk, t), w)
        if self.ik_pose:
            tt = (t % self.action.duration) if self.action.loop else min(t, self.action.duration)
            if self.smooth:
                tt = 0.0 if at <= 0 else ((at % self.action.duration) if self.action.loop
                                          else min(at, self.action.duration))
            for sol, keys in self.ik_pose:
                w = eval_keys(keys, tt)
                for bone, r in sol.items():
                    d = ch.setdefault(bone, {})
                    d["r"] = d.get("r", 0.0) * (1 - w) + r * w
        return ch

    def frame(self, t: float) -> FrameState:
        ch = self._channels(t)
        if self.smooth and not self.action.still:
            # trễ / vung theo: góc tay, đầu = tổng có trọng số của chính nó trong nửa giây trước (lò xo)
            from . import motion
            lag = {b: 0.0 for b in motion.LAG if b in ch and "r" in ch[b]}
            if lag:
                for tau, wk in motion.KERNEL_TAPS:
                    past = ch if tau == 0 else self._channels(t - tau)
                    for b in lag:
                        lag[b] += wk.get(b, 0.0) * past.get(b, {}).get("r", ch[b]["r"])
                for b, v in lag.items():
                    ch[b]["r"] = v
        if self.lie_root is not None:
            ch["root"] = {k: self.lie_root[k] for k in ("r", "x", "y")}
        if self.mount:
            for bone, r in mounts.RIDE_LEGS.items():
                ch[bone] = {"r": r}
        pose: Pose = {}
        for bone, d in ch.items():
            pose[bone] = BonePose(d.get("r", 0.0), d.get("x", 0.0), d.get("y", 0.0), d.get("sx", 1.0), d.get("sy", 1.0))
        if not self.action.still:
            # thở: ngực phồng nhẹ (scale quanh eo), vai nâng theo; ngủ thở chậm hơn
            period = 5.0 if self.action.eyes == "closed" else 3.6
            br = math.sin(t * math.tau / period + self.phase)
            tp = pose.setdefault("torso", BonePose())
            tp.sy *= 1.0 + 0.010 * br
            tp.sx *= 1.0 + 0.004 * br
            hp = pose.setdefault("head", BonePose())
            hp.r += (0.25 if self.action.lie else 0.6) * math.sin(t * math.tau / 5.3 + self.phase * 1.7)
        if self.sit_drop:
            pose.setdefault("hip", BonePose()).y += self.sit_drop
        if self.mount:
            pose.setdefault("hip", BonePose()).y += self.ride_lift - mounts.bob(self.mount, t, self.gait, self.phase)                 * self.rig.height / 1000.0
        slots = {"eyes": self.eyes(t), "brows": self.base_brows, "mouth": self.mouth(t), "view": self.view}
        slots.update(self.fx_slots)
        if not self.lifeless:
            slots.update(self.action.slots)
        dx = self.move_x * t
        return FrameState(pose, slots, dx)
