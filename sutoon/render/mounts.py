"""Thú cưỡi: voi chiến, ngựa (nhìn ngang, vẽ phẳng bằng skia, chuyển động theo thời gian).

Nhân vật có `CharacterInShot.mount` được đặt ngồi trên lưng thú: Animator (actions.py) ép chân sang tư thế cưỡi,
nâng hông lên mặt yên (`saddle`), cộng nhịp nhún theo bước; compositor vẽ con thú SAU nhân vật trong toạ độ của
puppet (cùng vị trí, tỉ lệ, hướng nhìn, cùng dịch chuyển khi đi), nên thú tự theo slot / facing / đi bộ.

    CharacterInShot(id="trung_trac", mount="elephant", action="point")   # cưỡi voi, đứng yên, chỉ tay
    CharacterInShot(id="trung_trac", mount="elephant", action="walk")    # voi bước đi, người ngồi trên lưng

Toạ độ vẽ: gốc ở điểm dưới hông người cưỡi trên mặt sàn, x hướng về phía thú nhìn, y hướng xuống (h = độ cao lấy
dấu âm), 1 đơn vị = 1/1000 chiều cao puppet.
"""
from __future__ import annotations

import math
from typing import Callable

import skia

from .skutil import circle, fill, oval, poly, rrect, shade, smooth, stroke

# id -> thông số. saddle = độ cao mặt yên (đơn vị puppet 1000); scale = hệ số cũ (trước 1.0.35 dùng để thu nhỏ người cưỡi; nay chỉ dùng khi quy đổi dự án cũ)
# (như đứng lùi ra sau); length = chiều dài thân theo chiều cao người (giãn cách khi nhiều người cưỡi đi cùng nhau)
MOUNTS: dict[str, dict] = {
    "elephant": {"label": "Voi chiến", "saddle": 1455, "scale": 0.62, "length": 1.9, "period": 1.9,
                 "speed": {"walk": 1.25, "run": 0.75}, "body": "#8f8b88", "cloth": "#a8322d", "trim": "#d9a441"},
    "elephant_white": {"label": "Voi trắng", "saddle": 1455, "scale": 0.62, "length": 1.9, "period": 1.9,
                       "speed": {"walk": 1.25, "run": 0.75}, "body": "#d8d2c6", "cloth": "#b8862b", "trim": "#f0cf6a"},
    "horse": {"label": "Ngựa nâu", "saddle": 885, "scale": 0.82, "length": 1.15, "period": 1.1,
              "speed": {"walk": 1.4, "run": 1.6}, "body": "#8a5530", "mane": "#3b2416", "cloth": "#a8322d",
              "trim": "#d9a441"},
    "horse_white": {"label": "Ngựa trắng", "saddle": 885, "scale": 0.82, "length": 1.15, "period": 1.1,
                    "speed": {"walk": 1.4, "run": 1.6}, "body": "#e8e2d6", "mane": "#b9b1a3", "cloth": "#2f5a8a",
                    "trim": "#d9a441"},
    "horse_black": {"label": "Ngựa ô", "saddle": 885, "scale": 0.82, "length": 1.15, "period": 1.1,
                    "speed": {"walk": 1.4, "run": 1.6}, "body": "#3a302c", "mane": "#191412", "cloth": "#a8322d",
                    "trim": "#d9a441"},
}
ALIASES = {"voi": "elephant", "voi_chien": "elephant", "war_elephant": "elephant", "voi_trang": "elephant_white",
           "ngua": "horse", "ngựa": "horse", "ngua_nau": "horse", "chestnut": "horse", "ngua_trang": "horse_white",
           "white_horse": "horse_white", "ngua_o": "horse_black", "black_horse": "horse_black",
           "ngua_den": "horse_black"}

