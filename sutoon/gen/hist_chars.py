"""Bộ nhân vật lịch sử phong kiến Việt Nam / Trung Quốc — vẽ bằng code, cùng phong cách cutout của engine.

Mở rộng `render.puppetgen` qua các móc (EXTRA_OUTFITS, HEAD_HOOKS, FACE_HOOKS, TORSO_HOOKS, PELVIS_HOOKS):
- Trang phục: hoàng bào, quan phục (bổ tử), áo giao lĩnh, áo tứ thân + yếm, cung phục nữ, giáp trụ, áo lính,
  áo nâu nông dân.
- Mũ: mũ xung thiên, mũ cánh chuồn, mũ miện, mũ ô sa cánh dài, khăn xếp, nón lá, nón dấu, mũ trụ có chùm lông,
  phượng quan, mũ quan nhỏ (tiểu quan) của nho sĩ, khăn mỏ quạ.
- Râu: long_beard (râu dài 3 chòm), long_mustache (ria rủ).

Mọi hoạ tiết là hình khối chung chung (không chữ, không biểu tượng thật). Gọi `register()` trước khi sinh nhân vật.
"""
from __future__ import annotations

import math

import skia

from ..render import puppetgen as pg
from ..render.puppetgen import CharParams, Spec, flat, lit, mul, paint, pen, seam
from ..render.skutil import capsule, circle, diff, inter, oval, poly, rrect, smooth, union

GOLD = "#e0b43c"
GOLD_DK = "#9a6a1a"
JADE = "#4fa37a"
RED = "#b8282a"
BLACK_HAT = "#1d1b20"


# =================================================================== trang phục -> Spec
def _c(p: CharParams, *keys: str, d: str) -> str:
    return next((p.colors[k] for k in keys if k in p.colors), d)


def _robe(p: CharParams, top: str, neck: str, trim: str | None, wide: float = 1.9, shoe_col: str = "#1c1b1f",
          lower_col: str | None = None) -> Spec:
    return Spec(top, neck, trim, "long", cuff=trim or mul(top, 0.85), lower="robe", lower_col=lower_col or top,
                hem=0.2, shoe="shoes", shoe_col=shoe_col, tunic=0.06, loose=True, sleeve_wide=wide)


def spec_hoang_bao(p: CharParams) -> Spec:      # hoàng bào cổ tròn (viên lĩnh), tay thụng
    top = _c(p, "robe", d="#e8a92a")
    return _robe(p, top, "round", _c(p, "trim", d="#8a1a14"), 2.0)


def spec_quan_phuc(p: CharParams) -> Spec:      # quan phục cổ tròn + bổ tử
    top = _c(p, "robe", d="#a3262a")
    return _robe(p, top, "round", _c(p, "trim", d=mul(top, 0.7)), 1.85)


def spec_giao_linh(p: CharParams) -> Spec:      # áo giao lĩnh (cổ chéo) — nho sĩ, thường dân, quân sư
    top = _c(p, "robe", d="#3a4a6a")
    return _robe(p, top, "wrap", _c(p, "trim", d="#ece4cf"), 1.6, lower_col=_c(p, "lower", d=top))


def spec_cung_phuc(p: CharParams) -> Spec:      # cung phục nữ: cổ chéo, tay thụng, váy dài chấm gót
    top = _c(p, "robe", d="#b8323a")
    return Spec(top, "wrap", _c(p, "trim", d=GOLD), "long", cuff=_c(p, "trim", d=GOLD), lower="robe",
                lower_col=_c(p, "skirt", d=mul(top, 0.86)), hem=0.2, shoe="shoes", shoe_col=_c(p, "shoes", d="#6a2a24"),
                tunic=0.05, loose=True, sleeve_wide=2.0)


def spec_tu_than(p: CharParams) -> Spec:        # áo tứ thân + yếm + váy đen
    top = _c(p, "top", d="#8a5a3a")
    return Spec(top, "v", None, "long", cuff=mul(top, 0.88), lower="sarong", lower_col=_c(p, "skirt", d="#24201f"),
                shoe="bare", shoe_col=p.skin, tunic=0.12, loose=True, sleeve_wide=1.25)


def spec_ao_nau(p: CharParams) -> Spec:         # áo nâu cánh + quần ống xắn, chân đất
    top = _c(p, "top", d="#7a5236")
    s = Spec(top, "round", None, "long", cuff=mul(top, 0.86), lower="pants", lower_col=_c(p, "pants", d="#3a2e28"),
             shoe="bare", shoe_col=p.skin, tunic=0.05, loose=True)
    return s


def spec_giap(p: CharParams) -> Spec:           # giáp trụ tướng: thân giáp vảy + váy giáp (vẽ ở móc), ủng
    arm = _c(p, "armor", d="#8a2a24")
    return Spec(_c(p, "plate", d="#b9a26a"), "round", None, "long", sleeve_col=arm, cuff=_c(p, "plate", d="#b9a26a"),
                lower="pants", lower_col=_c(p, "pants", d=mul(arm, 0.7)), shoe="boots", shoe_col=_c(p, "boots", d="#2a1e1a"),
                tunic=0.04, loose=True)


def spec_ao_linh(p: CharParams) -> Spec:        # áo nẹp lính: thân ngắn có huy hiệu tròn, quần + xà cạp
    top = _c(p, "top", d="#b8352a")
    return Spec(top, "round", None, "long", cuff=_c(p, "trim", d="#1f1c22"), lower="pants",
                lower_col=_c(p, "pants", d="#2a2a30"), shoe="shoes", shoe_col=_c(p, "shoes", d="#2a1e1a"),
                belt=_c(p, "belt", d="#1f1c22"), tunic=0.07, loose=True)


OUTFITS = {
    "hoang_bao": spec_hoang_bao,
    "quan_phuc": spec_quan_phuc,
    "giao_linh": spec_giao_linh,
    "cung_phuc": spec_cung_phuc,
    "tu_than": spec_tu_than,
    "ao_nau": spec_ao_nau,
    "giap": spec_giap,
    "ao_linh": spec_ao_linh,
}


# =================================================================== thân áo (móc TORSO)
def _round_collar(c, g, col: str) -> None:
    """Cổ tròn viên lĩnh: viền tròn quanh cổ + đường cài chéo sang nách phải."""
    cx, sy, Hf, nw = g.cx, g.shoulder_y, g.Hf, g.neck_w
    vtop = sy - 0.014 * Hf
    ring = diff(oval(cx, vtop + 0.004 * Hf, nw * 1.75, 0.03 * Hf), oval(cx, vtop - 0.002 * Hf, nw * 1.15, 0.018 * Hf))
    ring = inter(ring, rrect(cx - nw * 3, vtop - 0.004 * Hf, cx + nw * 3, vtop + 0.05 * Hf, 0))
    flat(c, ring, col, d=2, rim=0.2, hl=0.15, bottom=0)
    seam(c, [(cx + nw * 1.5, vtop + 0.02 * Hf), (cx + g.sw * 0.55, sy + 0.05 * Hf), (cx + g.sw * 0.85, sy + 0.09 * Hf)],
         mul(col, 0.85), 0.006 * Hf, 0.9)


