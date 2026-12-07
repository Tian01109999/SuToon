"""Bối cảnh lịch sử vẽ bằng code (flat 2D vector, gradient mềm, không viền, không chữ) — 3840x2160.

Mỗi cảnh: hàm scene_<id>(tod) -> Scene(far, mid, slots, lights). Biến thể thời gian ghi ra `<id>` (biến thể đầu)
và `<id>__<tod>`. Slot = chân nhân vật (px) + scale (1.0 = người cao ~744 px trên nền 2160).
"""
from __future__ import annotations

import json
import logging
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

import skia

from ..render.skutil import capsule, circle, color, fill, mix, oval, poly, rrect, save_png, shade, smooth, stroke

log = logging.getLogger("sutoon.gen")
W, H = 3840, 2160
REF_CHAR_PX = 744.0
PERSON_M = 1.65


# =================================================================== công cụ vẽ
def R(l, t, r, b) -> skia.Rect:
    return skia.Rect.MakeLTRB(l, t, r, b)


def surface() -> skia.Surface:
    s = skia.Surface(W, H)
    s.getCanvas().clear(skia.ColorTRANSPARENT)
    return s


def lin(p0, p1, cols, pos=None, a=1.0) -> skia.Paint:
    return skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(*p0), skia.Point(*p1)], [color(c, a) for c in cols], pos))


def vgrad(c, l, t, r, b, cols, pos=None, a=1.0) -> None:
    c.drawRect(R(l, t, r, b), lin((0, t), (0, b), cols, pos, a))


def glow(c, x, y, r, col, a=0.6) -> None:
    p = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        skia.Point(x, y), max(1.0, r), [color(col, a), color(col, a * 0.35), color(col, 0)], [0, 0.35, 1]))
    p.setBlendMode(skia.BlendMode.kScreen)
    c.drawCircle(x, y, r, p)


def soft(col, a, sigma) -> skia.Paint:
    p = fill(col, a)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, sigma))
    return p


def tint(s: skia.Surface, col: str, a: float) -> None:
    img = s.makeImageSnapshot()
    c = s.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    p = skia.Paint(ColorFilter=skia.ColorFilters.Blend(color(mix("#ffffff", col, a)), skia.BlendMode.kModulate))
    c.drawImage(img, 0, 0, skia.SamplingOptions(), p)


def sky(c, tod: str, bottom: float, seed: int = 3) -> None:
    rng = random.Random(seed)
    if tod == "night":
        vgrad(c, 0, 0, W, bottom, ["#0b1022", "#1d2742"])
        for _ in range(240):
            x, y = rng.uniform(0, W), rng.uniform(0, bottom * 0.75)
            c.drawCircle(x, y, rng.uniform(1.5, 4.0), fill("#f4f0e0", rng.uniform(0.3, 0.9)))
        c.drawCircle(W * 0.8, bottom * 0.22, 90, fill("#f1ead2"))
        glow(c, W * 0.8, bottom * 0.22, 360, "#f1ead2", 0.35)
    elif tod == "dusk":
        vgrad(c, 0, 0, W, bottom, ["#2e3370", "#5a4f8c", "#b77a8a", "#f0a870"], [0, 0.4, 0.75, 1])
        for _ in range(8):
            x, y = rng.uniform(-200, W), rng.uniform(bottom * 0.15, bottom * 0.7)
            wl, hh = rng.uniform(500, 1300), rng.uniform(24, 60)
            c.drawPath(rrect(x, y, x + wl, y + hh, hh / 2), fill("#f0b8a5", rng.uniform(0.3, 0.6)))
        c.drawCircle(W * 0.3, bottom * 0.92, 150, fill("#ffd28a", 0.9))
        glow(c, W * 0.3, bottom * 0.92, 700, "#ffb070", 0.45)
    elif tod == "fog":
        vgrad(c, 0, 0, W, bottom, ["#b9bdb8", "#dcdad2"])
    else:
        vgrad(c, 0, 0, W, bottom, ["#8fb0c8", "#e3e8e4"])
        for _ in range(7):
            x, y = rng.uniform(-200, W), rng.uniform(bottom * 0.08, bottom * 0.55)
            wl, hh = rng.uniform(600, 1200), rng.uniform(40, 80)
            c.drawPath(rrect(x, y, x + wl, y + hh, hh / 2), fill("#ffffff", 0.4))


def mountains(c, base, height, col, seed, n=7) -> None:
    rng = random.Random(seed)
    pts = [(-200, base)]
    step = (W + 400) / n
    for i in range(n + 1):
        x = -200 + i * step
        pts.append((x + rng.uniform(-step * 0.2, step * 0.2), base - height * rng.uniform(0.45, 1.0)))
        pts.append((x + step * 0.5, base - height * rng.uniform(0.1, 0.35)))
    pts.append((W + 200, base))
    c.drawPath(smooth(pts, tension=0.25), fill(col))


def hills(c, base, height, col, seed, n=5) -> None:
    rng = random.Random(seed)
    p = skia.Path()
    p.moveTo(-100, base)
    step = (W + 200) / n
    for i in range(n):
        x0 = -100 + i * step
        p.quadTo(x0 + step / 2, base - height * rng.uniform(0.5, 1.0) * 2, x0 + step, base)
    p.lineTo(W + 100, H)
    p.lineTo(-100, H)
    p.close()
    c.drawPath(p, fill(col))


def round_tree(c, x, base, r, leaf, trunk, seed=1) -> None:
    rng = random.Random(seed)
    c.drawPath(poly([(x - r * 0.12, base), (x + r * 0.12, base), (x + r * 0.07, base - r * 1.3), (x - r * 0.07, base - r * 1.3)]),
               fill(trunk))
    for _ in range(7):
        c.drawCircle(x + rng.uniform(-r * 0.7, r * 0.7), base - r * 1.5 + rng.uniform(-r * 0.5, r * 0.4),
                     r * rng.uniform(0.45, 0.7), fill(leaf))
    for _ in range(4):
        c.drawCircle(x + rng.uniform(-r * 0.5, r * 0.3), base - r * 1.75 + rng.uniform(-r * 0.3, r * 0.2),
                     r * rng.uniform(0.2, 0.35), fill(shade(leaf, 0.12)))


def banyan(c, x, base, s, leaf, trunk, seed=8) -> None:
    rng = random.Random(seed)
    c.drawPath(poly([(x - 170 * s, base), (x + 170 * s, base), (x + 90 * s, base - 700 * s), (x - 90 * s, base - 700 * s)]),
               fill(trunk))
    for _ in range(12):
        rx = x + rng.uniform(-500, 500) * s
        c.drawLine(rx, base - rng.uniform(600, 800) * s, rx + rng.uniform(-20, 20), base - rng.uniform(0, 250) * s,
                   stroke(shade(trunk, -0.1), 7 * s))
    for _ in range(18):
        c.drawCircle(x + rng.uniform(-650, 650) * s, base - rng.uniform(750, 1250) * s, rng.uniform(170, 300) * s, fill(leaf))
    for _ in range(9):
        c.drawCircle(x + rng.uniform(-550, 450) * s, base - rng.uniform(950, 1300) * s, rng.uniform(70, 150) * s,
                     fill(shade(leaf, 0.12)))