# tư thế chân người cưỡi (đùi chếch về trước, cẳng chân buông dọc sườn thú) — ghi đè chân của mọi động tác
RIDE_LEGS = {"leg_l_up": -34.0, "leg_r_up": -42.0, "leg_l_low": 40.0, "leg_r_low": 48.0}
# động tác thân dưới (đi, chạy, ngồi, quỳ, lạy, nằm) -> khi cưỡi chỉ giữ phần thân trên của "idle"
LOWER_BODY = {"walk", "run", "sit", "kneel", "kneel_report", "kowtow", "bow"}


def resolve(name: str | None) -> str | None:
    """Mã thú cưỡi từ tên tự do (None / 'none' / lạ -> None)."""
    if not name:
        return None
    n = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    n = ALIASES.get(n, n)
    return n if n in MOUNTS else None


def catalog() -> list[dict]:
    return [{"id": k, "label": v["label"]} for k, v in MOUNTS.items()]


def spec(kind: str) -> dict:
    return MOUNTS[kind]


def gait_for(move_x_per_s: float) -> str:
    if move_x_per_s >= 300:
        return "run"
    return "walk" if move_x_per_s > 0 else "idle"


def _cycle(kind: str, gait: str) -> float:
    p = MOUNTS[kind]["period"]
    return p * (0.55 if gait == "run" else 1.0)


def bob(kind: str, t: float, gait: str, phase: float = 0.0) -> float:
    """Độ nhún của lưng thú (đơn vị puppet, dương = nâng lên) — người cưỡi nhún theo."""
    if gait == "idle":
        return 2.0 * math.sin(t * math.tau / 3.4 + phase)
    amp = (10.0 if kind.startswith("elephant") else 12.0) * (2.6 if gait == "run" else 1.0)
    return amp * math.sin(2 * t * math.tau / _cycle(kind, gait) + phase)


def draw(c: skia.Canvas, kind: str, hip_x: float, floor: float, u: float, t: float, gait: str,
         phase: float = 0.0) -> None:
    """Vẽ thú `kind` trong toạ độ puppet (caller đã concat ma trận gốc của puppet)."""
    fn = DRAWERS.get(kind.split("_")[0])
    if fn is None:
        return
    c.save()
    c.translate(hip_x, floor)
    c.scale(u, u)
    fn(c, MOUNTS[kind], t, gait, phase, kind)
    c.restore()


# ------------------------------------------------------------------ tiện ích
def _shadow(c, x0, x1) -> None:
    p = fill("#000000", 0.24)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14))
    c.drawOval(skia.Rect.MakeLTRB(x0, -18, x1, 20), p)