def _wrap_collar(c, g, col: str, width: float = 0.014) -> None:
    """Cổ giao lĩnh: hai vạt chéo có nẹp viền (vạt trái đè vạt phải)."""
    cx, sy, Hf, nw = g.cx, g.shoulder_y, g.Hf, g.neck_w
    vtop = sy - 0.014 * Hf
    w = width * Hf
    seam(c, [(cx + nw * 1.3, vtop), (cx + nw * 0.3, sy + 0.04 * Hf), (cx - g.sw * 0.05, sy + 0.07 * Hf)], col, w, 1.0)
    seam(c, [(cx - nw * 1.3, vtop), (cx - nw * 0.2, sy + 0.05 * Hf), (cx + g.sw * 0.35, sy + 0.11 * Hf),
             (cx + g.sw * 0.62, sy + 0.15 * Hf)], col, w, 1.0)
    seam(c, [(cx - nw * 1.3, vtop + w * 0.6), (cx - nw * 0.2, sy + 0.05 * Hf + w * 0.6), (cx + g.sw * 0.35, sy + 0.11 * Hf + w * 0.6)],
         mul(col, 0.7), w * 0.25, 0.6)


def _belt(c, g, col: str, y: float | None = None, jade: str | None = None, h: float = 0.02) -> None:
    cx, Hf = g.cx, g.Hf
    y = g.waist_y - 0.004 * Hf if y is None else y
    hb = h * Hf
    b = rrect(cx - g.hw * 1.12, y - hb / 2, cx + g.hw * 1.12, y + hb / 2, hb * 0.3)
    flat(c, b, col, d=2, rim=0.2, hl=0.18, bottom=0)
    if jade:
        for k in (-0.7, -0.35, 0.0, 0.35, 0.7):
            x = cx + g.hw * k
            c.drawPath(rrect(x - hb * 0.35, y - hb * 0.32, x + hb * 0.35, y + hb * 0.32, hb * 0.12), paint(jade))
            c.drawPath(rrect(x - hb * 0.2, y - hb * 0.22, x + hb * 0.05, y - hb * 0.08, hb * 0.05), paint("#ffffff", 0.5))


def _dragon_badge(c, g, x: float, y: float, r: float, base: str = "#f2c84a", ring: str = "#a3262a") -> None:
    """Hoạ tiết rồng cách điệu trong vòng tròn (xoắn + vảy + mây), không chữ."""
    c.drawPath(circle(x, y, r), paint(ring))
    c.drawPath(circle(x, y, r * 0.86), paint(base))
    body = skia.Path()
    body.moveTo(x - r * 0.55, y + r * 0.35)
    body.cubicTo(x - r * 0.7, y - r * 0.3, x - r * 0.05, y - r * 0.55, x + r * 0.05, y - r * 0.05)
    body.cubicTo(x + r * 0.12, y + r * 0.35, x + r * 0.55, y + r * 0.25, x + r * 0.5, y - r * 0.35)
    c.drawPath(body, pen(ring, r * 0.16))
    c.drawPath(body, pen(lit(base, 0.35), r * 0.05, 0.9))
    c.drawPath(circle(x + r * 0.5, y - r * 0.42, r * 0.12), paint(ring))          # đầu rồng
    c.drawPath(circle(x + r * 0.53, y - r * 0.45, r * 0.035), paint("#fff3c4"))
    for a in range(0, 360, 30):                                                    # viền mây
        rad = math.radians(a)
        c.drawPath(circle(x + math.cos(rad) * r * 0.78, y + math.sin(rad) * r * 0.78, r * 0.05), paint(mul(base, 0.8)))


def _bo_tu(c, g, base: str, border: str = GOLD) -> None:
    """Bổ tử: ô vuông thêu trước ngực (hạc/mây cách điệu)."""
    cx, sy, Hf = g.cx, g.shoulder_y, g.Hf
    w, h = 0.068 * Hf, 0.062 * Hf
    y = sy + 0.115 * Hf
    c.drawPath(rrect(cx - w, y - h, cx + w, y + h, 0.006 * Hf), paint(border))
    c.drawPath(rrect(cx - w * 0.9, y - h * 0.9, cx + w * 0.9, y + h * 0.9, 0.004 * Hf), paint(base))
    # mặt trời + hạc giản lược + sóng
    c.drawPath(circle(cx + w * 0.45, y - h * 0.45, w * 0.13), paint("#e8503a"))
    bird = smooth([(cx - w * 0.5, y + h * 0.1), (cx - w * 0.1, y - h * 0.35), (cx + w * 0.15, y - h * 0.1),
                   (cx + w * 0.35, y - h * 0.3), (cx + w * 0.2, y + h * 0.05), (cx - w * 0.15, y + h * 0.15)], tension=0.35)
    c.drawPath(bird, paint("#f4f2ea"))
    c.drawPath(circle(cx + w * 0.36, y - h * 0.33, w * 0.05), paint("#c8282e"))
    for k in range(3):
        yy = y + h * (0.45 + k * 0.15)
        seam(c, [(cx - w * 0.8, yy), (cx - w * 0.4, yy - h * 0.08), (cx, yy), (cx + w * 0.4, yy - h * 0.08), (cx + w * 0.8, yy)],
             lit(base, 0.35), 0.003 * Hf, 0.9)


def _lamellar(c, g, path: skia.Path, base: str, rows_from: float, rows_to: float, step: float = 0.022) -> None:
    """Giáp vảy: các hàng vảy chữ nhật bo xếp so le trong vùng `path`."""
    Hf = g.Hf
    b = path.getBounds()
    c.save()
    c.clipPath(path, doAntiAlias=True)
    c.drawPath(path, paint(base))
    dk, lt = mul(base, 0.72), lit(base, 0.22)
    y, row = rows_from, 0
    sh, sw = step * Hf, step * Hf * 0.9
    while y < rows_to:
        x = b.left() - (sw * 0.5 if row % 2 else 0)
        while x < b.right():
            scale = rrect(x + 1, y, x + sw - 1, y + sh * 1.25, sw * 0.25)
            c.drawPath(scale, paint(base))
            c.drawPath(scale, pen(dk, 1.3, 0.9))
            c.drawPath(rrect(x + sw * 0.25, y + sh * 0.15, x + sw * 0.5, y + sh * 0.45, sw * 0.1), paint(lt, 0.7))
            x += sw
        y += sh
        row += 1
    c.restore()


