"""Nhân vật chibi "búp bê gỗ" (đầu tròn to, thân trụ, không tay chân, viền đen dày, màu phẳng, nét bút lông).

Mỗi nhân vật là một CÔNG THỨC (dict / JSON): tóc, mắt, mày, râu, mũ, trang phục/giáp, phụ kiện, bảng màu.
Mọi mảnh ghép đo theo đơn vị BÁN KÍNH ĐẦU (U(x, y): gốc ở tâm đầu, trục y xuống).

make_character() xuất công thức thành puppet đúng định dạng render.rig (character.json + parts/*.png):
xương root -> hip -> torso -> neck -> head (+ hand_l / hand_r ở hai bên thân để gắn đồ cầm). Nói = gật đầu,
đi = trượt + nảy, cúi / quỳ = nghiêng thân, biểu cảm = đổi ảnh mắt / mày (+ hiệu ứng mồ hôi, nước mắt...).

    python -X utf8 -m sutoon.render.chibi sheet  <ảnh.png>                 # bảng các nhân vật mẫu (gen.chibi_cast)
    python -X utf8 -m sutoon.render.chibi random <ảnh.png> [số] [seed]
"""
import copy
import json
import math
import random
import sys
from pathlib import Path

import skia

from ..vendor.perfect_freehand import get_stroke

# ------------------------------------------------------------------ khung
R = 120.0                      # bán kính đầu (px)
W, H = 560, 900
HX, HY = 280.0, 380.0          # tâm đầu
BT, BB = 1.03, 3.07            # đỉnh / đáy thân (đơn vị R, đo từ ảnh mẫu: thân cao ≈ đường kính đầu)
NECK = (0.0, 0.93)
OUT = 0.073 * R                # nét viền
DET = 0.054 * R                # nét chi tiết
INK = "#1d1b22"


def U(x, y):
    return (HX + x * R, HY + y * R)


def UU(pts):
    return [U(*p) for p in pts]


# ------------------------------------------------------------------ màu / bút
def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def col(h, a=1.0):
    r, g, b = rgb(h)
    return skia.Color(r, g, b, int(max(0, min(1, a)) * 255))


def mix(a, b, t):
    A, B = rgb(a), rgb(b)
    return "#%02x%02x%02x" % tuple(int(A[i] + (B[i] - A[i]) * t) for i in range(3))


def dk(h, k=.25):
    return mix(h, "#14121a", k)


def lt(h, k=.25):
    return mix(h, "#ffffff", k)


def paint(h, a=1.0):
    return skia.Paint(Color=col(h, a), AntiAlias=True)


def pen(w=DET, h=INK):
    return skia.Paint(Color=col(h), AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                      StrokeJoin=skia.Paint.kRound_Join, StrokeCap=skia.Paint.kRound_Cap)


# ------------------------------------------------------------------ nét bút lông (perfect-freehand)
def _end_ease(t):
    return (t - 1) ** 3 + 1          # bản Python của thư viện viết sai hàm này (nét đứt); dùng bản gốc JS


def _wobble(s, L, seed):
    u = s / L * 2 * math.pi
    return math.sin(u * 2 + seed) * .55 + math.sin(u * 3 + seed * 1.7) * .3 + math.sin(u * 5 + seed * .3) * .15


def freehand(path, w):
    out = skia.Path()
    m = skia.PathMeasure(path, False, 1.0)
    ci = 0
    while True:
        L = m.getLength()
        if L >= 1:
            n = max(int(L / 2.0), 4)
            seed = (L * .37 + ci) % 6.28
            pts = []
            if m.isClosed():
                for i in range(n + int(n * .06) + 2):
                    s = (i % n) * L / n
                    p, _ = m.getPosTan(s)
                    pts.append((p.x(), p.y(), .5 + .2 * _wobble(s, L, seed)))
                poly = get_stroke(pts, size=w, thinning=.9, smoothing=.6, streamline=.08, simulate_pressure=False, last=True)
            else:
                for i in range(n + 1):
                    s = i * L / n
                    p, _ = m.getPosTan(s)
                    pts.append((p.x(), p.y(), .62 + .25 * math.sin(s / L * math.pi) + .08 * _wobble(s, L, seed)))
                poly = get_stroke(pts, size=w * 1.05, thinning=.75, smoothing=.6, streamline=.1, simulate_pressure=False,
                                  taper_start=min(L * .18, 14) if L > 45 else 0, taper_end=min(L * .32, 30) if L > 45 else 0,
                                  taper_end_ease=_end_ease, last=True)
            if len(poly) > 2:
                out.addPoly([skia.Point(x, y) for x, y in poly], True)
        ci += 1
        if not m.nextContour():
            return out


class Brush:
    """Bọc canvas: mọi nét (stroke) vẽ lại thành nét bút lông."""

    def __init__(self, c, on=True):
        self.c, self.on = c, on

    def __getattr__(self, k):
        return getattr(self.c, k)

    def drawPath(self, path, p):
        if self.on and p.getStyle() == skia.Paint.kStroke_Style and p.getStrokeWidth() > 1:
            f = skia.Paint(p)
            f.setStyle(skia.Paint.kFill_Style)
            self.c.drawPath(freehand(path, p.getStrokeWidth()), f)
        else:
            self.c.drawPath(path, p)


# ------------------------------------------------------------------ hình cơ bản (toạ độ đơn vị R)
def curve(pts, close=True, t=.5):
    P = UU(pts)
    n = len(P)
    p = skia.Path()
    p.moveTo(*P[0])
    for i in range(n if close else n - 1):
        p0 = P[(i - 1) % n] if (close or i > 0) else P[i]
        p1, p2 = P[i], P[(i + 1) % n]
        p3 = P[(i + 2) % n] if (close or i + 2 < n) else p2
        k = t / 3
        p.cubicTo(p1[0] + (p2[0] - p0[0]) * k, p1[1] + (p2[1] - p0[1]) * k,
                  p2[0] - (p3[0] - p1[0]) * k, p2[1] - (p3[1] - p1[1]) * k, *p2)
    if close:
        p.close()
    return p


def spath(pts, t=.5):
    """Đường kín qua (x, y, nhọn?): giữa hai điểm nhọn là spline mềm, điểm nhọn là góc gắt."""
    n = len(pts)
    P = [U(q[0], q[1]) for q in pts]
    sharp = [i for i in range(n) if pts[i][2]] or [0]
    p = skia.Path()
    s0 = sharp[0]
    p.moveTo(*P[s0])
    cur = s0
    for nxt in sharp[1:] + [s0 + n]:
        run = [P[i % n] for i in range(cur, nxt + 1)]
        m = len(run)
        for i in range(m - 1):
            p0 = run[i - 1] if i > 0 else run[i]
            p1, p2 = run[i], run[i + 1]
            p3 = run[i + 2] if i + 2 < m else p2
            k = t / 3
            p.cubicTo(p1[0] + (p2[0] - p0[0]) * k, p1[1] + (p2[1] - p0[1]) * k,
                      p2[0] - (p3[0] - p1[0]) * k, p2[1] - (p3[1] - p1[1]) * k, *p2)
        cur = nxt
    p.close()
    return p


def poly(pts, close=True):
    P = UU(pts)
    p = skia.Path()
    p.moveTo(*P[0])
    for q in P[1:]:
        p.lineTo(*q)
    if close:
        p.close()
    return p


def circle(x, y, r):
    p = skia.Path()
    p.addCircle(*U(x, y), r * R)
    return p


def oval(x, y, rx, ry, rot=0.0):
    p = skia.Path()
    p.addOval(skia.Rect(*U(x - rx, y - ry), *U(x + rx, y + ry)))
    if rot:
        p.transform(skia.Matrix.RotateDeg(rot, skia.Point(*U(x, y))))
    return p


def rect(x0, y0, x1, y1, rad=0.0):
    p = skia.Path()
    p.addRRect(skia.RRect.MakeRectXY(skia.Rect(*U(x0, y0), *U(x1, y1)), rad * R, rad * R))
    return p