def bamboo(c, x, base, h, col, seed=2, n=7) -> None:
    rng = random.Random(seed)
    for i in range(n):
        bx = x + rng.uniform(-120, 120)
        top = base - h * rng.uniform(0.75, 1.0)
        lean = rng.uniform(-90, 90)
        c.drawLine(bx, base, bx + lean, top, stroke(col, rng.uniform(12, 18)))
        for k in range(6):
            t = k / 6
            yy = base + (top - base) * t
            c.drawLine(bx + lean * t - 9, yy, bx + lean * t + 9, yy, stroke(shade(col, -0.2), 4))
        for k in range(10):
            t = rng.uniform(0.45, 1.0)
            px, py = bx + lean * t, base + (top - base) * t
            d = rng.choice((-1, 1))
            c.drawPath(smooth([(px, py), (px + d * 70, py + 10), (px + d * 140, py + 40), (px + d * 70, py + 22)], tension=0.4),
                       fill(shade(col, 0.1)))


def curved_roof(c, cx, y, half, h, col, ridge=None, tiles=True) -> None:
    """Mái cong đầu đao: chân mái tại y, cao h, nửa rộng half."""
    ridge = ridge or shade(col, -0.25)
    p = skia.Path()
    p.moveTo(cx - half * 1.14, y - h * 0.32)
    p.quadTo(cx - half * 0.95, y + h * 0.02, cx - half * 0.72, y)
    p.lineTo(cx + half * 0.72, y)
    p.quadTo(cx + half * 0.95, y + h * 0.02, cx + half * 1.14, y - h * 0.32)
    p.quadTo(cx + half * 0.86, y - h * 0.42, cx + half * 0.6, y - h)
    p.lineTo(cx - half * 0.6, y - h)
    p.quadTo(cx - half * 0.86, y - h * 0.42, cx - half * 1.14, y - h * 0.32)
    p.close()
    c.drawPath(p, fill(col))
    if tiles:
        c.save()
        c.clipPath(p, doAntiAlias=True)
        k = cx - half * 1.2
        while k < cx + half * 1.2:
            c.drawLine(k, y + 10, cx + (k - cx) * 0.55, y - h, stroke(shade(col, -0.18), max(3.0, half * 0.012)))
            k += max(18.0, half * 0.07)
        c.drawRect(R(cx - half * 1.3, y - h * 0.12, cx + half * 1.3, y + 10), fill(shade(col, -0.3), 0.5))
        c.restore()
    c.drawPath(rrect(cx - half * 0.64, y - h - h * 0.12, cx + half * 0.64, y - h + h * 0.04, h * 0.05), fill(ridge))
    for sg in (-1, 1):
        c.drawPath(capsule(cx + sg * half * 0.6, y - h - h * 0.04, cx + sg * (half * 0.6 + h * 0.22), y - h - h * 0.3,
                           h * 0.07, h * 0.03), fill(ridge))
        c.drawPath(capsule(cx + sg * half * 1.08, y - h * 0.3, cx + sg * half * 1.2, y - h * 0.55, h * 0.06, h * 0.025),
                   fill(ridge))


def column(c, x, top, bot, w, col, gold="#d9a83a") -> None:
    c.drawRect(R(x - w / 2, top, x + w / 2, bot), fill(col))
    c.drawRect(R(x - w / 2, top, x - w / 2 + w * 0.28, bot), fill(shade(col, -0.18)))
    c.drawRect(R(x + w / 2 - w * 0.12, top, x + w / 2, bot), fill(shade(col, 0.15)))
    c.drawPath(rrect(x - w * 0.68, bot - w * 0.35, x + w * 0.68, bot, w * 0.1), fill("#8a8478"))
    c.drawRect(R(x - w / 2, top, x + w / 2, top + w * 0.3), fill(gold))


def lantern(c, x, y, r, col="#c8282e", lit=False) -> None:
    c.drawLine(x, y - r * 2.2, x, y - r, stroke("#2a1a14", max(2.0, r * 0.08)))
    c.drawPath(oval(x, y, r, r * 1.2), fill(col))
    for k in (-0.5, 0, 0.5):
        c.drawPath(oval(x + k * r * 0.9, y, r * 0.12, r * 1.15), fill(shade(col, -0.2), 0.6))
    c.drawPath(rrect(x - r * 0.5, y - r * 1.35, x + r * 0.5, y - r * 1.1, r * 0.1), fill("#d9a83a"))
    c.drawPath(rrect(x - r * 0.5, y + r * 1.1, x + r * 0.5, y + r * 1.35, r * 0.1), fill("#d9a83a"))
    c.drawLine(x, y + r * 1.35, x, y + r * 2.0, stroke("#f3c94e", max(2.0, r * 0.1)))
    if lit:
        glow(c, x, y, r * 5, "#ff8a3a", 0.55)


def banner(c, x, top, bot, col, emblem="#f3d36a", pole="#5a3a22", seed=0) -> None:
    c.drawLine(x, bot, x, top, stroke(pole, 12))
    c.drawCircle(x, top - 8, 14, fill("#d9a83a"))
    w = (bot - top) * 0.32
    f = skia.Path()
    f.moveTo(x, top + 10)
    f.lineTo(x + w, top + 10)
    f.lineTo(x + w, top + (bot - top) * 0.5)
    for k in range(4):
        f.lineTo(x + w * (1 - (k + 0.5) / 4), top + (bot - top) * (0.56 if k % 2 == 0 else 0.5))
    f.lineTo(x, top + (bot - top) * 0.5)
    f.close()
    c.drawPath(f, fill(col))
    c.drawPath(f, stroke(shade(col, -0.3), 4))
    c.drawCircle(x + w * 0.5, top + (bot - top) * 0.24, w * 0.24, fill(emblem, 0.9))
    c.drawCircle(x + w * 0.5, top + (bot - top) * 0.24, w * 0.13, fill(col))


def torch_post(c, x, base, h, lit=True) -> None:
    c.drawLine(x, base, x, base - h, stroke("#4a3020", 16))
    c.drawPath(rrect(x - 30, base - h - 20, x + 30, base - h + 30, 10), fill("#3a2418"))
    if lit:
        for (k, col) in ((1.0, "#ff6a1a"), (0.66, "#ffb43a"), (0.36, "#fff0a0")):
            fl = smooth([(x - 34 * k, base - h - 18), (x - 10 * k, base - h - 90 * k), (x + 4, base - h - 140 * k),
                         (x + 26 * k, base - h - 80 * k), (x + 34 * k, base - h - 18)], tension=0.4)
            c.drawPath(fl, fill(col))


def wall_bricks(c, l, t, r, b, col, bw=160, bh=70) -> None:
    c.drawRect(R(l, t, r, b), fill(col))
    line = shade(col, -0.15)
    y, row = t, 0
    while y < b:
        c.drawLine(l, y, r, y, stroke(line, 4))
        x = l - (bw / 2 if row % 2 else 0)
        while x < r:
            c.drawLine(x, y, x, min(b, y + bh), stroke(line, 3))
            x += bw
        y += bh
        row += 1