def torso_hook(c, g, sp, path, bottom, back) -> None:
    p = g.p
    o = p.outfit_type
    if o not in OUTFITS:
        return
    cx, sy, Hf = g.cx, g.shoulder_y, g.Hf
    if back:
        if o in ("hoang_bao", "quan_phuc", "giao_linh", "cung_phuc"):
            _belt(c, g, p.colors.get("belt", mul(sp.top, 0.7)))
        elif o == "giap":
            _lamellar(c, g, path, sp.top, sy - 0.02 * Hf, bottom + 4)
        return
    if o == "hoang_bao":
        _round_collar(c, g, sp.collar or "#8a1a14")
        _dragon_badge(c, g, cx, sy + 0.1 * Hf, 0.055 * Hf, base=lit(sp.top, 0.15), ring=sp.collar or "#8a1a14")
        for s in (-1, 1):   # rồng nhỏ hai vai
            _dragon_badge(c, g, cx + s * g.sw * 0.62, sy + 0.035 * Hf, 0.024 * Hf, base=lit(sp.top, 0.15),
                          ring=sp.collar or "#8a1a14")
        _belt(c, g, p.colors.get("belt", "#7a1a14"), jade=p.colors.get("jade", JADE))
    elif o == "quan_phuc":
        _round_collar(c, g, sp.collar or mul(sp.top, 0.7))
        _bo_tu(c, g, p.colors.get("bo_tu", "#1f3a5a"))
        _belt(c, g, p.colors.get("belt", "#2a2226"), jade=p.colors.get("jade", "#d9c56a"))
    elif o == "giao_linh":
        _wrap_collar(c, g, sp.collar or "#ece4cf")
        _belt(c, g, p.colors.get("sash", "#2a2226"), h=0.016)
    elif o == "cung_phuc":
        _wrap_collar(c, g, sp.collar or GOLD, 0.016)
        # dải thêu ngang ngực (yếm cao kiểu cung phục)
        y = sy + 0.075 * Hf
        band = rrect(cx - g.sw * 0.82, y - 0.012 * Hf, cx + g.sw * 0.82, y + 0.012 * Hf, 4)
        c.drawPath(inter(band, path), paint(p.colors.get("band", mul(sp.top, 0.8))))
        _belt(c, g, p.colors.get("sash", GOLD), h=0.024)
        for k in (-0.5, 0.0, 0.5):
            c.drawPath(circle(cx + g.hw * k, g.waist_y - 0.004 * Hf, 0.006 * Hf), paint("#fff3c4", 0.9))
    elif o == "tu_than":
        nw = g.neck_w
        vtop = sy - 0.014 * Hf
        yem = poly([(cx - nw * 1.15, vtop + 0.012 * Hf), (cx + nw * 1.15, vtop + 0.012 * Hf), (cx, sy + 0.055 * Hf)])
        c.drawPath(yem, paint(p.colors.get("yem", "#c8323a")))
        c.drawPath(poly([(cx - nw * 1.15, vtop + 0.012 * Hf), (cx + nw * 1.15, vtop + 0.012 * Hf)], close=False),
                   pen(mul(p.colors.get("yem", "#c8323a"), 0.7), 2))
        for s in (-1, 1):   # 2 vạt trước buông
            seam(c, [(cx + s * nw * 1.3, vtop), (cx + s * nw * 0.15, sy + 0.06 * Hf), (cx + s * nw * 0.4, bottom - 2)],
                 mul(sp.top, 0.62), 0.006 * Hf, 0.8)
        _belt(c, g, p.colors.get("sash", "#5aa06a"), h=0.018)
    elif o == "ao_nau":
        seam(c, [(cx - g.neck_w * 1.15, sy - 0.012 * Hf), (cx, sy + 0.004 * Hf), (cx + g.neck_w * 1.15, sy - 0.012 * Hf)],
             mul(sp.top, 0.7), 0.005 * Hf)
        seam(c, [(cx, sy + 0.004 * Hf), (cx, bottom - 4)], mul(sp.top, 0.66), 1.4, 0.7, curve=False)
        for i in range(4):
            by = sy + 0.03 * Hf + i * 0.042 * Hf
            if by < bottom - 0.01 * Hf:
                c.drawPath(circle(cx, by, 0.004 * Hf), paint(lit(sp.top, 0.3)))
        if "sash" in p.colors:
            _belt(c, g, p.colors["sash"], h=0.016)
    elif o == "giap":
        _lamellar(c, g, path, sp.top, sy - 0.02 * Hf, bottom + 4)
        mirror = p.colors.get("mirror", "#d9dde2")       # hộ tâm kính
        for s in (-1, 1):
            x, y = cx + s * g.sw * 0.38, sy + 0.085 * Hf
            c.drawPath(circle(x, y, 0.034 * Hf), paint(GOLD_DK))
            c.drawPath(circle(x, y, 0.028 * Hf), paint(mirror))
            c.drawPath(circle(x - 0.008 * Hf, y - 0.008 * Hf, 0.008 * Hf), paint("#ffffff", 0.7))
        # cổ giáp + dây chéo
        seam(c, [(cx - g.neck_w * 1.4, sy - 0.01 * Hf), (cx, sy + 0.012 * Hf), (cx + g.neck_w * 1.4, sy - 0.01 * Hf)],
             p.colors.get("armor", "#8a2a24"), 0.014 * Hf)
        _belt(c, g, p.colors.get("belt", "#3a2418"), h=0.026)
        c.drawPath(circle(cx, g.waist_y - 0.004 * Hf, 0.02 * Hf), paint(GOLD))
        c.drawPath(circle(cx, g.waist_y - 0.004 * Hf, 0.012 * Hf), paint(GOLD_DK))
    elif o == "ao_linh":
        seam(c, [(cx - g.neck_w * 1.15, sy - 0.012 * Hf), (cx, sy + 0.004 * Hf), (cx + g.neck_w * 1.15, sy - 0.012 * Hf)],
             sp.cuff or "#1f1c22", 0.01 * Hf)
        seam(c, [(cx, sy + 0.004 * Hf), (cx, bottom - 4)], sp.cuff or "#1f1c22", 0.008 * Hf, 0.9, curve=False)
        x, y, r = cx - g.sw * 0.02, sy + 0.1 * Hf, 0.045 * Hf      # huy hiệu tròn (không chữ)
        c.drawPath(circle(x, y, r), paint(p.colors.get("badge_ring", "#1f1c22")))
        c.drawPath(circle(x, y, r * 0.82), paint(p.colors.get("badge", "#efe6cf")))
        st = poly([(x + math.cos(math.radians(-90 + k * 36)) * (r * 0.5 if k % 2 == 0 else r * 0.22),
                        y + math.sin(math.radians(-90 + k * 36)) * (r * 0.5 if k % 2 == 0 else r * 0.22)) for k in range(10)])
        c.drawPath(st, paint(p.colors.get("badge_mark", "#b8282a")))
        c.drawPath(rrect(cx - g.hw * 1.12, bottom - 0.02 * Hf, cx + g.hw * 1.12, bottom + 1, 2), paint(sp.cuff or "#1f1c22"))


# =================================================================== vạt dưới (móc PELVIS)
def _robe_path(g, sp) -> tuple[skia.Path, float, float]:
    Hf, cx, hw = g.Hf, g.cx, g.hw
    top = g.waist_y - 0.012 * Hf
    hem = g.ankle_y - 0.01 * Hf
    fl = 1.45 if sp.lower == "robe" else 1.22
    sk = smooth([(cx - hw * 1.08, top - 0.02 * Hf), (cx - hw * 1.2, (top + hem) / 2), (cx - hw * fl, hem),
                 (cx, hem + 4), (cx + hw * fl, hem), (cx + hw * 1.2, (top + hem) / 2), (cx + hw * 1.08, top - 0.02 * Hf)],
                tension=0.25)
    return sk, top, hem