def _tube(c, pts, w0, w1, col, n=36) -> list[tuple[float, float]]:
    """Ống thuôn dọc đường cong Bezier bậc 3 qua 4 điểm điều khiển (vòi voi, đuôi)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
    out = []
    p = fill(col)
    for i in range(n + 1):
        s = i / n
        a, b, cc, d = (1 - s) ** 3, 3 * s * (1 - s) ** 2, 3 * s * s * (1 - s), s ** 3
        x = a * x0 + b * x1 + cc * x2 + d * x3
        y = a * y0 + b * y1 + cc * y2 + d * y3
        r = (w0 + (w1 - w0) * s) / 2
        c.drawCircle(x, y, r, p)
        out.append((x, y, r))
    return out


def _legs_phase(gait: str, t: float, kind: str, phase: float) -> float:
    return 0.0 if gait == "idle" else (t / _cycle(kind, gait)) * math.tau + phase


# ------------------------------------------------------------------ voi
def _elephant_leg(c, x, ang, lift, col, dark) -> None:
    """Chân voi: cột tròn, xoay quanh đỉnh (h=820), bàn chân rộng có móng."""
    c.save()
    c.translate(x, -820)
    c.rotate(ang)
    L = 820 - lift
    c.drawPath(smooth([(-92, -40), (92, -40), (96, L * 0.55), (104, L - 30), (98, L), (-98, L), (-104, L - 30),
                       (-94, L * 0.55)], tension=0.35), fill(col))
    c.drawLine(-60, L * 0.48, 40, L * 0.5, stroke(dark, 7, 0.55))
    c.drawLine(-50, L * 0.56, 50, L * 0.58, stroke(dark, 6, 0.45))
    for k in (-56, 0, 56):
        c.drawOval(skia.Rect.MakeLTRB(k - 22, L - 34, k + 22, L - 4), fill("#e9e2d3"))
    c.restore()


def _elephant(c, sp, t, gait, phase, kind) -> None:
    body = sp["body"]
    dark, darker, light = shade(body, -0.16), shade(body, -0.3), shade(body, 0.12)
    ph = _legs_phase(gait, t, kind, phase)
    amp = 0.0 if gait == "idle" else (11.0 if gait == "walk" else 17.0)

    def leg(x, off, col):
        a = ph + off * math.tau
        ang = -amp * math.sin(a)
        lift = max(0.0, math.cos(a)) * (40 if gait != "idle" else 0)
        _elephant_leg(c, x, ang, lift, col, darker)

    by = -bob(kind, t, gait, phase)
    _shadow(c, -820, 960)
    # chân phía xa (tối hơn), đuôi
    leg(-560, 0.5, dark)
    leg(250, 0.75, dark)
    tail_sw = 40 * math.sin(t * math.tau / 2.6 + phase) + (25 * math.sin(ph) if gait != "idle" else 0)
    c.save()
    c.translate(0, by)
    tp = _tube(c, [(-740, -1150), (-800, -1000), (-790 + tail_sw * 0.5, -860), (-780 + tail_sw, -720)], 30, 16,
               body)
    x, y, _ = tp[-1]
    c.drawPath(smooth([(x - 22, y - 10), (x + 22, y - 10), (x + 16, y + 70), (x, y + 92), (x - 16, y + 70)]),
               fill(darker))
    # thân
    br = 1.0 + 0.006 * math.sin(t * math.tau / 3.4 + phase)
    c.save()
    c.scale(1.0, br)
    trunk_body = smooth([(-770, -1010), (-640, -1300), (-260, -1410), (160, -1400), (470, -1270), (560, -960),
                         (430, -640), (0, -590), (-450, -630), (-730, -820)], tension=0.55)
    c.drawPath(trunk_body, fill(body))
    c.drawPath(smooth([(-700, -900), (-420, -660), (0, -620), (380, -680), (520, -900), (420, -700), (0, -650),
                       (-420, -700)], tension=0.5), fill(dark, 0.55))
    c.restore()
    c.restore()
    # chân phía gần
    leg(-450, 0.0, body)
    leg(350, 0.25, body)
    c.save()
    c.translate(0, by)
    # đầu, vòi, ngà, tai, mắt
    head_nod = 1.5 * math.sin(t * math.tau / 3.1 + phase) + (2.5 * math.sin(2 * ph) if gait != "idle" else 0)
    c.save()
    c.translate(560, -1180)
    c.rotate(head_nod)
    c.translate(-560, 1180)
    sw = 45 * math.sin(t * math.tau / 3.7 + phase * 1.3) + (30 * math.sin(ph + 1.0) if gait != "idle" else 0)
    tube = _tube(c, [(740, -1090), (880, -820), (790 + sw * 0.6, -470), (860 + sw, -190)], 170, 70, body)
    for i in range(6, len(tube) - 2, 3):   # nếp nhăn vòi
        x, y, r = tube[i]
        c.drawLine(x - r * 0.8, y + 4, x + r * 0.8, y - 4, stroke(darker, 6, 0.45))
    x, y, r = tube[-1]
    c.drawPath(smooth([(x - 30, y), (x + 40, y - 20), (x + 70, y + 20), (x + 30, y + 40)]), fill(body))
    c.drawPath(smooth([(430, -1390), (560, -1530), (720, -1490), (810, -1300), (820, -1080), (740, -940),
                       (600, -880), (470, -960)], tension=0.55), fill(body))
    c.drawPath(smooth([(520, -1460), (600, -1530), (690, -1500), (640, -1470)]), fill(light, 0.6))
    # ngà
    c.drawPath(smooth([(700, -990), (800, -950), (900, -880), (960, -830), (930, -860), (820, -910), (720, -955)],
                      tension=0.4), fill("#f3ecdc"))
    # mắt + nếp nhăn
    c.drawOval(skia.Rect.MakeLTRB(640, -1270, 676, -1240), fill("#1f1a17"))
    c.drawCircle(664, -1262, 6, fill("#ffffff", 0.8))
    c.drawArc(skia.Rect.MakeLTRB(620, -1300, 700, -1240), 200, 120, False, stroke(darker, 6, 0.6))
    # trán: dải vàng + chỏm tua đỏ
    c.drawPath(smooth([(470, -1420), (560, -1500), (700, -1470), (690, -1440), (560, -1465), (480, -1395)]),
               fill(sp["trim"]))
    c.drawCircle(600, -1500, 26, fill(sp["cloth"]))
    c.drawPath(poly([(585, -1480), (615, -1480), (625, -1400), (575, -1400)]), fill(sp["cloth"]))
    # tai (vẫy)
    flap = 1.0 - 0.14 * (0.5 + 0.5 * math.sin(t * math.tau / 2.3 + phase * 0.7))
    c.save()
    c.translate(640, 0)
    c.scale(flap, 1.0)
    c.translate(-640, 0)
    ear = smooth([(640, -1370), (520, -1360), (430, -1220), (450, -1040), (550, -980), (640, -1060)], tension=0.5)
    c.drawPath(ear, fill(dark))
    c.drawPath(ear, stroke(darker, 8, 0.5))
    c.restore()
    c.restore()
    # bành: thảm đỏ viền vàng có tua + đệm yên
    cloth = smooth([(-430, -1395), (-100, -1440), (250, -1425), (300, -1180), (290, -950), (-440, -950),
                    (-460, -1180)], tension=0.35)
    c.drawPath(cloth, fill(sp["cloth"]))
    c.drawPath(rrect(-450, -1010, 300, -950, 10), fill(sp["trim"]))
    for i in range(16):
        x = -440 + i * 46
        c.drawPath(poly([(x, -950), (x + 24, -950), (x + 12, -905)]), fill(sp["trim"]))
    c.drawCircle(-70, -1170, 70, fill(sp["trim"]))
    c.drawCircle(-70, -1170, 46, fill(sp["cloth"]))
    c.drawCircle(-70, -1170, 18, fill(sp["trim"]))
    c.drawPath(rrect(-220, -1475, 190, -1415, 26), fill(shade(sp["cloth"], -0.25)))
    c.drawLine(-210, -1470, 180, -1470, stroke(sp["trim"], 8))
    c.restore()


# ------------------------------------------------------------------ ngựa
def _horse_leg(c, x, a_up, a_low, col, hoof) -> None:
    c.save()
    c.translate(x, -600)
    c.rotate(a_up)
    c.drawPath(smooth([(-40, -60), (40, -60), (32, 160), (22, 250), (-22, 250), (-34, 160)], tension=0.4), fill(col))
    c.translate(0, 240)
    c.rotate(a_low)
    c.drawPath(rrect(-19, -10, 19, 300, 16), fill(col))
    c.drawPath(rrect(-26, 290, 30, 350, 10), fill(hoof))
    c.restore()


def _horse(c, sp, t, gait, phase, kind) -> None:
    body = sp["body"]
    dark, light, mane = shade(body, -0.18), shade(body, 0.12), sp["mane"]
    hoof = "#2a2320"
    ph = _legs_phase(gait, t, kind, phase)
    if gait == "run":
        amp_u, amp_l, offs = 30.0, 45.0, (0.0, 0.1, 0.5, 0.6)
    else:
        amp_u, amp_l, offs = (0.0, 0.0, (0, 0, 0, 0)) if gait == "idle" else (18.0, 30.0, (0.0, 0.5, 0.25, 0.75))

    def leg(x, off, col):
        a = ph + off * math.tau
        _horse_leg(c, x, -amp_u * math.sin(a), amp_l * max(0.0, math.cos(a)), col, hoof)

    by = -bob(kind, t, gait, phase)
    _shadow(c, -520, 640)
    leg(-370, offs[1], dark)          # sau xa
    leg(230, offs[3], dark)           # trước xa
    c.save()
    c.translate(0, by)
    sw = 30 * math.sin(t * math.tau / 2.2 + phase) + (40 * math.sin(ph) if gait != "idle" else 0)
    lift = 120 if gait == "run" else 0
    _tube(c, [(-420, -790), (-520, -760 + lift * 0.3), (-540 + sw * 0.4, -560 + lift), (-500 + sw, -380 + lift)],
          70, 34, mane)
    c.drawPath(smooth([(-440, -720), (-380, -850), (-150, -870), (160, -850), (340, -820), (410, -700), (360, -575),
                       (150, -540), (-200, -548), (-410, -600)], tension=0.55), fill(body))
    c.drawPath(smooth([(-380, -640), (-150, -560), (150, -555), (340, -610), (150, -580), (-150, -585)]),
               fill(dark, 0.5))
    c.restore()
    leg(-320, offs[0], body)          # sau gần
    leg(280, offs[2], body)           # trước gần
    c.save()
    c.translate(0, by)
    nod = 3 * math.sin(t * math.tau / 3.0 + phase) + (6 * math.sin(2 * ph) if gait != "idle" else 0)
    c.save()
    c.translate(330, -820)
    c.rotate(nod)
    c.translate(-330, 820)
    c.drawPath(smooth([(190, -830), (320, -1060), (420, -1130), (480, -1060), (410, -860), (380, -690)],
                      tension=0.5), fill(body))
    c.drawPath(smooth([(400, -1110), (470, -1150), (630, -1010), (665, -955), (630, -920), (560, -935),
                       (450, -1020)], tension=0.5), fill(body))
    c.drawPath(smooth([(610, -1000), (665, -955), (630, -920), (585, -940)]), fill(shade(body, -0.3), 0.6))
    c.drawPath(poly([(425, -1120), (440, -1205), (468, -1135)]), fill(dark))
    c.drawPath(smooth([(180, -840), (300, -1060), (420, -1150), (430, -1110), (330, -1020), (230, -820)],
                      tension=0.5), fill(mane))
    c.drawOval(skia.Rect.MakeLTRB(488, -1090, 516, -1066), fill("#16110f"))
    c.drawCircle(506, -1084, 4, fill("#ffffff", 0.8))
    c.drawCircle(640, -948, 7, fill("#16110f", 0.8))
    br = stroke("#3a2416", 9)
    c.drawLine(460, -1060, 600, -930, br)
    c.drawLine(470, -1110, 470, -1000, br)
    c.restore()
    # yên: thảm đỏ viền vàng + yên da + bàn đạp
    c.drawPath(smooth([(-200, -870), (200, -868), (215, -760), (195, -690), (-200, -690), (-215, -760)],
                      tension=0.3), fill(sp["cloth"]))
    c.drawPath(rrect(-215, -715, 215, -685, 8), fill(sp["trim"]))
    c.drawPath(smooth([(-150, -900), (-60, -880), (90, -880), (160, -910), (140, -850), (-130, -850)], tension=0.4),
               fill("#5a3520"))
    c.drawLine(10, -860, 25, -640, stroke("#3a2416", 7))
    c.drawPath(rrect(0, -650, 60, -625, 6), fill("#8d8a86"))
    c.drawLine(-120, -860, 300, -860, stroke(light, 4, 0.3))
    c.restore()


DRAWERS: dict[str, Callable] = {"elephant": _elephant, "horse": _horse}