def water(c, t, b, top_col, bot_col, seed=4, glints=True) -> None:
    vgrad(c, 0, t, W, b, [top_col, bot_col])
    if glints:
        rng = random.Random(seed)
        for _ in range(140):
            y = rng.uniform(t + 10, b)
            k = (y - t) / max(1, b - t)
            x = rng.uniform(-100, W)
            wl = rng.uniform(60, 260) * (0.4 + k)
            c.drawLine(x, y, x + wl, y, stroke("#ffffff", 2 + 5 * k, rng.uniform(0.08, 0.25)))


def vignette(c, a=0.35) -> None:
    c.drawRect(R(0, 0, W, H), skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        skia.Point(W / 2, H * 0.48), W * 0.66, [color("#000000", 0), color("#000000", a)], [0.5, 1])))


def slot(x, y, scale=1.0, **kw) -> dict:
    return {"x": round(x), "y": round(y), "scale": round(scale, 3), **kw}


@dataclass
class Persp:
    f: float = 1600.0
    cx: float = W / 2
    cy: float = 1000.0
    cam_h: float = 2.0

    def p(self, x, y, z):
        return self.cx + self.f * x / z, self.cy - self.f * (y - self.cam_h) / z

    def quad(self, pts3) -> skia.Path:
        return poly([self.p(*q) for q in pts3])

    def slot(self, x, z, y=0.0, **kw) -> dict:
        sx, sy = self.p(x, y, z)
        return slot(sx, sy, self.f * PERSON_M / z / REF_CHAR_PX, **kw)


@dataclass
class Scene:
    far: skia.Image | None
    mid: skia.Image
    slots: dict = field(default_factory=dict)
    floor_y: float = H * 0.88
    signs: list = field(default_factory=list)


def _finish(far_s, mid_s, tod, lights, night_col="#4a5a8a") -> tuple:
    """Áp biến thể thời gian lên lớp đã vẽ (bản ngày) + đèn."""
    if tod == "night":
        if far_s is not None:
            tint(far_s, night_col, 0.35)
        tint(mid_s, night_col, 0.62)
        c = mid_s.getCanvas()
        for (x, y, r, col) in lights:
            glow(c, x, y, r, col, 0.6)
    elif tod == "dusk":
        tint(mid_s, "#d89a8a", 0.3)
        for (x, y, r, col) in lights:
            glow(mid_s.getCanvas(), x, y, r * 0.7, col, 0.35)
    elif tod == "fog":
        tint(mid_s, "#c8ccc6", 0.25)
        c = mid_s.getCanvas()
        for k in range(3):
            c.drawRect(R(0, H * (0.35 + k * 0.15), W, H * (0.6 + k * 0.15)), soft("#e8e8e2", 0.28, 80))
    return (far_s.makeImageSnapshot() if far_s is not None else None), mid_s.makeImageSnapshot()