def pelvis_hook(c, g, sp, back) -> None:
    p = g.p
    o = p.outfit_type
    if o not in OUTFITS:
        return
    Hf, cx, hw = g.Hf, g.cx, g.hw
    if sp.lower in ("robe", "sarong"):
        sk, top, hem = _robe_path(g, sp)
        c.save()
        c.clipPath(sk, doAntiAlias=True)
        if o == "hoang_bao":   # chân áo sóng nước (thuỷ ba) nhiều màu
            cols = [p.colors.get("wave1", "#2f5f9a"), p.colors.get("wave2", "#f2ead8"), p.colors.get("wave3", "#3a8a6a")]
            band_h = 0.1 * Hf
            for k in range(9):
                x0 = cx - hw * 2 + k * hw * 0.5
                c.drawPath(poly([(x0, hem + 4), (x0 + hw * 0.25, hem + 4), (x0 + hw * 0.4, hem - band_h),
                                 (x0 + hw * 0.15, hem - band_h)]), paint(cols[k % 3]))
            for k in range(-4, 5):
                x = cx + k * hw * 0.32
                c.drawPath(circle(x, hem - band_h, hw * 0.16), paint(cols[1]))
                c.drawPath(circle(x, hem - band_h, hw * 0.16), pen(cols[0], 2.2))
            c.drawPath(rrect(cx - hw * 2, hem - band_h - 0.012 * Hf, cx + hw * 2, hem - band_h - 0.004 * Hf, 0),
                       paint(sp.collar or "#8a1a14"))
        elif o in ("quan_phuc", "giao_linh", "cung_phuc"):
            trim = sp.collar if o != "quan_phuc" else mul(sp.top, 0.78)
            c.drawPath(rrect(cx - hw * 2, hem - 0.03 * Hf, cx + hw * 2, hem + 6, 0), paint(trim or mul(sp.top, 0.7)))
            if o == "cung_phuc":
                for k in range(-6, 7):
                    c.drawPath(circle(cx + k * hw * 0.26, hem - 0.015 * Hf, 0.005 * Hf), paint(mul(trim or GOLD, 0.7)))
        c.restore()
        if not back and o in ("hoang_bao", "quan_phuc"):   # vạt áo cài chéo
            seam(c, [(cx + hw * 0.55, top), (cx + hw * 0.9, hem - 0.02 * Hf)], mul(sp.lower_col, 0.6), 2.2, 0.7, curve=False)
        if o in ("cung_phuc", "tu_than", "giao_linh") and not back:   # dải thắt lưng buông
            sc = p.colors.get("sash", GOLD if o == "cung_phuc" else ("#5aa06a" if o == "tu_than" else "#2a2226"))
            for s, ln in ((-1, 0.26), (1, 0.22)):
                x = cx + s * hw * 0.25
                rib = capsule(x, top + 0.02 * Hf, x + s * hw * 0.12, top + ln * Hf, 0.012 * Hf, 0.016 * Hf)
                flat(c, rib, sc, d=2, rim=0.2, hl=0.15, bottom=0)
    if o == "giap":   # váy giáp hai mảnh tới gối
        top = g.waist_y + 0.005 * Hf
        bot = g.knee_y + 0.01 * Hf
        for s in (-1, 1):
            flap = smooth([(cx + s * hw * 0.05, top), (cx + s * hw * 1.18, top), (cx + s * hw * 1.4, bot),
                           (cx + s * hw * 0.05, bot + 0.01 * Hf)], tension=0.15)
            _lamellar(c, g, flap, p.colors.get("plate", "#b9a26a"), top, bot + 8, step=0.02)
            c.drawPath(flap, pen(mul(p.colors.get("plate", "#b9a26a"), 0.55), 2.2))
        trim = p.colors.get("armor", "#8a2a24")
        c.drawPath(rrect(cx - hw * 1.42, bot - 0.004 * Hf, cx + hw * 1.42, bot + 0.012 * Hf, 3), paint(trim))
        if not back:   # mặt thú che bụng (tròn, cách điệu)
            x, y = cx, top + 0.035 * Hf
            c.drawPath(circle(x, y, 0.03 * Hf), paint(GOLD))
            c.drawPath(circle(x - 0.01 * Hf, y - 0.004 * Hf, 0.005 * Hf), paint(GOLD_DK))
            c.drawPath(circle(x + 0.01 * Hf, y - 0.004 * Hf, 0.005 * Hf), paint(GOLD_DK))
            c.drawPath(oval(x, y + 0.012 * Hf, 0.012 * Hf, 0.005 * Hf), paint(GOLD_DK))
    if o == "ao_linh" and "puttees" in p.accessories:
        pass


# =================================================================== mũ / khăn (móc HEAD)
def _hat_crown_band(c, g, col, v0=-0.55, v1=-0.35, w=1.08) -> None:
    band = smooth(g.pts([(-w, v1), (-w, v0), (0, v0 - 0.06), (w, v0), (w, v1), (0, v1 + 0.05)]), tension=0.3)
    flat(c, band, col, d=0.05 * g.rx, rim=0.2, hl=0.2, bottom=0)


def hat_xung_thien(c, g, back) -> None:
    """Mũ xung thiên: thân mũ vàng tròn cao, đai đỏ, 2 cánh chuồn dựng ngược lên phía sau."""
    p = g.p
    hc = p.colors.get("hat", "#e2b43a")
    dk = mul(hc, 0.72)
    for s in (-1, 1):   # cánh dựng (phía sau thân mũ)
        wing = smooth(g.pts([(s * 0.4, -1.1), (s * 0.85, -1.55), (s * 1.4, -1.95), (s * 1.7, -1.92), (s * 1.55, -1.65),
                             (s * 1.1, -1.3), (s * 0.8, -1.0)]), tension=0.35)
        flat(c, wing, hc, d=0.1 * g.rx, rim=0.25, hl=0.2, bottom=0)
        seam(c, g.pts([(s * 0.6, -1.15), (s * 1.1, -1.6), (s * 1.55, -1.85)]), dk, g.rx * 0.035, 0.8)
        for k in range(3):
            c.drawPath(circle(*g.P(s * (0.85 + k * 0.25), -1.35 - k * 0.2), g.rx * 0.045), paint(lit(hc, 0.35)))
    crown = smooth(g.pts([(-1.08, -0.35), (-1.12, -0.9), (-0.85, -1.38), (0, -1.55), (0.85, -1.38), (1.12, -0.9),
                          (1.08, -0.35), (0, -0.3)]), tension=0.4)
    flat(c, crown, hc, d=0.18 * g.rx, rim=0.3, hl=0.22)
    c.save()
    c.clipPath(crown, doAntiAlias=True)
    for v in (-1.2, -1.0, -0.82):
        seam(c, g.pts([(-1.2, v + 0.06), (0, v - 0.04), (1.2, v + 0.06)]), dk, g.rx * 0.025, 0.7)
    c.restore()
    _hat_crown_band(c, g, p.colors.get("hat_band", "#a3262a"))
    if not back:
        c.drawPath(circle(*g.P(0, -0.47), g.rx * 0.12), paint("#e8503a"))           # ngọc giữa trán
        c.drawPath(circle(*g.P(-0.03, -0.5), g.rx * 0.04), paint("#ffd6c4"))
        for u in (-0.6, 0.6):
            c.drawPath(circle(*g.P(u, -0.45), g.rx * 0.06), paint(lit(hc, 0.3)))
        c.drawPath(circle(*g.P(0, -1.12), g.rx * 0.14), paint("#e8503a"))           # trân châu đỉnh
        c.drawPath(circle(*g.P(-0.04, -1.16), g.rx * 0.05), paint("#ffd6c4"))


def hat_canh_chuon(c, g, back) -> None:
    """Mũ cánh chuồn (quan văn): mũ đen hai tầng, 2 cánh bầu dục chĩa ngang hai bên."""
    hc = g.p.colors.get("hat", BLACK_HAT)
    for s in (-1, 1):
        stem = capsule(*g.P(s * 0.6, -1.05), *g.P(s * 1.55, -1.18), g.rx * 0.05, g.rx * 0.04)
        c.drawPath(stem, paint(mul(hc, 1.0)))
        wing = oval(*g.P(s * 1.8, -1.22), 0.42 * g.rx, 0.2 * g.ry)
        flat(c, wing, lit(hc, 0.12), d=0.06 * g.rx, rim=0.25, hl=0.25, bottom=0)
        c.drawPath(oval(*g.P(s * 1.8, -1.22), 0.3 * g.rx, 0.1 * g.ry), pen(lit(hc, 0.35), g.rx * 0.02, 0.6))
    back_tier = smooth(g.pts([(-0.75, -1.0), (-0.72, -1.5), (0, -1.62), (0.72, -1.5), (0.75, -1.0)]), tension=0.35)
    flat(c, back_tier, lit(hc, 0.06), d=0.1 * g.rx, rim=0.25, hl=0.15)
    front = smooth(g.pts([(-1.1, -0.38), (-1.12, -0.85), (-0.8, -1.12), (0, -1.18), (0.8, -1.12), (1.12, -0.85),
                          (1.1, -0.38), (0, -0.32)]), tension=0.4)
    flat(c, front, hc, d=0.16 * g.rx, rim=0.3, hl=0.12)
    seam(c, g.pts([(-1.05, -0.5), (0, -0.56), (1.05, -0.5)]), lit(hc, 0.25), g.rx * 0.03, 0.7)


