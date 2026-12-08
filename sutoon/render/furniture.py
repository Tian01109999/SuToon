"""Đạo cụ trong cảnh: bàn + chai lọ / cốc đặt trên bàn (vector phẳng, cùng phong cách với ghế ở seats.py).

Shot.props = [ShotProp(kind="dining_table", items=["beer_bottle", "water_glass"]), ...]
  - kind là bàn  -> vẽ bàn, các vật trong `items` xếp đều trên mặt bàn.
  - kind là 1 vật (chai/cốc) -> đứng trên sàn tại vị trí đó.
  - Vị trí: `slot` (tên slot của bối cảnh) hoặc tự động: giữa hai người (thường là hai người ngồi đối diện),
    trước mặt người duy nhất trong cảnh, hoặc giữa khung.

Hệ toạ độ của mọi hàm vẽ: x = 0 ở giữa đồ vật, y hướng xuống, `floor` = mặt sàn (hoặc mặt bàn với vật đặt lên),
`u` = 1 đơn vị khi người cao 1000 đơn vị (giống seats.py). Đồ vật vẽ chính diện / nghiêng phẳng, không viền,
mảng màu + 1 dải sáng + 1 mảng tối như nhân vật cut-out.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Callable

import skia

from ..paths import PROPS
from .skutil import color, fill, oval, poly, rrect, shade, stroke

# ------------------------------------------------------------------ tiện ích


def _R(l, t, r, b) -> skia.Rect:
    return skia.Rect.MakeLTRB(l, t, r, b)


def _shadow(c, x0, x1, floor, u, a=0.22) -> None:
    p = fill("#000000", a)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 8 * u))
    c.drawOval(_R(x0, floor - 9 * u, x1, floor + 11 * u), p)


def _leg(c, x, y0, y1, w, col, splay=0.0) -> None:
    c.drawPath(poly([(x - w / 2, y0), (x + w / 2, y0), (x + w / 2 + splay, y1), (x - w / 2 + splay, y1)]), fill(col))


def _bottle_path(w, h, neck_w, neck_h, shoulder, y) -> skia.Path:
    """Chai đối xứng: thân (w × h-neck_h), vai cong `shoulder`, cổ (neck_w × neck_h). Đáy tại y."""
    body_top = y - (h - neck_h)
    p = skia.Path()
    p.moveTo(-w / 2, y - 4)
    p.lineTo(-w / 2, body_top + shoulder)
    p.cubicTo(-w / 2, body_top, -neck_w / 2, body_top + shoulder * 0.2, -neck_w / 2, body_top - shoulder * 0.15)
    p.lineTo(-neck_w / 2, y - h)
    p.lineTo(neck_w / 2, y - h)
    p.lineTo(neck_w / 2, body_top - shoulder * 0.15)
    p.cubicTo(neck_w / 2, body_top + shoulder * 0.2, w / 2, body_top, w / 2, body_top + shoulder)
    p.lineTo(w / 2, y - 4)
    p.quadTo(w / 2, y, w / 2 - 4, y)
    p.lineTo(-w / 2 + 4, y)
    p.quadTo(-w / 2, y, -w / 2, y - 4)
    p.close()
    return p


def _glass_tint(c, path, col, a=0.32) -> None:
    c.drawPath(path, fill(col, a))


def _hi(c, x, y0, y1, w, a=0.45) -> None:
    """Dải sáng dọc (phản chiếu)."""
    c.drawPath(rrect(x - w / 2, y0, x + w / 2, y1, w / 2), fill("#ffffff", a))


# ------------------------------------------------------------------ BÀN (trả về y mặt bàn)
def _table_top(c, w, top, th, col, u, lip=True) -> None:
    light, dark = shade(col, 0.16), shade(col, -0.22)
    c.drawPath(rrect(-w / 2, top, w / 2, top + th, 6 * u), fill(col))
    c.drawPath(rrect(-w / 2, top, w / 2, top + 8 * u, 4 * u), fill(light))          # mép trên bắt sáng
    if lip:
        c.drawRect(_R(-w / 2 + 6 * u, top + th - 7 * u, w / 2 - 6 * u, top + th), fill(dark))


def dining_table(c, floor, u, w, col="#8a5a34") -> float:
    """Bàn ăn gỗ chân thẳng."""
    top, th = floor - 430 * u, 30 * u
    dark = shade(col, -0.25)
    _shadow(c, -w / 2 - 20 * u, w / 2 + 20 * u, floor, u)
    for x in (-w / 2 + 70 * u, w / 2 - 70 * u):                                     # chân phía sau
        _leg(c, x, top + th, floor - 6 * u, 20 * u, shade(col, -0.38))
    c.drawRect(_R(-w / 2 + 22 * u, top + th, w / 2 - 22 * u, top + th + 46 * u), fill(dark))   # yếm bàn
    for x in (-w / 2 + 34 * u, w / 2 - 34 * u):                                     # chân phía trước
        _leg(c, x, top + th, floor, 28 * u, col)
        c.drawRect(_R(x - 14 * u, top + th, x - 8 * u, floor), fill(shade(col, 0.12)))
    _table_top(c, w, top, th, col, u)
    return top


def white_dining_table(c, floor, u, w) -> float:
    return dining_table(c, floor, u, w, "#e6e0d4")


def plastic_table(c, floor, u, w, col="#c8352e") -> float:
    """Bàn nhựa quán vỉa hè: mặt bàn dày bo tròn, chân choãi."""
    top, th = floor - 400 * u, 34 * u
    dark = shade(col, -0.28)
    _shadow(c, -w / 2 - 10 * u, w / 2 + 10 * u, floor, u)
    for sx in (-1, 1):
        x0 = sx * (w / 2 - 60 * u)
        c.drawPath(poly([(x0 - 22 * u, top + th), (x0 + 22 * u, top + th),
                         (x0 + sx * 48 * u + 16 * u, floor), (x0 + sx * 48 * u - 16 * u, floor)]), fill(dark))
        c.drawPath(poly([(x0 - 22 * u + sx * 8 * u, top + th), (x0 - 8 * u + sx * 8 * u, top + th),
                         (x0 + sx * 48 * u - 2 * u, floor), (x0 + sx * 48 * u - 14 * u, floor)]), fill(col, 0.55))
    c.drawPath(rrect(-w / 2, top, w / 2, top + th, 16 * u), fill(col))
    c.drawPath(rrect(-w / 2 + 6 * u, top + 3 * u, w / 2 - 6 * u, top + 11 * u, 4 * u), fill(shade(col, 0.3), 0.8))
    return top


def plastic_table_blue(c, floor, u, w) -> float:
    return plastic_table(c, floor, u, w, "#3a78c2")


def coffee_table(c, floor, u, w, col="#6a4426") -> float:
    """Bàn trà thấp trong phòng khách (có kệ dưới)."""
    top, th = floor - 250 * u, 28 * u
    dark = shade(col, -0.25)
    _shadow(c, -w / 2 - 10 * u, w / 2 + 10 * u, floor, u)
    for x in (-w / 2 + 30 * u, w / 2 - 30 * u):
        _leg(c, x, top + th, floor, 26 * u, dark)
    c.drawPath(rrect(-w / 2 + 30 * u, floor - 80 * u, w / 2 - 30 * u, floor - 62 * u, 4 * u), fill(dark))   # kệ dưới
    _table_top(c, w, top, th, col, u)
    return top


def office_desk(c, floor, u, w, col="#b8a17e", body="#5d6470") -> float:
    """Bàn làm việc: mặt gỗ sáng, hộc tủ kéo một bên, chân sắt bên kia."""
    top, th = floor - 440 * u, 26 * u
    _shadow(c, -w / 2 - 10 * u, w / 2 + 10 * u, floor, u)
    cab_w = min(170 * u, w * 0.38)
    c.drawPath(rrect(w / 2 - cab_w - 10 * u, top + th, w / 2 - 10 * u, floor, 4 * u), fill(body))
    for k in range(3):                                                              # 3 ngăn kéo
        y0 = top + th + 14 * u + k * (floor - top - th - 20 * u) / 3
        y1 = y0 + (floor - top - th - 20 * u) / 3 - 14 * u
        c.drawPath(rrect(w / 2 - cab_w, y0, w / 2 - 20 * u, y1, 4 * u), fill(shade(body, 0.12)))
        c.drawPath(rrect(w / 2 - cab_w / 2 - 34 * u, (y0 + y1) / 2 - 5 * u, w / 2 - cab_w / 2 + 14 * u,
                         (y0 + y1) / 2 + 5 * u, 4 * u), fill(shade(body, -0.35)))
    _leg(c, -w / 2 + 30 * u, top + th, floor, 22 * u, shade(body, -0.15))
    c.drawPath(rrect(-w / 2 + 20 * u, top + th, w / 2 - cab_w - 10 * u, top + th + 90 * u, 3 * u),
               fill(shade(body, -0.3), 0.85))                                       # tấm chắn chân
    _table_top(c, w, top, th, col, u)
    return top


def metal_table(c, floor, u, w, col="#8d939b") -> float:
    """Bàn sắt phòng thẩm vấn / bệnh viện: mặt xám, khung chân mảnh."""
    top, th = floor - 430 * u, 22 * u
    dark = shade(col, -0.35)
    _shadow(c, -w / 2 - 10 * u, w / 2 + 10 * u, floor, u)
    for x in (-w / 2 + 26 * u, w / 2 - 26 * u):
        _leg(c, x, top + th, floor, 16 * u, dark)
    c.drawLine(-w / 2 + 26 * u, floor - 110 * u, w / 2 - 26 * u, floor - 110 * u, stroke(dark, 8 * u))
    _table_top(c, w, top, th, col, u, lip=False)
    return top


def round_cafe_table(c, floor, u, w, col="#2f3238") -> float:
    """Bàn cà phê tròn một chân trụ (mặt bàn nhìn nghiêng thành dải mỏng)."""
    top, th = floor - 430 * u, 20 * u
    _shadow(c, -w * 0.3, w * 0.3, floor, u)
    c.drawPath(oval(0, floor - 8 * u, w * 0.24, 12 * u), fill(shade(col, -0.2)))   # đế
    _leg(c, 0, top + th, floor - 8 * u, 30 * u, col)
    c.drawRect(_R(-6 * u, top + th, -1 * u, floor - 10 * u), fill(shade(col, 0.25)))
    c.drawPath(rrect(-w / 2, top, w / 2, top + th, th / 2), fill(shade(col, 0.1)))
    c.drawPath(rrect(-w / 2 + 6 * u, top + 2 * u, w / 2 - 6 * u, top + 7 * u, 3 * u), fill(shade(col, 0.4), 0.8))
    return top


def low_tray_table(c, floor, u, w, col="#7a5032") -> float:
    """Mâm / chiếu thấp ngồi bệt kiểu Việt (bàn gỗ thấp chân ngắn)."""
    top, th = floor - 120 * u, 24 * u
    _shadow(c, -w / 2 - 10 * u, w / 2 + 10 * u, floor, u)
    for x in (-w / 2 + 30 * u, w / 2 - 30 * u):
        c.drawPath(rrect(x - 16 * u, top + th, x + 16 * u, floor, 6 * u), fill(shade(col, -0.25)))
    _table_top(c, w, top, th, col, u)
    return top


# ------------------------------------------------------------------ CHAI LỌ (đáy tại y)
def beer_bottle(c, y, u, col="#6b3a12") -> float:
    w, h = 40 * u, 140 * u
    p = _bottle_path(w, h, 15 * u, 52 * u, 26 * u, y)
    c.drawPath(p, fill(col, 0.92))
    c.drawPath(rrect(-w / 2, y - 66 * u, w / 2, y - 30 * u, 3 * u), fill("#efe6cf"))      # nhãn
    c.drawPath(rrect(-w / 2 + 6 * u, y - 60 * u, w / 2 - 6 * u, y - 52 * u, 2 * u), fill("#c8352e"))
    c.drawPath(rrect(-9 * u, y - h - 6 * u, 9 * u, y - h + 6 * u, 3 * u), fill("#c9a640"))   # nắp
    _hi(c, -w / 2 + 9 * u, y - 100 * u, y - 72 * u, 5 * u, 0.4)
    _hi(c, -w / 2 + 9 * u, y - 26 * u, y - 8 * u, 5 * u, 0.3)
    return w


def green_bottle(c, y, u) -> float:
    """Chai thủy tinh xanh lá (rượu / soju)."""
    w, h = 38 * u, 128 * u
    p = _bottle_path(w, h, 16 * u, 40 * u, 24 * u, y)
    c.drawPath(p, fill("#2f7a4a", 0.88))
    c.drawPath(rrect(-w / 2, y - 62 * u, w / 2, y - 28 * u, 3 * u), fill("#e9efe6"))
    c.drawPath(rrect(-w / 2 + 6 * u, y - 52 * u, w / 2 - 6 * u, y - 46 * u, 2 * u), fill("#2f7a4a"))
    c.drawPath(rrect(-9 * u, y - h - 10 * u, 9 * u, y - h + 4 * u, 3 * u), fill("#3c8c56"))
    _hi(c, -w / 2 + 9 * u, y - 96 * u, y - 68 * u, 5 * u, 0.4)
    return w


def wine_bottle(c, y, u) -> float:
    w, h = 44 * u, 175 * u
    p = _bottle_path(w, h, 15 * u, 62 * u, 34 * u, y)
    c.drawPath(p, fill("#3a1420", 0.95))
    c.drawPath(rrect(-w / 2, y - 76 * u, w / 2, y - 26 * u, 3 * u), fill("#efe6cf"))
    c.drawPath(rrect(-w / 2 + 8 * u, y - 60 * u, w / 2 - 8 * u, y - 52 * u, 2 * u), fill("#8a1e2c"))
    c.drawPath(rrect(-9 * u, y - h - 4 * u, 9 * u, y - h + 26 * u, 3 * u), fill("#8a1e2c"))   # màng bọc cổ
    _hi(c, -w / 2 + 10 * u, y - 120 * u, y - 84 * u, 5 * u, 0.35)
    return w


def water_bottle(c, y, u) -> float:
    """Chai nước suối nhựa trong, nắp xanh."""
    w, h = 40 * u, 132 * u
    p = _bottle_path(w, h, 20 * u, 22 * u, 20 * u, y)
    _glass_tint(c, p, "#bfe3f2", 0.55)
    c.drawRect(_R(-w / 2, y - 92 * u, w / 2, y), fill("#8fcbe6", 0.35))              # nước
    for k in range(3):                                                              # gờ nhựa
        yy = y - (20 + k * 22) * u
        c.drawLine(-w / 2 + 3 * u, yy, w / 2 - 3 * u, yy, stroke("#ffffff", 2.5 * u, 0.5))
    c.drawPath(rrect(-w / 2, y - 84 * u, w / 2, y - 60 * u, 2 * u), fill("#2b6fb3"))      # nhãn
    c.drawPath(rrect(-11 * u, y - h - 12 * u, 11 * u, y - h + 2 * u, 3 * u), fill("#2b6fb3"))
    _hi(c, -w / 2 + 8 * u, y - 110 * u, y - 96 * u, 5 * u, 0.55)
    return w


def soy_sauce(c, y, u) -> float:
    """Chai nước tương / nước mắm nhỏ, nắp đỏ."""
    w, h = 30 * u, 92 * u
    p = _bottle_path(w, h, 13 * u, 22 * u, 18 * u, y)
    c.drawPath(p, fill("#3a2416", 0.92))
    c.drawPath(rrect(-w / 2, y - 48 * u, w / 2, y - 22 * u, 2 * u), fill("#f1d27a"))
    c.drawPath(rrect(-9 * u, y - h - 12 * u, 9 * u, y - h + 2 * u, 3 * u), fill("#c8352e"))
    _hi(c, -w / 2 + 7 * u, y - 68 * u, y - 54 * u, 4 * u, 0.4)
    return w


def medicine_bottle(c, y, u) -> float:
    """Lọ thuốc nhựa cam nắp trắng."""
    w, h = 32 * u, 52 * u
    body = rrect(-w / 2, y - h + 12 * u, w / 2, y, 5 * u)
    c.drawPath(body, fill("#e08a2c", 0.9))
    c.drawPath(rrect(-w / 2 + 2 * u, y - h + 22 * u, w / 2 - 2 * u, y - 10 * u, 2 * u), fill("#ffffff"))
    c.drawPath(rrect(-w / 2 + 6 * u, y - h + 30 * u, w / 2 - 10 * u, y - h + 34 * u, 1 * u), fill("#8a8f98"))
    c.drawPath(rrect(-w / 2 - 2 * u, y - h, w / 2 + 2 * u, y - h + 13 * u, 3 * u), fill("#f4f2ec"))
    return w


def glass_jar(c, y, u) -> float:
    """Hũ thủy tinh nắp vặn (dưa / mứt / kẹo)."""
    w, h = 62 * u, 84 * u
    body = rrect(-w / 2, y - h + 14 * u, w / 2, y, 12 * u)
    _glass_tint(c, body, "#d9eef2", 0.5)
    c.drawPath(rrect(-w / 2 + 4 * u, y - h * 0.62, w / 2 - 4 * u, y - 3 * u, 9 * u), fill("#c9a03a", 0.8))  # đồ bên trong
    for i in range(5):
        c.drawCircle(-w / 2 + (12 + i * 10) * u, y - h * 0.45 + (i % 2) * 8 * u, 6 * u, fill("#a87c22", 0.8))
    c.drawPath(rrect(-w / 2 - 2 * u, y - h, w / 2 + 2 * u, y - h + 16 * u, 4 * u), fill("#c8352e"))
    _hi(c, -w / 2 + 9 * u, y - h + 22 * u, y - 12 * u, 6 * u, 0.5)
    return w


# ------------------------------------------------------------------ CỐC / LY
def mug(c, y, u, col="#f2efe8") -> float:
    """Cốc sứ có quai."""
    w, h = 54 * u, 62 * u
    c.drawPath(oval(w / 2 + 2 * u, y - h * 0.52, 15 * u, 19 * u), stroke(shade(col, -0.15), 8 * u))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 8 * u), fill(col))
    c.drawRect(_R(w / 2 - 12 * u, y - h + 6 * u, w / 2, y - 4 * u), fill(shade(col, -0.12)))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y - h + 7 * u, 3 * u), fill(shade(col, -0.3)))   # miệng cốc (bóng trong)
    return w + 18 * u


def red_mug(c, y, u) -> float:
    return mug(c, y, u, "#c8463a")


def water_glass(c, y, u) -> float:
    """Ly thủy tinh nước lọc."""
    w, h = 44 * u, 72 * u
    p = poly([(-w / 2, y - h), (w / 2, y - h), (w / 2 - 5 * u, y), (-w / 2 + 5 * u, y)])
    _glass_tint(c, p, "#dbeff6", 0.45)
    c.drawPath(poly([(-w / 2 + 2 * u, y - h * 0.62), (w / 2 - 2 * u, y - h * 0.62), (w / 2 - 6 * u, y - 3 * u),
                     (-w / 2 + 6 * u, y - 3 * u)]), fill("#9fd3ea", 0.45))
    c.drawLine(-w / 2, y - h, w / 2, y - h, stroke("#ffffff", 3 * u, 0.75))
    c.drawRect(_R(-w / 2 + 5 * u, y - 7 * u, w / 2 - 5 * u, y), fill("#ffffff", 0.35))
    _hi(c, -w / 2 + 9 * u, y - h + 8 * u, y - 14 * u, 5 * u, 0.5)
    return w


def beer_glass(c, y, u) -> float:
    """Cốc bia vàng có bọt (kiểu bia hơi)."""
    w, h = 50 * u, 84 * u
    p = poly([(-w / 2, y - h), (w / 2, y - h), (w / 2 - 6 * u, y), (-w / 2 + 6 * u, y)])
    _glass_tint(c, p, "#e8f2f4", 0.4)
    c.drawPath(poly([(-w / 2 + 2 * u, y - h + 16 * u), (w / 2 - 2 * u, y - h + 16 * u), (w / 2 - 7 * u, y - 3 * u),
                     (-w / 2 + 7 * u, y - 3 * u)]), fill("#e8a92e", 0.88))
    c.drawPath(rrect(-w / 2 - 2 * u, y - h - 6 * u, w / 2 + 2 * u, y - h + 20 * u, 10 * u), fill("#fbf6e8"))
    for i in range(4):
        c.drawCircle(-12 * u + i * 9 * u, y - 30 * u - (i % 2) * 16 * u, 2.5 * u, fill("#ffffff", 0.6))
    _hi(c, -w / 2 + 10 * u, y - h + 24 * u, y - 12 * u, 5 * u, 0.4)
    return w


def wine_glass(c, y, u) -> float:
    w = 46 * u
    bowl = skia.Path()
    bowl.moveTo(-w / 2, y - 112 * u)
    bowl.lineTo(w / 2, y - 112 * u)
    bowl.cubicTo(w / 2, y - 70 * u, 14 * u, y - 58 * u, 0, y - 58 * u)
    bowl.cubicTo(-14 * u, y - 58 * u, -w / 2, y - 70 * u, -w / 2, y - 112 * u)
    bowl.close()
    _glass_tint(c, bowl, "#e6f1f4", 0.45)
    wine = skia.Path()
    wine.moveTo(-w / 2 + 2 * u, y - 86 * u)
    wine.lineTo(w / 2 - 2 * u, y - 86 * u)
    wine.cubicTo(w / 2 - 4 * u, y - 68 * u, 12 * u, y - 61 * u, 0, y - 61 * u)
    wine.cubicTo(-12 * u, y - 61 * u, -w / 2 + 4 * u, y - 68 * u, -w / 2 + 2 * u, y - 86 * u)
    wine.close()
    c.drawPath(wine, fill("#8a1e2c", 0.9))
    c.drawRect(_R(-3 * u, y - 60 * u, 3 * u, y - 6 * u), fill("#dbe8ec", 0.8))
    c.drawPath(oval(0, y - 4 * u, 22 * u, 5 * u), fill("#dbe8ec", 0.85))
    _hi(c, -w / 2 + 9 * u, y - 108 * u, y - 90 * u, 4 * u, 0.55)
    return w


def tea_cup(c, y, u) -> float:
    """Chén trà nhỏ (không quai) kiểu Việt."""
    w, h = 40 * u, 30 * u
    p = skia.Path()
    p.moveTo(-w / 2, y - h)
    p.lineTo(w / 2, y - h)
    p.cubicTo(w / 2, y - 8 * u, 10 * u, y, 0, y)
    p.cubicTo(-10 * u, y, -w / 2, y - 8 * u, -w / 2, y - h)
    p.close()
    c.drawPath(p, fill("#f4f1ea"))
    c.drawLine(-w / 2 + 4 * u, y - h + 9 * u, w / 2 - 4 * u, y - h + 9 * u, stroke("#2f5f9a", 3 * u))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y - h + 5 * u, 2 * u), fill("#c79b4c"))    # nước trà
    return w


def teapot(c, y, u) -> float:
    """Ấm trà sứ trắng hoa xanh."""
    w, h = 84 * u, 70 * u
    c.drawPath(oval(w / 2 + 6 * u, y - h * 0.5, 14 * u, 18 * u), stroke("#e6e2d8", 7 * u))      # quai
    spout = poly([(-w / 2 + 6 * u, y - h * 0.45), (-w / 2 - 22 * u, y - h * 0.9), (-w / 2 - 14 * u, y - h * 0.95),
                  (-w / 2 + 10 * u, y - h * 0.7)])
    c.drawPath(spout, fill("#ece8de"))
    c.drawPath(oval(0, y - h * 0.42, w / 2, h * 0.42), fill("#f4f1ea"))
    c.drawPath(oval(0, y - h * 0.84, w * 0.26, 7 * u), fill("#e2ddd2"))
    c.drawCircle(0, y - h * 0.94, 6 * u, fill("#2f5f9a"))
    for x in (-18, 0, 18):
        c.drawCircle(x * u, y - h * 0.42, 5 * u, fill("#2f5f9a", 0.85))
    return w + 30 * u


def paper_cup(c, y, u) -> float:
    """Ly cà phê giấy mang đi (nắp + đai)."""
    w, h = 46 * u, 82 * u
    c.drawPath(poly([(-w / 2, y - h + 10 * u), (w / 2, y - h + 10 * u), (w / 2 - 7 * u, y), (-w / 2 + 7 * u, y)]),
               fill("#f2ede3"))
    c.drawPath(poly([(-w / 2 + 2 * u, y - 58 * u), (w / 2 - 2 * u, y - 58 * u), (w / 2 - 5 * u, y - 22 * u),
                     (-w / 2 + 5 * u, y - 22 * u)]), fill("#9a6a40"))                           # đai giấy
    c.drawPath(rrect(-w / 2 - 3 * u, y - h, w / 2 + 3 * u, y - h + 12 * u, 4 * u), fill("#3a3d44"))   # nắp
    return w


def plastic_cup(c, y, u) -> float:
    """Ly nhựa trà đá / trà sữa có đá viên."""
    w, h = 46 * u, 80 * u
    p = poly([(-w / 2, y - h), (w / 2, y - h), (w / 2 - 6 * u, y), (-w / 2 + 6 * u, y)])
    _glass_tint(c, p, "#eef6f6", 0.4)
    c.drawPath(poly([(-w / 2 + 2 * u, y - h + 14 * u), (w / 2 - 2 * u, y - h + 14 * u), (w / 2 - 7 * u, y - 3 * u),
                     (-w / 2 + 7 * u, y - 3 * u)]), fill("#b77a3a", 0.75))
    for i, (dx, dy) in enumerate(((-10, 22), (8, 30), (-4, 44), (11, 52))):
        c.drawPath(rrect((dx - 7) * u, y - h + dy * u, (dx + 7) * u, y - h + (dy + 12) * u, 3 * u), fill("#ffffff", 0.55))
    c.drawLine(-w / 2, y - h, w / 2, y - h, stroke("#ffffff", 3 * u, 0.7))
    return w


# ------------------------------------------------------------------ ĐÈN
def _soft_glow(c, x, y, r, col, a) -> None:
    p = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        skia.Point(x, y), max(1.0, r), [color(col, a), color(col, a * 0.35), color(col, 0)], [0, 0.35, 1]))
    p.setBlendMode(skia.BlendMode.kScreen)
    c.drawCircle(x, y, r, p)


def oil_lamp(c, y, u, lit=True) -> float:
    """Đèn dầu hột vịt: đế thủy tinh chứa dầu, bóng đèn thủy tinh thắt eo, ngọn lửa + quầng sáng."""
    w = 56 * u
    base = skia.Path()                                       # bầu dầu
    base.moveTo(-w * 0.32, y)
    base.cubicTo(-w * 0.62, y - 20 * u, -w * 0.62, y - 52 * u, -w * 0.2, y - 60 * u)
    base.lineTo(w * 0.2, y - 60 * u)
    base.cubicTo(w * 0.62, y - 52 * u, w * 0.62, y - 20 * u, w * 0.32, y)
    base.close()
    c.drawPath(base, fill("#d9ecef", 0.55))
    c.drawPath(base, stroke("#8aa4aa", 2.5 * u, 0.7))
    c.drawPath(rrect(-w * 0.44, y - 36 * u, w * 0.44, y - 6 * u, 10 * u), fill("#e0a84a", 0.65))      # dầu
    c.drawPath(rrect(-w * 0.24, y - 72 * u, w * 0.24, y - 58 * u, 3 * u), fill("#b08a3a"))            # khoá bấc đồng
    chim = skia.Path()                                       # bóng thủy tinh
    chim.moveTo(-w * 0.2, y - 72 * u)
    chim.cubicTo(-w * 0.46, y - 98 * u, -w * 0.46, y - 120 * u, -w * 0.13, y - 140 * u)
    chim.lineTo(-w * 0.15, y - 176 * u)
    chim.lineTo(w * 0.15, y - 176 * u)
    chim.lineTo(w * 0.13, y - 140 * u)
    chim.cubicTo(w * 0.46, y - 120 * u, w * 0.46, y - 98 * u, w * 0.2, y - 72 * u)
    chim.close()
    c.drawPath(chim, fill("#e8f4f6", 0.38))
    c.drawPath(chim, stroke("#8aa4aa", 2.5 * u, 0.6))
    _hi(c, -w * 0.22, y - 128 * u, y - 86 * u, 5 * u, 0.55)
    if lit:
        flame = skia.Path()
        flame.moveTo(0, y - 128 * u)
        flame.cubicTo(12 * u, y - 108 * u, 10 * u, y - 82 * u, 0, y - 78 * u)
        flame.cubicTo(-10 * u, y - 82 * u, -12 * u, y - 108 * u, 0, y - 128 * u)
        c.drawPath(flame, fill("#ff9a3a"))
        c.drawPath(oval(0, y - 90 * u, 4 * u, 9 * u), fill("#fff2b0"))
        _soft_glow(c, 0, y - 100 * u, 260 * u, "#ffc070", 0.55)
    return w


def oil_lamp_unlit(c, y, u) -> float:
    return oil_lamp(c, y, u, lit=False)


def flashlight(c, y, u, lit=False) -> float:
    """Đèn pin nằm ngang (thân đen, đầu loe bạc, công tắc đỏ)."""
    L, r = 150 * u, 15 * u
    c.drawPath(rrect(-L / 2, y - 2 * r, L / 2 - 30 * u, y, r * 0.6), fill("#2a2c32"))
    c.drawPath(poly([(L / 2 - 34 * u, y - 2 * r), (L / 2, y - 2 * r - 9 * u), (L / 2, y + 9 * u - 0.0),
                     (L / 2 - 34 * u, y)]), fill("#9aa0a8"))
    c.drawPath(rrect(L / 2 - 4 * u, y - 2 * r - 9 * u, L / 2 + 4 * u, y + 7 * u, 3 * u), fill("#e8f0f4" if lit else "#c8ced4"))
    c.drawPath(rrect(-10 * u, y - 2 * r - 5 * u, 14 * u, y - 2 * r + 3 * u, 2 * u), fill("#c8352e"))
    c.drawLine(-L / 2 + 10 * u, y - r * 1.4, L / 2 - 40 * u, y - r * 1.4, stroke("#ffffff", 3 * u, 0.25))
    for k in range(4):
        x = -L / 2 + (16 + k * 12) * u
        c.drawLine(x, y - 2 * r + 3 * u, x, y - 3 * u, stroke("#1a1b1f", 3 * u))
    return L


# ------------------------------------------------------------------ ĐỒ DÙNG HẰNG NGÀY (trên bàn)
def _bowl(c, y, u, w, h, col, rim=None) -> None:
    p = skia.Path()
    p.moveTo(-w / 2, y - h)
    p.lineTo(w / 2, y - h)
    p.cubicTo(w / 2, y - h * 0.3, w * 0.22, y, 0, y)
    p.cubicTo(-w * 0.22, y, -w / 2, y - h * 0.3, -w / 2, y - h)
    p.close()
    c.drawPath(p, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(-w / 2, 0), skia.Point(w / 2, 0)],
        [color(shade(col, -0.08)), color(col), color(shade(col, -0.22))], [0, 0.35, 1])))
    c.drawRect(_R(-w * 0.2, y - 4 * u, w * 0.2, y), fill(shade(col, -0.25)))            # chân bát
    if rim:
        c.drawLine(-w / 2 + 4 * u, y - h + 8 * u, w / 2 - 4 * u, y - h + 8 * u, stroke(rim, 3 * u))


def rice_bowl(c, y, u) -> float:
    """Bát cơm đầy + đôi đũa gác trên miệng bát."""
    w, h = 76 * u, 36 * u
    rice = oval(0, y - h, w * 0.46, 20 * u)                                             # cơm
    c.drawPath(rice, fill("#fbfaf4"))
    c.drawPath(rice, stroke("#cfc9b8", 2.5 * u))
    for dx, dy in ((-14, -8), (6, -14), (18, -6), (-2, -3), (-22, -2)):
        c.drawPath(oval(dx * u, y - h + dy * u, 4 * u, 2 * u), fill("#ddd6c4"))
    _bowl(c, y, u, w, h, "#f2efe8", "#3a6aa8")
    c.drawLine(-34 * u, y - h - 4 * u, 74 * u, y - h - 16 * u, stroke("#b07a40", 3.5 * u))
    c.drawLine(-30 * u, y - h + 1 * u, 76 * u, y - h - 9 * u, stroke("#9a6a36", 3.5 * u))
    return w + 30 * u


def plate_food(c, y, u) -> float:
    """Đĩa thức ăn: rau xanh + thịt kho."""
    w = 150 * u
    c.drawPath(oval(-22 * u, y - 14 * u, 40 * u, 13 * u), fill("#5a8a3a"))
    for dx in (-44, -24, -6):
        c.drawPath(oval(dx * u, y - 20 * u, 12 * u, 7 * u), fill("#6e9e48"))
    c.drawPath(oval(30 * u, y - 14 * u, 30 * u, 11 * u), fill("#a0582a"))
    c.drawPath(oval(36 * u, y - 18 * u, 14 * u, 6 * u), fill("#c07038"))
    c.drawPath(rrect(-w / 2, y - 9 * u, w / 2, y - 2 * u, 4 * u), fill("#f4f2ec"))
    c.drawPath(rrect(-w * 0.32, y - 3 * u, w * 0.32, y, 2 * u), fill("#d8d4ca"))
    return w


def cooking_pot(c, y, u) -> float:
    """Nồi nhôm có nắp, 2 quai."""
    w, h = 140 * u, 80 * u
    for sx in (-1, 1):                                                                    # 2 quai
        x0, x1 = sorted((sx * w / 2, sx * (w / 2 + 24 * u)))
        c.drawPath(rrect(x0, y - h + 14 * u, x1, y - h + 26 * u, 5 * u), fill("#2a2a2e"))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 8 * u),
               skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
                   [skia.Point(-w / 2, 0), skia.Point(w / 2, 0)],
                   [color("#9aa0a8"), color("#d8dce0"), color("#b8bcc2"), color("#8a9098")], [0, 0.3, 0.7, 1])))
    c.drawLine(-w / 2, y - 18 * u, w / 2, y - 18 * u, stroke("#8a9098", 2.5 * u, 0.6))
    lid = skia.Path()
    lid.moveTo(-w / 2 - 4 * u, y - h)
    lid.cubicTo(-w * 0.3, y - h - 24 * u, w * 0.3, y - h - 24 * u, w / 2 + 4 * u, y - h)
    lid.close()
    c.drawPath(lid, fill("#c8ccd2"))
    c.drawPath(rrect(-12 * u, y - h - 30 * u, 12 * u, y - h - 16 * u, 5 * u), fill("#2a2a2e"))
    _hi(c, -w / 2 + 18 * u, y - h + 10 * u, y - 10 * u, 7 * u, 0.4)
    return w + 48 * u


def kettle(c, y, u) -> float:
    """Ấm đun nước inox có vòi + quai."""
    w, h = 110 * u, 100 * u
    body = poly([(-w * 0.32, y - h * 0.72), (w * 0.32, y - h * 0.72), (w / 2, y), (-w / 2, y)])
    c.drawPath(skia.Path().addPoly([skia.Point(-w * 0.4, y - h * 0.5), skia.Point(-w * 0.78, y - h * 0.92),
                                    skia.Point(-w * 0.7, y - h * 0.97), skia.Point(-w * 0.32, y - h * 0.32)], True),
               fill("#aab0b8"))
    c.drawPath(body, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(-w / 2, 0), skia.Point(w / 2, 0)], [color("#9aa0a8"), color("#e0e4e8"), color("#8a9098")], [0, 0.35, 1])))
    c.drawPath(rrect(-w * 0.34, y - h * 0.78, w * 0.34, y - h * 0.7, 3 * u), fill("#b8bcc2"))
    c.drawCircle(0, y - h * 0.82, 7 * u, fill("#2a2a2e"))
    c.drawArc(_R(-w * 0.3, y - h * 1.08, w * 0.3, y - h * 0.62), 180, 180, False, stroke("#2a2a2e", 8 * u))
    return w * 1.3


def thermos(c, y, u) -> float:
    """Phích nước kiểu Việt: thân hoa đỏ, vai + nắp xám bạc."""
    w, h = 62 * u, 196 * u
    c.drawPath(rrect(-w / 2, y - h * 0.78, w / 2, y, 8 * u), fill("#c8463a"))
    for k in range(3):                                                                    # hoa trắng in
        cy = y - h * (0.18 + k * 0.2)
        cx = (-10 + (k % 2) * 18) * u
        for a in range(5):
            r = math.radians(a * 72)
            c.drawCircle(cx + math.cos(r) * 7 * u, cy + math.sin(r) * 7 * u, 5 * u, fill("#f6ece0", 0.9))
        c.drawCircle(cx, cy, 3.5 * u, fill("#f3c94e"))
    c.drawRect(_R(-w / 2, y - 10 * u, w / 2, y), fill("#b8bcc2"))
    sh = skia.Path()
    sh.moveTo(-w / 2, y - h * 0.78)
    sh.cubicTo(-w / 2, y - h * 0.9, -w * 0.22, y - h * 0.9, -w * 0.22, y - h * 0.94)
    sh.lineTo(w * 0.22, y - h * 0.94)
    sh.cubicTo(w * 0.22, y - h * 0.9, w / 2, y - h * 0.9, w / 2, y - h * 0.78)
    sh.close()
    c.drawPath(sh, fill("#c8ccd2"))
    c.drawPath(rrect(-w * 0.26, y - h, w * 0.26, y - h * 0.93, 4 * u), fill("#9aa0a8"))
    _hi(c, -w / 2 + 10 * u, y - h * 0.72, y - h * 0.1, 6 * u, 0.3)
    return w


def rice_cooker(c, y, u) -> float:
    """Nồi cơm điện trắng hoa, nắp vòm, quai xách, đèn báo đỏ."""
    w, h = 160 * u, 120 * u
    c.drawPath(rrect(-w / 2, y - h * 0.8, w / 2, y, 26 * u), fill("#f2f0ea"))
    lid = skia.Path()
    lid.moveTo(-w / 2 + 6 * u, y - h * 0.78)
    lid.cubicTo(-w * 0.4, y - h * 1.02, w * 0.4, y - h * 1.02, w / 2 - 6 * u, y - h * 0.78)
    lid.close()
    c.drawPath(lid, fill("#e4e2dc"))
    c.drawPath(rrect(-w * 0.2, y - h * 1.0, w * 0.2, y - h * 0.94, 5 * u), fill("#8a8f98"))
    for dx in (-40, 0, 40):
        c.drawCircle(dx * u, y - h * 0.42, 10 * u, fill("#e06a8a", 0.8))
        c.drawCircle(dx * u, y - h * 0.42, 4 * u, fill("#f3c94e"))
    c.drawPath(rrect(-26 * u, y - h * 0.22, 26 * u, y - h * 0.1, 4 * u), fill("#3a3d44"))
    c.drawCircle(-14 * u, y - h * 0.16, 3.5 * u, fill("#ff4a3a"))
    c.drawRect(_R(-w / 2 + 14 * u, y - 6 * u, w / 2 - 14 * u, y), fill("#c8c4ba"))
    return w


def gas_stove(c, y, u) -> float:
    """Bếp ga mini (nhúng lẩu): hộp thấp, mâm chia lửa, núm vặn."""
    w, h = 190 * u, 56 * u
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 8 * u), fill("#2e3036"))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y - h + 8 * u, 4 * u), fill("#4a4e56"))
    c.drawPath(rrect(w * 0.22, y - h * 0.7, w * 0.42, y - h * 0.25, 4 * u), fill("#d8dce0"))
    c.drawCircle(w * 0.32, y - h * 0.48, 9 * u, fill("#c8352e"))
    for dx in (-50, -20, 10):
        c.drawLine(dx * u, y - h - 2 * u, (dx + 18) * u, y - h - 2 * u, stroke("#5a5e66", 6 * u))
    return w


def alarm_clock(c, y, u) -> float:
    """Đồng hồ báo thức 2 chuông."""
    r = 38 * u
    cy = y - r - 12 * u
    for sx in (-1, 1):
        c.drawLine(sx * r * 0.55, y - 14 * u, sx * r * 0.8, y, stroke("#2a2a2e", 5 * u))
        c.drawPath(oval(sx * r * 0.62, cy - r * 0.95, r * 0.42, r * 0.3), fill("#c8ccd2"))
    c.drawLine(-r * 0.3, cy - r * 1.18, r * 0.3, cy - r * 1.18, stroke("#2a2a2e", 5 * u))
    c.drawCircle(0, cy, r, fill("#c8463a"))
    c.drawCircle(0, cy, r * 0.8, fill("#f6f4ee"))
    for k in range(12):
        a = math.radians(k * 30)
        c.drawCircle(math.cos(a) * r * 0.66, cy + math.sin(a) * r * 0.66, 2 * u, fill("#3a3d44"))
    c.drawLine(0, cy, 0, cy - r * 0.55, stroke("#2a2a2e", 4 * u))
    c.drawLine(0, cy, r * 0.42, cy + r * 0.1, stroke("#2a2a2e", 4 * u))
    c.drawCircle(0, cy, 3.5 * u, fill("#c8463a"))
    return 2 * r + 10 * u


def radio(c, y, u) -> float:
    """Radio cũ vỏ gỗ, loa lưới, mặt dò đài, ăng-ten."""
    w, h = 180 * u, 110 * u
    c.drawLine(w * 0.3, y - h, w * 0.62, y - h - 120 * u, stroke("#b8bcc2", 3.5 * u))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 12 * u), fill("#7a4a2a"))
    c.drawPath(rrect(-w / 2 + 8 * u, y - h + 8 * u, w / 2 - 8 * u, y - 8 * u, 8 * u), fill("#8a5a34"))
    c.drawCircle(-w * 0.2, y - h / 2, 36 * u, fill("#d8c49a"))
    for k in range(-3, 4):
        c.drawLine(-w * 0.2 - 30 * u, y - h / 2 + k * 8 * u, -w * 0.2 + 30 * u, y - h / 2 + k * 8 * u,
                   stroke("#a8946a", 2.5 * u))
    c.drawPath(rrect(w * 0.06, y - h * 0.72, w * 0.42, y - h * 0.5, 4 * u), fill("#f0e2b8"))
    c.drawLine(w * 0.22, y - h * 0.72, w * 0.22, y - h * 0.5, stroke("#c8352e", 2.5 * u))
    for dx in (0.14, 0.34):
        c.drawCircle(w * dx, y - h * 0.28, 10 * u, fill("#3a2a1e"))
    return w


def old_tv(c, y, u) -> float:
    """TV đời cũ (màn lồi), vỏ xám, núm vặn bên phải."""
    w, h = 210 * u, 170 * u
    c.drawPath(rrect(-w / 2, y - h, w / 2, y - 10 * u, 16 * u), fill("#8a8e96"))
    c.drawPath(rrect(-w / 2 + 14 * u, y - h + 14 * u, w * 0.22, y - 26 * u, 22 * u),
               skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
                   skia.Point(-w * 0.12, y - h * 0.58), w * 0.4, [color("#3a5a7a"), color("#1a2432")], None)))
    _hi(c, -w * 0.34, y - h * 0.86, y - h * 0.6, 6 * u, 0.3)
    for k in range(2):
        c.drawCircle(w * 0.36, y - h * (0.72 - k * 0.24), 12 * u, fill("#3a3d44"))
    for k in range(4):
        c.drawLine(w * 0.3, y - h * 0.28 + k * 7 * u, w * 0.42, y - h * 0.28 + k * 7 * u, stroke("#5a5e66", 2.5 * u))
    for sx in (-1, 1):
        c.drawRect(_R(sx * w * 0.36 - 8 * u, y - 10 * u, sx * w * 0.36 + 8 * u, y), fill("#3a3d44"))
    return w


def vase_flowers(c, y, u) -> float:
    """Bình gốm xanh cắm hoa."""
    w = 60 * u
    stems = [(-34, -190), (-10, -205), (14, -196), (36, -176), (2, -170)]
    for dx, dy in stems:
        c.drawLine(0, y - 100 * u, dx * u, y + dy * u + 14 * u, stroke("#4a7a3a", 3.5 * u))
    for dx, dy in ((-30, -150), (26, -140)):
        c.drawPath(oval(dx * u, y + dy * u, 14 * u, 6 * u), fill("#5a8a3a"))
    for i, (dx, dy) in enumerate(stems):
        col = ("#f3c94e", "#e06a8a", "#f6f4ee", "#e06a8a", "#f3c94e")[i]
        for a in range(5):
            r = math.radians(a * 72)
            c.drawCircle(dx * u + math.cos(r) * 9 * u, y + dy * u + math.sin(r) * 9 * u, 7 * u, fill(col))
        c.drawCircle(dx * u, y + dy * u, 5 * u, fill("#c8762a"))
    vase = skia.Path()
    vase.moveTo(-w * 0.22, y - 110 * u)
    vase.lineTo(w * 0.22, y - 110 * u)
    vase.cubicTo(w * 0.18, y - 80 * u, w * 0.62, y - 60 * u, w * 0.4, y)
    vase.lineTo(-w * 0.4, y)
    vase.cubicTo(-w * 0.62, y - 60 * u, -w * 0.18, y - 80 * u, -w * 0.22, y - 110 * u)
    vase.close()
    c.drawPath(vase, fill("#3a6aa8"))
    c.drawLine(-w * 0.42, y - 40 * u, w * 0.42, y - 40 * u, stroke("#f2efe8", 4 * u, 0.8))
    _hi(c, -w * 0.22, y - 90 * u, y - 20 * u, 5 * u, 0.35)
    return w


def book_stack(c, y, u) -> float:
    """Chồng 3 quyển sách."""
    yy = y
    for w, h, col, dx in ((140, 22, "#3a5a8a", 0), (126, 18, "#c8463a", -6), (134, 24, "#4a7a5a", 4)):
        c.drawPath(rrect((-w / 2 + dx) * u, yy - h * u, (w / 2 + dx) * u, yy, 3 * u), fill(col))
        c.drawRect(_R((-w / 2 + dx + 6) * u, yy - (h - 5) * u, (w / 2 + dx - 4) * u, yy - 4 * u), fill("#f4f1e8"))
        for k in range(1, 3):
            c.drawLine((-w / 2 + dx + 8) * u, yy - (4 + k * (h - 8) / 3) * u, (w / 2 + dx - 6) * u,
                       yy - (4 + k * (h - 8) / 3) * u, stroke("#d8d4c8", 1.5 * u))
        yy -= h * u
    return 144 * u


def notebook_pen(c, y, u) -> float:
    """Quyển vở nằm + cây bút bi."""
    w = 130 * u
    c.drawPath(rrect(-w / 2, y - 12 * u, w / 2, y, 2 * u), fill("#e8e2d0"))
    c.drawPath(rrect(-w / 2, y - 12 * u, w / 2, y - 8 * u, 2 * u), fill("#5a8ac8"))
    c.drawRect(_R(-w / 2, y - 12 * u, -w / 2 + 6 * u, y), fill("#2a3a5a"))
    c.drawLine(-30 * u, y - 15 * u, 56 * u, y - 19 * u, stroke("#2a4a9a", 5 * u))
    c.drawLine(50 * u, y - 18.7 * u, 58 * u, y - 19 * u, stroke("#e8e8e8", 5 * u))
    return w


def laptop(c, y, u) -> float:
    """Laptop mở (nhìn chính diện), màn hình sáng xanh."""
    w, h = 200 * u, 130 * u
    c.drawPath(rrect(-w / 2, y - h - 10 * u, w / 2, y - 10 * u, 8 * u), fill("#2e3036"))
    scr = _R(-w / 2 + 10 * u, y - h, w / 2 - 10 * u, y - 18 * u)
    c.drawRect(scr, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, y - h), skia.Point(0, y - 18 * u)], [color("#6a9ad0"), color("#2a4a7a")], None)))
    for k in range(3):
        c.drawPath(rrect(-w / 2 + 24 * u, y - h + (16 + k * 26) * u, -w / 2 + (24 + 60 + k * 10) * u,
                         y - h + (28 + k * 26) * u, 3 * u), fill("#ffffff", 0.45))
    c.drawPath(rrect(-w / 2 - 14 * u, y - 10 * u, w / 2 + 14 * u, y, 4 * u), fill("#b8bcc2"))
    c.drawPath(rrect(-22 * u, y - 10 * u, 22 * u, y - 6 * u, 2 * u), fill("#8a9098"))
    _soft_glow(c, 0, y - h * 0.55, 220 * u, "#9ac8f8", 0.18)
    return w + 28 * u


def candle(c, y, u, lit=True) -> float:
    """Nến trắng trên đĩa nhỏ."""
    w = 26 * u
    c.drawPath(oval(0, y - 3 * u, 30 * u, 6 * u), fill("#c8a050"))
    c.drawPath(rrect(-w / 2, y - 80 * u, w / 2, y - 4 * u, 3 * u), fill("#f6f2e4"))
    c.drawPath(oval(4 * u, y - 70 * u, 4 * u, 12 * u), fill("#ece6d0"))
    c.drawLine(0, y - 80 * u, 0, y - 88 * u, stroke("#2a2a2e", 2 * u))
    if lit:
        fl = skia.Path()
        fl.moveTo(0, y - 112 * u)
        fl.cubicTo(9 * u, y - 98 * u, 8 * u, y - 86 * u, 0, y - 84 * u)
        fl.cubicTo(-8 * u, y - 86 * u, -9 * u, y - 98 * u, 0, y - 112 * u)
        c.drawPath(fl, fill("#ff9a3a"))
        c.drawPath(oval(0, y - 92 * u, 3 * u, 6 * u), fill("#fff2b0"))
        _soft_glow(c, 0, y - 96 * u, 200 * u, "#ffc070", 0.5)
    return 60 * u


def tissue_box(c, y, u) -> float:
    w, h = 130 * u, 54 * u
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 5 * u), fill("#9ac8b8"))
    c.drawPath(rrect(-w / 2 + 10 * u, y - h + 12 * u, w / 2 - 10 * u, y - 12 * u, 4 * u), fill("#bfe0d2"))
    t = skia.Path()
    t.moveTo(-18 * u, y - h)
    t.cubicTo(-14 * u, y - h - 30 * u, 6 * u, y - h - 36 * u, 18 * u, y - h - 14 * u)
    t.lineTo(10 * u, y - h)
    t.close()
    c.drawPath(t, fill("#fbfaf6"))
    return w


def eyeglasses(c, y, u) -> float:
    """Kính mắt gấp càng đặt trên bàn (nhìn chính diện)."""
    r = 17 * u
    for sx in (-1, 1):
        c.drawCircle(sx * 22 * u, y - r - 2 * u, r, fill("#dbeff6", 0.4))
        c.drawCircle(sx * 22 * u, y - r - 2 * u, r, stroke("#2a2a2e", 4 * u))
    c.drawArc(_R(-8 * u, y - r * 1.4, 8 * u, y - r * 0.8), 200, 140, False, stroke("#2a2a2e", 3.5 * u))
    c.drawLine(-39 * u, y - 4 * u, 39 * u, y - 4 * u, stroke("#2a2a2e", 3 * u))
    return 84 * u


def _fan_head(c, cx, cy, R, u, blade="#4a86c8", cage="#d8dce0") -> None:
    c.drawCircle(cx, cy, R, fill(blade, 0.12))
    for k in range(3):
        c.save()
        c.rotate(k * 120 + 20, cx, cy)
        c.drawPath(oval(cx, cy - R * 0.48, R * 0.24, R * 0.44), fill(blade, 0.85))
        c.restore()
    c.drawCircle(cx, cy, R * 0.18, fill("#2e3036"))
    c.drawCircle(cx, cy, R, stroke(cage, max(2.0, R * 0.05)))
    for k in range(10):
        a = math.radians(k * 36)
        c.drawLine(cx + math.cos(a) * R * 0.2, cy + math.sin(a) * R * 0.2, cx + math.cos(a) * R, cy + math.sin(a) * R,
                   stroke(cage, max(1.5, R * 0.018), 0.8))
    c.drawCircle(cx, cy, R * 0.6, stroke(cage, max(1.5, R * 0.018), 0.8))


def table_fan(c, y, u) -> float:
    """Quạt bàn cánh xanh."""
    c.drawPath(oval(0, y - 6 * u, 70 * u, 12 * u), fill("#2e3036"))
    c.drawRect(_R(-8 * u, y - 120 * u, 8 * u, y - 8 * u), fill("#3a3d44"))
    c.drawPath(rrect(-26 * u, y - 140 * u, 26 * u, y - 112 * u, 10 * u), fill("#3a3d44"))
    _fan_head(c, 0, y - 180 * u, 72 * u, u)
    return 150 * u


def desk_lamp(c, y, u, lit=True) -> float:
    """Đèn bàn cần gập, chao hướng xuống bên phải."""
    c.drawPath(oval(0, y - 6 * u, 50 * u, 10 * u), fill("#2e3036"))
    c.drawLine(0, y - 8 * u, -30 * u, y - 140 * u, stroke("#3a3d44", 7 * u))
    c.drawLine(-30 * u, y - 140 * u, 50 * u, y - 210 * u, stroke("#3a3d44", 7 * u))
    c.drawCircle(-30 * u, y - 140 * u, 7 * u, fill("#2e3036"))
    shade_ = poly([(36 * u, y - 226 * u), (70 * u, y - 196 * u), (110 * u, y - 150 * u), (40 * u, y - 170 * u)])
    c.drawPath(shade_, fill("#2f6f5c"))
    if lit:
        c.drawPath(oval(76 * u, y - 160 * u, 30 * u, 10 * u), fill("#fff2c0"))
        _soft_glow(c, 70 * u, y - 140 * u, 220 * u, "#ffd890", 0.4)
    return 150 * u


def photo_frame(c, y, u) -> float:
    """Khung ảnh để bàn (ảnh 2 người, không mặt chi tiết)."""
    w, h = 96 * u, 124 * u
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 4 * u), fill("#7a4a2a"))
    c.drawRect(_R(-w / 2 + 10 * u, y - h + 10 * u, w / 2 - 10 * u, y - 10 * u), fill("#e8dcc4"))
    for dx, col in ((-16, "#5a7a9a"), (16, "#c87a6a")):
        c.drawCircle(dx * u, y - h * 0.58, 13 * u, fill("#e8b894"))
        c.drawPath(rrect((dx - 20) * u, y - h * 0.46, (dx + 20) * u, y - 10 * u, 10 * u), fill(col))
    return w


# ------------------------------------------------------------------ ĐỒ DÙNG HẰNG NGÀY (dưới sàn)
def standing_fan(c, y, u) -> float:
    """Quạt cây."""
    c.drawPath(oval(0, y - 10 * u, 110 * u, 18 * u), fill("#2e3036"))
    c.drawRect(_R(-9 * u, y - 560 * u, 9 * u, y - 14 * u), fill("#c8ccd2"))
    c.drawRect(_R(-14 * u, y - 330 * u, 14 * u, y - 300 * u), fill("#8a9098"))
    c.drawPath(rrect(-34 * u, y - 600 * u, 34 * u, y - 556 * u, 14 * u), fill("#3a3d44"))
    _fan_head(c, 0, y - 660 * u, 130 * u, u)
    return 270 * u


def bucket(c, y, u) -> float:
    """Xô nhựa xanh có quai."""
    w, h = 170 * u, 170 * u
    c.drawArc(_R(-w * 0.46, y - h - 70 * u, w * 0.46, y - h + 60 * u), 190, 160, False, stroke("#2a4a8a", 6 * u))
    c.drawPath(poly([(-w / 2, y - h), (w / 2, y - h), (w * 0.38, y), (-w * 0.38, y)]), fill("#3a78c2"))
    c.drawPath(rrect(-w / 2 - 6 * u, y - h - 8 * u, w / 2 + 6 * u, y - h + 8 * u, 5 * u), fill("#4a8ad2"))
    for f in (0.4, 0.75):
        c.drawLine(-w * (0.5 - 0.12 * f), y - h * (1 - f), w * (0.5 - 0.12 * f), y - h * (1 - f), stroke("#2f6ab0", 4 * u))
    _hi(c, -w * 0.3, y - h + 20 * u, y - 16 * u, 8 * u, 0.25)
    return w


def broom(c, y, u) -> float:
    """Chổi đót dựng đứng, cán tre, buộc dây đỏ."""
    c.drawPath(rrect(-7 * u, y - 620 * u, 7 * u, y - 200 * u, 5 * u), fill("#c8a060"))
    for k in range(4):
        c.drawLine(-7 * u, y - (560 - k * 110) * u, 7 * u, y - (560 - k * 110) * u, stroke("#a07a40", 3 * u))
    br = poly([(-16 * u, y - 230 * u), (16 * u, y - 230 * u), (70 * u, y), (-70 * u, y)])
    c.drawPath(br, fill("#d8b878"))
    for k in range(-6, 7):
        c.drawLine(k * 2 * u, y - 226 * u, k * 11 * u, y, stroke("#b8984a", 3 * u, 0.8))
    c.drawPath(rrect(-20 * u, y - 236 * u, 20 * u, y - 214 * u, 4 * u), fill("#c8352e"))
    return 150 * u


def umbrella(c, y, u) -> float:
    """Ô (dù) gấp dựng đứng, cán móc."""
    p = poly([(0, y), (-26 * u, y - 330 * u), (-8 * u, y - 400 * u), (8 * u, y - 400 * u), (26 * u, y - 330 * u)])
    c.drawPath(p, fill("#2a3a5a"))
    c.drawLine(-10 * u, y - 340 * u, 6 * u, y - 60 * u, stroke("#1e2a44", 3 * u))
    c.drawPath(rrect(-18 * u, y - 320 * u, 18 * u, y - 300 * u, 4 * u), fill("#1e2a44"))
    c.drawLine(0, y - 400 * u, 0, y - 470 * u, stroke("#5a3a22", 9 * u))
    c.drawArc(_R(0, y - 500 * u, 50 * u, y - 450 * u), 180, 180, False, stroke("#5a3a22", 9 * u))
    c.drawLine(0, y, 0, y + 2 * u, stroke("#c8ccd2", 4 * u))
    return 80 * u


def sandals(c, y, u) -> float:
    """Đôi dép tông xếp cạnh nhau (nhìn nghiêng): đế dày 2 lớp, quai chữ V."""
    for dx, dy, col in ((-80, 0, "#3a78c2"), (80, 0, "#c8463a")):
        sole = rrect((dx - 72) * u, y - 22 * u, (dx + 72) * u, y + dy, 10 * u)
        c.drawPath(sole, fill("#d9cfb8"))
        c.drawPath(rrect((dx - 72) * u, y - 22 * u, (dx + 72) * u, y - 12 * u, 6 * u), fill(col))
        c.drawPath(rrect((dx - 72) * u, y - 4 * u, (dx + 72) * u, y, 3 * u), fill(shade(col, -0.25)))
        strap = skia.Path()
        strap.moveTo((dx - 40) * u, y - 20 * u)
        strap.quadTo((dx - 6) * u, y - 66 * u, (dx + 14) * u, y - 22 * u)
        c.drawPath(strap, stroke(col, 9 * u))
        c.drawCircle((dx + 14) * u, y - 24 * u, 5 * u, fill(shade(col, -0.2)))
    return 310 * u


def backpack(c, y, u) -> float:
    """Ba lô xanh than đặt dưới sàn."""
    w, h = 200 * u, 270 * u
    c.drawArc(_R(-40 * u, y - h - 40 * u, 40 * u, y - h + 30 * u), 180, 180, False, stroke("#1e2a44", 10 * u))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 50 * u), fill("#2c3e66"))
    c.drawPath(rrect(-w * 0.36, y - h * 0.45, w * 0.36, y - 14 * u, 24 * u), fill("#34497a"))
    c.drawLine(-w * 0.3, y - h * 0.45 + 18 * u, w * 0.3, y - h * 0.45 + 18 * u, stroke("#c8ccd2", 4 * u))
    c.drawLine(-w / 2 + 30 * u, y - h + 40 * u, w / 2 - 30 * u, y - h + 40 * u, stroke("#c8ccd2", 4 * u, 0.7))
    return w


def trash_bin(c, y, u) -> float:
    """Thùng rác đạp chân."""
    w, h = 160 * u, 240 * u
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 14 * u), fill("#5a7a5a"))
    c.drawPath(rrect(-w / 2 - 6 * u, y - h - 14 * u, w / 2 + 6 * u, y - h + 10 * u, 8 * u), fill("#4a6a4a"))
    c.drawPath(rrect(-30 * u, y - 18 * u, 30 * u, y - 4 * u, 4 * u), fill("#2e3036"))
    _hi(c, -w * 0.3, y - h + 30 * u, y - 30 * u, 8 * u, 0.2)
    return w


def bamboo_basket(c, y, u) -> float:
    """Rổ tre đan."""
    w, h = 220 * u, 90 * u
    p = poly([(-w / 2, y - h), (w / 2, y - h), (w * 0.38, y), (-w * 0.38, y)])
    c.drawPath(p, fill("#c8a060"))
    c.save()
    c.clipPath(p, doAntiAlias=True)
    for k in range(-12, 13):
        c.drawLine(k * 18 * u, y - h, k * 18 * u + 40 * u, y, stroke("#a07a40", 3 * u, 0.8))
        c.drawLine(k * 18 * u, y - h, k * 18 * u - 40 * u, y, stroke("#a07a40", 3 * u, 0.8))
    c.restore()
    c.drawPath(rrect(-w / 2 - 6 * u, y - h - 8 * u, w / 2 + 6 * u, y - h + 6 * u, 6 * u), fill("#a07a40"))
    return w


def plastic_basin(c, y, u) -> float:
    """Chậu nhựa đỏ."""
    w, h = 260 * u, 80 * u
    c.drawPath(poly([(-w / 2, y - h), (w / 2, y - h), (w * 0.34, y), (-w * 0.34, y)]), fill("#c8352e"))
    c.drawPath(rrect(-w / 2 - 8 * u, y - h - 8 * u, w / 2 + 8 * u, y - h + 8 * u, 6 * u), fill("#d8463a"))
    _hi(c, -w * 0.3, y - h + 16 * u, y - 12 * u, 8 * u, 0.22)
    return w


# ------------------------------------------------------------------ GIƯỜNG (đặt dưới người nằm / đứng riêng)
BED_TOP = {"bed": 260.0, "hospital_bed": 330.0}      # mặt nệm cách sàn (u)


def draw_bed(c, kind, x, floor, u, L, head_dir=-1) -> None:
    """Giường nhìn ngang dài L (px) tâm x; head_dir = +1 đầu giường bên phải, -1 bên trái."""
    top = floor - BED_TOP.get(kind, 260.0) * u
    hx = x + head_dir * L / 2                 # đầu giường
    fx = x - head_dir * L / 2                 # chân giường
    l, r = min(hx, fx), max(hx, fx)
    _shadow(c, l - 20 * u, r + 20 * u, floor, u, 0.25)
    if kind == "hospital_bed":
        metal, dark = "#b8bec6", "#7a828c"
        c.drawLine(hx - head_dir * 40 * u, top - 520 * u, hx - head_dir * 40 * u, floor, stroke("#9aa0a8", 7 * u))  # cọc truyền
        c.drawLine(hx - head_dir * 40 * u, top - 520 * u, hx - head_dir * 110 * u, top - 520 * u, stroke("#9aa0a8", 5 * u))
        bx = hx - head_dir * 110 * u
        c.drawPath(rrect(bx - 26 * u, top - 510 * u, bx + 26 * u, top - 420 * u, 12 * u), fill("#e6f2f6", 0.85))
        c.drawLine(bx, top - 420 * u, x, top - 40 * u, stroke("#cfe2ea", 3 * u, 0.8))
        for px_ in (l + 50 * u, r - 50 * u):                                              # chân + bánh xe
            c.drawRect(_R(px_ - 9 * u, top + 70 * u, px_ + 9 * u, floor - 34 * u), fill(dark))
            c.drawCircle(px_, floor - 18 * u, 18 * u, fill("#2e3036"))
            c.drawCircle(px_, floor - 18 * u, 7 * u, fill("#8a9098"))
        c.drawPath(rrect(l, top + 50 * u, r, top + 86 * u, 8 * u), fill(metal))                 # khung
        c.drawLine(l + 40 * u, floor - 120 * u, r - 40 * u, floor - 120 * u, stroke(dark, 8 * u))
        c.drawPath(rrect(min(hx, hx - head_dir * 22 * u), top - 230 * u, max(hx, hx - head_dir * 22 * u),
                         top + 86 * u, 8 * u), fill(metal))                                  # thành đầu giường
        c.drawPath(rrect(min(fx, fx + head_dir * 22 * u), top - 120 * u, max(fx, fx + head_dir * 22 * u), top + 86 * u,
                         8 * u), fill(metal))
        c.drawPath(rrect(l + 18 * u, top, r - 18 * u, top + 56 * u, 18 * u), fill("#f4f6f6"))   # nệm + ga trắng
        c.drawLine(l + 30 * u, top + 30 * u, r - 30 * u, top + 30 * u, stroke("#9ac8d8", 6 * u, 0.6))
        rail_l, rail_r = sorted((hx - head_dir * 60 * u, x))                                 # thanh chắn nửa trên
        for yy in (top - 70 * u, top - 20 * u):
            c.drawLine(rail_l, yy, rail_r, yy, stroke(dark, 7 * u, 0.85))
        for xx in (rail_l, (rail_l + rail_r) / 2, rail_r):
            c.drawLine(xx, top - 70 * u, xx, top + 50 * u, stroke(dark, 6 * u, 0.85))
    else:
        wood, sheet = "#7a4a2a", "#efe9dc"
        for px_ in (l + 30 * u, r - 30 * u):
            c.drawRect(_R(px_ - 16 * u, top + 90 * u, px_ + 16 * u, floor), fill(shade(wood, -0.2)))
        c.drawPath(rrect(l, top + 60 * u, r, top + 130 * u, 8 * u), fill(wood))                 # thành giường
        c.drawPath(rrect(l, top + 60 * u, r, top + 72 * u, 5 * u), fill(shade(wood, 0.2)))
        c.drawPath(rrect(min(hx, hx - head_dir * 34 * u), top - 330 * u, max(hx, hx - head_dir * 34 * u), floor,
                         10 * u), fill(wood))                                                # đầu giường cao
        c.drawPath(rrect(min(hx, hx - head_dir * 34 * u) - 6 * u, top - 346 * u,
                         max(hx, hx - head_dir * 34 * u) + 6 * u, top - 318 * u, 8 * u), fill(shade(wood, 0.15)))
        c.drawPath(rrect(min(fx, fx + head_dir * 30 * u), top - 120 * u, max(fx, fx + head_dir * 30 * u), floor,
                         10 * u), fill(wood))                                                # chân giường thấp
        c.drawPath(rrect(l + 20 * u, top, r - 20 * u, top + 66 * u, 22 * u), fill(sheet))     # nệm
        c.drawLine(l + 30 * u, top + 44 * u, r - 30 * u, top + 44 * u, stroke("#c8b89a", 5 * u, 0.6))
    pw = 230 * u                                                                             # gối
    px0 = hx - head_dir * (40 * u + pw / 2)
    c.drawPath(rrect(px0 - pw / 2, top - 92 * u, px0 + pw / 2, top + 10 * u, 40 * u), fill("#fbfaf6"))
    c.drawLine(px0 - pw / 2 + 24 * u, top - 30 * u, px0 + pw / 2 - 24 * u, top - 30 * u, stroke("#d8d2c4", 4 * u))


def draw_blanket(c, kind, x, floor, u, L, head_dir, thick) -> None:
    """Chăn đắp từ chân tới ngực người nằm (vẽ SAU nhân vật)."""
    top = floor - BED_TOP.get(kind, 260.0) * u
    col = "#cfe3ee" if kind == "hospital_bed" else "#6a8ac0"
    foot = x - head_dir * L * 0.47
    chest = x + head_dir * L * 0.1
    l, r = min(foot, chest), max(foot, chest)
    h = max(thick * 1.05, 70 * u)         # phủ kín thân + chân (động tác nằm có chân hơi co)
    p = skia.Path()                       # gò chăn: cao ở hông, thấp dần về phía chân
    p.moveTo(foot, top + 70 * u)
    p.lineTo(foot, top - h * 0.45)
    p.cubicTo(foot + (chest - foot) * 0.25, top - h * 0.75, foot + (chest - foot) * 0.5, top - h * 1.05,
              foot + (chest - foot) * 0.75, top - h)
    p.lineTo(chest, top - h * 0.95)
    p.lineTo(chest, top + 70 * u)
    p.close()
    c.drawPath(p, fill(col))
    c.drawPath(rrect(l, top + 40 * u, r, top + 70 * u, 12 * u), fill(shade(col, -0.18)))      # mép chăn buông
    fold_l, fold_r = (chest - 60 * u, chest) if head_dir > 0 else (chest, chest + 60 * u)
    c.drawPath(rrect(fold_l, top - h * 0.95 - 8 * u, fold_r, top + 66 * u, 22 * u), fill(shade(col, 0.25)))  # mép gập
    if kind != "hospital_bed":
        for k in range(1, 5):
            xx = l + (r - l) * k / 5
            c.drawLine(xx, top - h + 16 * u, xx - 10 * u, top + 30 * u, stroke(shade(col, -0.12), 4 * u, 0.6))


def bed(c, y, u) -> float:
    draw_bed(c, "bed", 0, y, u, 1150 * u, -1)
    return 1150 * u


def hospital_bed(c, y, u) -> float:
    draw_bed(c, "hospital_bed", 0, y, u, 1150 * u, -1)
    return 1150 * u


# ------------------------------------------------------------------ MÁY TÍNH, MÂM CƠM
def desktop_computer(c, y, u) -> float:
    """Máy tính để bàn: màn hình + bàn phím + chuột + thùng máy."""
    mw, mh = 230 * u, 150 * u
    c.drawPath(rrect(110 * u, y - 190 * u, 180 * u, y, 8 * u), fill("#2e3036"))             # thùng máy
    c.drawCircle(145 * u, y - 165 * u, 6 * u, fill("#5ad0a0"))
    c.drawLine(122 * u, y - 140 * u, 168 * u, y - 140 * u, stroke("#4a4e56", 3 * u))
    c.drawPath(oval(-40 * u, y - 6 * u, 70 * u, 8 * u), fill("#3a3d44"))                     # chân màn
    c.drawRect(_R(-52 * u, y - 60 * u, -28 * u, y - 6 * u), fill("#3a3d44"))
    c.drawPath(rrect(-40 * u - mw / 2, y - 60 * u - mh, -40 * u + mw / 2, y - 56 * u, 8 * u), fill("#26282e"))
    scr = _R(-40 * u - mw / 2 + 10 * u, y - 50 * u - mh, -40 * u + mw / 2 - 10 * u, y - 70 * u)
    c.drawRect(scr, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, scr.top()), skia.Point(0, scr.bottom())], [color("#5a9ad8"), color("#24467a")], None)))
    for k in range(3):
        c.drawPath(rrect(scr.left() + 16 * u, scr.top() + (16 + k * 30) * u, scr.left() + (90 + k * 20) * u,
                         scr.top() + (28 + k * 30) * u, 3 * u), fill("#ffffff", 0.45))
    c.drawPath(rrect(-130 * u, y - 12 * u, 50 * u, y, 4 * u), fill("#3a3d44"))              # bàn phím
    for k in range(8):
        c.drawLine((-120 + k * 22) * u, y - 9 * u, (-108 + k * 22) * u, y - 9 * u, stroke("#8a9098", 3 * u))
    c.drawPath(oval(78 * u, y - 7 * u, 14 * u, 7 * u), fill("#3a3d44"))                     # chuột
    _soft_glow(c, -40 * u, y - 60 * u - mh / 2, 260 * u, "#9ac8f8", 0.16)
    return 330 * u


def meal_tray(c, y, u) -> float:
    """Mâm cơm gia đình (nhìn ngang hơi cao): mâm nhôm tròn, nồi cơm, bát canh, đĩa rau, đĩa cá, bát mắm, bát đũa."""
    w = 440 * u
    c.drawPath(oval(0, y - 6 * u, w / 2, 16 * u), fill("#b8bcc2"))                           # mặt mâm
    c.drawPath(oval(0, y - 2 * u, w / 2, 12 * u), fill("#9aa0a8"))
    c.drawPath(rrect(-w / 2, y - 12 * u, w / 2, y - 2 * u, 6 * u), fill("#c8ccd2"))          # vành mâm
    yy = y - 14 * u
    for name, dx, s in ((cooking_pot, -150, 0.62), (plate_food, -40, 0.75), (rice_bowl, 70, 0.72),
                        (rice_bowl, 150, 0.72)):
        c.save()
        c.translate(dx * u, 0)
        name(c, yy, u * s)
        c.restore()
    c.save()                                                                                  # bát canh
    c.translate(-110 * u, 0)
    _bowl(c, yy + 6 * u, u, 84 * u, 40 * u, "#e8e2d4", "#3a6aa8")
    c.drawPath(oval(0, yy - 34 * u, 38 * u, 7 * u), fill("#c8a050"))
    c.drawPath(oval(-10 * u, yy - 36 * u, 14 * u, 4 * u), fill("#5a8a3a"))
    c.restore()
    c.drawPath(oval(10 * u, yy - 4 * u, 20 * u, 6 * u), fill("#f2efe8"))                     # chén nước mắm
    c.drawPath(oval(10 * u, yy - 6 * u, 15 * u, 4 * u), fill("#b8762a"))
    c.drawCircle(14 * u, yy - 7 * u, 2.5 * u, fill("#d8352a"))
    return w


# ------------------------------------------------------------------ CHÓ, MÈO
def dog(c, y, u, col="#c8964e") -> float:
    """Chó vàng ngồi nhìn sang phải (kiểu chó ta)."""
    u = u * 1.15
    dark, light = shade(col, -0.25), shade(col, 0.3)
    c.drawPath(oval(0, y - 4 * u, 120 * u, 12 * u), fill("#000000", 0.2))
    tail = skia.Path()
    tail.moveTo(-70 * u, y - 40 * u)
    tail.cubicTo(-150 * u, y - 60 * u, -150 * u, y - 140 * u, -110 * u, y - 170 * u)
    c.drawPath(tail, stroke(col, 18 * u))
    c.drawPath(oval(-20 * u, y - 70 * u, 80 * u, 70 * u), fill(col))                         # thân ngồi
    c.drawPath(oval(-40 * u, y - 30 * u, 50 * u, 30 * u), fill(dark))                        # đùi sau
    c.drawPath(rrect(-60 * u, y - 22 * u, -10 * u, y, 10 * u), fill(dark))
    c.drawPath(poly([(20 * u, y - 130 * u), (70 * u, y - 170 * u), (80 * u, y - 90 * u), (40 * u, y - 60 * u)]),
               fill(col))                                                                    # cổ
    for xx in (30 * u, 58 * u):                                                               # chân trước
        c.drawPath(rrect(xx - 11 * u, y - 100 * u, xx + 11 * u, y, 10 * u), fill(col))
        c.drawPath(oval(xx + 4 * u, y - 4 * u, 16 * u, 6 * u), fill(light))
    c.drawPath(oval(78 * u, y - 190 * u, 50 * u, 42 * u), fill(col))                          # đầu
    c.drawPath(rrect(100 * u, y - 196 * u, 162 * u, y - 160 * u, 18 * u), fill(light))      # mõm
    c.drawCircle(160 * u, y - 186 * u, 9 * u, fill("#2a2220"))                               # mũi
    c.drawCircle(98 * u, y - 204 * u, 7 * u, fill("#2a2220"))                                # mắt
    c.drawCircle(100 * u, y - 206 * u, 2.5 * u, fill("#ffffff"))
    ear = poly([(52 * u, y - 222 * u), (70 * u, y - 280 * u), (92 * u, y - 226 * u)])
    c.drawPath(ear, fill(dark))
    c.drawLine(120 * u, y - 168 * u, 140 * u, y - 166 * u, stroke("#5a3a2a", 3 * u))
    return 280 * u


def cat(c, y, u, col="#8a8f98") -> float:
    """Mèo xám mướp ngồi, đuôi cuộn, nhìn sang phải (phóng nhẹ cho dễ thấy kiểu hoạt hình)."""
    u = u * 1.35
    dark = shade(col, -0.3)
    c.drawPath(oval(0, y - 3 * u, 70 * u, 8 * u), fill("#000000", 0.2))
    tail = skia.Path()
    tail.moveTo(-40 * u, y - 10 * u)
    tail.cubicTo(-110 * u, y - 10 * u, -100 * u, y + 2 * u, -20 * u, y - 4 * u)
    c.drawPath(tail, stroke(col, 13 * u))
    body = skia.Path()
    body.moveTo(-50 * u, y)
    body.cubicTo(-60 * u, y - 80 * u, -10 * u, y - 120 * u, 30 * u, y - 110 * u)
    body.cubicTo(55 * u, y - 80 * u, 50 * u, y - 30 * u, 40 * u, y)
    body.close()
    c.drawPath(body, fill(col))
    for k in range(3):                                                                        # vằn
        c.drawArc(_R(-40 * u, y - (90 - k * 22) * u, 30 * u, y - (60 - k * 22) * u), 200, 110, False,
                  stroke(dark, 6 * u, 0.7))
    c.drawPath(rrect(18 * u, y - 40 * u, 40 * u, y, 10 * u), fill(shade(col, 0.1)))         # chân trước
    c.drawPath(oval(30 * u, y - 140 * u, 40 * u, 34 * u), fill(col))                          # đầu
    for ex in (8, 44):                                                                         # tai
        c.drawPath(poly([((ex - 16) * u, y - 160 * u), (ex * u, y - 196 * u), ((ex + 14) * u, y - 164 * u)]),
                   fill(col))
        c.drawPath(poly([((ex - 8) * u, y - 164 * u), (ex * u, y - 184 * u), ((ex + 7) * u, y - 166 * u)]),
                   fill("#e8a8a8"))
    for ex in (20, 46):                                                                        # mắt
        c.drawPath(oval(ex * u, y - 146 * u, 6 * u, 8 * u), fill("#e8d860"))
        c.drawPath(oval(ex * u, y - 146 * u, 2 * u, 6 * u), fill("#1a1a1e"))
    c.drawPath(poly([(31 * u, y - 132 * u), (37 * u, y - 132 * u), (34 * u, y - 127 * u)]), fill("#d88a8a"))
    for s in (-1, 1):
        c.drawLine(34 * u + s * 8 * u, y - 128 * u, 34 * u + s * 40 * u, y - 132 * u, stroke("#f2efe8", 2 * u, 0.8))
    return 180 * u


def school_backpack(c, y, u) -> float:
    """Ba lô học sinh hồng có móc khoá."""
    w, h = 190 * u, 250 * u
    c.drawArc(_R(-38 * u, y - h - 36 * u, 38 * u, y - h + 26 * u), 180, 180, False, stroke("#b85a7a", 9 * u))
    c.drawPath(rrect(-w / 2, y - h, w / 2, y, 60 * u), fill("#e58fb0"))
    c.drawPath(rrect(-w * 0.34, y - h * 0.48, w * 0.34, y - 14 * u, 26 * u), fill("#ee9fbe"))
    c.drawLine(-w * 0.28, y - h * 0.48 + 18 * u, w * 0.28, y - h * 0.48 + 18 * u, stroke("#ffffff", 4 * u))
    c.drawCircle(w * 0.3, y - h * 0.35, 14 * u, fill("#f3c94e"))                              # móc khoá
    c.drawLine(w * 0.3, y - h * 0.35 - 14 * u, w * 0.26, y - h * 0.48 + 16 * u, stroke("#c8ccd2", 2.5 * u))
    return w


# ------------------------------------------------------------------ ghế trống (đặt riêng, không có người ngồi)
SEAT_TOP = 220.0      # mặt ghế ~0.22 chiều cao người lớn khi ngồi


def _empty_seat(kind):
    def fn(c, y, u) -> float:
        from . import seats
        seats.draw_seat(c, kind, 0, y, y - SEAT_TOP * u, 1000 * u)
        return 380 * u
    return fn


# ------------------------------------------------------------------ đạo cụ truyện làng núi (lô 11)
def incense_bowl(c, y, u, lit=True) -> float:
    """Bát hương sứ men lam + 3 nén nhang (đang cháy: đầu đỏ + khói)."""
    w, h = 120 * u, 80 * u
    c.drawPath(oval(0, y - 4 * u, w * 0.5, 8 * u), fill("#000000", 0.25))
    body = skia.Path()
    body.moveTo(-w / 2, y - h)
    body.cubicTo(-w / 2, y - h * 0.2, -w * 0.3, y, 0, y)
    body.cubicTo(w * 0.3, y, w / 2, y - h * 0.2, w / 2, y - h)
    body.close()
    c.drawPath(body, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(-w / 2, 0), skia.Point(w / 2, 0)], [color("#c8ccd0"), color("#f4f4f0"), color("#b0b4ba")], [0, 0.4, 1])))
    c.drawPath(oval(0, y - h, w / 2, 10 * u), fill("#8a7a60"))                                # tro hương
    for k in range(3):
        c.drawLine(-w * 0.3, y - h * (0.35 + k * 0.18), w * 0.3, y - h * (0.35 + k * 0.18), stroke("#3a5a9a", 3 * u, 0.7))
    for dx in (-18, 0, 18):
        tx, ty = dx * 1.5 * u, y - h - 170 * u
        c.drawLine(dx * u, y - h, tx, ty, stroke("#c86a4a", 5 * u))
        if lit:
            c.drawCircle(tx, ty, 5 * u, fill("#ff5a2a"))
    if lit:
        s = skia.Path()
        s.moveTo(0, y - h - 180 * u)
        s.cubicTo(40 * u, y - h - 250 * u, -40 * u, y - h - 320 * u, 15 * u, y - h - 400 * u)
        p = stroke("#d8d8d8", 6 * u, 0.35)
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 4 * u))
        c.drawPath(s, p)
        _soft_glow(c, 0, y - h - 170 * u, 60 * u, "#ff7a3a", 0.5)
    return w * 1.1


def god_statue(c, y, u) -> float:
    """Tượng thần núi bằng gỗ cỡ nhỏ đặt trên bàn thờ (cao ~ 330u)."""
    # SửToon: tượng gỗ giản lược (không phụ thuộc bộ sinh nền của StoryToon)
    c.drawPath(rrect(-60 * u, y - 60 * u, 60 * u, y, 10 * u), fill("#5a3a22"))
    body = skia.Path()
    body.moveTo(-50 * u, y - 60 * u)
    body.cubicTo(-60 * u, y - 160 * u, -40 * u, y - 220 * u, 0, y - 230 * u)
    body.cubicTo(40 * u, y - 220 * u, 60 * u, y - 160 * u, 50 * u, y - 60 * u)
    body.close()
    c.drawPath(body, fill("#8a5a32"))
    c.drawCircle(0, y - 265 * u, 42 * u, fill("#9a6a3e"))
    c.drawPath(oval(0, y - 300 * u, 50 * u, 16 * u), fill("#6a4026"))
    return 240 * u


def kitchen_knife(c, y, u) -> float:
    """Con dao bếp đặt trên bàn, lưỡi hơi nghiêng lên để thấy bản dao."""
    c.save()
    c.rotate(-8, 0, y)
    L = 300 * u
    c.drawPath(rrect(-L * 0.5, y - 26 * u, -L * 0.12, y - 4 * u, 6 * u), fill("#4a2e1e"))       # cán gỗ
    for x in (-L * 0.42, -L * 0.3, -L * 0.2):
        c.drawCircle(x, y - 15 * u, 3.5 * u, fill("#c8c8c8"))
    blade = skia.Path()
    blade.moveTo(-L * 0.12, y - 4 * u)
    blade.lineTo(L * 0.5, y - 4 * u)
    blade.quadTo(L * 0.45, y - 40 * u, L * 0.2, y - 48 * u)
    blade.lineTo(-L * 0.12, y - 48 * u)
    blade.close()
    c.drawPath(blade, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, y - 48 * u), skia.Point(0, y - 4 * u)], [color("#e8ecf0"), color("#9aa2aa")], None)))
    c.drawLine(-L * 0.1, y - 8 * u, L * 0.46, y - 8 * u, stroke("#ffffff", 2 * u, 0.7))
    c.restore()
    return L * 1.05


def cigarettes_lighter(c, y, u) -> float:
    """Bao thuốc lá trơn (không chữ) mở nắp + điếu thuốc + bật lửa nhựa."""
    w, h = 64 * u, 96 * u
    x0 = -60 * u
    c.drawPath(rrect(x0 - w / 2, y - h, x0 + w / 2, y, 4 * u), fill("#e8e2d4"))
    c.drawRect(_R(x0 - w / 2, y - h * 0.62, x0 + w / 2, y - h * 0.42), fill("#b0302a"))
    for dx in (-14, 0, 14):
        c.drawPath(rrect(x0 + dx * u - 5 * u, y - h - 22 * u, x0 + dx * u + 5 * u, y - h + 4 * u, 2 * u),
                   fill("#d8a060" if dx else "#f4f2ec"))
    lx = 60 * u
    c.drawPath(rrect(lx - 20 * u, y - 80 * u, lx + 20 * u, y, 6 * u), fill("#2a6ab0"))           # bật lửa
    c.drawPath(rrect(lx - 20 * u, y - 96 * u, lx + 20 * u, y - 78 * u, 3 * u), fill("#b8bcc2"))
    return 200 * u


def rope_coil(c, y, u) -> float:
    """Cuộn dây thừng đay đặt sàn + một đầu dây duỗi ra."""
    col = "#b08a52"
    w = 280 * u
    for k in range(6):
        yy = y - 12 * u - k * 16 * u
        ww = w * (0.5 - k * 0.02)
        c.drawPath(oval(0, yy, ww, 22 * u), stroke(shade(col, -0.08 * (k % 2)), 16 * u))
        for j in range(10):
            a = j / 10 * math.tau
            c.drawLine(math.cos(a) * ww, yy + math.sin(a) * 22 * u - 6 * u, math.cos(a) * ww + 6 * u,
                       yy + math.sin(a) * 22 * u + 6 * u, stroke(shade(col, -0.3), 2 * u, 0.6))
    tail = skia.Path()
    tail.moveTo(w * 0.48, y - 20 * u)
    tail.cubicTo(w * 0.7, y - 10 * u, w * 0.75, y, w * 0.95, y - 4 * u)
    c.drawPath(tail, stroke(col, 15 * u))
    return w * 1.5


def folded_blanket(c, y, u) -> float:
    """Tấm chăn bông cũ gấp đặt sàn (vỏ chăn hoa tím bạc màu)."""
    w = 460 * u
    cols = ("#6a5a7a", "#7a6a8a", "#6e5e7e", "#7e6e8e")
    for k, col in enumerate(cols):
        t = y - (k + 1) * 34 * u
        c.drawPath(rrect(-w / 2 + k * 6 * u, t, w / 2 - k * 6 * u, t + 40 * u, 16 * u), fill(col))
        for j in range(5):
            c.drawCircle(-w * 0.35 + j * w * 0.17, t + 20 * u, 5 * u, fill("#c8b8d0", 0.45))
    c.drawLine(-w / 2 + 20 * u, y - 70 * u, w / 2 - 20 * u, y - 70 * u, stroke("#4a3e5a", 3 * u, 0.6))
    return w * 1.05


def cloth_shoes(c, y, u) -> float:
    """Đôi giày vải đen đế trắng mỏng, đặt song song (nhìn ngang)."""
    for k, dx in enumerate((-70 * u, 60 * u)):
        L, h = 250 * u, 72 * u
        c.save()
        c.translate(dx, -k * 6 * u)
        c.drawPath(rrect(-L / 2, y - 12 * u, L / 2, y, 6 * u), fill("#e8e4da"))               # đế
        up = skia.Path()
        up.moveTo(-L / 2, y - 12 * u)
        up.cubicTo(-L / 2, y - h, L * 0.1, y - h, L * 0.3, y - h * 0.55)
        up.cubicTo(L * 0.45, y - h * 0.4, L / 2, y - h * 0.3, L / 2, y - 12 * u)
        up.close()
        c.drawPath(up, fill("#1e1e22" if k else "#26262a"))
        c.drawPath(oval(-L * 0.18, y - h * 0.82, L * 0.2, 9 * u), fill("#0e0e10"))           # miệng giày
        c.drawLine(-L * 0.05, y - h * 0.8, L * 0.25, y - h * 0.55, stroke("#3a3a40", 3 * u, 0.7))
        c.restore()
    return 380 * u


def motorbike(c, y, u) -> float:
    """Xe máy số dựng chân chống (nhìn ngang, đầu xe bên phải): xe ôm đậu chờ khách."""
    L = 1050 * u
    R = 150 * u
    body = "#2a4a7a"
    for x in (-L * 0.36, L * 0.36):                                                          # bánh xe
        c.drawCircle(x, y - R, R, fill("#1a1a1e"))
        c.drawCircle(x, y - R, R * 0.62, fill("#9aa0a8"))
        c.drawCircle(x, y - R, R * 0.2, fill("#3a3a40"))
    c.drawLine(-L * 0.36, y - R, -L * 0.05, y - R * 1.6, stroke("#4a4a50", 20 * u))               # càng sau
    c.drawLine(L * 0.36, y - R, L * 0.27, y - 560 * u, stroke("#b8bcc2", 22 * u))                  # phuộc trước
    frame = skia.Path()                                                                      # thân + yếm
    frame.moveTo(-L * 0.42, y - 300 * u)
    frame.lineTo(-L * 0.05, y - 330 * u)
    frame.cubicTo(L * 0.1, y - 250 * u, L * 0.18, y - 240 * u, L * 0.26, y - 440 * u)
    frame.lineTo(L * 0.32, y - 440 * u)
    frame.lineTo(L * 0.3, y - 300 * u)
    frame.cubicTo(L * 0.15, y - 160 * u, -L * 0.1, y - 200 * u, -L * 0.3, y - 230 * u)
    frame.close()
    c.drawPath(frame, fill(body))
    c.drawPath(rrect(-L * 0.08, y - 280 * u, L * 0.08, y - 170 * u, 20 * u), fill("#3a3a40"))       # máy
    c.drawPath(rrect(-L * 0.42, y - 385 * u, -L * 0.02, y - 330 * u, 26 * u), fill("#1e1e22"))      # yên
    c.drawPath(rrect(L * 0.2, y - 600 * u, L * 0.4, y - 560 * u, 10 * u), fill("#2a2a2e"))         # ghi đông
    c.drawPath(oval(L * 0.38, y - 520 * u, 34 * u, 40 * u), fill("#f4f0d8"))                       # đèn pha
    c.drawLine(-L * 0.25, y - 160 * u, -L * 0.5, y - 150 * u, stroke("#8a8e94", 18 * u))           # ống xả
    c.drawLine(-L * 0.02, y - 170 * u, -L * 0.08, y, stroke("#3a3a40", 10 * u))                    # chân chống
    c.drawPath(oval(L * 0.24, y - 640 * u, 70 * u, 50 * u), fill("#c83a2a"))                       # mũ bảo hiểm treo
    c.drawPath(oval(0, y + 2 * u, L * 0.5, 12 * u), fill("#000000", 0.2))
    return L * 1.05


# ------------------------------------------------------------------ đăng ký
# bàn: (hàm vẽ, chiều rộng mặc định u)
TABLES: dict[str, tuple[Callable, float]] = {
    "dining_table": (dining_table, 560), "white_dining_table": (white_dining_table, 560),
    "plastic_table": (plastic_table, 440), "plastic_table_blue": (plastic_table_blue, 440),
    "coffee_table": (coffee_table, 520), "office_desk": (office_desk, 600), "metal_table": (metal_table, 520),
    "round_cafe_table": (round_cafe_table, 300), "low_tray_table": (low_tray_table, 480),
}
ITEMS: dict[str, Callable] = {
    "beer_bottle": beer_bottle, "green_bottle": green_bottle, "wine_bottle": wine_bottle,
    "water_bottle": water_bottle, "soy_sauce": soy_sauce, "medicine_bottle": medicine_bottle, "glass_jar": glass_jar,
    "mug": mug, "red_mug": red_mug, "water_glass": water_glass, "beer_glass": beer_glass, "wine_glass": wine_glass,
    "tea_cup": tea_cup, "teapot": teapot, "paper_cup": paper_cup, "plastic_cup": plastic_cup,
    "oil_lamp": oil_lamp, "oil_lamp_unlit": oil_lamp_unlit, "flashlight": flashlight,
    # đồ dùng hằng ngày — trên bàn
    "rice_bowl": rice_bowl, "plate_food": plate_food, "cooking_pot": cooking_pot, "kettle": kettle,
    "thermos": thermos, "rice_cooker": rice_cooker, "gas_stove": gas_stove, "alarm_clock": alarm_clock,
    "radio": radio, "old_tv": old_tv, "vase_flowers": vase_flowers, "book_stack": book_stack,
    "notebook_pen": notebook_pen, "laptop": laptop, "candle": candle, "tissue_box": tissue_box,
    "eyeglasses": eyeglasses, "table_fan": table_fan, "desk_lamp": desk_lamp, "photo_frame": photo_frame,
    # dưới sàn
    "standing_fan": standing_fan, "bucket": bucket, "broom": broom, "umbrella": umbrella, "sandals": sandals,
    "backpack": backpack, "trash_bin": trash_bin, "bamboo_basket": bamboo_basket, "plastic_basin": plastic_basin,
    # máy tính, mâm cơm, giường, thú cưng, ba lô học sinh, ghế trống
    "desktop_computer": desktop_computer, "meal_tray": meal_tray, "bed": bed, "hospital_bed": hospital_bed,
    "dog": dog, "cat": cat, "school_backpack": school_backpack,
    "red_plastic_chair": _empty_seat("plastic_chair_red"), "red_plastic_stool": _empty_seat("plastic_stool"),
    "empty_wooden_chair": _empty_seat("wooden_chair"),
    # truyện làng núi: bát hương, tượng thần nhỏ, dao, thuốc lá; sàn: dây thừng, chăn gấp, giày vải, xe máy
    "incense_bowl": incense_bowl, "god_statue": god_statue, "kitchen_knife": kitchen_knife,
    "cigarettes_lighter": cigarettes_lighter, "rope_coil": rope_coil, "folded_blanket": folded_blanket,
    "cloth_shoes": cloth_shoes, "motorbike": motorbike,
}
# đồ to / đặt sàn: không xếp lên mặt bàn (là đạo cụ đứng riêng cạnh nhân vật)
FLOOR_ITEMS = frozenset({"standing_fan", "bucket", "broom", "umbrella", "sandals", "backpack", "trash_bin",
                         "bamboo_basket", "plastic_basin", "bed", "hospital_bed", "dog", "cat", "school_backpack",
                         "red_plastic_chair", "red_plastic_stool", "empty_wooden_chair",
                         "rope_coil", "folded_blanket", "cloth_shoes", "motorbike"})
TABLE_ITEMS = tuple(k for k in ITEMS if k not in FLOOR_ITEMS)
NAMES_VI = {
    "dining_table": "bàn ăn gỗ", "white_dining_table": "bàn ăn trắng", "plastic_table": "bàn nhựa đỏ quán vỉa hè",
    "plastic_table_blue": "bàn nhựa xanh", "coffee_table": "bàn trà phòng khách", "office_desk": "bàn làm việc",
    "metal_table": "bàn sắt (thẩm vấn / bệnh viện)", "round_cafe_table": "bàn cà phê tròn",
    "low_tray_table": "mâm gỗ thấp ngồi bệt",
    "beer_bottle": "chai bia nâu", "green_bottle": "chai thủy tinh xanh (rượu/soju)", "wine_bottle": "chai rượu vang",
    "water_bottle": "chai nước suối", "soy_sauce": "chai nước tương/nước mắm", "medicine_bottle": "lọ thuốc",
    "glass_jar": "hũ thủy tinh", "mug": "cốc sứ trắng", "red_mug": "cốc sứ đỏ", "water_glass": "ly nước",
    "beer_glass": "cốc bia hơi", "wine_glass": "ly rượu vang", "tea_cup": "chén trà", "teapot": "ấm trà",
    "paper_cup": "ly cà phê giấy", "plastic_cup": "ly nhựa trà đá",
    "oil_lamp": "đèn dầu (đang cháy)", "oil_lamp_unlit": "đèn dầu (tắt)", "flashlight": "đèn pin (đặt nằm)",
    "rice_bowl": "bát cơm + đũa", "plate_food": "đĩa thức ăn", "cooking_pot": "nồi nhôm", "kettle": "ấm đun nước",
    "thermos": "phích nước", "rice_cooker": "nồi cơm điện", "gas_stove": "bếp ga mini", "alarm_clock": "đồng hồ báo thức",
    "radio": "radio cũ", "old_tv": "TV đời cũ", "vase_flowers": "bình hoa", "book_stack": "chồng sách",
    "notebook_pen": "vở + bút", "laptop": "laptop", "candle": "nến (đang cháy)", "tissue_box": "hộp giấy ăn",
    "eyeglasses": "kính mắt", "table_fan": "quạt bàn", "desk_lamp": "đèn bàn (đang bật)", "photo_frame": "khung ảnh",
    "standing_fan": "quạt cây (đặt sàn)", "bucket": "xô nhựa (đặt sàn)", "broom": "chổi đót (đặt sàn)",
    "umbrella": "ô dựng (đặt sàn)", "sandals": "đôi dép (đặt sàn)", "backpack": "ba lô (đặt sàn)",
    "trash_bin": "thùng rác (đặt sàn)", "bamboo_basket": "rổ tre (đặt sàn)", "plastic_basin": "chậu nhựa (đặt sàn)",
    "desktop_computer": "máy tính để bàn", "meal_tray": "mâm cơm gia đình",
    "bed": "giường gỗ (đặt sàn)", "hospital_bed": "giường bệnh viện (đặt sàn)", "dog": "con chó (đặt sàn)",
    "cat": "con mèo (đặt sàn)", "school_backpack": "ba lô học sinh hồng (đặt sàn)",
    "red_plastic_chair": "ghế nhựa đỏ trống (đặt sàn)", "red_plastic_stool": "ghế đẩu đỏ trống (đặt sàn)",
    "empty_wooden_chair": "ghế gỗ trống (đặt sàn)",
    "incense_bowl": "bát hương (nhang đang cháy)", "god_statue": "tượng thần núi bằng gỗ (nhỏ, đặt bàn thờ)",
    "kitchen_knife": "con dao bếp", "cigarettes_lighter": "bao thuốc lá + bật lửa",
    "rope_coil": "cuộn dây thừng (đặt sàn)", "folded_blanket": "tấm chăn gấp (đặt sàn)",
    "cloth_shoes": "đôi giày vải đen (đặt sàn)", "motorbike": "xe máy / xe ôm đậu (đặt sàn)",
}
ALIASES = {
    "table": "dining_table", "ban": "dining_table", "ban_an": "dining_table", "desk": "office_desk",
    "street_table": "plastic_table", "interrogation_table": "metal_table", "cafe_table": "round_cafe_table",
    "bottle": "water_bottle", "beer": "beer_bottle", "wine": "wine_bottle", "soju": "green_bottle",
    "jar": "glass_jar", "pill_bottle": "medicine_bottle", "pills": "medicine_bottle", "cup": "mug",
    "coffee": "paper_cup", "coffee_cup": "paper_cup", "glass": "water_glass", "tea": "tea_cup",
    "iced_tea": "plastic_cup", "fish_sauce": "soy_sauce",
    "lamp": "oil_lamp", "kerosene_lamp": "oil_lamp", "den_dau": "oil_lamp", "torch": "flashlight", "den_pin": "flashlight",
    "bowl": "rice_bowl", "chopsticks": "rice_bowl", "plate": "plate_food", "dish": "plate_food", "pot": "cooking_pot",
    "flask": "thermos", "phich": "thermos", "clock": "alarm_clock", "tv": "old_tv", "television": "old_tv",
    "vase": "vase_flowers", "flowers": "vase_flowers", "books": "book_stack", "book": "book_stack",
    "notebook": "notebook_pen", "pen": "notebook_pen", "computer": "laptop", "tissues": "tissue_box",
    "glasses_pair": "eyeglasses", "fan": "standing_fan", "electric_fan": "standing_fan", "lamp_desk": "desk_lamp",
    "photo": "photo_frame", "picture_frame": "photo_frame", "pail": "bucket", "slippers": "sandals",
    "flip_flops": "sandals", "bag": "backpack", "trash_can": "trash_bin", "bin": "trash_bin", "basket": "bamboo_basket",
    "basin": "plastic_basin",
    "computer_desktop": "desktop_computer", "pc": "desktop_computer", "may_tinh": "desktop_computer",
    "tray": "meal_tray", "mam_com": "meal_tray", "family_meal": "meal_tray", "giuong": "bed",
    "giuong_benh": "hospital_bed", "puppy": "dog", "con_cho": "dog", "kitten": "cat", "con_meo": "cat",
    "schoolbag": "school_backpack", "red_chair": "red_plastic_chair", "ghe_do": "red_plastic_chair",
    "empty_chair": "empty_wooden_chair", "chair_empty": "empty_wooden_chair",
    "incense": "incense_bowl", "bat_huong": "incense_bowl", "incense_burner": "incense_bowl",
    "statue": "god_statue", "idol": "god_statue", "tuong": "god_statue", "tuong_than": "god_statue",
    "knife": "kitchen_knife", "dao": "kitchen_knife", "cigarettes": "cigarettes_lighter",
    "cigarette": "cigarettes_lighter", "lighter": "cigarettes_lighter", "thuoc_la": "cigarettes_lighter",
    "rope": "rope_coil", "day_thung": "rope_coil", "blanket": "folded_blanket", "chan": "folded_blanket",
    "shoes": "cloth_shoes", "giay": "cloth_shoes", "black_shoes": "cloth_shoes", "giay_vai": "cloth_shoes",
    "motorcycle": "motorbike", "scooter": "motorbike", "xe_may": "motorbike", "xe_om": "motorbike",
}
MAX_ITEMS = 6
_WIDTH = {"bed": 1150, "hospital_bed": 1150, "meal_tray": 440, "standing_fan": 270, "plastic_basin": 280,
          "bamboo_basket": 230, "dog": 340, "cat": 250, "red_plastic_chair": 380, "red_plastic_stool": 340,
          "empty_wooden_chair": 360, "trash_bin": 170, "backpack": 200, "school_backpack": 190,
          "rope_coil": 420, "folded_blanket": 480, "cloth_shoes": 400, "motorbike": 1100}


def item_width(kind: str) -> float:
    """Bề ngang ước lượng (u) của vật đứng riêng — để xếp cạnh nhân vật không chồng lên nhau."""
    if is_ai(kind):
        return ai_width(kind)
    return float(_WIDTH.get(kind, 180))


def resolve(name: str | None) -> str | None:
    """Tên chuẩn của bàn / vật từ tên tự do; không biết -> None."""
    if not name:
        return None
    n = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    if n.startswith("ai_"):              # đồ vật do Claude vẽ (assets/props/ai_*)
        return n if (PROPS / f"{n}.json").exists() else None
    n = ALIASES.get(n, n)
    return n if n in TABLES or n in ITEMS else None


def is_table(kind: str) -> bool:
    return kind in TABLES


@lru_cache(maxsize=256)
def prop_bounds(kind: str, items: tuple = (), wu: float | None = None) -> tuple[float, float, float, float] | None:
    """Khung bao thật (đơn vị u) của đạo cụ quanh (x = 0, sàn = 0): vẽ thử ở tỉ lệ nhỏ rồi đo phần có màu."""
    import numpy as np
    U, OX, FY = 0.2, 800, 1000
    s = skia.Surface(1600, 1150)
    cv = s.getCanvas()
    cv.clear(skia.ColorTRANSPARENT)
    draw_prop(cv, kind, OX, FY, U, items, wu * U if wu else None)
    a = s.makeImageSnapshot().toarray()[..., 3]
    ys, xs = np.nonzero(a > 8)
    if not len(xs):
        return None
    return ((xs.min() - OX) / U, (ys.min() - FY) / U, (xs.max() + 1 - OX) / U, (ys.max() + 1 - FY) / U)


def draw_prop_rot(c: skia.Canvas, kind: str, x: float, floor: float, u: float, items=(), width: float | None = None,
                  rot: float = 0.0) -> None:
    """Như draw_prop, xoay `rot` độ quanh tâm đồ vật rồi hạ xuống cho điểm thấp nhất chạm sàn (đặt nằm, lật...)."""
    rot = float(rot or 0.0) % 360.0
    b = prop_bounds(kind, tuple(items or ()), round(width / u, 1) if width else None) if rot else None
    if not b:
        draw_prop(c, kind, x, floor, u, items, width)
        return
    l, t, r, btm = (v * u for v in b)
    cx, cy = x + (l + r) / 2, floor + (t + btm) / 2
    rad = math.radians(rot)
    co, si = math.cos(rad), math.sin(rad)
    hw, hh = (r - l) / 2, (btm - t) / 2
    low = max(cy + dx * si + dy * co for dx in (-hw, hw) for dy in (-hh, hh))   # điểm thấp nhất sau khi xoay
    c.save()
    c.translate(0, floor - low)
    c.translate(cx, cy)
    c.rotate(rot)
    c.translate(-cx, -cy)
    draw_prop(c, kind, x, floor, u, items, width)
    c.restore()


def draw_prop(c: skia.Canvas, kind: str, x: float, floor: float, u: float, items=(), width: float | None = None) -> None:
    """Vẽ 1 đạo cụ tại (x, floor) — toạ độ bối cảnh; u = px cho 1 đơn vị người-cao-1000."""
    c.save()
    c.translate(x, 0)
    if kind in TABLES:
        fn, w0 = TABLES[kind]
        w = width if width else w0 * u
        top = fn(c, floor, u, w)
        names = [i for i in items if (i in ITEMS and i not in FLOOR_ITEMS) or is_ai(i)][:MAX_ITEMS]
        if names:
            inner = w * (0.36 if kind == "round_cafe_table" else 0.78)
            step = inner / len(names)
            for i, name in enumerate(names):
                xx = -inner / 2 + step * (i + 0.5)
                c.save()
                c.translate(xx, 0)
                if is_ai(name):
                    draw_ai(c, name, top + 2 * u, u)
                else:
                    ITEMS[name](c, top + 2 * u, u)
                c.restore()
    elif kind in ITEMS:
        _shadow(c, -30 * u, 30 * u, floor, u, 0.18)
        ITEMS[kind](c, floor, u)
    elif is_ai(kind):
        w = ai_width(kind) * u
        _shadow(c, -w / 2, w / 2, floor, u, 0.16)
        draw_ai(c, kind, floor, u)
    c.restore()


def table_height(kind: str) -> float:
    """Độ cao mặt bàn (đơn vị u) — để đặt bàn trước người ngồi."""
    return {"coffee_table": 250, "low_tray_table": 120, "plastic_table": 400, "plastic_table_blue": 400,
            "office_desk": 440}.get(kind, 430)


def render_preview(kinds, w: int = 1800, h: int = 900) -> skia.Image:
    """Tờ duyệt: mỗi bàn kèm vài vật; hàng dưới là mọi vật đứng riêng."""
    s = skia.Surface(w, h)
    c = s.getCanvas()
    c.clear(skia.Color4f(0.93, 0.92, 0.89, 1).toColor())
    u = 0.55
    tables = [k for k in kinds if k in TABLES]
    items = [k for k in kinds if k in ITEMS]
    if tables:
        step = w / len(tables)
        for i, k in enumerate(tables):
            draw_prop(c, k, step * (i + 0.5), h * 0.48, u * 0.6, items[i % len(items):][:3] if items else [],
                      width=min(TABLES[k][1] * u * 0.6, step * 0.9))
    if items:
        step = w / len(items)
        for i, k in enumerate(items):
            draw_prop(c, k, step * (i + 0.5), h * 0.92, u * 1.6)
    return s.makeImageSnapshot()


# ------------------------------------------------------------------ đồ vật do Claude vẽ, đặt trong cảnh
def is_ai(kind: str | None) -> bool:
    return bool(kind) and kind.startswith("ai_")


def _ai(kind: str):
    from .handheld import ai_prop
    return ai_prop(kind)


def ai_width(kind: str) -> float:
    """Bề ngang (u) phần có hình của đồ vật AI; `size` trong meta = cạnh hộp vuông so với người cao 1000u."""
    got = _ai(kind)
    if got is None:
        return 180.0
    m = got[1]
    box = m.get("box") or [0, 0, 1, 1]
    return float(m.get("size", 0.45)) * 1000 * (box[2] - box[0])


def draw_ai(c: skia.Canvas, kind: str, floor: float, u: float) -> None:
    """Đồ vật AI dựng thẳng: đáy phần có hình chạm `floor`, giữa phần có hình ở x = 0."""
    got = _ai(kind)
    if got is None:
        return
    img, m = got
    size = float(m.get("size", 0.45)) * 1000 * u
    box = m.get("box") or [0, 0, 1, 1]
    cx, bottom = (box[0] + box[2]) / 2, box[3]
    c.drawImageRect(img, _R(-cx * size, floor - bottom * size, (1 - cx) * size, floor + (1 - bottom) * size),
                    skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))


def catalog() -> list[dict]:
    """Đồ vật vẽ sẵn có thể đặt trong bối cảnh: group = table (bàn) | item (đặt bàn hoặc sàn) | floor (chỉ đặt sàn)."""
    out = [{"id": k, "label": NAMES_VI.get(k, k), "group": "table"} for k in TABLES]
    out += [{"id": k, "label": NAMES_VI.get(k, k), "group": "floor" if k in FLOOR_ITEMS else "item"} for k in ITEMS]
    return out


def thumb(kind: str, w: int = 480, h: int = 270) -> skia.Image:
    """Ảnh thu nhỏ 1 đồ vật trên nền giấy (cùng kiểu ảnh thu nhỏ đạo cụ AI)."""
    import numpy as np
    S = 1400
    s = skia.Surface(S, S)
    c = s.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    u = 0.9
    draw_prop(c, kind, S / 2, S * 0.85, u, width=TABLES[kind][1] * u if kind in TABLES else None)
    img = s.makeImageSnapshot()
    a = img.toarray()[:, :, 3]
    ys, xs = np.nonzero(a > 40)
    t = skia.Surface(w, h)
    tc = t.getCanvas()
    tc.clear(color("#e8dcc0"))
    if len(ys):
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        k = min(w * 0.8 / (x1 - x0), h * 0.84 / (y1 - y0))
        tc.drawImageRect(img, _R(x0, y0, x1, y1),
                         skia.Rect.MakeXYWH((w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2, (x1 - x0) * k, (y1 - y0) * k),
                         skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
    return t.makeImageSnapshot()