# =================================================================== 1. điện rồng (Việt / Trung)
def _throne_hall(tod: str, viet: bool) -> Scene:
    P = Persp()
    s = surface()
    c = s.getCanvas()
    wall = "#7a1e1a" if viet else "#5a1414"
    colc = "#b0261f" if viet else "#a01c1c"
    gold = "#d9a83a" if viet else "#e2b43c"
    floor_a, floor_b = ("#5a4a3e", "#6a5848") if viet else ("#3e3a3c", "#4a4648")
    Z0, ZB, XW, YC = 2.0, 15.0, 5.2, 6.6
    c.drawRect(R(0, 0, W, H), fill(shade(wall, -0.35)))
    # trần + sàn + tường
    c.drawPath(P.quad([(-XW, YC, Z0), (XW, YC, Z0), (XW, YC, ZB), (-XW, YC, ZB)]), fill("#3a1a12"))
    c.drawPath(P.quad([(-XW, 0, Z0), (XW, 0, Z0), (XW, 0, ZB), (-XW, 0, ZB)]), fill(floor_a))
    for k in range(-5, 6):
        c.drawPath(P.quad([(k, 0, Z0), (k + 0.04, 0, Z0), (k + 0.04, 0, ZB), (k, 0, ZB)]), fill(floor_b))
    z = Z0
    while z < ZB:
        c.drawPath(P.quad([(-XW, 0, z), (XW, 0, z), (XW, 0, z + 0.05), (-XW, 0, z + 0.05)]), fill(floor_b))
        z += 1.0
    # thảm đỏ giữa
    c.drawPath(P.quad([(-1.0, 0.01, Z0), (1.0, 0.01, Z0), (1.0, 0.01, 11.5), (-1.0, 0.01, 11.5)]), fill("#a3262a"))
    c.drawPath(P.quad([(-0.85, 0.012, Z0), (-0.8, 0.012, Z0), (-0.8, 0.012, 11.5), (-0.85, 0.012, 11.5)]), fill(gold))
    c.drawPath(P.quad([(0.8, 0.012, Z0), (0.85, 0.012, Z0), (0.85, 0.012, 11.5), (0.8, 0.012, 11.5)]), fill(gold))
    for sx in (-1, 1):
        c.drawPath(P.quad([(sx * XW, 0, Z0), (sx * XW, 0, ZB), (sx * XW, YC, ZB), (sx * XW, YC, Z0)]), fill(wall))
        for zz in (4.5, 8.0, 11.5):   # cửa bức bàn (ô hoa) trên tường bên
            q = P.quad([(sx * XW, 0.4, zz - 1.2), (sx * XW, 0.4, zz + 1.2), (sx * XW, 4.2, zz + 1.2), (sx * XW, 4.2, zz - 1.2)])
            c.drawPath(q, fill(shade(wall, 0.12)))
            c.drawPath(q, stroke(gold, 4))
    # tường hậu + bình phong rồng
    bl, bt = P.p(-XW, YC, ZB)
    br, bb = P.p(XW, 0, ZB)
    c.drawRect(R(bl, bt, br, bb), fill(shade(wall, 0.05)))
    # bậc + bệ rồng
    for k in range(4):
        y0 = k * 0.25
        c.drawPath(P.quad([(-2.6 + k * 0.1, y0, 11.5 + k * 0.25), (2.6 - k * 0.1, y0, 11.5 + k * 0.25),
                           (2.6 - k * 0.1, y0 + 0.25, 11.5 + k * 0.25), (-2.6 + k * 0.1, y0 + 0.25, 11.5 + k * 0.25)]),
                   fill(shade("#b8b0a0", -0.05 * k)))
        c.drawPath(P.quad([(-2.6 + k * 0.1, y0 + 0.25, 11.5 + k * 0.25), (2.6 - k * 0.1, y0 + 0.25, 11.5 + k * 0.25),
                           (2.6 - k * 0.1, y0 + 0.25, 11.75 + k * 0.25), (-2.6 + k * 0.1, y0 + 0.25, 11.75 + k * 0.25)]),
                   fill("#d8d2c4"))
    c.drawPath(P.quad([(-2.3, 1.0, 12.5), (2.3, 1.0, 12.5), (2.3, 1.0, ZB), (-2.3, 1.0, ZB)]), fill("#c9c0ae"))
    # bình phong sau ngai
    sl, st = P.p(-2.0, 4.6, 14.6)
    sr, sb = P.p(2.0, 1.0, 14.6)
    c.drawPath(rrect(sl, st, sr, sb, 12), fill(gold if viet else "#2a1a14"))
    c.drawPath(rrect(sl + 18, st + 18, sr - 18, sb - 18, 8), fill("#b0261f" if viet else gold))
    mx, my, mr = (sl + sr) / 2, (st + sb) / 2, (sr - sl) * 0.2
    c.drawCircle(mx, my, mr, fill(gold if viet else "#a01c1c"))
    body = skia.Path()
    body.moveTo(mx - mr * 0.6, my + mr * 0.4)
    body.cubicTo(mx - mr * 0.8, my - mr * 0.4, mx, my - mr * 0.6, mx + mr * 0.1, my)
    body.cubicTo(mx + mr * 0.2, my + mr * 0.5, mx + mr * 0.7, my + mr * 0.3, mx + mr * 0.6, my - mr * 0.4)
    c.drawPath(body, stroke("#7a1a14" if viet else "#f2d27a", mr * 0.14))
    # ngai vàng
    tx, ty = P.p(0, 1.0, 13.2)
    k = P.f / 13.2
    tw, th = 0.95 * k, 1.5 * k
    c.drawPath(rrect(tx - tw * 0.55, ty - th, tx + tw * 0.55, ty - th * 0.35, tw * 0.15), fill(gold))
    c.drawPath(rrect(tx - tw * 0.45, ty - th * 0.92, tx + tw * 0.45, ty - th * 0.4, tw * 0.1), fill("#b0261f"))
    c.drawPath(rrect(tx - tw * 0.6, ty - th * 0.42, tx + tw * 0.6, ty - th * 0.28, tw * 0.05), fill(shade(gold, -0.15)))
    for sg in (-1, 1):
        c.drawPath(rrect(tx + sg * tw * 0.6 - tw * 0.1, ty - th * 0.62, tx + sg * tw * 0.6 + tw * 0.1, ty - th * 0.3,
                         tw * 0.05), fill(gold))
        c.drawCircle(tx + sg * tw * 0.6, ty - th * 0.64, tw * 0.1, fill(shade(gold, 0.15)))
    c.drawRect(R(tx - tw * 0.55, ty - th * 0.3, tx + tw * 0.55, ty), fill(shade(gold, -0.25)))
    # cột hai hàng
    lights = []
    for zz in (11.5, 8.0, 4.5):
        for sx in (-1, 1):
            xb, yb = P.p(sx * 3.4, 0, zz)
            xt, yt = P.p(sx * 3.4, YC, zz)
            column(c, xb, yt, yb, 0.42 * P.f / zz, colc, gold)
            if viet:   # rồng cuốn cột (dải vàng xoắn)
                for kk in range(5):
                    yy = yt + (yb - yt) * (0.15 + kk * 0.17)
                    c.drawLine(xb - 0.2 * P.f / zz, yy, xb + 0.2 * P.f / zz, yy + 0.1 * P.f / zz,
                               stroke(gold, 0.05 * P.f / zz, 0.8))
            lx, ly = P.p(sx * 2.6, 4.2, zz)
            lantern(c, lx, ly, 0.22 * P.f / zz, "#c8282e" if viet else "#d8402a")
            lights.append((lx, ly, 1.6 * P.f / zz, "#ff9a4a"))
    # xà ngang trần
    for zz in (4.5, 8.0, 11.5):
        c.drawPath(P.quad([(-XW, YC - 0.4, zz), (XW, YC - 0.4, zz), (XW, YC, zz), (-XW, YC, zz)]), fill("#3a1a12"))
        c.drawPath(P.quad([(-XW, YC - 0.4, zz), (XW, YC - 0.4, zz), (XW, YC - 0.3, zz), (-XW, YC - 0.3, zz)]), fill(gold))
    vignette(c, 0.3)
    far, mid = _finish(None, s, "night" if tod == "night" else "indoor", lights, "#6a5a7a")
    slots = {
        "center": P.slot(0, 4.0), "left": P.slot(-1.7, 4.6), "right": P.slot(1.7, 4.6),
        "far_left": P.slot(-2.4, 7.0), "far_right": P.slot(2.4, 7.0),
        "throne_seat": P.slot(0, 13.0, y=1.0, pose="sit"), "throne": P.slot(0, 12.4, y=1.0),
        "court_left": P.slot(-1.6, 9.0), "court_right": P.slot(1.6, 9.0),
    }
    return Scene(None, mid, slots, slots["center"]["y"])


def scene_dien_rong_viet(tod):
    return _throne_hall(tod, True)


def scene_dien_rong_trung(tod):
    return _throne_hall(tod, False)


# =================================================================== 2. cổng thành
def scene_cong_thanh(tod):
    f = surface()
    sky(f.getCanvas(), tod, 1300, 11)
    mountains(f.getCanvas(), 1250, 380, "#8a9aa8" if tod == "day" else "#4a4a6a", 5)
    s = surface()
    c = s.getCanvas()
    base = 1500
    wall_col = "#9a9284"
    wall_bricks(c, 0, 820, W, base, wall_col)
    c.drawRect(R(0, 780, W, 840), fill(shade(wall_col, 0.1)))
    for x in range(0, W + 80, 110):   # lỗ châu mai
        c.drawRect(R(x, 720, x + 70, 790), fill(shade(wall_col, 0.06)))
    # vọng lâu trên cổng
    cx = W / 2
    c.drawRect(R(cx - 560, 470, cx + 560, 790), fill("#a3262a"))
    for k in range(-4, 5):
        c.drawRect(R(cx + k * 125 - 20, 470, cx + k * 125 + 20, 790), fill("#7a1a14"))
    c.drawRect(R(cx - 600, 600, cx + 600, 640), fill("#5a3a22"))
    curved_roof(c, cx, 610, 700, 180, "#4a4440")
    curved_roof(c, cx, 470, 640, 260, "#4a4440")
    # cửa vòm
    ar = 300
    arch = skia.Path()
    arch.moveTo(cx - ar, base)
    arch.lineTo(cx - ar, 1180)
    arch.arcTo(R(cx - ar, 1180 - ar, cx + ar, 1180 + ar), 180, 180, False)
    arch.lineTo(cx + ar, base)
    arch.close()
    c.drawPath(arch, fill("#1a1410"))
    for sg in (-1, 1):   # cánh cửa gỗ mở
        door = poly([(cx + sg * ar, base), (cx + sg * ar * 0.55, base - 20), (cx + sg * ar * 0.55, 1060), (cx + sg * ar, 980)])
        c.drawPath(door, fill("#6a3a1e"))
        for k in range(4):
            c.drawCircle(cx + sg * ar * 0.75, 1100 + k * 90, 12, fill("#d9a83a"))
    # đất + đường đá
    vgrad(c, 0, base, W, H, ["#a08a6a", "#7a6648"])
    c.drawPath(poly([(cx - ar, base), (cx + ar, base), (cx + 900, H), (cx - 900, H)]), fill("#b0a48c"))
    for k in range(6):
        y = base + (H - base) * (k / 6) ** 1.4
        c.drawLine(0, y, W, y, stroke("#8a7656", 3, 0.5))
    lights = []
    for x in (cx - 1300, cx + 1300, 500, W - 500):
        banner(c, x, 400, 900, "#b8282a" if x < cx else "#e0a82a", seed=int(x))
    for x in (cx - 420, cx + 420):
        torch_post(c, x, base, 360, lit=tod in ("night", "dusk"))
        lights.append((x, base - 400, 260, "#ff8a3a"))
    far, mid = _finish(f, s, tod, lights)
    slots = {"left": slot(W * 0.28, H * 0.9, 0.95), "center": slot(W * 0.5, H * 0.92, 1.0),
             "right": slot(W * 0.72, H * 0.9, 0.95), "far_left": slot(W * 0.12, H * 0.86, 0.85),
             "far_right": slot(W * 0.88, H * 0.86, 0.85), "gate": slot(cx, base + 10, 0.55),
             "wall_top": slot(cx - 1100, 790, 0.35)}
    return Scene(far, mid, slots, slots["center"]["y"])