def hat_mien(c, g, back) -> None:
    """Mũ miện: mũ đen + tấm miện phẳng trên đỉnh (mặt dưới đỏ), chuỗi hạt rủ trước/sau."""
    p = g.p
    hc = p.colors.get("hat", "#1d1b20")
    cap = smooth(g.pts([(-1.04, -0.38), (-1.06, -0.9), (-0.7, -1.3), (0, -1.38), (0.7, -1.3), (1.06, -0.9),
                        (1.04, -0.38), (0, -0.32)]), tension=0.4)
    flat(c, cap, hc, d=0.15 * g.rx, rim=0.3, hl=0.15)
    _hat_crown_band(c, g, p.colors.get("hat_band", GOLD), -0.52, -0.38, 1.06)
    # tấm miện (phối cảnh hơi thấy mặt dưới)
    l, r = g.U(-1.75), g.U(1.75)
    y0, y1 = g.V(-1.62), g.V(-1.45)
    c.drawPath(rrect(l, y0, r, y1, g.rx * 0.05), paint(hc))
    c.drawPath(rrect(l, y1 - (y1 - y0) * 0.35, r, y1, g.rx * 0.03), paint("#a3262a"))
    c.drawPath(rrect(g.U(-0.12), g.V(-1.45), g.U(0.12), g.V(-1.25), 2), paint(GOLD))
    beads = ["#e8503a", "#f2c84a", "#4fa37a", "#3a78c2", "#f4f2ea"]
    for k in range(9):   # chuỗi hạt (lưu) trước mặt — ngắn, không che mắt
        x = l + (r - l) * (k + 0.5) / 9
        for j in range(4 if back else 3):
            c.drawPath(circle(x, y1 + g.ry * (0.1 + j * 0.13), g.rx * 0.045), paint(beads[(k + j) % len(beads)]))
        c.drawPath(poly([(x, y1), (x, y1 + g.ry * 0.42)], close=False), pen("#3a2a22", 1.2, 0.6))
    if not back:
        c.drawPath(circle(*g.P(0, -0.86), g.rx * 0.11), paint(GOLD))


def hat_o_sa(c, g, back) -> None:
    """Mũ ô sa cánh dài (quan Trung Hoa): mũ đen gù sau, 2 cánh dẹt rất dài nằm ngang."""
    hc = g.p.colors.get("hat", BLACK_HAT)
    for s in (-1, 1):
        u0, u1 = sorted((s * 0.6, s * 2.6))
        wing = rrect(g.U(u0), g.V(-1.2), g.U(u1), g.V(-1.08), g.rx * 0.04)
        flat(c, wing, lit(hc, 0.08), d=0.02 * g.rx, rim=0.2, hl=0.25, bottom=0)
        e0, e1 = sorted((s * 2.45, s * 2.6))
        c.drawPath(rrect(g.U(e0), g.V(-1.22), g.U(e1), g.V(-1.06), g.rx * 0.03), paint(mul(hc, 0.8)))
    hump = smooth(g.pts([(-0.7, -1.0), (-0.68, -1.48), (0, -1.6), (0.68, -1.48), (0.7, -1.0)]), tension=0.35)
    flat(c, hump, lit(hc, 0.05), d=0.1 * g.rx, rim=0.25, hl=0.15)
    front = smooth(g.pts([(-1.1, -0.38), (-1.12, -0.85), (-0.8, -1.1), (0, -1.15), (0.8, -1.1), (1.12, -0.85),
                          (1.1, -0.38), (0, -0.32)]), tension=0.4)
    flat(c, front, hc, d=0.16 * g.rx, rim=0.3, hl=0.12)


def hat_khan_xep(c, g, back) -> None:
    """Khăn xếp (khăn đóng): vành khăn đen quấn nhiều nếp quanh đầu."""
    hc = g.p.colors.get("hat", "#1d1b20")
    shell = smooth(g.pts([(-1.12, -0.3), (-1.14, -0.82), (-0.82, -1.2), (0, -1.28), (0.82, -1.2), (1.14, -0.82),
                          (1.12, -0.3), (0, -0.4)]), tension=0.4)
    flat(c, shell, hc, d=0.15 * g.rx, rim=0.3, hl=0.12)
    c.save()
    c.clipPath(shell, doAntiAlias=True)
    for k in range(6):
        v = -0.42 - k * 0.14
        seam(c, g.pts([(-1.2, v + 0.04 + (k % 2) * 0.03), (0, v - 0.08), (1.2, v + 0.04 - (k % 2) * 0.03)]),
             lit(hc, 0.28), g.rx * 0.035, 0.8)
    c.restore()
    if not back:   # nếp chéo chữ nhân trước trán
        seam(c, g.pts([(-0.35, -0.42), (0.05, -0.95)]), lit(hc, 0.35), g.rx * 0.04, 0.8, curve=False)
        seam(c, g.pts([(0.35, -0.42), (-0.05, -0.95)]), lit(hc, 0.2), g.rx * 0.04, 0.8, curve=False)


def hat_khan_mo_qua(c, g, back) -> None:
    """Khăn mỏ quạ (phụ nữ Bắc Bộ): khăn đen trùm đầu, chóp nhọn trước trán, hai vạt buông hai bên."""
    hc = g.p.colors.get("hat", "#24201f")
    for s in (-1, 1):
        flap = smooth(g.pts([(s * 1.0, -0.6), (s * 1.18, 0.1), (s * 1.1, 0.55), (s * 0.92, 0.5), (s * 0.95, -0.2)]),
                      tension=0.35)
        flat(c, flap, hc, d=0.06 * g.rx, rim=0.2, hl=0.1, bottom=0)
    shell = smooth(g.pts([(-1.1, -0.35), (-1.12, -0.85), (-0.75, -1.22), (-0.1, -1.3), (0, -1.55), (0.1, -1.3),
                          (0.75, -1.22), (1.12, -0.85), (1.1, -0.35), (0, -0.48)]), tension=0.3)
    flat(c, shell, hc, d=0.14 * g.rx, rim=0.3, hl=0.15)
    seam(c, g.pts([(-1.0, -0.45), (0, -0.55), (1.0, -0.45)]), lit(hc, 0.25), g.rx * 0.03, 0.7)


def hat_non_la(c, g, back) -> None:
    """Nón lá: hình nón rộng vành, các vòng nan, quai."""
    hc = g.p.colors.get("hat", "#e6cf8f")
    if not back:
        for s in (-1, 1):
            seam(c, g.pts([(s * 1.05, -0.4), (s * 0.95, 0.4), (s * 0.55, 0.95)]), g.p.colors.get("strap", "#c8323a"),
                 g.rx * 0.05, 0.9)
    cone = poly(g.pts([(-2.0, -0.42), (0, -1.75), (2.0, -0.42)]))
    cone = union(cone, oval(*g.P(0, -0.42), 2.0 * g.rx, 0.12 * g.ry))
    flat(c, cone, hc, d=0.35 * g.rx, rim=0.25, hl=0.2, bottom=0.05)
    c.save()
    c.clipPath(cone, doAntiAlias=True)
    for k in range(1, 8):
        t = k / 8
        v = -1.75 + (1.75 - 0.42) * t
        seam(c, g.pts([(-2.0 * t, v + 0.03), (0, v + 0.12 * t), (2.0 * t, v + 0.03)]), mul(hc, 0.8), g.rx * 0.022, 0.7)
    c.restore()