def ribbon(center, w0, w1, w_mid=None):
    """Dải theo đường tâm (đơn vị R), rộng w0 -> (w_mid) -> w1; trả về đường kín + 2 mép."""
    n = len(center)
    L, Rr = [], []
    for i, (x, y) in enumerate(center):
        a, b = center[max(i - 1, 0)], center[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1
        nx, ny = -dy / d, dx / d
        t = i / (n - 1)
        w = (w0 + (w1 - w0) * t if w_mid is None else
             (w0 + (w_mid - w0) * t * 2 if t < .5 else w_mid + (w1 - w_mid) * (t - .5) * 2)) / 2
        L.append((x + nx * w, y + ny * w))
        Rr.append((x - nx * w, y - ny * w))
    return curve(L + Rr[::-1], t=.5), L, Rr


def op(a, b, k):
    return skia.Op(a, b, k) or skia.Path()


INTER, DIFF, UNION = skia.PathOp.kIntersect_PathOp, skia.PathOp.kDifference_PathOp, skia.PathOp.kUnion_PathOp


def mirror(pts):
    return [(-x, y) + tuple(r) for x, y, *r in pts]


def fill(c, path, color, w=DET):
    c.drawPath(path, paint(color))
    if w:
        c.drawPath(path, pen(w))


def ln(c, pts, w=DET, color=INK, smooth=True):
    c.drawPath(curve(pts, False) if smooth else poly(pts, False), pen(w, color))


def clip(c, path):
    c.save()
    c.clipPath(path, doAntiAlias=True)


def body_path(wt, wb, top=BT, bot=BB, sh=.5):
    """Thân trụ: vai bo tròn, đáy cong nhẹ. Bề rộng theo đơn vị R."""
    l0, r0, l1, r1 = -wt / 2, wt / 2, -wb / 2, wb / 2
    p = skia.Path()
    p.moveTo(*U(l1, bot - .07))
    p.lineTo(*U(l0, top + sh))
    p.quadTo(*U(l0, top), *U(l0 + sh, top))
    p.lineTo(*U(r0 - sh, top))
    p.quadTo(*U(r0, top), *U(r0, top + sh))
    p.lineTo(*U(r1, bot - .07))
    p.quadTo(*U(0, bot + .07), *U(l1, bot - .07))
    p.close()
    return p


def half_w(y, wt, wb):
    """Nửa bề rộng thân ở độ cao y (đơn vị R)."""
    t = (y - BT) / (BB - BT)
    return (wt + (wb - wt) * max(0, min(1, t))) / 2


# ================================================================== ĐẦU
SKINS = {"sang": "#fde9e2", "hong": "#f9dccf", "nau": "#eec8a8", "dam": "#d9a982", "do": "#d8584a", "den": "#6e5a52"}


def face_cx(rc):
    return rc.get("look", 0.0) * .26


LONG_HAIR = ("long_slick", "long_fringe", "half_up", "long_center", "long_wild", "hime")
MED_HAIR = ("side_swept", "bob", "curly", "lob")
SHAVED = ("buzz", "undercut")                                       # tóc cạo sát: phủ màu da pha tóc                          # tóc sau gáy dài ngang vai
SLICK_LINE = ("slick", "topknot", "bun_f", "long_slick", "ponytail", "half_up", "high_bun", "braids", "low_tail", "side_bun",
              "ribbon_bun", "loops", "coiled", "curly", "side_locks", "messy_bun", "side_braid", "quiff", "side_part")
FRINGE_LINE = ("fringe", "long_fringe", "wild", "twin_buns", "long_wild", "spiky")
BALDISH = ("bald", "tuft", "khitan", "balding")
TOP_OK = ("none", "headband", "phoenix", "feathers")          # mũ không che đỉnh đầu -> búi / đuôi tóc vẫn lộ


def hairline(style, cx, part):
    """Đường chân tóc trái -> phải (x, y, nhọn?). Vùng mặt = phía dưới đường này."""
    style = {"pixie": "side_swept", "hime": "bob", "lob": "long_center", "buzz": "crop", "undercut": "crop"}.get(style, style)
    if style == "long_center":           # rẽ ngôi giữa, hai mảng tóc ôm trán
        return [(-1.3, .4, True), (-.9, .4, True), (-.88, .05, False), (cx - .62, -.3, False), (cx - .22, -.5, False),
                (cx, -.64, True), (cx + .22, -.5, False), (cx + .62, -.3, False), (.88, .05, False), (.9, .4, True),
                (1.3, .4, True)]
    if style == "side_swept":           # mái lệch hất chéo che một bên trán
        return [(-1.3, .45, True), (-.92, .45, True), (-.9, .02, False), (cx - .66, -.12, False), (cx - .4, -.1, True),
                (cx - .22, -.22, False), (cx + .12, -.42, False), (cx + .5, -.44, False), (.78, -.12, False), (.86, .35, True),
                (1.3, .35, True)]
    if style == "crop":                 # húi ngắn: chân tóc vuông góc cạnh
        return [(-1.3, .3, True), (-.86, .3, True), (-.84, -.06, True), (-.7, -.4, True), (cx - .2, -.47, False),
                (cx + .3, -.47, False), (.7, -.4, True), (.84, -.06, True), (.86, .3, True), (1.3, .3, True)]
    if style == "high_forehead":        # trán cao hói trước (lão tướng, quân sư già)
        return [(-1.3, .3, True), (-.92, .3, True), (-.92, -.2, False), (-.72, -.64, False), (cx, -.84, False),
                (.72, -.64, False), (.92, -.2, False), (.92, .3, True), (1.3, .3, True)]
    if style == "long_waves":           # rẽ ngôi lệch, mái lượn sóng ôm trán
        return [(-1.3, .4, True), (-.9, .4, True), (-.9, .02, False), (cx - .7, -.2, False), (cx - .36, -.44, False),
                (cx - .1, -.6, True), (cx + .16, -.36, False), (cx + .5, -.3, False), (cx + .76, -.1, False), (.9, .1, False),
                (.92, .4, True), (1.3, .4, True)]
    if style == "bob":                  # mái bằng, hai bên ngang cằm
        return [(-1.3, .72, True), (-.8, .72, True), (-.8, .1, False), (-.78, -.22, True), (cx * .5, -.26, False),
                (.78, -.22, True), (.8, .1, False), (.8, .72, True), (1.3, .72, True)]
    if style in SLICK_LINE:
        style = "slick"
    elif style in FRINGE_LINE:
        style = "fringe"
    elif style in BALDISH:
        style = "bald"
    if style in ("slick", "topknot", "bun_f", "long_slick"):
        return [(-1.3, .32, True), (-.82, .32, True), (-.74, -.02, False), (cx - .62, -.34, False), (cx - .3, -.5, False),
                (cx + .02, -.53, False), (cx + .34, -.49, False), (cx + .64, -.32, False), (.76, -.02, False),
                (.84, .32, True), (1.3, .32, True)]
    if style in ("fringe", "long_fringe"):
        # các lọn mái nhọn chỉ xuống, khe ngôi lệch (part) lộ trán
        xs = [-.86, -.6, -.33, -.06, .2, .46, .72, .9]
        px = cx + part
        ip = min(range(1, len(xs) - 1), key=lambda i: abs(xs[i] + cx * .6 - px))
        pts = [(-1.3, .4, True), (-.9, .4, True), (-.92, .15, False)]
        for i in range(len(xs) - 1):
            a, b = xs[i] + cx * .6, xs[i + 1] + cx * .6
            ya = -.52 if i == ip else -.26
            yb = -.52 if i + 1 == ip else -.26
            sweep = (-.07 if (a + b) / 2 < px else .07)
            tip = ((a + b) / 2 + sweep, .1 + .1 * math.sin(i * 2.3) + (.08 if i in (0, len(xs) - 2) else 0))
            pts += [(a, ya, True), ((a + tip[0]) / 2 - .03, (ya + tip[1]) / 2, False), (tip[0], tip[1], True),
                    ((b + tip[0]) / 2 + .03, (yb + tip[1]) / 2, False)]
        pts += [(xs[-1] + cx * .6, -.26, True), (.94, .15, False), (.92, .4, True), (1.3, .4, True)]
        return pts
    if style == "bald":
        return [(-1.3, -1.5, True), (1.3, -1.5, True)]
    raise ValueError(style)


def draw_head(c, rc, back, phase="all"):
    """phase: "base" (sau mặt + da + râu dưới + viền đầu), "over" (miệng, râu trên, tóc, mũ), "all" (cả hai + mắt/mày)."""
    if phase in ("all", "base"):
        _head_base(c, rc, back)
    if phase == "all":
        draw_eyes(c, rc, "open")
        draw_brows(c, rc, "neutral")
    if phase in ("all", "over"):
        _head_over(c, rc)


def _head_base(c, rc, back):
    skin = SKINS.get(rc.get("skin", "sang"), rc.get("skin", "#fde9e2"))
    hair = rc.get("hair", {})
    hs, hcol = hair.get("style", "slick"), hair.get("color", "#2f2a30")
    part = hair.get("part", .18)
    cx = face_cx(rc)
    hat = rc.get("hat", {}).get("style", "none")

    # ---- phía sau đầu (lớp sau): tóc dài, áo choàng trùm...
    hacc = hair.get("pin", hair.get("band", "#c8323a"))
    if hs in MED_HAIR:
        sh = spath([(-.96, -.2, False), (-1.05, .4, False), (-1.04, .86, False), (-.9, 1.06, True), (-.72, .92, False),
                    (.72, .92, False), (.9, 1.06, True), (1.04, .86, False), (1.05, .4, False), (.96, -.2, False), (0, -1.0, False)])
        fill(back, sh, dk(hcol, .12), OUT * .85)
    if hs == "long_waves":                     # tóc dài gợn sóng buông sau lưng
        pts = [(-.96, -.2, False)]
        for i in range(7):
            y = .1 + i * .26
            pts.append((-1.06 - (.1 if i % 2 else 0), y, False))
        pts += [(-.95, 1.95, True), (-.7, 1.72, False), (-.5, 1.98, True), (-.3, 1.7, False), (.3, 1.7, False), (.5, 1.98, True),
                (.7, 1.72, False), (.95, 1.95, True)]
        for i in reversed(range(7)):
            y = .1 + i * .26
            pts.append((1.06 + (.1 if i % 2 else 0), y, False))
        pts += [(.96, -.2, False), (0, -1.0, False)]
        fill(back, spath(pts), dk(hcol, .12), OUT * .85)
        for sx in (-1, 1):
            ln(back, [(sx * .9, .5), (sx * 1.0, .9), (sx * .9, 1.3), (sx * .98, 1.7)], DET * .8)
    if hs == "high_forehead":                  # tóc dài buộc sau gáy, đuôi buông sau vai
        tp, _, _ = ribbon([(-.5, .5), (-.84, .9), (-.96, 1.5), (-.9, 2.05)], .4, .1, .36)
        fill(back, tp, hcol, OUT * .85)
        fill(back, oval(-.62, .68, .14, .1, -35), hacc, DET)
    if hs == "low_tail":                       # buộc thấp sau gáy, đuôi buông sau vai
        tp, _, _ = ribbon([(-.55, .55), (-.86, .95), (-.98, 1.45), (-.94, 1.95)], .36, .08, .32)
        fill(back, tp, hcol, OUT * .85)
        fill(back, oval(-.66, .72, .13, .1, -35), hacc, DET)
    if hs == "ribbon_bun" and hat in TOP_OK:    # búi tó buộc dải lụa dài bay sau
        for k, (dy, ln_) in enumerate(((0, 1.0), (.16, .8))):
            rb, _, _ = ribbon([(cx * .2 - .1, -1.1), (-.6, -1.05 + dy), (-1.15, -.8 + dy), (-1.55 * ln_, -.35 + dy * 2)], .16, .06, .2)
            fill(back, rb, hacc if k == 0 else dk(hacc, .2), DET * .9)
        fill(c, circle(cx * .2, -1.12, .28), hcol, OUT * .85)
        ln(c, [(cx * .2 - .16, -1.26), (cx * .2, -1.34), (cx * .2 + .15, -1.25)], DET * .8)
        fill(c, rect(cx * .2 - .3, -.98, cx * .2 + .3, -.86, .05), hacc, DET)
    if hs == "loops" and hat in TOP_OK:          # song hoàn: hai vòng tóc cao trên đỉnh (thiếu nữ, cung nữ)
        for s_ in (-1, 1):
            ring = op(oval(s_ * .4, -1.22, .25, .34, s_ * 18), oval(s_ * .4, -1.26, .11, .18, s_ * 18), DIFF)
            fill(c, ring, hcol, OUT * .85)
            fill(c, circle(s_ * .3, -.92, .08), hacc, DET * .7)
    if hs == "side_bun":                        # búi thấp sau gáy, lộ một bên (phụ nữ, mẹ, bà)
        fill(c, circle(-.94, .02, .3), hcol, OUT * .85)
        ln(c, [(-1.08, -.1), (-.96, -.2), (-.82, -.14)], DET * .7)
        ln(c, [(-1.28, -.26), (-.7, .2)], DET * 1.1, INK, False)
        ln(c, [(-1.28, -.26), (-.7, .2)], DET * .55, hacc, False)
    if hs in LONG_HAIR:
        sh = spath([(-.96, -.2, False), (-1.04, .5, False), (-1.06, 1.3, False), (-1.0, 1.72, True), (-.86, 1.5, False),
                    (-.76, 1.78, True), (-.62, 1.55, False), (.62, 1.55, False), (.76, 1.78, True), (.86, 1.5, False),
                    (1.0, 1.72, True), (1.06, 1.3, False), (1.04, .5, False), (.96, -.2, False), (0, -1.0, False)])
        fill(back, sh, dk(hcol, .12), OUT * .85)
        for s in (-1, 1):
            ln(back, [(s * .9, .7), (s * .94, 1.2), (s * .88, 1.55)], DET * .9)
    if hs == "ponytail" and hat in TOP_OK + ("guan",):  # đuôi ngựa buộc cao, vắt ra sau lưng
        tp, _, _ = ribbon([(-.3, -1.02), (-.82, -1.2), (-1.24, -.92), (-1.38, -.25), (-1.3, .5), (-1.1, 1.15)], .42, .06, .5)
        fill(back, tp, hcol, OUT * .85)
        ln(back, [(-.9, -1.05), (-1.18, -.7), (-1.22, .1)], DET * .7, lt(hcol, .2))
        fill(c, oval(-.52, -1.02, .14, .12, -20), hacc, DET)
    if hat == "futou":                         # phốc đầu: hai dải khăn buông sau tai
        for s in (-1, 1):
            rb, _, _ = ribbon([(s * .5, -1.1), (s * 1.1, -1.25), (s * 1.55, -1.05), (s * 1.7, -.7)], .1, .16)
            fill(back, rb, lt(rc["hat"].get("color", "#22222c"), .12), OUT * .7)
    if hs == "half_up" and hat in TOP_OK:      # búi nửa đầu + dải buộc
        for s in (-1, 1):
            rb, _, _ = ribbon([(cx * .2, -1.1), (cx * .2 - .3 + s * .12, -.85), (cx * .2 - .55 + s * .1, -.45)], .1, .05)
            fill(back, rb, hacc, DET * .8)
        fill(c, circle(cx * .2, -1.08, .22), hcol, OUT * .85)
        fill(c, rect(cx * .2 - .24, -.96, cx * .2 + .24, -.86, .04), hacc, DET)
    if hs == "twin_buns" and hat in TOP_OK:    # hai búi tròn hai bên (trẻ, thị nữ)
        for s in (-1, 1):
            fill(c, circle(s * .74, -.84, .3), hcol, OUT * .85)
            ln(c, [(s * .58, -1.0), (s * .78, -1.1), (s * .94, -.96)], DET * .7)
            fill(c, spath([(s * .5, -.66, True), (s * .66, -.58, False), (s * .96, -.62, True), (s * .9, -.52, False),
                           (s * .52, -.56, True)]), hacc, DET * .8)
    if hs == "high_bun" and hat in TOP_OK + ("buyao",):     # búi cao hai vòng (cung phi, mệnh phụ)
        bun = op(op(circle(cx * .2 - .3, -1.28, .32), circle(cx * .2 + .3, -1.28, .32), UNION),
                 oval(cx * .2, -1.0, .5, .24), UNION)
        fill(c, bun, hcol, OUT * .85)
        for s in (-1, 1):
            ln(c, [(cx * .2 + s * .12, -1.0), (cx * .2 + s * .3, -1.42), (cx * .2 + s * .5, -1.3)], DET * .7)
        ln(c, [(cx * .2 - .75, -1.16), (cx * .2 + .7, -1.4)], DET * 1.1, INK, False)
        ln(c, [(cx * .2 - .75, -1.16), (cx * .2 + .7, -1.4)], DET * .55, hacc, False)
        fill(c, circle(cx * .2 + .72, -1.4, .07), hacc, DET * .7)
    if hs == "side_braid":                      # một bím to vắt lệch trước vai phải
        for i in range(7):
            t_ = i / 6
            fill(c, oval(.72 + .1 * t_, .35 + i * .22, .17 - .03 * t_, .15), hcol, DET * .8)
        fill(c, rect(.74, 1.72, .98, 1.82, .03), hacc, DET * .7)
        fill(c, spath([(.78, 1.82, True), (.86, 2.06, True), (.94, 1.82, True)]), hcol, DET * .7)
    if hs == "braids":                          # hai bím tóc buông trước vai
        for s in (-1, 1):
            for i in range(6):
                y = .3 + i * .22
                fill(c, oval(s * (.88 - i * .015), y, .13, .14), hcol, DET * .8)
            fill(c, rect(s * .82 - .09, 1.6, s * .82 + .09, 1.68, .03), hacc, DET * .7)
            fill(c, spath([(s * .82 - .07, 1.68, True), (s * .82, 1.9, True), (s * .82 + .07, 1.68, True)]), hcol, DET * .7)
    if hs == "khitan":                          # cạo đỉnh, hai vòng tóc tết bên tai (phương Bắc)
        for s in (-1, 1):
            fill(c, op(oval(s * .98, .3, .2, .3), oval(s * .98, .3, .08, .15), DIFF), hcol, DET * .9)
    if hat in ("guan", "lotus") and hs not in ("half_up", "high_bun"):      # búi tó dưới kim quan
        fill(c, circle(cx * .2, -1.08, .26), hcol, OUT * .85)
    if hat == "official":                      # cánh chuồn: hai cánh ngang sau mũ (xoay theo đầu -> lớp đầu, vẽ trước)
        for s in (-1, 1):
            wing = spath([(s * .5, -1.06, True), (s * 1.62, -1.2, False), (s * 1.7, -1.06, False), (s * 1.6, -.95, False),
                          (s * .5, -.9, True)])
            fill(c, wing, rc["hat"].get("color", "#22222c"), OUT * .8)
    if hat == "general":                       # chùm lông đỏ sau mũ tướng
        plume = rc["hat"].get("plume", "#c8323a")
        pl = spath([(-.05, -1.45, True), (-.3, -1.85, False), (-.55, -2.25, False), (-.42, -2.5, True), (-.18, -2.2, False),
                    (.12, -1.82, False), (.12, -1.45, True)])
        fill(c, pl, plume, OUT * .85)
        ln(c, [(-.05, -1.6), (-.25, -1.95), (-.4, -2.3)], DET * .8)

    # ---- búi tóc (trước mũ / chỏm tóc)
    if hs == "topknot" and hat in ("none", "headband"):
        fill(c, circle(cx * .2, -1.12, .3), hcol, OUT * .85)
        ln(c, [(cx * .2 - .18, -1.25), (cx * .2, -1.33), (cx * .2 + .16, -1.24)], DET * .8)
        fill(c, rect(cx * .2 - .3, -.98, cx * .2 + .3, -.86, .05), hair.get("band", "#8c2f2f"), DET)
    if hs == "side_locks" and hat in ("none", "headband"):   # búi tó + hai lọn mai dài trước tai
        fill(c, circle(cx * .2, -1.12, .28), hcol, OUT * .85)
        ln(c, [(cx * .2 - .16, -1.24), (cx * .2, -1.31), (cx * .2 + .15, -1.23)], DET * .8)
        fill(c, rect(cx * .2 - .28, -.98, cx * .2 + .28, -.87, .05), hair.get("band", "#8c2f2f"), DET)
    if hs == "messy_bun" and hat in TOP_OK:    # búi to lệch, rối, vài lọn tóc thò ra
        bx_ = cx * .2 + .22
        fill(c, op(circle(bx_, -1.1, .36), circle(bx_ + .26, -1.28, .16), UNION), hcol, OUT * .85)
        for a, b in (((bx_ - .3, -1.3), (bx_ - .52, -1.5)), ((bx_ + .3, -.98), (bx_ + .58, -1.02)), ((bx_, -1.44), (bx_ + .1, -1.66))):
            ln(c, [a, b], DET * 1.3)
            ln(c, [a, b], DET * .55, hcol)
        ln(c, [(bx_ - .62, -.6), (bx_ + .7, -1.6)], DET * 1.1, INK, False)       # trâm gỗ
        ln(c, [(bx_ - .62, -.6), (bx_ + .7, -1.6)], DET * .55, hacc, False)
    if hs == "bun_f" and hat in ("none", "headband", "phoenix"):
        fill(c, circle(-.42 + cx * .2, -1.0, .38), hcol, OUT * .85)
        ln(c, [(-.66 + cx * .2, -1.1), (-.46 + cx * .2, -1.26), (-.22 + cx * .2, -1.2)], DET * .8)
        pin = rc["hair"].get("pin", "#e8b33a")
        ln(c, [(-.95 + cx * .2, -1.32), (.05 + cx * .2, -.8)], DET * 1.1, INK, False)
        ln(c, [(-.95 + cx * .2, -1.32), (.05 + cx * .2, -.8)], DET * .55, pin, False)
        fill(c, circle(-.95 + cx * .2, -1.32, .09), pin, DET * .8)

    # ---- mặt
    head = circle(0, 0, 1)
    fill(c, head, skin, 0)
    if rc.get("blush"):
        for s in (-1, 1):
            c.drawPath(oval(cx + s * .42, .42, .14, .07), paint("#f39aa0", .55))

    # ---- râu dài / quai nón vẽ trước tóc nhưng sau mặt
    draw_beard(c, rc, cx, skin, phase="under")
    c.drawPath(head, pen(OUT))


def _head_over(c, rc):
    skin = skin_of(rc)
    hair = rc.get("hair", {})
    hs, hcol = hair.get("style", "slick"), hair.get("color", "#2f2a30")
    part = hair.get("part", .18)
    cx = face_cx(rc)
    head = circle(0, 0, 1)
    draw_face(c, rc, cx)
    draw_beard(c, rc, cx, skin, phase="over")
    draw_adorn(c, rc, cx, "face")

    # ---- mái tóc
    if hs not in BALDISH:
        hl = hairline(hs, cx, part)
        face = spath(hl + [(1.3, 2.0, True), (-1.3, 2.0, True)])
        if hs == "curly":                      # tóc xoăn: vòm gồm nhiều lọn tròn
            vol = oval(cx * .1, -.08, 1.05, 1.05)
            for i in range(9):
                a = math.pi + math.pi * (i + .5) / 9
                vol = op(vol, circle(cx * .1 + math.cos(a) * .98, -.1 + math.sin(a) * .98, .25), UNION)
        elif hs == "buzz":                     # đầu đinh: sát da đầu
            vol = oval(cx * .1, -.03, 1.0, 1.0)
        elif hs == "spiky":                    # tóc ngắn dựng nhọn
            n = 17
            pts = [(-1.0, .2, True)]
            for i in range(n):
                a = math.pi + math.pi * (i + .5) / n
                r_ = 1.2 if i % 2 else 1.0
                pts.append((cx * .1 + math.cos(a) * r_, -.12 + math.sin(a) * r_, True))
            pts.append((1.0, .2, True))
            vol = spath(pts)
        elif hs in ("wild", "long_wild"):      # tóc bờm xờm dựng tua tủa
            n = 13
            pts = [(-1.0, .3, True)]
            for i in range(n):
                a = math.pi + math.pi * (i + .5) / n
                r_ = 1.3 if i % 2 else 1.02
                pts.append((cx * .1 + math.cos(a) * r_ * (1.04 if i % 2 else 1), -.1 + math.sin(a) * r_, True))
            pts.append((1.0, .3, True))
            vol = spath(pts)
        else:
            vol = oval(cx * .1, -.08, 1.05, 1.05)
        cap = op(op(vol, head, UNION), face, DIFF)
        fill(c, cap, mix(hcol, skin, .45) if hs in SHAVED else hcol, 0)
        clip(c, cap)
        for pts in hair_lines(hs, cx, part):
            ln(c, pts, DET)
        c.restore()
        c.drawPath(cap, pen(OUT * .88))
        if hs == "buzz":                       # chấm chân tóc ngắn
            for i in range(-4, 5):
                for j in range(3):
                    x = i * .17 + (j % 2) * .08
                    y = -.62 - j * .14 - .2 * (1 - abs(x))
                    if x * x + y * y < .9:
                        c.drawPath(circle(cx * .1 + x, y, .022), paint(dk(hcol, .1), .7))
        if hs == "undercut":                   # hai bên cạo, mảng tóc trên vuốt hất sang một bên
            top = spath([(-.84, -.42, True), (-.7, -.86, False), (-.2, -1.16, False), (.4, -1.16, False), (.9, -.9, False),
                         (1.12, -.62, True), (.84, -.66, False), (.56, -.52, True), (.1, -.5, False), (-.4, -.46, False)])
            fill(c, top, hcol, OUT * .85)
            clip(c, top)
            for x in (-.4, 0, .4):
                ln(c, [(x - .2, -.6), (x + .2, -.95), (x + .55, -1.0)], DET * .7, lt(hcol, .2))
            c.restore()
        if hs == "quiff":                      # mái vuốt dựng cao phía trước
            qf = spath([(cx - .7, -.6, True), (cx - .62, -1.05, False), (cx - .28, -1.4, False), (cx + .3, -1.46, False),
                        (cx + .72, -1.2, False), (cx + .8, -.86, True), (cx + .5, -.95, False), (cx, -.9, False)])
            fill(c, qf, hcol, OUT * .85)
            for k in (-.3, .05, .38):
                ln(c, [(cx + k - .1, -.95), (cx + k + .05, -1.25), (cx + k + .3, -1.35)], DET * .7, lt(hcol, .2))
        if hs == "side_part":                  # rẽ ngôi 7/3 gọn gàng
            ln(c, [(cx - .36, -.5), (cx - .38, -.78), (cx - .32, -1.0)], DET * .9, lt(skin, .0))
            for k in (0, .3, .6):
                ln(c, [(cx - .2 + k, -.55), (cx + k, -.82), (cx + .2 + k, -.92)], DET * .7)
        if hs == "side_locks":
            for sx in (-1, 1):
                lk, _, _ = ribbon([(sx * .8, -.3), (sx * .92, .12), (sx * .86, .6), (sx * .94, 1.02)], .2, .06, .18)
                fill(c, lk, hcol, OUT * .8)
        if hs == "messy_bun":
            for sx in (-1, 1):   # lọn tóc rơi ở thái dương
                pts_ = [(sx * .74, -.3), (sx * .8, .05), (sx * .72, .38)]
                ln(c, pts_, DET * 1.5)
                ln(c, pts_, DET * .65, hcol)
        if hs == "coiled":                     # tóc vấn trần: lọn tóc to quấn vòng quanh đầu (phụ nữ Việt)
            band = spath([(-1.06, -.3, True), (-.8, -.72, False), (0, -.9, False), (.8, -.72, False), (1.06, -.3, True),
                          (1.0, -.08, True), (.7, -.44, False), (0, -.6, False), (-.7, -.44, False), (-1.0, -.08, True)])
            fill(c, band, dk(hcol, .05), OUT * .85)
            clip(c, band)
            for i in range(-6, 7):
                x = i * .17
                ln(c, [(x - .1, -.42 - .3 * (1 - abs(x))), (x + .12, -.6 - .3 * (1 - abs(x)))], DET * .6, lt(hcol, .25), False)
            c.restore()
    else:
        for s in (-1, 1):
            ln(c, [(cx + s * .38, -.62), (cx + s * .46, -.66)], DET * .7)
        if hs == "tuft":                       # để chỏm (trẻ con Việt)
            fill(c, spath([(cx * .3 - .2, -.9, True), (cx * .3 - .26, -1.08, False), (cx * .3, -1.3, True), (cx * .3 + .12, -1.1, False),
                           (cx * .3 + .2, -.9, True), (cx * .3, -.96, False)]), hcol, OUT * .8)
            fill(c, rect(cx * .3 - .14, -.98, cx * .3 + .14, -.9, .03), hair.get("band", "#c8323a"), DET * .7)
        elif hs == "balding":                  # hói đỉnh, còn tóc hai bên thái dương (ông già, thầy đồ)
            for s in (-1, 1):
                pad = op(spath([(s * 1.08, -.5, True), (s * .88, -.4, False), (s * .82, -.05, False), (s * .88, .28, True), (s * 1.08, .28, True)]),
                         circle(0, 0, 1.02), INTER)
                fill(c, pad, hcol, OUT * .8)
                ln(c, [(s * .86, -.3), (s * .82, 0)], DET * .6, lt(hcol, .25))
        elif hs == "khitan":                   # chỏm tóc nhỏ trước trán
            fill(c, spath([(cx - .22, -.86, True), (cx - .16, -.6, False), (cx, -.42, True), (cx + .16, -.6, False), (cx + .22, -.86, True),
                           (cx, -.96, False)]), hcol, OUT * .8)

    draw_hat(c, rc, cx)
    draw_adorn(c, rc, cx, "top")


def hair_lines(hs, cx, part):
    if hs == "long_center":
        return [[(cx, -.66), (cx - .05, -.85), (cx - .02, -1.02)], [(cx - .3, -.5), (cx - .6, -.62), (cx - .76, -.4)],
                [(cx + .3, -.5), (cx + .6, -.62), (cx + .76, -.4)], [(-.86, -.1), (-.88, .2)], [(.86, -.1), (.88, .2)]]
    if hs == "curly":
        return [[(cx + x - .06, y), (cx + x, y - .07), (cx + x + .06, y)]
                for x, y in ((-.5, -.7), (-.1, -.82), (.3, -.75), (-.75, -.3), (.7, -.32))]
    if hs == "side_swept":
        return [[(cx - .3, .0), (cx - .1, -.3), (cx + .3, -.6)], [(cx + .1, -.4), (cx + .4, -.62)], [(-.86, .1), (-.88, .4)],
                [(.86, .1), (.88, .4)]]
    if hs == "bob":
        return [[(x, -.3), (x, -.6)] for x in (-.5, -.2, .1, .4)] + [[(-.86, .1), (-.86, .55)], [(.86, .1), (.86, .55)]]
    if hs in ("buzz", "side_part", "quiff"):
        return [[(-.86, -.1), (-.86, -.4)], [(.86, -.1), (.86, -.4)]]
    if hs == "undercut":
        return [[(sx * .88, -.3), (sx * .9, .05)] for sx in (-1, 1)]
    if hs == "pixie":
        return [[(cx - .3, .0), (cx - .1, -.3), (cx + .3, -.6)], [(cx + .1, -.4), (cx + .4, -.62)]]
    if hs == "hime":
        return [[(x, -.3), (x, -.6)] for x in (-.5, -.2, .1, .4)] + [[(-.86, .1), (-.86, .6)], [(.86, .1), (.86, .6)]]
    if hs == "lob":
        return [[(cx, -.66), (cx - .05, -.85), (cx - .02, -1.02)], [(cx - .3, -.5), (cx - .6, -.62), (cx - .76, -.4)],
                [(cx + .3, -.5), (cx + .6, -.62), (cx + .76, -.4)]]
    if hs == "crop":
        return [[(x, -.5 - .25 * (1 - abs(x))), (x + .05, -.62 - .25 * (1 - abs(x)))] for x in (-.6, -.3, 0, .3, .6)]
    if hs == "high_forehead":
        return [[(-.86, -.3), (-.9, 0)], [(.86, -.3), (.9, 0)], [(cx - .4, -.9), (cx, -.98), (cx + .4, -.9)]]
    if hs == "long_waves":
        return [[(cx - .1, -.62), (cx - .4, -.8), (cx - .7, -.62)], [(cx + .2, -.5), (cx + .5, -.62), (cx + .74, -.4)],
                [(-.86, -.1), (-.9, .2)], [(.86, -.1), (.9, .2)]]
    if hs in ("wild", "long_wild", "spiky"):
        return [[(cx - .5, -.5), (cx - .7, -.85)], [(cx - .1, -.55), (cx - .12, -.95)], [(cx + .3, -.52), (cx + .45, -.9)],
                [(-.85, -.2), (-.98, -.5)], [(.85, -.2), (.98, -.5)]]
    if hs in SLICK_LINE:
        return [[(cx - .55, -.42), (cx - .42, -.72), (cx - .18, -.9)], [(cx + .2, -.55), (cx + .42, -.74), (cx + .6, -.78)],
                [(-.86, -.1), (-.86, -.42), (-.72, -.66)], [(.86, -.1), (.86, -.42), (.74, -.66)]]
    if hs in FRINGE_LINE:
        px = cx + part
        out = [[(px - .1, -.66), (px + .05, -.74), (px + .2, -.66)], [(-.72, -.55), (-.52, -.78), (-.25, -.88)],
               [(.4, -.78), (.62, -.66), (.74, -.48)]]
        for x in (-.62, -.2, .36, .62):
            x += cx * .6
            out.append([(x, -.3), (x - .02 if x < px else x + .02, -.08), (x - .05 if x < px else x + .05, .06)])
        return out
    return []


def _eye_xs(rc):
    cx, t = face_cx(rc), rc.get("look", 0.0)
    return [cx - .34 * (1 - .2 * max(t, 0)), cx + .34 * (1 - .2 * max(-t, 0))]


EYE_Y = .16
# trạng thái mắt cho biểu cảm / chớp mắt (render.actions: open, half, closed + các trạng thái trong EXPRESSIONS)
EYE_STATES = ("open", "half", "closed", "happy", "wide", "big", "shock", "teary", "droop", "wince", "angry")
BROW_STATES = ("neutral", "angry", "sad", "surprised", "evil", "worried_asym", "low", "smirk")


def _eye_style(c, rc, eyes, ex, s):
    t = rc.get("look", 0.0)
    ey = EYE_Y
    if eyes == "dash":
        ln(c, [(ex, ey - .12), (ex, ey + .12)], .075 * R, smooth=False)
    elif eyes == "serif":
        ln(c, [(ex, ey - .13), (ex, ey + .13)], .07 * R, smooth=False)
        ln(c, [(ex - .07, ey + .15), (ex + .07, ey + .15)], .05 * R, smooth=False)
        ln(c, [(ex - .06, ey - .15), (ex + .06, ey - .15)], .05 * R, smooth=False)
    elif eyes == "fierce":
        ln(c, [(ex - s * .13, ey - .02), (ex + s * .12, ey - .12)], .07 * R, smooth=False)
        ln(c, [(ex + s * .02, ey - .04), (ex + s * .02, ey + .1)], .07 * R, smooth=False)
    elif eyes == "closed":
        ln(c, [(ex - .1, ey), (ex, ey + .06), (ex + .1, ey)], .06 * R)
    elif eyes == "round":
        c.drawPath(oval(ex, ey, .07, .1), paint(INK))
        c.drawPath(oval(ex + .025, ey - .04, .025, .03), paint("#ffffff"))
    elif eyes == "soft":
        ln(c, [(ex, ey - .1), (ex, ey + .1)], .07 * R, smooth=False)
        ln(c, [(ex + s * .02, ey - .1), (ex + s * .12, ey - .17)], .045 * R)
    elif eyes == "phoenix":          # mắt phượng: nét dài xếch lên phía ngoài, mi khép hờ
        ln(c, [(ex - s * .13, ey + .04), (ex, ey - .01), (ex + s * .16, ey - .09)], .065 * R)
        ln(c, [(ex - s * .02, ey + .02), (ex + s * .06, ey + .02)], .06 * R, smooth=False)
    elif eyes == "glare":            # mắt báo: tròn trợn, lòng trắng, con ngươi nhỏ
        fill(c, oval(ex, ey, .13, .12), "#fbf7ef", DET * .85)
        c.drawPath(circle(ex + .02 * t, ey + .01, .045), paint(INK))
    elif eyes == "old":
        ln(c, [(ex - .1, ey + .02), (ex, ey - .03), (ex + .1, ey + .02)], .06 * R)
        ln(c, [(ex - .08, ey + .1), (ex + .06, ey + .11)], .035 * R)
    else:
        ln(c, [(ex, ey - .12), (ex, ey + .12)], .075 * R, smooth=False)


def draw_eyes(c, rc, state="open"):
    """Mắt theo trạng thái; "open" = kiểu mắt của công thức."""
    style = rc.get("eyes", "dash")
    t = rc.get("look", 0.0)
    ey = EYE_Y
    for i, ex in enumerate(_eye_xs(rc)):
        s = -1 if i == 0 else 1            # -1 mắt trái, 1 mắt phải
        if state == "open":
            _eye_style(c, rc, style, ex, s)
        elif state == "half":              # mi khép nửa (chớp mắt, mệt, khinh khỉnh)
            ln(c, [(ex - .1, ey + .03), (ex + .1, ey + .03)], .07 * R, smooth=False)
            ln(c, [(ex - .02, ey + .03), (ex - .02, ey + .09)], .06 * R, smooth=False)
        elif state == "closed":
            ln(c, [(ex - .1, ey), (ex, ey + .06), (ex + .1, ey)], .06 * R)
        elif state == "happy":             # mắt cười ^ ^
            ln(c, [(ex - .1, ey + .05), (ex, ey - .05), (ex + .1, ey + .05)], .065 * R)
        elif state in ("wide", "big", "shock"):
            rx, ry = {"wide": (.12, .12), "big": (.14, .15), "shock": (.13, .14)}[state]
            fill(c, oval(ex, ey, rx, ry), "#fbf7ef", DET * .85)
            pr = {"wide": .05, "big": .065, "shock": .028}[state]
            c.drawPath(circle(ex + .02 * t, ey + .01, pr), paint(INK))
            if state == "big":
                c.drawPath(circle(ex + .02 * t + .025, ey - .02, .02), paint("#ffffff"))
        elif state == "teary":             # mắt long lanh ngấn lệ
            fill(c, oval(ex, ey, .1, .11), INK, 0)
            c.drawPath(oval(ex + .03, ey - .04, .035, .04), paint("#ffffff"))
            c.drawPath(oval(ex - .03, ey + .05, .02, .02), paint("#ffffff"))
            ln(c, [(ex - .12, ey + .14), (ex, ey + .17), (ex + .12, ey + .14)], .04 * R, "#6fb6e6")
        elif state == "droop":             # buồn: mắt + mi sụp xuống phía ngoài
            _eye_style(c, rc, "dash" if style in ("glare", "round") else style, ex, s)
            ln(c, [(ex - s * .13, ey - .14), (ex + s * .14, ey - .08)], .05 * R, smooth=False)
        elif state == "wince":             # nhăn nhó > <
            ln(c, [(ex - s * .1, ey - .08), (ex + s * .08, ey), (ex - s * .1, ey + .08)], .065 * R, smooth=False)
        elif state == "angry":             # trợn giận: mắt xếch nghiêng vào trong
            if style in ("glare", "fierce"):
                _eye_style(c, rc, style, ex, s)
            else:
                ln(c, [(ex - s * .13, ey - .02), (ex + s * .12, ey - .12)], .07 * R, smooth=False)
                ln(c, [(ex + s * .02, ey - .04), (ex + s * .02, ey + .1)], .07 * R, smooth=False)


def _brow_look(rc):
    b = rc.get("brows", "none")
    w = {"thin": .05, "thick": .1, "wild": .12, "silkworm": .1, "white": .11, "fierce": .085}.get(b, .065)
    color = "#f4f1ea" if b == "white" else None
    return b, w, color


def _brow_line(c, pts, w, color):
    ln(c, pts, w * R, INK, smooth=len(pts) > 2)
    if color:
        ln(c, pts, w * R * .55, color, smooth=len(pts) > 2)


def draw_brows(c, rc, state="neutral"):
    """Mày theo trạng thái; "neutral" = kiểu mày của công thức (có thể không có)."""
    brows, w, wcol = _brow_look(rc)
    for i, ex in enumerate(_eye_xs(rc)):
        s = -1 if i == 0 else 1
        by = EYE_Y - .27
        st = state
        if st == "worried_asym":
            st = "sad" if s < 0 else "surprised"
        elif st == "smirk":
            st = "surprised" if s > 0 else "neutral"
        if st == "neutral":
            if brows == "fierce":
                ln(c, [(ex - s * .15, by + .07), (ex + s * .16, by - .04)], .085 * R, smooth=False)
            elif brows == "thin":
                ln(c, [(ex - .12, by + .02), (ex, by - .02), (ex + .12, by + .02)], .045 * R)
            elif brows == "sad":
                ln(c, [(ex - s * .14, by - .06), (ex + s * .14, by + .04)], .06 * R, smooth=False)
            elif brows == "thick":
                ln(c, [(ex - .15, by + .03), (ex, by - .03), (ex + .15, by + .02)], .1 * R)
            elif brows == "silkworm":        # mày tằm nằm: dày, cong, đuôi xếch
                ln(c, [(ex - s * .14, by + .05), (ex - s * .02, by - .02), (ex + s * .12, by - .05), (ex + s * .2, by - .12)],
                   .1 * R)
            elif brows == "wild":            # mày rậm dựng
                ln(c, [(ex - s * .16, by + .08), (ex + s * .18, by - .08)], .12 * R, smooth=False)
                for k in (-.08, .02, .12):
                    ln(c, [(ex + s * k, by - .02 - k * .4), (ex + s * (k + .04), by - .12 - k * .4)], .04 * R, smooth=False)
            elif brows == "white":
                ln(c, [(ex - s * .05, by), (ex + s * .2, by + .1)], .11 * R, smooth=False)
                ln(c, [(ex - s * .05, by), (ex + s * .2, by + .1)], .06 * R, "#f4f1ea", smooth=False)
        elif st == "angry":
            _brow_line(c, [(ex - s * .16, by + .09), (ex + s * .16, by - .05)], max(w, .075), wcol)
        elif st == "evil":
            _brow_line(c, [(ex - s * .17, by + .11), (ex, by + .01), (ex + s * .18, by - .09)], max(w, .075), wcol)
        elif st == "sad":
            _brow_line(c, [(ex - s * .15, by - .07), (ex + s * .14, by + .05)], max(w, .06), wcol)
        elif st == "surprised":
            _brow_line(c, [(ex - .13, by - .04), (ex, by - .12), (ex + .13, by - .04)], max(w, .06), wcol)
        elif st == "low":
            _brow_line(c, [(ex - .14, by + .06), (ex + .14, by + .06)], max(w, .06), wcol)


def draw_fx(c, rc, fx):
    """Hiệu ứng biểu cảm trên mặt (theo đầu): flush, sweat, tears, vein."""
    cx = face_cx(rc)
    xs = _eye_xs(rc)
    if fx == "flush":
        for x in xs:
            c.drawPath(oval(x, .4, .17, .08), paint("#f2737d", .55))
            for k in (-.07, 0, .07):
                ln(c, [(x + k - .02, .44), (x + k + .02, .37)], .025 * R, "#d9495a", False)
    elif fx == "sweat":
        x = xs[1] + .42
        fill(c, spath([(x, -.32, True), (x - .1, -.08, False), (x, .02, False), (x + .1, -.08, False)]), "#bfe6fb", DET * .7)
        c.drawPath(oval(x - .03, -.08, .02, .03), paint("#ffffff"))
    elif fx == "tears":
        for x in xs:
            st = spath([(x - .07, EYE_Y + .12, True), (x - .1, .45, False), (x - .08, .78, True), (x, .5, False),
                        (x + .06, EYE_Y + .12, True)])
            fill(c, st, "#8fd0f4", DET * .6)
    elif fx == "vein":
        x, y = (cx + .5 if cx >= 0 else cx - .5), -.42
        for a in (0, 90, 180, 270):
            r_ = math.radians(a + 45)
            dx, dy = math.cos(r_) * .1, math.sin(r_) * .1
            ln(c, [(x + dx * .45, y + dy * .45), (x + dx * 1.2 + dy * .35, y + dy * 1.2 - dx * .35)], .045 * R, "#d8323c")


FX = ("flush", "sweat", "tears", "vein")


def draw_face(c, rc, cx):
    """Miệng (mắt / mày vẽ riêng theo trạng thái biểu cảm)."""
    mouth = rc.get("mouth", "none")
    if mouth == "line":
        ln(c, [(cx - .07, .5), (cx + .07, .5)], .045 * R)
    elif mouth == "shout":
        fill(c, oval(cx, .52, .09, .07), "#7a2630", DET * .8)
    elif mouth == "smile":
        ln(c, [(cx - .08, .48), (cx, .52), (cx + .08, .48)], .045 * R)


def draw_beard(c, rc, cx, skin, phase):
    bd = rc.get("beard", "none")
    if bd == "none":
        return
    bc = rc.get("beard_color") or rc.get("hair", {}).get("color", "#2f2a30")
    if phase == "under" and bd == "tiger":          # râu hùm: quai nón dựng tua tủa như rễ tre
        pts = [(cx - .86, .2, True)]
        spikes = [(-.98, .5), (-.9, .8), (-.72, 1.05), (-.5, 1.22), (-.25, 1.32), (0, 1.38), (.25, 1.32), (.5, 1.22), (.72, 1.05),
                  (.9, .8), (.98, .5)]
        for i, (x, y) in enumerate(spikes):
            pts.append((cx + x * 1.06, y + .04, True))
            if i < len(spikes) - 1:
                nx_, ny_ = spikes[i + 1]
                pts.append((cx + (x + nx_) / 2 * .86, (y + ny_) / 2 - .06, True))
        pts += [(cx + .86, .2, True), (cx + .5, .58, False), (cx, .66, False), (cx - .5, .58, False)]
        b = spath(pts)
        fill(c, b, bc, OUT * .85)
        clip(c, b)
        for x, y in spikes[1:-1:2]:
            ln(c, [(cx + x * .55, y * .7 + .2), (cx + x * .85, y * .95 + .02)], DET * .7, lt(bc, .25))
        c.restore()
    if phase == "under" and bd == "trimmed":       # râu quai hàm tỉa gọn (hiện đại)
        b = spath([(cx - .93, .05, True), (cx - .9, .55, False), (cx - .58, .98, False), (cx, 1.14, False), (cx + .58, .98, False),
                   (cx + .9, .55, False), (cx + .93, .05, True), (cx + .7, .08, True), (cx + .6, .42, False), (cx + .34, .64, False),
                   (cx, .7, False), (cx - .34, .64, False), (cx - .6, .42, False), (cx - .7, .08, True)])
        fill(c, b, bc, OUT * .75)
        clip(c, b)
        for x in (-.7, -.4, 0, .4, .7):
            ln(c, [(cx + x * .95, .62 + .25 * (1 - abs(x))), (cx + x, .78 + .25 * (1 - abs(x)))], DET * .55, lt(bc, .3))
        c.restore()
    if phase == "under" and bd == "sideburns":     # tóc mai rậm chạy xuống quai hàm
        for sx in (-1, 1):
            sb_ = spath([(sx * .95, -.2, True), (sx * .98, .3, False), (sx * .84, .74, False), (sx * .56, .96, True),
                         (sx * .52, .8, False), (sx * .68, .5, False), (sx * .74, -.2, True)])
            fill(c, sb_, bc, OUT * .8)
    if phase == "under" and bd == "fork":          # râu cằm chẻ đôi hai mũi
        b = spath([(cx - .36, .46, True), (cx - .4, .9, False), (cx - .3, 1.3, False), (cx - .2, 1.58, True), (cx - .08, 1.2, False),
                   (cx, 1.06, True), (cx + .08, 1.2, False), (cx + .2, 1.58, True), (cx + .3, 1.3, False), (cx + .4, .9, False),
                   (cx + .36, .46, True), (cx, .62, False)])
        fill(c, b, bc, OUT * .85)
        for sx in (-1, 1):
            ln(c, [(cx + sx * .14, .8), (cx + sx * .2, 1.3)], DET * .7, lt(bc, .25))
    if phase == "under" and bd == "braided":       # râu dài tết thành bím, buộc đầu
        for i in range(6):
            fill(c, oval(cx, .66 + i * .2, .2 - .015 * i, .13), bc, DET * .8)
        fill(c, rect(cx - .12, 1.74, cx + .12, 1.84, .03), rc.get("hair", {}).get("pin", "#c8323a"), DET * .7)
        fill(c, spath([(cx - .08, 1.84, True), (cx, 2.02, True), (cx + .08, 1.84, True)]), bc, DET * .7)
    if phase == "under" and bd in ("long", "full"):
        if bd == "long":
            b = spath([(cx - .34, .46, True), (cx - .28, .8, False), (cx - .16, 1.2, False), (cx, 1.62, True), (cx + .16, 1.2, False),
                       (cx + .28, .8, False), (cx + .34, .46, True), (cx, .62, False)])
        else:
            b = spath([(cx - .82, .28, True), (cx - .74, .7, False), (cx - .5, 1.06, True), (cx - .36, .96, False),
                       (cx - .22, 1.2, True), (cx - .06, 1.05, False), (cx + .08, 1.28, True), (cx + .2, 1.04, False),
                       (cx + .36, 1.16, True), (cx + .48, .94, False), (cx + .62, 1.0, True), (cx + .8, .62, False),
                       (cx + .84, .28, True), (cx + .5, .6, False), (cx, .7, False), (cx - .5, .6, False)])
        fill(c, b, bc, OUT * .85)
        clip(c, b)
        if bd == "long":
            for x in (-.12, .1):
                ln(c, [(cx + x, .8), (cx + x * 1.1, 1.1), (cx + x * .6, 1.35)], DET * .8)
        else:
            for x in (-.5, -.15, .2, .5):
                ln(c, [(cx + x, .72), (cx + x * 1.05, .92)], DET * .8)
        c.restore()
    if phase == "over" and bd == "flowing":          # mỹ nhiêm: râu dài óng tới ngang đai, chia lọn
        b = spath([(cx - .42, .46, True), (cx - .44, .9, False), (cx - .34, 1.5, False), (cx - .2, 2.0, False),
                   (cx - .06, 2.38, True), (cx - .02, 2.14, False), (cx + .06, 2.42, True), (cx + .2, 1.98, False),
                   (cx + .34, 1.5, False), (cx + .44, .9, False), (cx + .42, .46, True), (cx + .2, .62, False),
                   (cx, .66, False), (cx - .2, .62, False)])
        fill(c, b, bc, OUT * .85)
        clip(c, b)
        for x in (-.22, -.06, .1, .25):
            ln(c, [(cx + x * .9, .78), (cx + x * 1.05, 1.3), (cx + x * .7, 1.9)], DET * .75, lt(bc, .22))
        c.restore()
        c.drawPath(b, pen(OUT * .85))
    if phase == "over" and bd == "thin3":            # chòm râu mảnh ba chòm (nho sĩ)
        for s in (-1, 1):
            ln(c, [(cx + s * .03, .45), (cx + s * .14, .46), (cx + s * .22, .56), (cx + s * .24, .72)], .05 * R, bc)
        g = spath([(cx - .06, .6, True), (cx - .05, .9, False), (cx, 1.18, True), (cx + .05, .9, False), (cx + .06, .6, True)])
        fill(c, g, bc, DET * .8)
    if phase == "over" and bd == "stubble":         # râu lún phún quanh cằm, mép
        for i in range(26):
            a = math.pi * (.12 + .76 * i / 25)
            for rr in (.74, .86):
                x, y = cx + math.cos(a) * rr * .9, .25 + math.sin(a) * rr * .82
                if y > .5:
                    c.drawPath(circle(x, y, .025), paint(bc, .6))
        for sx in (-1, 1):
            for k in range(3):
                c.drawPath(circle(cx + sx * (.12 + k * .08), .45 + k * .015, .022), paint(bc, .6))
    if phase == "over" and bd == "walrus":          # ria rậm rủ trùm miệng
        b = spath([(cx - .44, .66, True), (cx - .36, .44, False), (cx - .12, .36, False), (cx, .4, True), (cx + .12, .36, False),
                   (cx + .36, .44, False), (cx + .44, .66, True), (cx + .24, .58, False), (cx, .62, False), (cx - .24, .58, False)])
        fill(c, b, bc, OUT * .8)
        for x in (-.24, -.1, .1, .24):
            ln(c, [(cx + x, .44), (cx + x * 1.15, .56)], DET * .55, lt(bc, .25))
    if phase == "over" and bd == "curled":          # ria vểnh xoắn hai đầu
        for sx in (-1, 1):
            ln(c, [(cx + sx * .03, .45), (cx + sx * .2, .47), (cx + sx * .36, .42), (cx + sx * .42, .32), (cx + sx * .36, .26),
                   (cx + sx * .3, .3)], .08 * R, bc)
    if phase == "over":
        if bd in ("mustache", "mustache_goatee", "long", "full", "flowing", "tiger", "fork", "braided", "trimmed"):
            for s in (-1, 1):
                ln(c, [(cx + s * .03, .44), (cx + s * .17, .43), (cx + s * .3, .52)], .1 * R, bc)
                ln(c, [(cx + s * .03, .44), (cx + s * .17, .43), (cx + s * .3, .52)], .1 * R, INK) if bc == INK else None
        if bd in ("goatee", "mustache_goatee"):
            g = spath([(cx - .1, .6, True), (cx - .06, .76, False), (cx, .9, True), (cx + .06, .76, False), (cx + .1, .6, True)])
            fill(c, g, bc, DET * .9)


def draw_hat(c, rc, cx):
    h = rc.get("hat", {})
    st = h.get("style", "none")
    hc, tr = h.get("color", "#2a2a36"), h.get("trim", "#e8b33a")
    if st == "none":
        return
    if st == "crown":            # mũ vua: khối + ván chéo + vương miện vàng
        fill(c, curve([(-.26, -1.31), (-.27, -1.76), (-.22, -1.88), (.26, -1.89), (.32, -1.76), (.32, -1.31)], t=.2), hc, OUT * .9)
        fill(c, curve([(-.5, -2.32), (1.0, -2.3), (.97, -2.18), (.14, -1.9), (-.29, -1.76), (-.72, -1.58), (-.77, -1.64)], t=.12),
             hc, OUT * .9)
        ln(c, [(-.44, -2.24), (.9, -2.22)], DET * .7, lt(hc, .25), False)
        cr = spath([(-.45, -1.42, True), (-.31, -1.33, False), (-.19, -1.25, False), (-.05, -1.19, False), (.1, -1.2, False),
                    (.24, -1.27, False), (.37, -1.34, False), (.48, -1.39, True), (.39, -1.27, False), (.34, -1.1, False),
                    (.37, -.94, True), (-.01, -.89, False), (-.33, -.93, True), (-.32, -1.1, False), (-.37, -1.3, False)])
        fill(c, cr, tr, OUT * .85)
        fill(c, oval(.01, -1.13, .1, .2), h.get("jewel", tr), DET * 1.05)
    elif st == "official":       # mũ cánh chuồn
        cap = spath([(-.8, -.52, True), (-.84, -.95, False), (-.62, -1.22, False), (-.2, -1.3, False), (.22, -1.42, False),
                     (.5, -1.5, False), (.74, -1.36, False), (.84, -.95, False), (.8, -.52, True), (0, -.6, False)])
        fill(c, cap, hc, OUT * .9)
        band = spath([(-.82, -.66, True), (0, -.76, False), (.82, -.66, True), (.8, -.5, True), (0, -.6, False), (-.8, -.5, True)])
        fill(c, band, dk(hc, .3), DET)
        ln(c, [(-.1, -1.25), (.3, -1.33), (.55, -1.32)], DET * .7, lt(hc, .25))
        fill(c, oval(0, -.92, .1, .1), tr, DET * .9)
    elif st in ("helmet", "general"):
        dome = spath([(-.98, -.36, True), (-1.0, -.8, False), (-.7, -1.22, False), (0, -1.42, False), (.7, -1.22, False),
                      (1.0, -.8, False), (.98, -.36, True), (0, -.5, False)])
        fill(c, dome, hc, OUT * .9)
        clip(c, dome)
        for x in (-.55, 0, .55):
            ln(c, [(x * .6, -1.38), (x, -.9), (x * 1.1, -.4)], DET * .7, dk(hc, .45))
        c.restore()
        brim = spath([(-1.04, -.48, True), (0, -.66, False), (1.04, -.48, True), (1.02, -.28, True), (0, -.44, False),
                      (-1.02, -.28, True)])
        fill(c, brim, tr, DET)
        for s in (-1, 1):       # má che tai
            flap = spath([(s * .92, -.32, True), (s * 1.06, .05, False), (s * 1.0, .36, True), (s * .82, .3, False),
                          (s * .8, -.3, True)])
            fill(c, flap, hc, OUT * .85)
        if st == "helmet":
            fill(c, rect(-.07, -1.62, .07, -1.38, .03), tr, DET * .9)
            tas = spath([(-.04, -1.6, True), (-.22, -1.5, False), (-.3, -1.3, True), (-.06, -1.42, False), (.06, -1.42, False),
                         (.3, -1.3, True), (.22, -1.5, False), (.04, -1.6, True)])
            fill(c, tas, h.get("plume", "#c8323a"), DET)
        else:
            crest = spath([(0, -1.95, True), (-.16, -1.62, False), (-.1, -1.4, True), (.1, -1.4, True), (.16, -1.62, False)])
            fill(c, crest, tr, DET)
            for s in (-1, 1):
                horn = spath([(s * .4, -1.3, True), (s * .75, -1.62, False), (s * 1.0, -1.98, True), (s * .82, -1.48, False),
                              (s * .62, -1.2, True)])
                fill(c, horn, tr, DET)
            fill(c, spath([(0, -.88, True), (-.16, -.62, False), (0, -.5, True), (.16, -.62, False)]), h.get("plume", "#c8323a"),
                 DET * .9)
    elif st == "headband":
        band = spath([(-1.02, -.4, True), (0, -.6, False), (1.02, -.4, True), (1.0, -.2, True), (0, -.4, False), (-1.0, -.2, True)])
        fill(c, band, hc, DET * 1.1)
        k = .96
        fill(c, oval(k, -.32, .1, .1), hc, DET)
        for dy, ex in ((0, .3), (.1, .5)):
            tail = spath([(k, -.3, True), (k + .14, -.05 + dy, False), (k + .1 + ex * .2, .2 + ex, True), (k + .02, .0 + dy, False)])
            fill(c, tail, hc, DET)
    elif st == "conical":        # nón lá
        cone = spath([(-1.5, -.56, True), (-.7, -1.15, False), (0, -1.82, True), (.7, -1.15, False), (1.5, -.56, True),
                      (0, -.42, False)])
        fill(c, cone, hc, OUT * .9)
        clip(c, cone)
        for t in (.3, .55, .8):
            ln(c, [(-1.5 * t, -1.82 + 1.26 * t), (0, -1.82 + 1.36 * t), (1.5 * t, -1.82 + 1.26 * t)], DET * .6, dk(hc, .35))
        c.restore()
        ln(c, [(-.8, -.5), (-.86, .2), (cx - .2, .9)], DET * .6, dk(hc, .5))
        ln(c, [(.8, -.5), (.86, .2), (cx + .2, .9)], DET * .6, dk(hc, .5))
    elif st == "turban":         # khăn xếp / khăn vấn
        tb = spath([(-1.04, -.3, True), (-1.06, -.72, False), (-.7, -1.12, False), (0, -1.24, False), (.7, -1.12, False),
                    (1.06, -.72, False), (1.04, -.3, True), (0, -.5, False)])
        fill(c, tb, hc, OUT * .9)
        clip(c, tb)
        for i in range(5):
            y = -.42 - i * .17
            ln(c, [(-1.1, y + .12), (0, y - .06), (1.1, y + .12)], DET * .7, dk(hc, .45))
        c.restore()
        if h.get("knot", True):
            fill(c, oval(-.55, -1.02, .16, .12, -25), hc, DET)
    elif st == "mongol":         # mũ lông (giặc phương bắc)
        top = spath([(-.82, -.62, True), (-.6, -1.2, False), (0, -1.72, True), (.6, -1.2, False), (.82, -.62, True)])
        fill(c, top, hc, OUT * .9)
        fur = h.get("fur", "#8a6a4a")
        pts = [(-1.08, -.32, True)]
        for i in range(9):
            x = -1.0 + i * .25
            pts += [(x, -.82 - .06 * (i % 2), False)]
        pts += [(1.08, -.32, True), (.7, -.3, False), (0, -.46, False), (-.7, -.3, False)]
        fill(c, spath(pts), fur, OUT * .85)
        fill(c, rect(-.05, -1.95, .05, -1.68, .02), tr, DET * .8)
        for s in (-1, 1):
            flap = spath([(s * .96, -.4, True), (s * 1.12, .1, False), (s * 1.0, .42, True), (s * .82, .3, False),
                          (s * .8, -.36, True)])
            fill(c, flap, fur, OUT * .85)
    elif st == "pheasant":       # tử kim quan cắm hai lông trĩ (Lữ Bố)
        fe = h.get("feather", "#e9dcc0")
        for s in (-1, 1):
            cen = [(s * .22, -1.25), (s * .5, -1.9), (s * .95, -2.45), (s * 1.55, -2.75), (s * 2.05, -2.62), (s * 2.25, -2.3)]
            fp, Lp, Rp = ribbon(cen, .16, .04, .2)
            fill(c, fp, fe, OUT * .8)
            clip(c, fp)
            for i in range(1, len(cen) * 3 - 2):                 # vằn lông trĩ
                t = i / (len(cen) * 3 - 2)
                k = t * (len(cen) - 1)
                j = min(int(k), len(cen) - 2)
                f = k - j
                p0 = (Lp[j][0] + (Lp[j + 1][0] - Lp[j][0]) * f, Lp[j][1] + (Lp[j + 1][1] - Lp[j][1]) * f)
                p1 = (Rp[j][0] + (Rp[j + 1][0] - Rp[j][0]) * f, Rp[j][1] + (Rp[j + 1][1] - Rp[j][1]) * f)
                ln(c, [p0, p1], DET * .75, h.get("bar", "#7a4a2a"), False)
            c.restore()
            c.drawPath(fp, pen(OUT * .8))
        cap = spath([(-.5, -.82, True), (-.56, -1.12, False), (-.3, -1.4, False), (0, -1.48, True), (.3, -1.4, False),
                     (.56, -1.12, False), (.5, -.82, True), (0, -.92, False)])
        fill(c, cap, hc, OUT * .9)                                # mũ tím
        band = spath([(-.6, -.92, True), (0, -1.04, False), (.6, -.92, True), (.58, -.76, True), (0, -.88, False), (-.58, -.76, True)])
        fill(c, band, tr, DET)                                    # vành vàng
        for s in (-1, 1):
            fill(c, spath([(s * .36, -1.0, True), (s * .5, -1.42, True), (s * .58, -1.02, True)]), tr, DET * .9)
        fill(c, spath([(0, -1.02, True), (-.13, -1.3, False), (0, -1.62, True), (.13, -1.3, False)]), tr, DET)
        fill(c, oval(0, -1.28, .055, .09), h.get("jewel", "#d23c4b"), DET * .7)
    elif st == "scarf":          # khăn trùm đầu buộc nút trên đỉnh (khăn xanh Quan Vũ)
        sc = spath([(-1.04, -.18, True), (-1.06, -.7, False), (-.72, -1.14, False), (0, -1.3, False), (.72, -1.14, False),
                    (1.06, -.7, False), (1.04, -.18, True), (.6, -.4, False), (0, -.48, False), (-.6, -.4, False)])
        fill(c, sc, hc, OUT * .9)
        clip(c, sc)
        for k in (-.5, 0, .5):
            ln(c, [(k * .5, -1.25), (k * 1.1, -.85), (k * 1.6, -.4)], DET * .6, dk(hc, .4))
        c.restore()
        fill(c, spath([(-1.04, -.32, True), (0, -.56, False), (1.04, -.32, True), (1.02, -.16, True), (0, -.4, False),
                       (-1.02, -.16, True)]), tr, DET)
        fill(c, oval(.05, -1.36, .2, .15), hc, DET)
        for s in (-1, 1):
            fill(c, spath([(.05, -1.38, True), (.05 + s * .32, -1.6, False), (.05 + s * .42, -1.48, True), (.05 + s * .2, -1.32, False)]),
                 hc, DET)
        fill(c, oval(0, -.38, .09, .07), h.get("jewel", "#e8e4d6"), DET * .7)
    elif st == "luan":           # khăn luân (Gia Cát Lượng): khăn cứng, cao, xếp nếp dọc, hai dải buông sau
        for s in (-1, 1):
            fill(c, spath([(s * .62, -1.12, True), (s * .92, -.6, False), (s * 1.08, .0, False), (s * 1.1, .42, True), (s * .98, .36, False),
                           (s * .92, -.1, False), (s * .66, -.62, False), (s * .5, -1.0, True)]), dk(hc, .1), DET * .9)
        cap = spath([(-.84, -.5, True), (-.86, -.95, False), (-.76, -1.46, True), (0, -1.54, False), (.76, -1.46, True),
                     (.86, -.95, False), (.84, -.5, True), (0, -.6, False)])
        fill(c, cap, hc, OUT * .9)
        clip(c, cap)
        for x in (-.46, -.15, .15, .46):
            ln(c, [(x * 1.05, -1.5), (x, -1.05), (x * .95, -.55)], DET * .65, lt(hc, .28))
        c.restore()
        fill(c, spath([(-.86, -.62, True), (0, -.74, False), (.86, -.62, True), (.84, -.46, True), (0, -.58, False), (-.84, -.46, True)]),
             tr, DET)
    elif st == "phoenix":        # mũ phượng (hậu, công chúa)
        band = spath([(-.9, -.6, True), (0, -.86, False), (.9, -.6, True), (.86, -.42, True), (0, -.68, False), (-.86, -.42, True)])
        for s in (-1, 0, 1):
            orn = spath([(s * .48 - .14, -.8, True), (s * .48 - .16, -1.1, False), (s * .48, -1.3 - (.12 if s == 0 else 0), True),
                         (s * .48 + .16, -1.1, False), (s * .48 + .14, -.8, True)])
            fill(c, orn, tr, DET)
            fill(c, circle(s * .48, -1.0, .06), h.get("jewel", "#d23c4b"), DET * .7)
        fill(c, band, tr, DET)
        for s in (-1, 1):
            ln(c, [(s * .86, -.5), (s * .92, -.1)], DET * .5, INK, False)
            fill(c, circle(s * .92, -.04, .055), h.get("jewel", "#d23c4b"), DET * .6)
    elif st == "guan":           # tiểu kim quan chụp búi tó + trâm ngang (công tử, tướng trẻ, vương hầu)
        bx = cx * .2
        fill(c, spath([(bx - .26, -.9, True), (bx - .3, -1.2, False), (bx - .18, -1.42, True), (bx + .18, -1.42, True),
                       (bx + .3, -1.2, False), (bx + .26, -.9, True), (bx, -.96, False)]), hc, OUT * .85)
        ln(c, [(bx - .12, -1.36), (bx - .14, -1.02)], DET * .6, dk(hc, .4))
        ln(c, [(bx + .12, -1.36), (bx + .14, -1.02)], DET * .6, dk(hc, .4))
        ln(c, [(bx - .55, -1.18), (bx + .55, -1.24)], DET * 1.3, INK, False)
        ln(c, [(bx - .55, -1.18), (bx + .55, -1.24)], DET * .65, tr, False)
        fill(c, circle(bx - .58, -1.18, .07), tr, DET * .7)
        fill(c, circle(bx, -1.24, .07), h.get("jewel", "#d23c4b"), DET * .7)
    elif st == "lotus":          # liên hoa quan (đạo sĩ, ẩn sĩ)
        bx = cx * .2
        for a, s_ in ((-38, .8), (38, .8), (0, 1.0)):
            p = spath([(bx, -.92, True), (bx - .16 * s_, -1.12, False), (bx, -1.42 * (1 if a == 0 else .96), True),
                       (bx + .16 * s_, -1.12, False)])
            p.transform(skia.Matrix.RotateDeg(a, skia.Point(*U(bx, -.92))))
            fill(c, p, hc, DET)
        ln(c, [(bx - .5, -1.08), (bx + .5, -1.12)], DET * 1.2, INK, False)
        ln(c, [(bx - .5, -1.08), (bx + .5, -1.12)], DET * .6, tr, False)
    elif st == "futou":          # khăn phốc đầu mềm (quan văn, sĩ tử)
        fill(c, circle(cx * .1 - .05, -1.12, .4), hc, OUT * .85)
        cap = spath([(-.88, -.42, True), (-.92, -.86, False), (-.62, -1.16, False), (0, -1.24, False), (.62, -1.16, False),
                     (.92, -.86, False), (.88, -.42, True), (0, -.56, False)])
        fill(c, cap, hc, OUT * .9)
        ln(c, [(-.5, -1.05), (0, -1.14), (.5, -1.05)], DET * .6, lt(hc, .2))
        fill(c, spath([(-.9, -.56, True), (0, -.7, False), (.9, -.56, True), (.88, -.42, True), (0, -.56, False), (-.88, -.42, True)]),
             dk(hc, .3), DET * .8)
    elif st == "scholar":        # khăn vuông nho sĩ (tứ phương bình định cân)
        cap = spath([(-.84, -.48, True), (-.92, -1.62, True), (0, -1.7, False), (.92, -1.62, True), (.84, -.48, True), (0, -.6, False)])
        fill(c, cap, hc, OUT * .9)
        clip(c, cap)
        ln(c, [(-.02, -1.66), (0, -.58)], DET * .7, lt(hc, .25), False)
        for s in (-1, 1):
            ln(c, [(s * .45, -1.66), (s * .44, -.56)], DET * .55, lt(hc, .18), False)
        c.restore()
        fill(c, spath([(-.86, -.62, True), (0, -.74, False), (.86, -.62, True), (.84, -.46, True), (0, -.58, False), (-.84, -.46, True)]),
             tr, DET * .9)
    elif st in ("wide_hat", "veil_hat"):    # nón rộng vành (kiếm khách, ẩn sĩ) / có mạng che (nữ hiệp)
        fill(c, oval(0, -.98, .62, .44), hc, OUT * .9)
        fill(c, rect(-.6, -1.0, .6, -.86, .03), tr, DET * .9)
        brim = oval(0, -.66, 1.72, .3)
        fill(c, brim, hc, OUT * .9)
        clip(c, brim)
        for k in range(-6, 7):
            ln(c, [(k * .13, -.86), (k * .3, -.4)], DET * .45, dk(hc, .3), False)
        c.restore()
        if st == "veil_hat":
            vc = h.get("plume", "#f4efe2")
            for s in (-1, 1):
                v = spath([(s * .62, -.5, True), (s * 1.66, -.6, True), (s * 1.6, .2, False), (s * 1.7, .95, True), (s * 1.3, .82, False),
                           (s * 1.0, 1.0, True), (s * .9, .5, False), (s * .62, -.5, True)])
                c.drawPath(v, paint(vc, .5))
                c.drawPath(v, pen(DET * .7))
                for x in (1.0, 1.3):
                    ln(c, [(s * x, -.42), (s * (x + .03), .3), (s * (x + .05), .85)], DET * .4, dk(vc, .35))
        else:
            for s in (-1, 1):
                ln(c, [(s * .58, -.5), (s * .82, .2), (cx + s * .25, .92)], DET * .55, dk(hc, .5))
    elif st == "feathers":       # mũ cắm lông chim (Lạc Việt, tù trưởng, rợ phương Nam)
        fe = h.get("plume", "#e8c45a")
        for i, a in enumerate((-42, -22, 0, 22, 42)):
            r_ = math.radians(a)
            L = 1.25 if i % 2 == 0 else 1.05
            bx_, by_ = math.sin(r_) * .55, -.72 - math.cos(r_) * .2
            cen = [(bx_, by_), (bx_ + math.sin(r_) * L * .5, by_ - math.cos(r_) * L * .5),
                   (bx_ + math.sin(r_) * L, by_ - math.cos(r_) * L)]
            fp, _, _ = ribbon(cen, .1, .04, .26)
            fill(c, fp, fe if i % 2 == 0 else tr, OUT * .75)
            ln(c, [cen[0], cen[2]], DET * .5, dk(fe, .45))
        band = spath([(-1.0, -.44, True), (0, -.66, False), (1.0, -.44, True), (.98, -.24, True), (0, -.46, False), (-.98, -.24, True)])
        fill(c, band, hc, DET * 1.1)
        for x in (-.6, -.2, .2, .6):
            fill(c, circle(x, -.5 + abs(x) * .14, .06), tr, DET * .6)
    elif st == "winged_helmet":  # mũ trụ cánh phượng (tướng trẻ anh tuấn)
        dome = spath([(-.96, -.36, True), (-1.0, -.8, False), (-.7, -1.22, False), (0, -1.4, False), (.7, -1.22, False),
                      (1.0, -.8, False), (.96, -.36, True), (0, -.5, False)])
        for s in (-1, 1):
            wg = spath([(s * .7, -.9, True), (s * 1.12, -1.3, False), (s * 1.42, -1.9, True), (s * 1.2, -1.66, False),
                        (s * 1.3, -1.5, True), (s * 1.06, -1.36, False), (s * 1.12, -1.18, True), (s * .9, -1.05, False),
                        (s * .86, -.72, True)])
            fill(c, wg, tr, OUT * .8)
        fill(c, dome, hc, OUT * .9)
        clip(c, dome)
        ln(c, [(0, -1.4), (0, -.5)], DET * .7, dk(hc, .4), False)
        c.restore()
        fill(c, spath([(-1.02, -.48, True), (0, -.66, False), (1.02, -.48, True), (1.0, -.28, True), (0, -.44, False),
                       (-1.0, -.28, True)]), tr, DET)
        fill(c, spath([(0, -.9, True), (-.14, -.66, False), (0, -.52, True), (.14, -.66, False)]), h.get("jewel", "#3aa0c8"), DET * .8)
        fill(c, rect(-.06, -1.62, .06, -1.38, .03), tr, DET * .9)
        fill(c, circle(0, -1.68, .1), h.get("plume", "#c8323a"), DET * .9)
    elif st == "kerchief":       # khăn mỏ quạ (phụ nữ Việt)
        sc = spath([(-1.04, -.12, True), (-1.06, -.68, False), (-.7, -1.1, False), (cx * .3 - .25, -1.2, False), (cx * .3, -1.5, True),
                    (cx * .3 + .25, -1.2, False), (.7, -1.1, False), (1.06, -.68, False), (1.04, -.12, True), (.6, -.34, False),
                    (0, -.46, False), (-.6, -.34, False)])
        fill(c, sc, hc, OUT * .9)
        clip(c, sc)
        ln(c, [(cx * .3, -1.46), (cx * .3 - .05, -.5)], DET * .6, lt(hc, .2))
        for s in (-1, 1):
            ln(c, [(s * .3, -1.12), (s * .7, -.7), (s * .9, -.3)], DET * .55, lt(hc, .2))
        c.restore()
    elif st == "mian":           # mũ miện có chuỗi ngọc (hoàng đế đại lễ)
        fill(c, curve([(-.6, -.5), (-.62, -1.3), (.62, -1.3), (.6, -.5), (0, -.58)], t=.2), hc, OUT * .9)
        fill(c, spath([(-1.2, -1.5, True), (1.2, -1.5, True), (1.16, -1.32, True), (-1.16, -1.32, True)]), hc, OUT * .85)
        ln(c, [(-1.1, -1.42), (1.1, -1.42)], DET * .6, tr, False)
        for i in range(9):
            x = -1.04 + i * .26
            ln(c, [(x, -1.32), (x, -.66)], DET * .5, INK, False)
            for k in range(3):
                fill(c, circle(x, -1.18 + k * .2, .05), h.get("jewel", "#e6d58a") if k % 2 else tr, DET * .4)
        for s in (-1, 1):
            ln(c, [(s * .62, -1.0), (s * 1.0, -.6), (s * 1.06, .1)], DET * .5, INK)
            fill(c, circle(s * 1.06, .16, .08), h.get("jewel", "#e6d58a"), DET * .7)
    elif st == "hood":           # mũ trùm (ẩn sĩ, thích khách, người đi đường)
        hd = op(op(oval(0, -.1, 1.2, 1.2), spath([(-1.16, .2, True), (-1.16, 1.25, True), (1.16, 1.25, True), (1.16, .2, True)]), UNION),
                oval(cx * .8, .14, .84, .88), DIFF)
        fill(c, hd, hc, OUT * .9)
        clip(c, hd)
        for s in (-1, 1):
            ln(c, [(s * .5, -1.1), (s * .98, -.4), (s * 1.0, .9)], DET * .6, dk(hc, .4))
        c.restore()
        ln(c, [(-.82, .9), (cx * .8, 1.05), (.82, .9)], DET * .9, tr)


# phụ kiện trên mặt / tóc ("adorn": tối đa vài thứ) — nét riêng nhỏ để phân biệt nhân vật cùng kiểu
ADORN = ("eyepatch", "scar", "mole", "earrings", "forehead_mark", "flower", "buyao", "hairpin")


def draw_adorn(c, rc, cx, phase):
    ad = rc.get("adorn") or []
    if not ad:
        return
    xs = _eye_xs(rc)
    ac = rc.get("hair", {}).get("pin", "#e8b33a")
    if phase == "face":
        if "scar" in ad:                  # sẹo chéo qua mắt trái
            x = xs[0]
            ln(c, [(x - .16, EYE_Y - .3), (x + .1, EYE_Y + .32)], DET * 1.1, "#b5545a", False)
            for t in (.3, .55, .8):
                px, py = x - .16 + .26 * t, EYE_Y - .3 + .62 * t
                ln(c, [(px - .07, py + .02), (px + .07, py - .02)], DET * .6, "#b5545a", False)
        if "mole" in ad:
            c.drawPath(circle(cx + .3, .5, .035), paint(INK))
        if "forehead_mark" in ad:         # hoa điền / chấm son giữa trán
            fill(c, spath([(cx, -.36, True), (cx - .07, -.27, False), (cx, -.16, True), (cx + .07, -.27, False)]), "#d23c4b", DET * .5)
        if "eyepatch" in ad:              # bịt mắt (che mắt trái)
            x = xs[0]
            ln(c, [(-1.0, -.38), (x, EYE_Y - .05), (1.0, -.02)], DET * .8, INK)
            fill(c, oval(x, EYE_Y + .01, .16, .14), "#2a2428", DET * .8)
        return
    hs = rc.get("hair", {}).get("style", "slick")
    if "earrings" in ad:
        for s in (-1, 1):
            ln(c, [(s * .97, .28), (s * .98, .46)], DET * .5, INK, False)
            fill(c, circle(s * .98, .52, .07), ac, DET * .7)
    if "flower" in ad:                    # hoa cài tóc bên phải
        fx_, fy_ = .74, -.66
        for k in range(5):
            a = math.radians(k * 72 - 90)
            fill(c, circle(fx_ + math.cos(a) * .12, fy_ + math.sin(a) * .12, .1), rc.get("flower", "#e8708a"), DET * .6)
        fill(c, circle(fx_, fy_, .07), "#f2d14e", DET * .5)
    if "buyao" in ad:                     # trâm bộ diêu: nhánh vàng có chuỗi hạt rủ
        top = -1.3 if hs in ("high_bun", "bun_f") else -.95
        for s in (-1, 1):
            x0, y0 = s * .5, top + .1
            ln(c, [(s * .2, top + .3), (x0, y0), (s * .78, y0 - .14)], DET * .9, INK)
            ln(c, [(s * .2, top + .3), (x0, y0), (s * .78, y0 - .14)], DET * .45, ac)
            fill(c, circle(s * .78, y0 - .14, .08), ac, DET * .6)
            for j, dx in enumerate((.6, .78)):
                ln(c, [(s * dx, y0 - .1), (s * dx, y0 + .3 + j * .1)], DET * .35, INK, False)
                fill(c, circle(s * dx, y0 + .34 + j * .1, .045), rc.get("hat", {}).get("jewel", "#d23c4b"), DET * .4)
    if "hairpin" in ad:                   # trâm ngọc cắm chéo
        ln(c, [(-.95, -.95), (-.3, -.62)], DET * 1.1, INK, False)
        ln(c, [(-.95, -.95), (-.3, -.62)], DET * .55, ac, False)
        fill(c, circle(-.95, -.95, .08), "#5fb89a", DET * .6)


# ================================================================== THÂN
OUTFIT_SIZE = {"robe_armor": (1.38, 1.48), "robe": (1.3, 1.42), "armor": (1.38, 1.46), "peasant": (1.24, 1.34), "dress": (1.18, 1.56), "monk": (1.3, 1.44),
               "dragon": (1.34, 1.5), "court": (1.32, 1.46), "taoist": (1.3, 1.46), "fur": (1.42, 1.5), "ruqun": (1.16, 1.62),
               "tu_than": (1.2, 1.5), "plate": (1.4, 1.48)}


def draw_body(c, rc):
    o = rc.get("outfit", {})
    st = o.get("style", "robe")
    main, sec, trim = o.get("main", "#2c2c40"), o.get("second", "#a8303c"), o.get("trim", "#f2c14e")
    belt, skirt = o.get("belt", trim), o.get("skirt", sec)
    wt, wb = OUTFIT_SIZE[st]
    b = body_path(wt, wb)
    fill(c, b, main, 0)
    clip(c, b)
    if st == "robe":
        fill(c, rect(-1, 2.3, 1, 2.86), skirt, DET)
        fill(c, rect(-1, 2.86, 1, 3.3), o.get("hem", dk(main, .2)), DET)
        fill(c, poly([(-.12, BT - .02), (.12, BT - .02), (0, BT + .2)]), "#ffffff", DET)          # cổ áo trong
        fill(c, poly([(.06, BT - .02), (.26, BT - .02), (-.58, 1.95), (-.78, 1.95)]), sec, DET)  # vạt chéo (giao lĩnh)
        fill(c, poly([(-.26, BT - .02), (-.08, BT - .02), (.05, 1.24), (-.06, 1.34)]), sec, DET)
        fill(c, curve([(-1, 1.94), (0, 2.0), (1, 1.94), (1, 2.3), (0, 2.36), (-1, 2.3)], t=.2), belt, DET)
    elif st == "armor":
        fill(c, rect(-1, 2.34, 1, 3.3), o.get("hem", sec), DET)                                   # vạt áo trong
        clip(c, rect(-1, BT, 1, 2.0))
        rows = 7
        for r in range(rows):                                                                     # vảy giáp
            y = 1.22 + r * .11
            for i in range(-6, 7):
                x = i * .13 + (.065 if r % 2 else 0)
                ln(c, [(x - .06, y), (x, y + .07), (x + .06, y)], DET * .45, dk(main, .5))
        c.restore()
        if o.get("chest", "mirror") == "beast":                                                  # mặt thú nuốt đầu
            fill(c, spath([(-.34, 1.3, True), (-.2, 1.4, False), (0, 1.36, False), (.2, 1.4, False), (.34, 1.3, True),
                           (.36, 1.62, False), (.18, 1.86, False), (0, 1.9, True), (-.18, 1.86, False), (-.36, 1.62, False)]),
                 trim, DET * 1.05)
            for s_ in (-1, 1):
                fill(c, spath([(s_ * .07, 1.5, True), (s_ * .26, 1.42, True), (s_ * .2, 1.56, True)]), INK, 0)   # mắt thú
                fill(c, spath([(s_ * .07, 1.74, True), (s_ * .13, 1.88, True), (s_ * .17, 1.72, True)]), "#ffffff", DET * .5)  # nanh
            ln(c, [(-.06, 1.62), (0, 1.66), (.06, 1.62)], DET * .7)
            ln(c, [(-.18, 1.72), (0, 1.76), (.18, 1.72)], DET * .7)
        else:
            fill(c, circle(0, 1.52, .24), trim, DET * 1.05)                                       # hộ tâm kính
            fill(c, circle(0, 1.52, .13), o.get("mirror", lt(trim, .35)), DET * .8)
        fill(c, curve([(-1, BT + .02), (0, BT + .14), (1, BT + .02), (1, BT + .16), (0, BT + .28), (-1, BT + .16)], t=.2), trim, DET)
        for i in range(-3, 4):                                                                    # vạt giáp dưới đai
            x = i * .21
            fill(c, rect(x - .1, 2.2, x + .1, 2.62, .04), main if i % 2 else dk(main, .15), DET * .8)
        fill(c, curve([(-1, 1.96), (0, 2.02), (1, 1.96), (1, 2.24), (0, 2.3), (-1, 2.24)], t=.2), belt, DET)
        fill(c, circle(0, 2.13, .14), trim, DET)                                                  # khoá đai đầu thú
        for s in (-1, 1):
            ln(c, [(s * .05, 2.08), (s * .06, 2.09)], DET * .9, INK, False)
        ln(c, [(-.05, 2.18), (0, 2.2), (.05, 2.18)], DET * .6)
    elif st == "peasant":
        fill(c, rect(-1, 2.6, 1, 3.3), o.get("hem", dk(main, .3)), DET)
        ln(c, [(0, BT + .06), (0, 2.6)], DET * .8, INK, False)
        fill(c, poly([(-.14, BT - .02), (.14, BT - .02), (0, BT + .18)]), skin_of(rc), DET * .8)
        fill(c, curve([(-1, 1.98), (0, 2.03), (1, 1.98), (1, 2.16), (0, 2.21), (-1, 2.16)], t=.2), belt, DET)
        fill(c, spath([(.12, 2.1, True), (.3, 2.5, True), (.18, 2.52, True), (.06, 2.14, True)]), belt, DET * .8)
        if o.get("patch", True):
            fill(c, rect(-.46, 1.5, -.26, 1.68, .02), dk(main, .2), DET * .7)
            fill(c, rect(.3, 2.74, .52, 2.92, .02), lt(main, .15), DET * .7)
    elif st == "dress":
        fill(c, rect(-.2, 1.5, .2, 3.3), sec, DET)                                                # vạt trước
        fill(c, curve([(-1, BT + .0), (0, BT + .1), (1, BT + .0), (1, BT + .14), (0, BT + .24), (-1, BT + .14)], t=.2), trim, DET)
        fill(c, curve([(-1, 1.88), (0, 1.94), (1, 1.88), (1, 2.08), (0, 2.14), (-1, 2.08)], t=.2), belt, DET)
        for s in (-1, 1):                                                                          # nơ
            fill(c, spath([(0, 2.0, True), (s * .3, 1.86, False), (s * .34, 2.12, False)]), belt, DET)
        fill(c, circle(0, 2.0, .07), belt, DET * .8)
        for s in (-1, 1):
            ln(c, [(s * .2, 2.4), (s * .2, 3.3)], DET * .6, dk(main, .4), False)
        fill(c, rect(-1, 2.95, 1, 3.3), trim, DET)
    elif st == "robe_armor":    # áo bào khoác ngoài giáp: giáp lộ ở ngực giữa hai vạt, giáp vai
        arm = o.get("armor", "#c9a243")
        vee = poly([(-.34, BT - .02), (.34, BT - .02), (.16, 1.96), (-.16, 1.96)])
        fill(c, vee, arm, 0)
        clip(c, vee)
        for r in range(8):
            y = 1.12 + r * .11
            for i in range(-3, 4):
                x = i * .13 + (.065 if r % 2 else 0)
                ln(c, [(x - .06, y), (x, y + .07), (x + .06, y)], DET * .45, dk(arm, .5))
        c.restore()
        c.drawPath(vee, pen(DET))
        for sx in (-1, 1):
            fill(c, poly([(sx * .34, BT - .02), (sx * .5, BT - .02), (sx * .3, 1.96), (sx * .16, 1.96)]), sec, DET)   # nẹp vạt
        fill(c, rect(-1, 2.34, 1, 2.9), skirt, DET)
        fill(c, rect(-1, 2.9, 1, 3.3), o.get("hem", sec), DET)
        fill(c, curve([(-1, 1.94), (0, 2.0), (1, 1.94), (1, 2.26), (0, 2.32), (-1, 2.26)], t=.2), belt, DET)
        fill(c, circle(0, 2.12, .13), trim, DET)
    elif st == "monk":
        fill(c, poly([(.4, BT - .1), (.75, BT + .1), (.75, 3.3), (-.75, 3.3), (-.75, 2.6)]), sec, DET)     # cà sa vắt chéo
        ln(c, [(.3, BT + .2), (-.4, 2.3)], DET * .7, dk(sec, .4))
        for i in range(9):                                                                                # tràng hạt
            a = math.pi * (.15 + .7 * i / 8)
            fill(c, circle(math.cos(a) * .42, BT + .02 + math.sin(a) * .42, .05), "#6b3e26", DET * .5)
    elif st == "dragon":        # long bào: cổ tròn, ngực thêu rồng cuộn trong vòng tròn, gấu sóng nước
        fill(c, rect(-1, 2.78, 1, 3.3), sec, DET)
        for i in range(-5, 6):                                                                    # sóng thuỷ ba
            x = i * .2
            ln(c, [(x - .1, 2.98), (x, 2.88), (x + .1, 2.98)], DET * .6, trim)
        fill(c, curve([(-.42, BT - .02), (0, BT + .24), (.42, BT - .02), (.32, BT - .02), (0, BT + .12), (-.32, BT - .02)], t=.3),
             sec, DET)
        fill(c, circle(0, 1.62, .34), sec, DET)
        fill(c, circle(0, 1.62, .27), trim, DET * .7)
        ln(c, [(-.16, 1.5), (.0, 1.44), (.14, 1.54), (.02, 1.66), (-.12, 1.74), (.02, 1.82), (.16, 1.76)], DET * .9, dk(trim, .55))
        fill(c, circle(.14, 1.5, .05), dk(trim, .55), 0)
        fill(c, curve([(-1, 2.02), (0, 2.08), (1, 2.02), (1, 2.26), (0, 2.32), (-1, 2.26)], t=.2), belt, DET)
        for x in (-.5, -.2, .2, .5):
            fill(c, rect(x - .08, 2.08 + abs(x) * -.02, x + .08, 2.24 + abs(x) * -.02, .02), o.get("jade", "#e8f0e0"), DET * .6)
    elif st == "court":         # quan phục cổ tròn + bổ tử vuông thêu chim / thú + đai ngọc
        fill(c, rect(-1, 2.9, 1, 3.3), o.get("hem", dk(main, .2)), DET)
        fill(c, curve([(-.42, BT - .02), (0, BT + .24), (.42, BT - .02), (.32, BT - .02), (0, BT + .12), (-.32, BT - .02)], t=.3),
             sec, DET)
        fill(c, rect(-.38, 1.4, .38, 2.0, .03), trim, DET)
        fill(c, rect(-.3, 1.48, .3, 1.92, .02), sec, DET * .6)
        fill(c, oval(-.02, 1.72, .12, .08), "#f4f1ea", DET * .5)                                   # chim hạc
        ln(c, [(.08, 1.68), (.18, 1.58), (.2, 1.54)], DET * .5, "#f4f1ea")
        ln(c, [(-.12, 1.7), (-.2, 1.62)], DET * .5, "#f4f1ea")
        fill(c, curve([(-1, 2.12), (0, 2.22), (1, 2.12), (1, 2.3), (0, 2.4), (-1, 2.3)], t=.2), belt, DET)
        for x in (-.55, -.25, .25, .55):
            fill(c, rect(x - .07, 2.2, x + .07, 2.34, .02), o.get("jade", "#e8f0e0"), DET * .5)
    elif st == "taoist":        # đạo bào: nẹp to chạy suốt vạt trước, thái cực trên ngực, dây thắt buông
        fill(c, rect(-.2, BT, .2, 3.3), sec, DET)
        ln(c, [(0, BT + .1), (0, 3.3)], DET * .6, dk(sec, .4), False)
        fill(c, rect(-1, 2.95, 1, 3.3), sec, DET)
        cx_, cy_ = -.52, 1.58
        fill(c, circle(cx_, cy_, .18), "#f4f1ea", DET * .7)
        half = skia.Path()
        half.addArc(skia.Rect(*U(cx_ - .18, cy_ - .18), *U(cx_ + .18, cy_ + .18)), 90, 180)
        half.close()
        yy = op(op(half, circle(cx_, cy_ + .09, .09), UNION), circle(cx_, cy_ - .09, .09), DIFF)
        c.drawPath(yy, paint(INK))
        c.drawPath(circle(cx_, cy_ - .09, .03), paint(INK))
        c.drawPath(circle(cx_, cy_ + .09, .03), paint("#f4f1ea"))
        c.drawPath(circle(cx_, cy_, .18), pen(DET * .7))
        fill(c, curve([(-1, 2.0), (0, 2.04), (1, 2.0), (1, 2.14), (0, 2.18), (-1, 2.14)], t=.2), belt, DET * .9)
        for s in (-1, 1):
            ln(c, [(.3, 2.12), (.3 + s * .08, 2.5), (.32 + s * .1, 2.8)], DET * .9, belt)
    elif st == "fur":           # áo da cổ lông (phương Bắc, thợ săn, rợ)
        fur = o.get("fur", sec)
        ln(c, [(.18, BT + .2), (.18, 3.3)], DET * .9, INK, False)
        for y in (1.45, 1.75):
            fill(c, rect(.1, y, .3, y + .07, .02), trim, DET * .6)
        pts = []
        for i in range(9):
            pts.append((-1 + i * .25, 2.95 - .07 * (i % 2), False))
        fill(c, spath([(-1.1, 3.4, True)] + pts + [(1.1, 3.4, True)]), fur, DET)
        fill(c, curve([(-1, 2.0), (0, 2.06), (1, 2.0), (1, 2.18), (0, 2.24), (-1, 2.18)], t=.2), belt, DET)
        fill(c, circle(0, 2.12, .11), trim, DET * .8)
    elif st == "ruqun":         # áo nhu quần: áo ngắn cổ chéo, đai cao, váy dài xếp ly, dải lụa buông
        fill(c, rect(-1, 1.74, 1, 3.3), skirt, DET)
        for x in (-.6, -.3, 0, .3, .6):
            ln(c, [(x, 1.9), (x * 1.08, 3.3)], DET * .5, dk(skirt, .35), False)
        fill(c, poly([(.06, BT - .02), (.24, BT - .02), (-.44, 1.68), (-.62, 1.68)]), trim, DET)
        fill(c, poly([(-.24, BT - .02), (-.08, BT - .02), (.04, 1.2), (-.06, 1.28)]), trim, DET)
        fill(c, curve([(-1, 1.6), (0, 1.66), (1, 1.6), (1, 1.8), (0, 1.86), (-1, 1.8)], t=.2), belt, DET)
        for s in (-1, 1):
            rb, _, _ = ribbon([(s * .1, 1.8), (s * .16, 2.3), (s * .12, 2.9)], .12, .1)
            fill(c, rb, belt, DET * .8)
        fill(c, circle(0, 1.74, .07), o.get("jade", "#7fc8a8"), DET * .6)
    elif st == "tu_than":       # áo tứ thân: yếm đỏ, hai vạt mở, thắt lưng buông đầu trước bụng
        fill(c, poly([(-.32, BT - .02), (.32, BT - .02), (.12, 2.0), (-.12, 2.0)]), sec, DET)          # yếm
        fill(c, rect(-1, 2.62, 1, 3.3), o.get("hem", dk(main, .35)), DET)                                # váy
        for s in (-1, 1):
            ln(c, [(s * .32, BT), (s * .12, 2.0)], DET, INK, False)
        fill(c, curve([(-1, 1.96), (0, 2.02), (1, 1.96), (1, 2.14), (0, 2.2), (-1, 2.14)], t=.2), belt, DET)
        for dx in (-.08, .1):
            fill(c, spath([(dx - .07, 2.12, True), (dx - .1, 2.6, False), (dx, 2.72, True), (dx + .1, 2.6, False), (dx + .07, 2.12, True)]),
                 belt, DET * .8)
    elif st == "plate":         # minh quang giáp: hai tấm hộ tâm tròn, giáp lá ngang
        fill(c, rect(-1, 2.34, 1, 3.3), o.get("hem", sec), DET)
        for r in range(4):
            y = 1.78 + r * .1
            ln(c, [(-1, y), (0, y + .04), (1, y)], DET * .5, dk(main, .45))
        fill(c, poly([(-.08, BT), (.08, BT), (.06, 1.76), (-.06, 1.76)]), trim, DET * .8)
        for s in (-1, 1):
            fill(c, circle(s * .34, 1.48, .25), trim, DET * 1.05)
            fill(c, circle(s * .34, 1.48, .16), o.get("mirror", lt(trim, .4)), DET * .7)
        fill(c, curve([(-1, BT + .02), (0, BT + .14), (1, BT + .02), (1, BT + .16), (0, BT + .28), (-1, BT + .16)], t=.2), trim, DET)
        for i in range(-3, 4):
            x = i * .21
            fill(c, rect(x - .1, 2.2, x + .1, 2.66, .04), main if i % 2 else dk(main, .15), DET * .8)
        fill(c, curve([(-1, 1.98), (0, 2.04), (1, 1.98), (1, 2.24), (0, 2.3), (-1, 2.24)], t=.2), belt, DET)
        fill(c, circle(0, 2.14, .13), trim, DET)
    c.restore()
    if st == "fur":             # cổ lông xù trùm vai
        fur = o.get("fur", sec)
        pts = [(-.74, BT + .05, True)]
        for i in range(11):
            a = math.pi * (1 - i / 10)
            r_ = .78 if i % 2 else .66
            pts.append((math.cos(a) * r_, BT + .12 + math.sin(a) * r_ * .5, True))
        pts += [(.74, BT + .05, True), (.3, BT - .08, False), (-.3, BT - .08, False)]
        fill(c, spath(pts), fur, OUT * .85)
    c.drawPath(b, pen(OUT))
    if st in ("armor", "robe_armor", "plate") and o.get("pauldrons"):                                                     # giáp vai
        pc = o.get("pauldron_color", trim)
        for s in (-1, 1):
            pd = spath([(s * .3, BT - .02, True), (s * .62, BT - .06, False), (s * .86, BT + .16, False), (s * .84, BT + .44, True),
                        (s * .6, BT + .36, False), (s * .38, BT + .24, False)])
            fill(c, pd, pc, OUT * .85)
            for k in (.14, .26):
                ln(c, [(s * .44, BT + k + .02), (s * .64, BT + k), (s * .8, BT + k + .14)], DET * .6, dk(pc, .45))
    if "fan" in rc.get("extras", []):           # quạt lông vũ (Gia Cát Lượng), cầm trước ngực
        fx, fy = .42, 1.72
        fill(c, rect(fx - .05, fy, fx + .05, fy + .62, .03), "#6b4a2e", DET * .9)
        fan = spath([(fx - .1, fy + .02, True), (fx - .46, fy - .3, False), (fx - .44, fy - .72, False), (fx, fy - .9, False),
                     (fx + .44, fy - .72, False), (fx + .46, fy - .3, False), (fx + .1, fy + .02, True)])
        fill(c, fan, "#f6f3ea", OUT * .8)
        clip(c, fan)
        for a in (-50, -25, 0, 25, 50):
            r_ = math.radians(a)
            ln(c, [(fx, fy), (fx + math.sin(r_) * .8, fy - math.cos(r_) * .8)], DET * .5, "#b9b2a2", False)
        c.restore()
        c.drawPath(fan, pen(OUT * .8))
        fill(c, rect(fx - .12, fy - .04, fx + .12, fy + .06, .03), "#3a3a48", DET * .8)
    if "sword" in rc.get("extras", []):         # chuôi kiếm bên hông
        fill(c, rect(-.86, 1.62, -.74, 2.12, .03), "#4a3728", DET)
        fill(c, rect(-.94, 2.1, -.66, 2.18, .03), rc.get("outfit", {}).get("trim", "#f2c14e"), DET)
        fill(c, poly([(-.85, 2.18), (-.75, 2.18), (-.78, 2.9), (-.82, 2.9)]), "#6c6f7c", DET)


def skin_of(rc):
    return SKINS.get(rc.get("skin", "sang"), rc.get("skin", "#fde9e2"))


def draw_back(c, rc, moving, only=None):
    """Đồ phía sau thân. moving=False: áo choàng, cờ, giáo, kích (đứng yên, lớp thân);
    moving=True: thứ gắn vào đầu (dải lụa vương miện) -> lớp sau, xoay theo khi gật."""
    ex = rc.get("extras", [])
    o = rc.get("outfit", {})
    if moving:
        if "tassels" in ex:
            for top, bot in (((-.62, -.6), (-1.0, 1.95)), ((.66, -.6), (.84, 2.0))):
                ln(c, [top, bot], .12 * R, INK, False)
                ln(c, [top, bot], .07 * R, o.get("trim", "#f2c14e"), False)
        return
    if "cape" in ex and only in (None, "cape"):
        cp = rc.get("cape", "#b8323a")
        cape = spath([(-.62, BT + .05, True), (-.9, 2.0, False), (-1.04, 3.02, True), (-.6, 2.95, False), (.6, 2.95, False),
                      (1.04, 3.02, True), (.9, 2.0, False), (.62, BT + .05, True)])
        fill(c, cape, cp, OUT * .9)
        for s in (-1, 1):
            ln(c, [(s * .82, 2.0), (s * .92, 2.9)], DET * .7, dk(cp, .45))
    if only == "cape":
        return
    if "flag" in ex:
        fl = rc.get("flag", {"color": "#c8323a", "border": "#f2c14e"})
        ln(c, [(.62, -1.9), (.62, 2.4)], .1 * R, INK, False)
        ln(c, [(.62, -1.9), (.62, 2.4)], .055 * R, "#7a5634", False)
        f = spath([(.62, -1.85, True), (1.55, -1.75, True), (1.32, -1.4, False), (1.55, -1.05, True), (.62, -.95, True)])
        fill(c, f, fl["color"], OUT * .85)
        clip(c, f)
        c.drawPath(f, pen(.14 * R, fl.get("border", "#f2c14e")))
        c.restore()
        c.drawPath(f, pen(OUT * .85))
        if fl.get("mark"):
            fill(c, circle(1.0, -1.4, .17), fl.get("border", "#f2c14e"), DET * .8)
    if "spear" in ex:
        x = -.92
        ln(c, [(x, -2.0), (x, 3.0)], .1 * R, INK, False)
        ln(c, [(x, -2.0), (x, 3.0)], .055 * R, "#7a5634", False)
        fill(c, spath([(x, -2.55, True), (x - .1, -2.2, False), (x - .07, -1.98, True), (x + .07, -1.98, True), (x + .1, -2.2, False)]),
             "#c9ccd6", DET)
        fill(c, spath([(x - .1, -1.98, True), (x - .2, -1.7, True), (x, -1.82, False), (x + .2, -1.7, True), (x + .1, -1.98, True)]),
             "#c8323a", DET * .8)
    if "guandao" in ex:                                       # thanh long yển nguyệt đao
        x = 1.22
        ln(c, [(x, -2.0), (x, 3.0)], .11 * R, INK, False)
        ln(c, [(x, -2.0), (x, 3.0)], .06 * R, rc.get("pole", "#2f5a3a"), False)
        blade = spath([(x - .07, -1.94, True), (x - .12, -2.45, False), (x - .04, -2.9, False), (x + .14, -3.18, True),
                       (x + .44, -2.86, False), (x + .6, -2.4, False), (x + .54, -2.02, True), (x + .38, -2.14, False),
                       (x + .36, -1.94, True), (x + .1, -1.94, True)])
        fill(c, blade, "#d6d9e2", DET)
        ln(c, [(x - .02, -2.02), (x - .04, -2.5), (x + .12, -2.98)], DET * .55, "#9aa0ad")
        fill(c, circle(x + .14, -2.2, .06), o.get("guard", "#3f8a5a"), DET * .6)
        fill(c, spath([(x - .18, -1.98, True), (x - .12, -1.76, False), (x, -1.66, True), (x + .12, -1.76, False), (x + .18, -1.98, True),
                       (x, -1.9, False)]), o.get("guard", "#3f8a5a"), DET)      # khâu rồng xanh
        fill(c, spath([(x - .08, -1.66, True), (x - .22, -1.3, True), (x, -1.44, False), (x + .22, -1.3, True), (x + .08, -1.66, True)]),
             "#c8323a", DET * .8)
    if "snake_spear" in ex:                                   # trượng bát xà mâu
        x = 1.2
        ln(c, [(x, -2.1), (x, 3.0)], .1 * R, INK, False)
        ln(c, [(x, -2.1), (x, 3.0)], .055 * R, "#3a2a22", False)
        pts = [(x - .1, -2.1, True)]
        for i in range(1, 6):
            pts.append((x - .1 + (.14 if i % 2 else -.14), -2.1 - i * .17, False))
        pts += [(x, -3.15, True)]
        for i in range(5, 0, -1):
            pts.append((x + .1 + (.14 if i % 2 else -.14), -2.1 - i * .17, False))
        pts += [(x + .1, -2.1, True)]
        fill(c, spath(pts), "#d6d9e2", DET)
        fill(c, spath([(x - .1, -2.12, True), (x - .22, -1.78, True), (x, -1.9, False), (x + .22, -1.78, True), (x + .1, -2.12, True)]),
             "#c8323a", DET * .8)
    if "halberd" in ex:                                       # phương thiên họa kích
        x = 1.22
        ln(c, [(x, -2.3), (x, 3.0)], .11 * R, INK, False)
        ln(c, [(x, -2.3), (x, 3.0)], .06 * R, rc.get("pole", "#8a2a2a"), False)
        fill(c, spath([(x, -3.05, True), (x - .1, -2.7, False), (x - .07, -2.36, True), (x + .07, -2.36, True), (x + .1, -2.7, False)]),
             "#d6d9e2", DET)                                    # mũi giáo
        for s in (-1, 1):                                       # hai lưỡi trăng khuyết
            fill(c, spath([(x + s * .06, -2.52, True), (x + s * .3, -2.76, False), (x + s * .5, -2.62, True),
                           (x + s * .42, -2.46, False), (x + s * .46, -2.28, True), (x + s * .28, -2.36, False),
                           (x + s * .06, -2.3, True)]), "#d6d9e2", DET)
        fill(c, rect(x - .12, -2.36, x + .12, -2.24, .03), o.get("trim", "#f2c14e"), DET * .8)
        fill(c, spath([(x - .1, -2.24, True), (x - .24, -1.9, True), (x, -2.02, False), (x + .24, -1.9, True), (x + .1, -2.24, True)]),
             "#c8323a", DET * .8)                               # tua đỏ




def skin_color(rc):
    return skin_of(rc)


# ================================================================== XUẤT PUPPET (định dạng render.rig)
# Toạ độ "px mẫu" (R = 120, tâm đầu (HX, HY)) -> đơn vị puppet: đỉnh đầu (trần) .. đáy thân = HEIGHT, đáy thân ở ROOT.
HEIGHT = 1000.0
ROOT = (300.0, 1000.0)
G = HEIGHT / ((BB + 1.0) * R)            # đơn vị puppet / px mẫu
IMAGE_SCALE = 1.0                         # điểm ảnh / đơn vị puppet
SRC = (-170.0, -140.0, 730.0, 905.0)     # vùng vẽ (px mẫu) đủ chứa mũ lông trĩ, đao, cờ


def to_rig(px, py):
    return (ROOT[0] + (px - HX) * G, ROOT[1] + (py - (HY + BB * R)) * G)


def ur(x, y):
    """Điểm đơn vị R -> toạ độ puppet."""
    return to_rig(*U(x, y))


EXPRESSIONS = {
    "neutral": {"eyes": "open", "brows": "neutral", "fx": []},
    "happy": {"eyes": "happy", "brows": "neutral", "fx": ["flush"]},
    "sad": {"eyes": "droop", "brows": "sad", "fx": []},
    "angry": {"eyes": "angry", "brows": "angry", "fx": ["vein"]},
    "scared": {"eyes": "wide", "brows": "sad", "fx": ["sweat"]},
    "evil": {"eyes": "half", "brows": "evil", "fx": []},
    "surprised": {"eyes": "big", "brows": "surprised", "fx": []},
    "nervous": {"eyes": "open", "brows": "worried_asym", "fx": ["sweat"]},
    "shocked": {"eyes": "shock", "brows": "surprised", "fx": ["sweat"]},
    "crying": {"eyes": "teary", "brows": "sad", "fx": ["tears"]},
    "tired": {"eyes": "half", "brows": "low", "fx": []},
    "smirk": {"eyes": "half", "brows": "smirk", "fx": []},
    "laughing": {"eyes": "happy", "brows": "surprised", "fx": ["flush"]},
    "pained": {"eyes": "wince", "brows": "sad", "fx": ["sweat"]},
    "shout_angry": {"eyes": "angry", "brows": "angry", "fx": ["vein", "flush"]},
    "wailing": {"eyes": "wince", "brows": "sad", "fx": ["tears"]},
}
ACTION_NAMES = ["idle", "talk", "walk", "run", "point", "nod", "shake_head", "bow", "salute", "kneel", "kneel_report",
                "kowtow", "raise_arm", "sword_strike", "hold_weapon", "think", "angry", "scared", "sit", "cry", "lie",
                "sleep", "lie_wounded", "dead"]


def _layer(fn, brush=True):
    """Vẽ fn(canvas) vào vùng SRC ở độ phân giải puppet; trả về (ảnh đã cắt sát, góc trên-trái theo px mẫu) hoặc None."""
    k = G * IMAGE_SCALE
    x0, y0, x1, y1 = SRC
    w, h = int(math.ceil((x1 - x0) * k)), int(math.ceil((y1 - y0) * k))
    s = skia.Surface(w, h)
    c = s.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    c.scale(k, k)
    c.translate(-x0, -y0)
    fn(Brush(c, brush))
    img = s.makeImageSnapshot()
    a = img.toarray(colorType=skia.kRGBA_8888_ColorType)
    ys, xs = (a[:, :, 3] > 3).nonzero()
    if len(xs) == 0:
        return None
    l, t = max(int(xs.min()) - 2, 0), max(int(ys.min()) - 2, 0)
    r, b = min(int(xs.max()) + 3, w), min(int(ys.max()) + 3, h)
    crop = skia.Image.fromarray(a[t:b, l:r].copy(), colorType=skia.kRGBA_8888_ColorType)
    return crop, (x0 + l / k, y0 + t / k)


def render_layers(rc, brush=True):
    """Công thức -> {tên: (ảnh, góc px mẫu)}; mắt / mày / fx có một ảnh mỗi trạng thái ("eyes:open", "fx:sweat"...)."""
    out = {}

    def put(name, fn):
        r = _layer(fn, brush)
        if r is not None:
            out[name] = r

    def back(c):
        draw_back(c, rc, moving=True)
        _head_base(_Null(), rc, c)          # chỉ lấy phần tóc dài sau lưng

    put("back", back)
    put("cape", lambda c: draw_back(c, rc, moving=False, only="cape"))
    put("weapons", lambda c: draw_back(c, rc, moving=False, only="weapons"))
    put("body", lambda c: draw_body(c, rc))
    put("head", lambda c: _head_base(c, rc, _Null()))
    for st in EYE_STATES:
        put("eyes:" + st, lambda c, st=st: draw_eyes(c, rc, st))
    for st in BROW_STATES:
        put("brows:" + st, lambda c, st=st: draw_brows(c, rc, st))
    put("head_over", lambda c: _head_over(c, rc))
    for fx in FX:
        put("fx:" + fx, lambda c, fx=fx: draw_fx(c, rc, fx))
    return out


class _Null:
    """Canvas rỗng: nuốt mọi lệnh vẽ (để chạy riêng một nửa của hàm vẽ hai lớp)."""

    def __getattr__(self, k):
        return lambda *a, **kw: None


Z = {"back": -30, "cape": -20, "weapons": -10, "body": 0, "head": 10, "eyes": 11, "brows": 12, "head_over": 13, "fx": 14}
BONE = {"back": "head", "cape": "torso", "weapons": "hip", "body": "torso", "head": "head", "eyes": "head", "brows": "head",
        "head_over": "head", "fx": "head"}


def bones():
    nx, ny = ur(*NECK)
    hip = ur(0, BB - .08)
    tor = ur(.55, BB - .05)        # mép trước đáy thân: cúi thì đổ về trước, không lún xuống sàn
    return {
        "root": {"parent": None, "pivot": list(ROOT)},
        "hip": {"parent": "root", "pivot": [round(v, 2) for v in hip]},
        "torso": {"parent": "hip", "pivot": [round(v, 2) for v in tor]},
        "neck": {"parent": "torso", "pivot": [round(nx, 2), round(ny, 2)]},
        "head": {"parent": "neck", "pivot": [round(nx, 2), round(ny, 2)]},
        "hand_l": {"parent": "torso", "pivot": [round(v, 2) for v in ur(-.8, 2.05)]},
        "hand_r": {"parent": "torso", "pivot": [round(v, 2) for v in ur(.8, 2.05)]},
    }


def normalize(rc):
    """Công thức chuẩn cho puppet: mặt nghiêng về bên phải (compositor lật ảnh khi nhân vật nhìn trái)."""
    rc = copy.deepcopy(rc)
    rc["look"] = abs(float(rc.get("look", .15) or 0.0))
    o = rc.setdefault("outfit", {})
    if o.get("style") not in OUTFIT_SIZE:
        o["style"] = "robe"
    return rc


def make_character(cid, recipe, out_root, profile=None, provenance=None, brush=True):
    """Công thức -> thư mục puppet `out_root/cid` (character.json, parts/*.png, preview.png). Trả về thư mục."""
    rc = normalize(recipe)
    d = Path(out_root) / cid
    pd = d / "parts"
    if pd.exists():
        for f in pd.glob("*.png"):
            f.unlink()
    pd.mkdir(parents=True, exist_ok=True)
    layers = render_layers(rc, brush)
    parts = []
    slots = {}
    for name, (img, (px, py)) in layers.items():
        kind, _, state = name.partition(":")
        fn = f"parts/{kind}_{state}.png" if state else f"parts/{name}.png"
        img.save(str(d / fn))
        off = [round(v, 3) for v in to_rig(px, py)]
        if state:
            slot = kind if kind != "fx" else f"fx_{state}"
            key = state if kind != "fx" else "on"
            e = slots.setdefault(slot, {"name": slot, "bone": BONE[kind], "slot": slot, "images": {}, "offsets": {},
                                        "z": Z[kind]})
            e["images"][key] = fn
            e["offsets"][key] = off
        else:
            parts.append({"name": name, "bone": BONE[name], "image": fn, "offset": off, "z": Z[name]})
    # rig chỉ có 1 offset mỗi bộ phận -> ảnh các trạng thái của một slot phải cùng khung: dán lại vào khung chung
    for slot, e in slots.items():
        offs = e.pop("offsets")
        imgs = {k: skia.Image.open(str(d / v)) for k, v in e["images"].items()}
        l = min(o[0] for o in offs.values())
        t = min(o[1] for o in offs.values())
        r = max(offs[k][0] + imgs[k].width() / IMAGE_SCALE for k in imgs)
        b = max(offs[k][1] + imgs[k].height() / IMAGE_SCALE for k in imgs)
        W_, H_ = int(math.ceil((r - l) * IMAGE_SCALE)), int(math.ceil((b - t) * IMAGE_SCALE))
        for k, im in imgs.items():
            s = skia.Surface(W_, H_)
            c = s.getCanvas()
            c.clear(skia.ColorTRANSPARENT)
            c.drawImage(im, round((offs[k][0] - l) * IMAGE_SCALE), round((offs[k][1] - t) * IMAGE_SCALE))
            s.makeImageSnapshot().save(str(d / e["images"][k]))
        e["offset"] = [round(l, 3), round(t, 3)]
        if slot.startswith("fx_"):
            e["default"] = "off"
        parts.append(e)
    parts.sort(key=lambda p: p["z"])
    # khung đầu: bề ngang đầu, đỉnh = đỉnh mũ / tóc (tối đa 2R trên tâm đầu), đáy = cằm
    top = -1.0
    if "head_over" in layers:
        img, (px, py) = layers["head_over"]
        top = max(min((py - HY) / R, -1.0), -2.0)
    hl, ht = ur(-1.05, top)
    hr, hb = ur(1.05, 1.0)
    bn = bones()
    hand = bn["hand_r"]["pivot"]
    prof = dict(profile or {})
    prof.setdefault("label", rc.get("name", cid))
    prof.update({"style": "chibi", "coverage": "full_body", "actions": ACTION_NAMES, "lipsync": False,
                 "views": ["front"], "expressions": list(EXPRESSIONS)[:12], "extra_expressions": list(EXPRESSIONS)[12:],
                 "outfit": rc["outfit"]["style"], "hair_style": rc.get("hair", {}).get("style", "slick")})
    data = {
        "id": cid, "height_px": HEIGHT, "image_scale": IMAGE_SCALE, "canvas": [600, int(HEIGHT)],
        "head_box": [round(hl, 1), round(ht, 1), round(hr, 1), round(hb, 1)],
        "bones": bn, "parts": parts, "expressions": EXPRESSIONS, "views": ["front"],
        "hand_prop_anchor": {"bone": "hand_r", "point": [hand[0], round(hand[1] + 20, 2)]},
        "generator": {"kind": "chibi", "version": 1},
        "provenance": provenance or {"kind": "procedural", "generator": "sutoon.render.chibi"},
        "profile": prof, "recipe": rc,
    }
    (d / "character.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    preview(layers, d / "preview.png")
    return d


def compose(layers, scale=.5, pad=8):
    """Ghép các lớp ở trạng thái mặc định thành 1 ảnh (xem trước). Trả về (ảnh, góc px mẫu, tỉ lệ px mẫu -> ảnh)."""
    names = ["back", "cape", "weapons", "body", "head", "eyes:open", "brows:neutral", "head_over"]
    got = [layers[n] for n in names if n in layers]
    k0 = G * IMAGE_SCALE
    l = min(o[0] for _, o in got)
    t = min(o[1] for _, o in got)
    r = max(o[0] + im.width() / k0 for im, o in got)
    b = max(o[1] + im.height() / k0 for im, o in got)
    k = k0 * scale
    s = skia.Surface(int((r - l) * k) + 2 * pad, int((b - t) * k) + 2 * pad)
    c = s.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    for im, (px, py) in got:
        c.drawImageRect(im, skia.Rect.MakeXYWH(pad + (px - l) * k, pad + (py - t) * k, im.width() * scale, im.height() * scale),
                        skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
    return s.makeImageSnapshot(), (l - pad / k, t - pad / k), k


def preview(layers, path, scale=.5):
    img, _, _ = compose(layers, scale)
    img.save(str(path))
    return path


def render_preview(recipe, path, scale=.5, brush=True):
    return preview(render_layers(normalize(recipe), brush), path, scale)


def sheet(recipes, path, cols=4, cell=(360, 560), brush=True):
    """Bảng xem nhiều công thức (đáy thân thẳng hàng)."""
    cw, ch = cell
    rows = (len(recipes) + cols - 1) // cols
    s = skia.Surface(cw * cols, ch * rows)
    c = s.getCanvas()
    c.clear(skia.Color(0xF1, 0xEA, 0xDC))
    font = skia.Font(skia.Typeface("Segoe UI"), 20)
    for i, rc in enumerate(recipes):
        x0, y0 = (i % cols) * cw, (i // cols) * ch
        img, (ox, oy), k = compose(render_layers(normalize(rc), brush), .42)
        bx, by = U(0, BB)
        c.drawImage(img, x0 + cw / 2 - (bx - ox) * k, y0 + ch - 44 - (by - oy) * k)
        name = rc.get("name", rc.get("id", ""))
        tw = font.measureText(name)
        c.drawString(name, x0 + (cw - tw) / 2, y0 + ch - 14, font, paint(INK))
    s.makeImageSnapshot().save(str(path))
    return path


# ================================================================== TỪ VỰNG (cho AI viết công thức) + NGẪU NHIÊN
VOCAB = {
    "skin": list(SKINS) + ["#rrggbb"],
    "eyes": ["dash", "serif", "fierce", "closed", "round", "soft", "phoenix", "glare", "old"],
    "brows": ["none", "thin", "fierce", "sad", "thick", "silkworm", "wild", "white"],
    "mouth": ["none", "line", "smile", "shout"],
    "beard": ["none", "mustache", "goatee", "mustache_goatee", "long", "full", "flowing", "thin3", "tiger", "stubble",
              "sideburns", "fork", "walrus", "curled", "braided", "trimmed"],
    "hair.style": ["slick", "fringe", "topknot", "long_slick", "long_fringe", "bun_f", "bald", "wild", "ponytail", "half_up",
                   "long_center", "twin_buns", "high_bun", "braids", "tuft", "khitan", "side_swept", "bob", "curly", "long_wild",
                   "low_tail", "side_bun", "ribbon_bun", "loops", "coiled", "balding", "spiky", "crop", "side_locks",
                   "messy_bun", "high_forehead", "side_braid", "long_waves", "buzz", "undercut", "quiff", "side_part",
                   "pixie", "lob", "hime"],
    "hat.style": ["none", "crown", "official", "helmet", "general", "headband", "conical", "turban", "mongol", "pheasant",
                  "scarf", "luan", "phoenix", "guan", "lotus", "futou", "scholar", "wide_hat", "veil_hat", "feathers",
                  "winged_helmet", "kerchief", "mian", "hood"],
    "adorn": list(ADORN),
    "outfit.style": list(OUTFIT_SIZE),
    "outfit.chest": ["mirror", "beast"],
    "extras": ["cape", "flag", "spear", "sword", "guandao", "snake_spear", "halberd", "fan", "tassels"],
}
HAIR_COLORS = ["#2f2a30", "#3b3440", "#4d6c88", "#5a3e2e", "#7a5a44", "#d9d6cf", "#8e8a86"]
CLOTH = ["#2c2c40", "#2f4a3a", "#7c2433", "#a8303c", "#c25a35", "#3a5a8c", "#5a3f6e", "#8a6a3a", "#e0d3b8", "#3f6f6a", "#b9893a"]
TRIMS = ["#f2c14e", "#e8b33a", "#d9d6cf", "#c25a35", "#7fb0c8"]


def random_recipe(rng):
    female = rng.random() < .3
    outfit = rng.choice(["armor", "robe", "robe", "peasant"] + (["dress", "ruqun", "tu_than"] if female else
                                                                ["monk", "plate", "court", "taoist", "fur"]))
    hair = rng.choice(["bun_f", "long_fringe", "long_slick", "long_center", "high_bun", "braids", "twin_buns", "bob", "loops",
                       "coiled", "side_bun", "low_tail", "side_braid", "long_waves"] if female else
                      ["slick", "fringe", "topknot", "long_slick", "bald", "wild", "ponytail", "half_up", "side_swept", "curly",
                       "long_wild", "low_tail", "ribbon_bun", "balding", "spiky", "crop", "side_locks", "messy_bun",
                       "high_forehead"])
    if outfit == "monk":
        hair = "bald"
    hat = rng.choice({"armor": ["helmet", "general", "headband", "winged_helmet", "none"], "plate": ["helmet", "winged_helmet", "guan"],
                      "robe": ["official", "turban", "crown", "guan", "scholar", "futou", "wide_hat", "none"],
                      "court": ["official", "futou"], "taoist": ["lotus", "luan", "none"], "fur": ["mongol", "none"],
                      "peasant": ["conical", "headband", "wide_hat", "none"], "dress": ["phoenix", "none", "veil_hat"],
                      "ruqun": ["none", "phoenix"], "tu_than": ["kerchief", "none"], "monk": ["none"]}[outfit])
    if outfit not in ("plate",) and rng.random() < .5:      # đa số để đầu trần: lộ kiểu tóc đặc trưng
        hat = "none"
    main, sec = rng.sample(CLOTH, 2)
    rc = {
        "name": f"ngẫu nhiên {rng.randint(100, 999)}",
        "skin": rng.choice(list(SKINS)[:4]),
        "look": rng.choice([0, .2, .35]),
        "eyes": rng.choice(["soft", "dash", "round"] if female else VOCAB["eyes"][:7]),
        "brows": "thin" if female else rng.choice(["none", "thin", "fierce", "sad", "thick"]),
        "beard": "none" if female else rng.choice(["none", "mustache", "goatee", "mustache_goatee", "long", "full", "stubble",
                                                   "sideburns", "fork", "walrus", "curled", "braided"]),
        "blush": female,
        "hair": {"style": hair, "color": rng.choice(HAIR_COLORS), "part": rng.choice([-.25, .18, .3])},
        "hat": {"style": hat, "color": rng.choice(["#22222c", "#3a3a48", "#6c6f7c", "#c9a55a", "#7c2433"]), "trim": rng.choice(TRIMS)},
        "outfit": {"style": outfit, "main": main, "second": sec, "trim": rng.choice(TRIMS)},
        "extras": rng.sample(["cape", "flag", "spear", "sword"], rng.randint(0, 2)) if outfit == "armor" else [],
        "cape": rng.choice(["#b8323a", "#2c2c40", "#3a5a8c"]),
    }
    if hat == "conical":
        rc["hat"]["color"] = "#e6cf98"
    if hat == "mongol":
        rc["hat"]["fur"] = "#8a6a4a"
    return rc


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "sheet"
    out = Path(argv[2]) if len(argv) > 2 else Path("chibi_sheet.png")
    if cmd == "sheet":
        from ..gen import chibi_cast
        print(sheet([dict(r, name=r.get("name") or m.get("label", cid)) for cid, r, m in chibi_cast.entries()], out))
    elif cmd == "random":
        n = int(argv[3]) if len(argv) > 3 else 8
        rng = random.Random(int(argv[4]) if len(argv) > 4 else 1)
        print(sheet([random_recipe(rng) for _ in range(n)], out))


if __name__ == "__main__":
    main(sys.argv)