# =================================================================== 3. làng quê
def scene_lang_que(tod):
    f = surface()
    fc = f.getCanvas()
    sky(fc, tod, 1250, 21)
    hills(fc, 1180, 120, "#8aa07a" if tod != "night" else "#3a4a4a", 3)
    s = surface()
    c = s.getCanvas()
    # ruộng lúa
    vgrad(c, 0, 1150, W, 1450, ["#9ab86a", "#7a9a4a"])
    for k in range(9):
        y = 1150 + 300 * (k / 9) ** 1.3
        c.drawLine(0, y, W, y + 30, stroke("#6a8a3a", 4, 0.6))
    # luỹ tre xa
    for x in range(-100, W + 200, 260):
        bamboo(c, x, 1180, 420, "#5a7a3a", seed=x, n=4)
    # đình làng bên trái
    c.drawRect(R(260, 950, 1260, 1240), fill("#8a5a3a"))
    for k in range(6):
        c.drawRect(R(300 + k * 180, 980, 330 + k * 180, 1240), fill("#5a3a22"))
    curved_roof(c, 760, 990, 640, 330, "#6a4a40")
    # đường đất
    vgrad(c, 0, 1450, W, H, ["#b8a07a", "#8a7454"])
    c.drawPath(poly([(1700, 1450), (2300, 1450), (3300, H), (900, H)]), fill("#c8b088"))
    # cổng làng giữa
    gx, gb = 2000, 1480
    c.drawRect(R(gx - 380, 1000, gx + 380, gb), fill("#d8cdb4"))
    c.drawRect(R(gx - 210, 1120, gx + 210, gb), fill("#2a2018"))
    arch = skia.Path()
    arch.addOval(R(gx - 210, 1030, gx + 210, 1240))
    c.drawPath(arch, fill("#2a2018"))
    c.drawRect(R(gx - 380, 1000, gx + 380, 1040), fill("#b8ad94"))
    curved_roof(c, gx, 1000, 440, 200, "#6a4a40")
    c.drawPath(rrect(gx - 160, 860, gx + 160, 930, 8), fill("#2a1d12"))   # bảng tên cổng (để trống)
    c.drawPath(rrect(gx - 148, 872, gx + 148, 918, 6), stroke("#c99a3c", 5))
    # cây đa bên phải
    banyan(c, 3250, 1560, 1.0, "#4a6a3a", "#5a4636")
    # bụi tre gần
    bamboo(c, 120, 1700, 900, "#4a6a2a", seed=9, n=6)
    lights = [(gx, 1150, 300, "#ffb060"), (760, 1100, 260, "#ffb060")]
    if tod == "night":
        for (x, y) in ((gx - 300, 1300), (gx + 300, 1300)):
            lantern(c, x, y, 40, lit=False)
    far, mid = _finish(f, s, tod, lights)
    slots = {"left": slot(W * 0.3, H * 0.9, 0.95), "center": slot(W * 0.5, H * 0.92, 1.0),
             "right": slot(W * 0.7, H * 0.9, 0.95), "far_left": slot(W * 0.14, H * 0.88, 0.9),
             "far_right": slot(W * 0.86, H * 0.88, 0.9), "gate": slot(gx, gb, 0.5), "banyan": slot(3050, 1600, 0.6)}
    return Scene(far, mid, slots, slots["center"]["y"])


# =================================================================== 4. sông Bạch Đằng (bãi cọc + chiến thuyền)
def _junk(c, x, base, k, hull="#5a3a22", sail="#c8b084", flip=1) -> None:
    hp = skia.Path()
    hp.moveTo(x - 420 * k * flip, base - 120 * k)
    hp.quadTo(x, base + 60 * k, x + 460 * k * flip, base - 160 * k)
    hp.lineTo(x + 380 * k * flip, base - 40 * k)
    hp.quadTo(x, base + 10 * k, x - 380 * k * flip, base - 20 * k)
    hp.close()
    c.drawPath(hp, fill(hull))
    c.drawRect(R(min(x - 300 * k * flip, x + 300 * k * flip), base - 150 * k, max(x - 300 * k * flip, x + 300 * k * flip),
                 base - 100 * k), fill(shade(hull, 0.15)))
    for mx, h in ((x - 120 * k * flip, 640), (x + 150 * k * flip, 520)):
        c.drawLine(mx, base - 120 * k, mx, base - h * k, stroke("#3a2418", 10 * k))
        sp = poly([(mx + 10 * k * flip, base - (h - 20) * k), (mx + 210 * k * flip, base - (h - 60) * k),
                   (mx + 230 * k * flip, base - 200 * k), (mx + 10 * k * flip, base - 190 * k)])
        c.drawPath(sp, fill(sail))
        for j in range(5):
            yy = base - (h - 20) * k + (h - 210) * k * (j + 1) / 6
            c.drawLine(mx + 10 * k * flip, yy, mx + 220 * k * flip, yy - 8 * k, stroke(shade(sail, -0.3), 5 * k))