def hat_non_dau(c, g, back) -> None:
    """Nón dấu (lính): nón chóp sơn đen vành nhỏ, chóp nhọn cao + tua đỏ."""
    hc = g.p.colors.get("hat", "#2a2224")
    cone = smooth(g.pts([(-1.45, -0.5), (-0.6, -1.0), (-0.12, -1.6), (0, -1.75), (0.12, -1.6), (0.6, -1.0),
                         (1.45, -0.5), (0, -0.42)]), tension=0.25)
    flat(c, cone, hc, d=0.25 * g.rx, rim=0.25, hl=0.25)
    c.drawPath(oval(*g.P(0, -0.52), 1.45 * g.rx, 0.12 * g.ry), paint(mul(hc, 0.8)))
    seam(c, g.pts([(-1.2, -0.58), (0, -0.66), (1.2, -0.58)]), g.p.colors.get("hat_band", "#c8323a"), g.rx * 0.06, 0.95)
    tip = g.P(0, -1.75)
    c.drawPath(rrect(tip[0] - g.rx * 0.05, tip[1] - g.ry * 0.3, tip[0] + g.rx * 0.05, tip[1], 2), paint(GOLD))
    for k in range(5):
        c.drawPath(poly([(tip[0], tip[1] - g.ry * 0.28), (tip[0] + (k - 2) * g.rx * 0.07, tip[1] - g.ry * 0.05)], close=False),
                   pen("#c8282e", g.rx * 0.05))


def hat_mu_tru(c, g, back) -> None:
    """Mũ trụ (tướng): mũ kim loại tròn, che tai hai bên, chóp + chùm lông đỏ."""
    p = g.p
    hc = p.colors.get("helm", "#b9a26a")
    plume = p.colors.get("plume", "#c8282e")
    for s in (-1, 1):   # che tai / gáy
        guard = smooth(g.pts([(s * 1.0, -0.45), (s * 1.22, -0.1), (s * 1.2, 0.45), (s * 0.95, 0.5), (s * 0.95, -0.1)]),
                       tension=0.3)
        _lam = guard
        flat(c, _lam, p.colors.get("armor", "#8a2a24"), d=0.05 * g.rx, rim=0.2, hl=0.15, bottom=0)
        for v in (-0.05, 0.15, 0.35):
            seam(c, g.pts([(s * 0.98, v), (s * 1.18, v + 0.05)]), mul(p.colors.get("armor", "#8a2a24"), 0.7), g.rx * 0.02, 0.8,
                 curve=False)
    # chùm lông
    top = g.P(0, -1.62)
    for k in range(7):
        a = math.radians(-90 + (k - 3) * 14)
        x2, y2 = top[0] + math.cos(a) * g.rx * 0.9, top[1] + math.sin(a) * g.rx * 1.0
        c.drawPath(capsule(top[0], top[1], x2, y2, g.rx * 0.06, g.rx * 0.11), paint(plume if k % 2 else mul(plume, 0.85)))
    c.drawPath(rrect(top[0] - g.rx * 0.07, top[1], top[0] + g.rx * 0.07, top[1] + g.ry * 0.3, 3), paint(GOLD))
    dome = smooth(g.pts([(-1.12, -0.4), (-1.12, -0.95), (-0.75, -1.36), (0, -1.48), (0.75, -1.36), (1.12, -0.95),
                         (1.12, -0.4), (0, -0.34)]), tension=0.4)
    flat(c, dome, hc, d=0.18 * g.rx, rim=0.3, hl=0.25, edge=0.3)
    c.save()
    c.clipPath(dome, doAntiAlias=True)
    for u in (-0.55, 0.0, 0.55):
        seam(c, g.pts([(u * 1.4, -0.35), (u, -1.0), (u * 0.3, -1.5)]), mul(hc, 0.7), g.rx * 0.03, 0.7)
    c.restore()
    if not back:
        brim = smooth(g.pts([(-1.15, -0.44), (0, -0.52), (1.15, -0.44), (1.0, -0.32), (0, -0.36), (-1.0, -0.32)]), tension=0.4)
        flat(c, brim, mul(hc, 0.85), d=0.05 * g.rx, rim=0.2, hl=0.3, bottom=0)
        c.drawPath(circle(*g.P(0, -0.7), g.rx * 0.1), paint(plume))


def hat_phuong_quan(c, g, back) -> None:
    """Phượng quan (hoàng hậu): vương miện vàng, cánh phượng hai bên, trâm ngọc, tua ngọc rủ."""
    gold = g.p.colors.get("hat", "#e0b43c")
    for s in (-1, 1):   # cánh phượng
        wing = smooth(g.pts([(s * 0.6, -1.0), (s * 1.3, -1.35), (s * 1.75, -1.25), (s * 1.55, -1.05), (s * 1.75, -0.9),
                             (s * 1.25, -0.82), (s * 0.9, -0.7)]), tension=0.3)
        flat(c, wing, gold, d=0.06 * g.rx, rim=0.2, hl=0.25, bottom=0)
        for k in range(3):
            c.drawPath(circle(*g.P(s * (1.0 + k * 0.22), -1.08 + k * 0.05), g.rx * 0.05), paint("#4fa3c8"))
        for k in range(3):   # tua ngọc
            x, y = g.P(s * (1.55 - k * 0.12), -0.92)
            for j in range(4):
                c.drawPath(circle(x, y + g.ry * (0.1 + j * 0.14), g.rx * 0.035), paint("#f4f2ea" if j % 2 else "#e8503a"))
    base = smooth(g.pts([(-1.0, -0.62), (-1.0, -1.05), (-0.6, -1.4), (0, -1.6), (0.6, -1.4), (1.0, -1.05),
                         (1.0, -0.62), (0, -0.7)]), tension=0.35)
    flat(c, base, gold, d=0.15 * g.rx, rim=0.3, hl=0.3)
    c.save()
    c.clipPath(base, doAntiAlias=True)
    for k in range(-3, 4):
        c.drawPath(poly(g.pts([(k * 0.3 - 0.1, -0.64), (k * 0.3, -1.0), (k * 0.3 + 0.1, -0.64)])), paint(mul(gold, 0.82)))
    c.restore()
    if not back:
        c.drawPath(circle(*g.P(0, -1.12), g.rx * 0.16), paint("#e8503a"))
        c.drawPath(circle(*g.P(-0.05, -1.16), g.rx * 0.05), paint("#ffd6c4"))
        for u in (-0.55, 0.55):
            c.drawPath(circle(*g.P(u, -0.95), g.rx * 0.09), paint("#4fa37a"))


def hat_tieu_quan(c, g, back) -> None:
    """Tiểu quan: mũ nhỏ cài trên búi tóc đỉnh đầu + trâm ngang (nho sĩ / quân sư Trung Hoa)."""
    hc = g.p.colors.get("hat", "#2a2224")
    cap = smooth(g.pts([(-0.38, -1.05), (-0.42, -1.4), (-0.2, -1.62), (0.2, -1.62), (0.42, -1.4), (0.38, -1.05)]),
                 tension=0.3)
    flat(c, cap, hc, d=0.05 * g.rx, rim=0.2, hl=0.25)
    c.drawPath(poly([g.P(-0.75, -1.3), g.P(0.75, -1.38)], close=False), pen(g.p.colors.get("pin", GOLD), g.rx * 0.06))
    c.drawPath(circle(*g.P(0.75, -1.38), g.rx * 0.07), paint(g.p.colors.get("pin", GOLD)))


def hat_tram_cai(c, g, back) -> None:
    """Trâm cài + hoa trên búi tóc (thiếu nữ / cung nữ)."""
    pc = g.p.colors.get("pin", GOLD)
    a, b = g.P(-0.7, -1.25), g.P(0.75, -1.55)
    c.drawPath(poly([a, b], close=False), pen(mul(pc, 0.75), g.rx * 0.05))
    c.drawPath(circle(*b, g.rx * 0.09), paint(pc))
    fl = g.p.colors.get("flower", "#e86a8a")
    x, y = g.P(-0.62, -1.15)
    for k in range(5):
        r = math.radians(k * 72)
        c.drawPath(circle(x + math.cos(r) * g.rx * 0.1, y + math.sin(r) * g.rx * 0.1, g.rx * 0.08), paint(fl))
    c.drawPath(circle(x, y, g.rx * 0.06), paint("#f8e08a"))
    for j in range(3):
        c.drawPath(circle(b[0] + g.rx * 0.05, b[1] + g.ry * (0.15 + j * 0.12), g.rx * 0.035), paint("#f4f2ea"))


HATS = {
    "mu_xung_thien": (hat_xung_thien, 1.5),
    "mu_canh_chuon": (hat_canh_chuon, 0.75),
    "mu_mien": (hat_mien, 0.85),
    "mu_o_sa": (hat_o_sa, 0.75),
    "khan_xep": (hat_khan_xep, 0.3),
    "khan_mo_qua": (hat_khan_mo_qua, 0.45),
    "non_la": (hat_non_la, 0.95),
    "non_dau": (hat_non_dau, 0.95),
    "mu_tru": (hat_mu_tru, 1.4),
    "phuong_quan": (hat_phuong_quan, 0.85),
    "tieu_quan": (hat_tieu_quan, 0.75),
    "tram_cai": (hat_tram_cai, 0.6),
}


def head_hook(c, g, back) -> None:
    for name in g.p.accessories:
        h = HATS.get(name)
        if h:
            h[0](c, g, back)


# =================================================================== râu (móc FACE)
def face_hook(c, g) -> None:
    p = g.p
    fh = p.facial_hair
    if fh not in ("long_beard", "long_mustache"):
        return
    fu = g.fu
    bc = p.colors.get("beard") or (p.brow_color or p.hair_color)
    mus = smooth(g.pts([(fu - 0.36, 0.6), (fu - 0.12, 0.49), (fu, 0.52), (fu + 0.12, 0.49), (fu + 0.36, 0.6),
                        (fu + 0.24, 0.62), (fu, 0.57), (fu - 0.24, 0.62)]), tension=0.4)
    c.drawPath(mus, paint(bc))
    for s in (-1, 1):   # ria rủ hai bên khoé miệng
        tail = capsule(*g.P(fu + s * 0.32, 0.6), *g.P(fu + s * 0.42, 1.0 if fh == "long_beard" else 1.15),
                       g.rx * 0.045, g.rx * 0.02)
        c.drawPath(tail, paint(bc))
    if fh == "long_beard":
        beard = smooth(g.pts([(fu - 0.18, 0.84), (fu, 0.86), (fu + 0.18, 0.84), (fu + 0.16, 1.2), (fu + 0.06, 1.6),
                              (fu, 1.72), (fu - 0.06, 1.6), (fu - 0.16, 1.2)]), tension=0.4)
        flat(c, beard, bc, d=0.04 * g.rx, rim=0.2, hl=0.05, bottom=0)
        for k in (-0.08, 0.0, 0.08):
            seam(c, g.pts([(fu + k, 0.95), (fu + k * 0.6, 1.5)]), lit(bc, 0.25) if bc != "#ecebe6" else "#c9c8c2",
                 g.rx * 0.015, 0.6)


# =================================================================== đăng ký
_REGISTERED = False


def register() -> None:
    global _REGISTERED
    if _REGISTERED:
        return
    pg.EXTRA_OUTFITS.update(OUTFITS)
    pg.EXTRA_FACIAL_HAIR.update({"long_beard", "long_mustache"})
    pg.HEAD_HOOKS.append(head_hook)
    pg.FACE_HOOKS.append(face_hook)
    pg.TORSO_HOOKS.append(torso_hook)
    pg.PELVIS_HOOKS.append(pelvis_hook)
    pg.TALL_HATS.update({k: v[1] for k, v in HATS.items()})
    _REGISTERED = True