def scene_song_bach_dang(tod):
    f = surface()
    fc = f.getCanvas()
    sky(fc, tod, 1150, 31)
    mountains(fc, 1100, 420, "#7a8a96" if tod != "night" else "#2a3248", 7, 9)
    mountains(fc, 1120, 260, "#6a7a78" if tod != "night" else "#222a3a", 12, 6)
    s = surface()
    c = s.getCanvas()
    water(c, 1100, H, "#7a96a0" if tod != "dusk" else "#9a7a8a", "#4a6470" if tod != "dusk" else "#5a4a62")
    # thuyền chiến giặc xa
    _junk(c, 1100, 1260, 0.55, "#4a2a1a", "#b89a6a")
    _junk(c, 2500, 1240, 0.45, "#4a2a1a", "#b89a6a", flip=-1)
    _junk(c, 3300, 1300, 0.6, "#4a2a1a", "#b89a6a", flip=-1)
    # bãi cọc nhô mặt nước
    rng = random.Random(7)
    for _ in range(55):
        x = rng.uniform(200, W - 200)
        y = rng.uniform(1360, 1700)
        k = 0.6 + (y - 1360) / 500
        h = rng.uniform(90, 170) * k
        c.drawPath(poly([(x - 14 * k, y), (x + 14 * k, y), (x + 3 * k, y - h), (x - 3 * k, y - h * 0.95)]), fill("#3a2a1e"))
        c.drawPath(oval(x, y, 30 * k, 7 * k), fill("#ffffff", 0.18))
    # bờ gần + lau sậy
    bank = skia.Path()
    bank.moveTo(0, 1780)
    bank.quadTo(900, 1700, 1700, 1820)
    bank.quadTo(2600, 1940, W, 1860)
    bank.lineTo(W, H)
    bank.lineTo(0, H)
    bank.close()
    c.drawPath(bank, fill("#6a5a3e"))
    for _ in range(90):
        x = rng.uniform(0, W)
        y = rng.uniform(1860, H)
        c.drawLine(x, y, x + rng.uniform(-30, 30), y - rng.uniform(80, 200), stroke("#8a7a4a", 5))
    banner(c, 500, 1250, 1800, "#b8282a")
    banner(c, 3400, 1300, 1860, "#b8282a")
    far, mid = _finish(f, s, tod, [(600, 1500, 200, "#ff8a3a")])
    slots = {"left": slot(W * 0.25, 1880, 0.95), "center": slot(W * 0.5, 1960, 1.0), "right": slot(W * 0.75, 1940, 0.95),
             "far_left": slot(W * 0.1, 1830, 0.88), "far_right": slot(W * 0.9, 1900, 0.9)}
    return Scene(far, mid, slots, 1940)


# =================================================================== 5. doanh trại
def _tent(c, x, base, w, h, col, door="#2a1e18") -> None:
    c.drawPath(poly([(x - w / 2, base), (x, base - h), (x + w / 2, base)]), fill(col))
    c.drawPath(poly([(x - w / 2, base), (x, base - h), (x - w * 0.05, base)]), fill(shade(col, -0.18)))
    c.drawPath(poly([(x - w * 0.12, base), (x, base - h * 0.45), (x + w * 0.12, base)]), fill(door))
    c.drawLine(x, base - h, x, base - h - 60, stroke("#4a3020", 8))
    c.drawPath(poly([(x, base - h - 60), (x + 70, base - h - 45), (x, base - h - 30)]), fill("#b8282a"))


def scene_doanh_trai(tod):
    f = surface()
    fc = f.getCanvas()
    sky(fc, tod, 1200, 41)
    mountains(fc, 1150, 360, "#7a8a7a" if tod != "night" else "#26304a", 15)
    s = surface()
    c = s.getCanvas()
    vgrad(c, 0, 1100, W, H, ["#9a8a62", "#6a5a3e"])
    for x in range(0, W + 60, 60):   # hàng rào cọc nhọn
        c.drawPath(poly([(x, 1240), (x + 22, 1180), (x + 44, 1240), (x + 44, 1300), (x, 1300)]), fill("#6a4a2e"))
    c.drawLine(0, 1270, W, 1270, stroke("#4a3020", 8))
    for (x, base, w, h, col) in ((500, 1330, 520, 360, "#d8ccb0"), (1350, 1320, 460, 320, "#c8b898"),
                                 (2700, 1330, 540, 380, "#d8ccb0"), (3450, 1320, 460, 320, "#c8b898")):
        _tent(c, x, base, w, h, col)
    # lều chỉ huy lớn
    _tent(c, 1950, 1420, 900, 560, "#b8322a", "#3a1a14")
    lights = []
    for x in (1380, 2520):
        torch_post(c, x, 1600, 420, lit=tod in ("night", "dusk"))
        lights.append((x, 1180, 320, "#ff8a3a"))
    for x, col in ((300, "#b8282a"), (900, "#e0a82a"), (3000, "#b8282a"), (3600, "#e0a82a")):
        banner(c, x, 820, 1400, col)
    # giá vũ khí
    for k in range(5):
        x = 3000 + k * 40
        c.drawLine(x, 1700, x + 10, 1320, stroke("#7a5230", 10))
        c.drawPath(poly([(x - 2, 1320), (x + 12, 1250), (x + 26, 1320)]), fill("#c9ced4"))
    c.drawRect(R(2960, 1560, 3240, 1580), fill("#5a3a22"))
    # đống lửa
    fx, fy = 900, 1780
    for k in range(5):
        a = math.radians(k * 36 + 10)
        c.drawLine(fx - math.cos(a) * 120, fy, fx + math.cos(a) * 120, fy - 30, stroke("#4a3020", 22))
    if tod in ("night", "dusk"):
        for (k, col) in ((1.0, "#ff6a1a"), (0.66, "#ffb43a"), (0.36, "#fff0a0")):
            c.drawPath(smooth([(fx - 100 * k, fy - 20), (fx - 40 * k, fy - 200 * k), (fx + 10, fy - 300 * k),
                               (fx + 60 * k, fy - 170 * k), (fx + 100 * k, fy - 20)], tension=0.4), fill(col))
        lights.append((fx, fy - 120, 600, "#ff8a3a"))
    far, mid = _finish(f, s, tod, lights)
    slots = {"left": slot(W * 0.3, H * 0.9, 0.95), "center": slot(W * 0.5, H * 0.92, 1.0),
             "right": slot(W * 0.7, H * 0.9, 0.95), "far_left": slot(W * 0.12, H * 0.88, 0.9),
             "far_right": slot(W * 0.88, H * 0.88, 0.9), "fire": slot(fx + 300, fy + 60, 0.85),
             "tent": slot(1950, 1440, 0.62)}
    return Scene(far, mid, slots, slots["center"]["y"])


# =================================================================== 6. phố cổ (Trung Hoa)
def scene_pho_co(tod):
    f = surface()
    sky(f.getCanvas(), tod, 1000, 51)
    s = surface()
    c = s.getCanvas()
    vgrad(c, 0, 1350, W, H, ["#a8a090", "#7a7262"])
    for k in range(8):   # lát đá
        y = 1350 + (H - 1350) * (k / 8) ** 1.3
        c.drawLine(0, y, W, y, stroke("#6a6252", 3, 0.6))
    rng = random.Random(4)
    lights = []
    x = -80
    shops = ["#8a3a2a", "#6a4a3a", "#7a2a22", "#5a4a3a", "#8a5a3a", "#6a3a2a"]
    i = 0
    while x < W:
        w = rng.uniform(560, 760)
        col = shops[i % len(shops)]
        top = rng.uniform(700, 820)
        c.drawRect(R(x, top, x + w, 1370), fill("#d8cdb4"))
        c.drawRect(R(x, top + 180, x + w, top + 220), fill(col))
        c.drawRect(R(x + 40, top + 260, x + w - 40, 1370), fill(shade(col, -0.2)))
        for k in range(4):   # cửa gỗ ô
            dx = x + 60 + k * (w - 120) / 4
            c.drawRect(R(dx, top + 300, dx + (w - 120) / 4 - 16, 1370), fill(col))
            c.drawRect(R(dx + 14, top + 320, dx + (w - 120) / 4 - 30, top + 520), stroke("#d9a83a", 4))
        curved_roof(c, x + w / 2, top + 20, w / 2 + 30, 200, "#3a3a40")
        c.drawPath(rrect(x + w / 2 - 70, top + 240, x + w / 2 + 70, top + 580, 6), fill("#2a1d12"))   # bảng dọc trống
        c.drawPath(rrect(x + w / 2 - 58, top + 252, x + w / 2 + 58, top + 568, 4), stroke("#c99a3c", 4))
        for lx in (x + 90, x + w - 90):
            lantern(c, lx, top + 330, 46)
            lights.append((lx, top + 330, 240, "#ff8a3a"))
        # quầy hàng
        c.drawRect(R(x + 80, 1240, x + w - 80, 1300), fill("#6a4a2e"))
        for k in range(5):
            c.drawCircle(x + 140 + k * (w - 260) / 4, 1225, 26, fill(rng.choice(["#d8423a", "#f3c94e", "#4fa35a", "#e8e0cc"])))
        x += w + 20
        i += 1
    # dây đèn lồng ngang phố
    for k in range(9):
        lx = 200 + k * 440
        lantern(c, lx, 560 + math.sin(k) * 30, 54, "#d8402a")
        lights.append((lx, 560, 280, "#ff8a3a"))
    far, mid = _finish(f, s, tod, lights)
    slots = {"left": slot(W * 0.28, H * 0.9, 0.95), "center": slot(W * 0.5, H * 0.92, 1.0),
             "right": slot(W * 0.72, H * 0.9, 0.95), "far_left": slot(W * 0.12, H * 0.87, 0.88),
             "far_right": slot(W * 0.88, H * 0.87, 0.88)}
    return Scene(far, mid, slots, slots["center"]["y"])


# =================================================================== 7. vườn phủ (đình nghỉ, hồ sen, cổng trăng)
def scene_vuon_phu(tod):
    f = surface()
    sky(f.getCanvas(), tod, 1100, 61)
    s = surface()
    c = s.getCanvas()
    vgrad(c, 0, 1380, W, H, ["#a89e8a", "#7a7060"])
    # tường trắng + cổng trăng
    c.drawRect(R(0, 760, W, 1380), fill("#ece6d8"))
    c.drawRect(R(0, 720, W, 780), fill("#4a4440"))
    mx, my, mr = 900, 1090, 260
    c.drawCircle(mx, my, mr + 30, fill("#8a8478"))
    c.drawCircle(mx, my, mr, fill("#7a9a6a"))
    round_tree(c, mx + 40, my + 230, 150, "#5a7a4a", "#5a4636", 3)
    c.drawRect(R(mx - mr - 40, my + mr - 20, mx + mr + 40, 1380), fill("#ece6d8"))
    # đình nghỉ (thuỷ tạ) bên phải
    px = 2650
    for k in (-1, 1):
        column(c, px + k * 420, 980, 1400, 46, "#a3262a")
    c.drawRect(R(px - 470, 1330, px + 470, 1400), fill("#8a8478"))
    curved_roof(c, px, 990, 560, 330, "#3a4a4a")
    # hồ sen
    pond = oval(1900, 1600, 1500, 190)
    c.drawPath(pond, fill("#5a8a8a"))
    c.save()
    c.clipPath(pond, doAntiAlias=True)
    water(c, 1410, 1800, "#6a9a9a", "#4a7a7a", 3)
    rng = random.Random(5)
    for _ in range(22):
        x, y = rng.uniform(600, 3300), rng.uniform(1470, 1760)
        c.drawPath(oval(x, y, 70, 22), fill("#4a7a3a"))
        if rng.random() < 0.35:
            c.drawPath(oval(x + 10, y - 30, 22, 30), fill("#e88aa0"))
    c.restore()
    c.drawPath(pond, stroke("#9a9284", 14))
    # cầu đá cong
    br = skia.Path()
    br.moveTo(1500, 1620)
    br.quadTo(1900, 1360, 2300, 1620)
    c.drawPath(br, stroke("#b8b0a0", 50))
    # cây + đèn đá
    round_tree(c, 200, 1500, 300, "#5a7a4a", "#5a4636", 7)
    round_tree(c, 3600, 1450, 260, "#6a8a4a", "#5a4636", 8)
    vgrad(c, 0, 1800, W, H, ["#9a9080", "#7a7060"])
    lights = []
    for lx in (1250, 3150):
        c.drawRect(R(lx - 30, 1640, lx + 30, 1820), fill("#9a948a"))
        c.drawRect(R(lx - 70, 1560, lx + 70, 1660), fill("#b4ae9e"))
        c.drawPath(poly([(lx - 100, 1560), (lx, 1490), (lx + 100, 1560)]), fill("#8a8478"))
        lights.append((lx, 1610, 220, "#ffb060"))
    far, mid = _finish(f, s, tod, lights + [(px, 1150, 400, "#ffb060")])
    slots = {"left": slot(W * 0.22, 1960, 1.0), "center": slot(W * 0.5, 1990, 1.0), "right": slot(W * 0.78, 1960, 1.0),
             "far_left": slot(W * 0.1, 1930, 0.95), "far_right": slot(W * 0.9, 1930, 0.95),
             "pavilion": slot(px, 1395, 0.55), "moon_gate": slot(mx, 1380, 0.55)}
    return Scene(far, mid, slots, 1990)


# =================================================================== 8. chiến trường
def scene_chien_truong(tod):
    f = surface()
    fc = f.getCanvas()
    sky(fc, tod, 1320, 71)
    mountains(fc, 1150, 300, "#8a8a96" if tod != "night" else "#2a3248", 23)
    s = surface()
    c = s.getCanvas()
    hills(c, 1250, 90, "#8a8a5a", 4)
    vgrad(c, 0, 1240, W, H, ["#9a8a5a", "#6a5a3a"])
    rng = random.Random(3)
    # đoàn quân xa (bóng người + giáo + cờ)
    for side, col, x0, x1 in ((-1, "#3a2a2a", 150, 1500), (1, "#2a2a3a", 2400, 3750)):
        for _ in range(70):
            x = rng.uniform(x0, x1)
            y = rng.uniform(1180, 1320)
            k = 0.5 + (y - 1180) / 300
            c.drawPath(rrect(x - 9 * k, y - 60 * k, x + 9 * k, y, 5 * k), fill(col))
            c.drawCircle(x, y - 68 * k, 9 * k, fill(col))
            if rng.random() < 0.5:
                c.drawLine(x + 10 * k, y - 20 * k, x + 14 * k, y - 140 * k, stroke(col, 3 * k))
        for _ in range(6):
            x = rng.uniform(x0, x1)
            banner(c, x, 980, 1260, "#b8282a" if side < 0 else "#2a4a7a")
    # khói
    for _ in range(9):
        x, y = rng.uniform(0, W), rng.uniform(900, 1250)
        c.drawPath(oval(x, y, rng.uniform(150, 320), rng.uniform(60, 120)), soft("#d8d4cc", 0.35, 40))
    # tiền cảnh: cờ gãy, giáo cắm, khiên
    for (x, a) in ((600, -12), (3100, 18), (2200, -6)):
        c.save()
        c.translate(x, 1900)
        c.rotate(a)
        c.drawLine(0, 0, 0, -520, stroke("#5a3a22", 14))
        c.drawPath(poly([(-14, -520), (0, -600), (14, -520)]), fill("#c9ced4"))
        c.restore()
    c.drawPath(oval(1500, 1960, 90, 30), fill("#6a4a2e"))
    c.drawCircle(1500, 1900, 80, fill("#8a5a32"))
    c.drawCircle(1500, 1900, 26, fill("#c9a04a"))
    for _ in range(40):
        x, y = rng.uniform(0, W), rng.uniform(1700, H)
        c.drawLine(x, y, x + rng.uniform(-20, 20), y - rng.uniform(40, 120), stroke("#7a6a3a", 5))
    far, mid = _finish(f, s, tod, [])
    slots = {"left": slot(W * 0.3, H * 0.9, 0.95), "center": slot(W * 0.5, H * 0.92, 1.0),
             "right": slot(W * 0.7, H * 0.9, 0.95), "far_left": slot(W * 0.12, H * 0.88, 0.9),
             "far_right": slot(W * 0.88, H * 0.88, 0.9)}
    return Scene(far, mid, slots, slots["center"]["y"])