# =================================================================== danh sách nhân vật
# meta: label, era ("viet" | "trung"), roles (từ khoá vai), tags (tìm kiếm), voice gender theo params.gender
CHARACTERS: dict[str, dict] = {
    # ---------------- Việt Nam
    "vua_viet": {
        "label": "Vua Việt (hoàng bào, mũ xung thiên)", "era": "viet",
        "roles": ["vua", "hoàng đế", "nhà vua", "thiên tử", "bệ hạ", "hoàng thượng", "quân vương"],
        "params": dict(gender="male", age="adult", skin="#e2b08a", hair_style="short_side_part", outfit_type="hoang_bao",
                       accessories=["mu_xung_thien"], facial_hair="long_mustache", blush=0.3,
                       colors={"robe": "#e8a92a", "trim": "#8a1a14", "shoes": "#3a1a14"}),
    },
    "hoang_hau_viet": {
        "label": "Hoàng hậu Việt (phượng quan)", "era": "viet",
        "roles": ["hoàng hậu", "hoàng thái hậu", "thái hậu", "nữ hoàng", "công chúa", "phi tần", "quý phi", "nương nương"],
        "params": dict(gender="female", age="adult", skin="#f0cfb2", hair_style="bun", outfit_type="cung_phuc",
                       accessories=["phuong_quan"], lip_color="#c8404a",
                       colors={"robe": "#c8323a", "skirt": "#e8a92a", "trim": "#f2c84a", "sash": "#3a78c2"}),
    },
    "quan_van_viet": {
        "label": "Quan văn Việt (mũ cánh chuồn, bổ tử)", "era": "viet",
        "roles": ["quan", "đại thần", "tể tướng", "thượng thư", "thái sư", "quan văn", "triều thần", "tiến sĩ",
                  "trạng nguyên", "thừa tướng"],
        "params": dict(gender="male", age="old", skin="#ddb08a", hair_style="grey_short", hair_color="#bdbab4",
                       outfit_type="quan_phuc", accessories=["mu_canh_chuon"], facial_hair="long_beard",
                       colors={"robe": "#a3262a", "bo_tu": "#1f3a5a", "beard": "#ecebe6"}),
    },
    "tuong_viet": {
        "label": "Tướng Việt (giáp trụ, mũ trụ)", "era": "viet",
        "roles": ["tướng", "tướng quân", "đại tướng", "nguyên soái", "chủ tướng", "anh hùng", "đô đốc", "tiết chế"],
        "params": dict(gender="male", age="adult", skin="#c9926a", hair_style="short_side_part", build="heavy",
                       outfit_type="giap", accessories=["mu_tru"], facial_hair="long_mustache",
                       colors={"plate": "#b9a26a", "armor": "#8a2a24", "helm": "#c9b27a", "plume": "#c8282e",
                               "pants": "#4a1a18", "boots": "#2a1e1a"}),
    },
    "linh_viet": {
        "label": "Lính Việt (nón dấu, áo nẹp đỏ)", "era": "viet",
        "roles": ["lính", "quân lính", "binh lính", "quân sĩ", "nghĩa quân", "binh sĩ", "quân ta", "vệ binh", "thị vệ"],
        "params": dict(gender="male", age="young", skin="#c9926a", hair_style="buzz", outfit_type="ao_linh",
                       accessories=["non_dau"], colors={"top": "#b8352a", "trim": "#1f1c22", "pants": "#2a2a30"}),
    },
    "nong_dan_viet": {
        "label": "Nông dân Việt (nón lá, áo nâu)", "era": "viet",
        "roles": ["nông dân", "dân làng", "người dân", "dân", "lão nông", "phu", "ngư dân", "trai làng", "bá tánh"],
        "params": dict(gender="male", age="adult", skin="#b07e56", hair_style="buzz", outfit_type="ao_nau",
                       accessories=["non_la"], colors={"top": "#7a5236", "pants": "#3a2e28", "sash": "#a33a2a"}),
    },
    "thon_nu_viet": {
        "label": "Thôn nữ Việt (áo tứ thân, khăn mỏ quạ)", "era": "viet",
        "roles": ["cô gái", "thôn nữ", "thiếu nữ", "nàng", "cô thôn nữ", "vợ", "người con gái", "nữ"],
        "params": dict(gender="female", age="young", skin="#ecc3a0", hair_style="short_side_part", outfit_type="tu_than",
                       accessories=["khan_mo_qua"], lip_color="#c8404a",
                       colors={"top": "#8a5a3a", "yem": "#c8323a", "skirt": "#24201f", "sash": "#5aa06a"}),
    },
    "nho_si_viet": {
        "label": "Nho sĩ Việt (áo giao lĩnh, khăn xếp)", "era": "viet",
        "roles": ["nho sĩ", "thư sinh", "sĩ tử", "thầy đồ", "học trò", "văn nhân", "ẩn sĩ", "thầy giáo", "mưu sĩ"],
        "params": dict(gender="male", age="young", skin="#e6bb94", hair_style="short_side_part", outfit_type="giao_linh",
                       accessories=["khan_xep"], colors={"robe": "#2f4a6a", "trim": "#ece4cf", "sash": "#ece4cf"}),
    },
    "ba_lao_viet": {
        "label": "Bà lão Việt (áo nâu, khăn vấn)", "era": "viet",
        "roles": ["bà lão", "bà cụ", "mẹ", "bà", "người mẹ", "lão bà", "bà già"],
        "params": dict(gender="female", age="old", skin="#d8a882", hair_style="bun", hair_color="#bdbab4",
                       outfit_type="ao_nau", accessories=["khan_mo_qua"],
                       colors={"top": "#6a4a32", "pants": "#24201f", "hat": "#3a2e2a"}),
    },
    # ---------------- Trung Quốc
    "hoang_de_trung": {
        "label": "Hoàng đế Trung Hoa (long bào, mũ miện)", "era": "trung",
        "roles": ["hoàng đế", "vua", "thiên tử", "bệ hạ", "hoàng thượng", "hán đế", "tống đế", "minh đế", "khả hãn",
                  "vua phương bắc", "vua tàu"],
        "params": dict(gender="male", age="adult", skin="#ecc6a2", hair_style="short_side_part", outfit_type="hoang_bao",
                       accessories=["mu_mien"], facial_hair="long_beard",
                       colors={"robe": "#f2c230", "trim": "#1d1b20", "belt": "#1d1b20", "wave1": "#2a4a8a",
                               "beard": "#1c1a1f"}),
    },
    "hoang_hau_trung": {
        "label": "Hoàng hậu Trung Hoa (phượng quan, cung phục)", "era": "trung",
        "roles": ["hoàng hậu", "thái hậu", "phi tần", "quý phi", "công chúa", "nương nương", "cung phi"],
        "params": dict(gender="female", age="adult", skin="#f3d7c0", hair_style="bun", outfit_type="cung_phuc",
                       accessories=["phuong_quan"], lip_color="#c03040",
                       colors={"robe": "#2a4a8a", "skirt": "#b8323a", "trim": "#e0b43c", "sash": "#e0b43c",
                               "band": "#e0b43c"}),
    },
    "quan_trung": {
        "label": "Quan Trung Hoa (mũ ô sa, quan phục)", "era": "trung",
        "roles": ["quan", "đại thần", "thái thú", "thứ sử", "tể tướng", "sứ thần", "quan lại", "tri phủ", "thái giám"],
        "params": dict(gender="male", age="adult", skin="#e6bb94", hair_style="short_side_part", outfit_type="quan_phuc",
                       accessories=["mu_o_sa"], facial_hair="long_mustache",
                       colors={"robe": "#2f6a4a", "bo_tu": "#7a1a14", "trim": "#1f3a2a"}),
    },
    "tuong_trung": {
        "label": "Tướng Trung Hoa (giáp bạc, mũ trụ lông đỏ)", "era": "trung",
        "roles": ["tướng", "tướng giặc", "tướng quân", "nguyên soái", "đô đốc", "chủ tướng giặc", "thái tử",
                  "tướng nam hán", "tướng tống", "tướng nguyên", "tướng minh"],
        "params": dict(gender="male", age="adult", skin="#e2b08a", hair_style="short_side_part", build="heavy",
                       outfit_type="giap", accessories=["mu_tru"], facial_hair="long_beard",
                       colors={"plate": "#a9b0b8", "armor": "#2a3a5a", "helm": "#c9ced4", "plume": "#c8282e",
                               "pants": "#1f2a40", "boots": "#1a1a1e", "beard": "#1c1a1f", "mirror": "#f2e6b0"}),
    },
    "linh_trung": {
        "label": "Lính Trung Hoa (mũ trụ nhỏ, áo lính xanh)", "era": "trung",
        "roles": ["lính giặc", "quân giặc", "giặc", "quân địch", "lính địch", "quân nam hán", "quân tống",
                  "quân nguyên", "quân minh", "quân thanh", "lính phương bắc"],
        "params": dict(gender="male", age="young", skin="#e2b08a", hair_style="buzz", outfit_type="ao_linh",
                       accessories=["mu_tru"], colors={"top": "#2a4a7a", "trim": "#8a2a24", "pants": "#1f2a40",
                                                        "helm": "#8a9098", "plume": "#2a2a30", "armor": "#3a3a40",
                                                        "badge_mark": "#2a4a7a"}),
    },
    "quan_su_trung": {
        "label": "Quân sư Trung Hoa (áo trắng, tiểu quan, quạt lông)", "era": "trung",
        "roles": ["quân sư", "mưu sĩ", "học sĩ", "đạo sĩ", "thầy", "tiên sinh", "văn nhân"],
        "params": dict(gender="male", age="adult", skin="#ecc6a2", hair_style="bun", outfit_type="giao_linh",
                       accessories=["tieu_quan"], facial_hair="long_beard",
                       colors={"robe": "#ece8de", "trim": "#2a2a30", "sash": "#2a2a30", "beard": "#1c1a1f"}),
    },
    "tieu_thu_trung": {
        "label": "Tiểu thư Trung Hoa (hán phục hồng, trâm cài)", "era": "trung",
        "roles": ["tiểu thư", "cô nương", "cung nữ", "thiếu nữ", "nàng", "mỹ nhân", "nữ"],
        "params": dict(gender="female", age="young", skin="#f5dcc6", hair_style="bun", outfit_type="cung_phuc",
                       accessories=["tram_cai"], lip_color="#d04a5a",
                       colors={"robe": "#e89aa8", "skirt": "#f4e4e0", "trim": "#c8506a", "sash": "#c8506a",
                               "band": "#f4e4e0"}),
    },
}