# =================================================================== danh mục
LOCATIONS: dict[str, dict] = {
    "dien_rong_viet": {"fn": scene_dien_rong_viet, "variants": ["indoor", "night"], "era": "viet",
                       "label": "Điện rồng (triều đình Việt)",
                       "tags": ["điện", "cung điện", "triều đình", "điện kính thiên", "điện thái hoà", "ngai vàng", "thiết triều",
                                "buổi chầu", "hoàng cung", "kinh thành", "throne hall", "palace", "việt"]},
    "dien_rong_trung": {"fn": scene_dien_rong_trung, "variants": ["indoor", "night"], "era": "trung",
                        "label": "Điện rồng (cung đình Trung Hoa)",
                        "tags": ["điện", "cung điện", "triều đình", "hoàng cung", "tử cấm thành", "ngai vàng", "thiết triều",
                                 "trường an", "biện kinh", "đại đô", "bắc kinh", "kinh đô phương bắc", "throne hall", "trung"]},
    "cong_thanh": {"fn": scene_cong_thanh, "variants": ["day", "dusk", "night"], "era": "chung",
                   "label": "Cổng thành (vọng lâu, tường đá)",
                   "tags": ["cổng thành", "thành", "thành trì", "kinh thành", "ngọ môn", "thành lũy", "cửa thành", "tường thành",
                            "citadel", "gate"]},
    "lang_que": {"fn": scene_lang_que, "variants": ["day", "dusk", "night"], "era": "viet",
                 "label": "Làng quê (cổng làng, đình, cây đa)",
                 "tags": ["làng", "làng quê", "thôn", "xóm", "cổng làng", "đình làng", "cây đa", "ruộng", "đồng lúa", "lũy tre",
                          "quê nhà", "village"]},
    "song_bach_dang": {"fn": scene_song_bach_dang, "variants": ["day", "dusk", "fog"], "era": "viet",
                       "label": "Sông lớn — bãi cọc & chiến thuyền",
                       "tags": ["sông", "bạch đằng", "cửa sông", "bãi cọc", "cọc", "thủy chiến", "thuyền", "chiến thuyền",
                                "thủy quân", "bến sông", "river", "naval"]},
    "doanh_trai": {"fn": scene_doanh_trai, "variants": ["night", "day", "dusk"], "era": "chung",
                   "label": "Doanh trại (lều, rào cọc, đuốc)",
                   "tags": ["doanh trại", "trại", "quân doanh", "đại bản doanh", "trại quân", "lều", "đóng quân", "bàn kế",
                            "hành dinh", "camp"]},
    "pho_co": {"fn": scene_pho_co, "variants": ["day", "night"], "era": "trung",
               "label": "Phố cổ (nhà mái cong, đèn lồng)",
               "tags": ["phố", "phố cổ", "phố chợ", "chợ", "kinh thành", "đường phố", "quán", "tửu lầu", "street", "market"]},
    "vuon_phu": {"fn": scene_vuon_phu, "variants": ["day", "night"], "era": "chung",
                 "label": "Vườn phủ (thủy tạ, hồ sen, cổng trăng)",
                 "tags": ["vườn", "phủ", "dinh thự", "hoa viên", "ngự uyển", "hậu cung", "hồ sen", "thủy tạ", "đình nghỉ",
                          "garden", "mansion"]},
    "chien_truong": {"fn": scene_chien_truong, "variants": ["dusk", "day"], "era": "chung",
                     "label": "Chiến trường (đồng trống, hai đạo quân)",
                     "tags": ["chiến trường", "trận", "trận đánh", "giao chiến", "xung trận", "đánh giặc", "sa trường",
                              "cánh đồng", "battlefield", "battle"]},
}

TOD_SCHEMA = {"day": "day", "night": "night", "dusk": "dusk", "indoor": "indoor", "fog": "day"}
TOD_VI = {"day": "ngày", "night": "đêm", "dusk": "hoàng hôn", "indoor": "trong nhà", "fog": "sương mù"}


def _write(folder: Path, sc: Scene, meta: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for stale in ("bg_far.png", "bg_mid.png", "bg.png"):
        (folder / stale).unlink(missing_ok=True)
    comp = surface()
    cc = comp.getCanvas()
    cc.clear(color("#000000"))
    if sc.far is not None:
        cc.drawImage(sc.far, 0, 0)
    cc.drawImage(sc.mid, 0, 0)
    save_png(comp.makeImageSnapshot(), folder / "bg.png")
    if sc.far is not None:
        save_png(sc.far, folder / "bg_far.png")
        save_png(sc.mid, folder / "bg_mid.png")
        meta["layers"] = {"far": {"image": "bg_far.png", "parallax": 0.85}, "mid": {"image": "bg_mid.png", "parallax": 1.0}}
    # ảnh nhỏ cho UI
    thumb = skia.Surface(480, 270)
    thumb.getCanvas().drawImageRect(comp.makeImageSnapshot(), R(0, 0, 480, 270),
                                    skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
    save_png(thumb.makeImageSnapshot(), folder / "thumb.png")
    (folder / "location.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def build(out_root: Path, only: list[str] | None = None) -> list[Path]:
    out = []
    for lid, d in LOCATIONS.items():
        if only and lid not in only:
            continue
        for i, tod in enumerate(d["variants"]):
            aid = lid if i == 0 else f"{lid}__{tod}"
            sc = d["fn"](tod)
            label = f"{d['label']} — {TOD_VI.get(tod, tod)}"
            meta = {
                "id": aid, "name": d["label"], "size": [W, H], "time_of_day": TOD_SCHEMA.get(tod, "day"), "bg": "bg.png",
                "floor_y": round(sc.floor_y), "slots": sc.slots, "signs": sc.signs,
                "profile": {"label": label, "base": lid, "variant": tod, "era": d["era"], "tags": d["tags"] + [TOD_VI.get(tod, tod)],
                            "time_variants": [lid if j == 0 else f"{lid}__{t}" for j, t in enumerate(d["variants"])],
                            "style": "cutout"},
                "provenance": {"kind": "procedural", "generator": "sutoon.gen.hist_locs"},
            }
            _write(out_root / aid, sc, meta)
            log.info("bối cảnh: %s", aid)
            out.append(out_root / aid)
    return out
