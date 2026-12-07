"""Ảnh chèn cận cảnh đạo cụ lịch sử (shot `insert:<id>`): vật chính giữa, nền gỗ/lụa tối, vignette. Không chữ thật:
chữ trên chiếu chỉ/bản đồ là nét cọ trừu tượng."""
from __future__ import annotations

import json
import logging
import math
import random
from pathlib import Path

import skia

from ..render.skutil import capsule, circle, color, fill, oval, poly, rrect, save_png, shade, smooth, stroke
from .hist_locs import glow, lin, soft

log = logging.getLogger("sutoon.gen")
W, H = 2560, 1440


def R(l, t, r, b):
    return skia.Rect.MakeLTRB(l, t, r, b)


def _bg(c, kind="wood") -> None:
    if kind == "wood":
        c.drawRect(R(0, 0, W, H), lin((0, 0), (0, H), ["#4a2e1e", "#2a1a12"]))
        rng = random.Random(2)
        for _ in range(70):
            y = rng.uniform(0, H)
            c.drawLine(0, y, W, y + rng.uniform(-30, 30), stroke("#5a3a26", rng.uniform(2, 6), rng.uniform(0.2, 0.5)))
    elif kind == "silk":
        c.drawRect(R(0, 0, W, H), lin((0, 0), (W, H), ["#7a1a18", "#4a0e0e"]))
        for x in range(-H, W, 90):
            c.drawLine(x, H, x + H, 0, stroke("#8a2a22", 3, 0.35))
    else:
        c.drawRect(R(0, 0, W, H), lin((0, 0), (0, H), ["#2a2a30", "#141418"]))


def _vig(c) -> None:
    c.drawRect(R(0, 0, W, H), skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        skia.Point(W / 2, H / 2), W * 0.62, [color("#000000", 0), color("#000000", 0.65)], [0.45, 1])))


def _brush_text(c, l, t, r, b, cols, rows, col="#2a1a12", seed=1, vertical=True) -> None:
    """Chữ cọ trừu tượng (không đọc được) xếp cột dọc."""
    rng = random.Random(seed)
    cw, rh = (r - l) / cols, (b - t) / rows
    for i in range(cols):
        for j in range(rows):
            if rng.random() < 0.12:
                continue
            x0, y0 = l + i * cw + cw * 0.2, t + j * rh + rh * 0.15
            s = min(cw, rh) * 0.6
            for _ in range(rng.randint(3, 5)):
                a = (x0 + rng.uniform(0, s), y0 + rng.uniform(0, s))
                bb = (a[0] + rng.uniform(-s * 0.5, s * 0.5), a[1] + rng.uniform(-s * 0.3, s * 0.6))
                c.drawLine(*a, *bb, stroke(col, s * 0.12))


def ins_ngoc_ty(c):
    _bg(c, "silk")
    cx, cy = W / 2, H * 0.58
    c.drawPath(oval(cx, cy + 260, 620, 120), soft("#000000", 0.5, 30))
    c.drawPath(rrect(cx - 620, cy + 40, cx + 620, cy + 270, 60), fill("#c8282a"))   # gối lụa
    c.drawPath(rrect(cx - 600, cy + 50, cx + 600, cy + 120, 40), fill("#e04a3a", 0.6))
    for sx in (-1, 1):
        c.drawCircle(cx + sx * 620, cy + 150, 40, fill("#e0b43c"))
        c.drawLine(cx + sx * 620, cy + 190, cx + sx * 640, cy + 330, stroke("#e0b43c", 14))
    c.drawPath(rrect(cx - 330, cy - 180, cx + 330, cy + 80, 26), fill("#3f9a72"))          # khối ấn ngọc
    c.drawPath(rrect(cx - 330, cy - 180, cx - 230, cy + 80, 26), fill("#2f7a5a"))
    c.drawPath(rrect(cx - 300, cy - 160, cx + 260, cy - 120, 14), fill("#7ad0a8", 0.6))
    body = smooth([(cx - 250, cy - 180), (cx - 230, cy - 380), (cx - 60, cy - 470), (cx + 160, cy - 430), (cx + 260, cy - 300),
                   (cx + 250, cy - 180)], tension=0.35)                                     # núm ấn (thú cách điệu)
    c.drawPath(body, fill("#4fb088"))
    c.drawPath(smooth([(cx - 150, cy - 300), (cx, cy - 400), (cx + 150, cy - 330)], close=False), stroke("#2f7a5a", 18))
    c.drawCircle(cx + 120, cy - 360, 22, fill("#1a3a2a"))
    c.drawPath(oval(cx - 140, cy - 380, 60, 26), fill("#ffffff", 0.35))
    glow(c, cx, cy - 200, 700, "#ffe6a0", 0.25)


def ins_chieu_chi(c):
    _bg(c, "wood")
    l, r, t, b = 420, W - 420, 250, H - 250
    c.drawPath(rrect(l + 20, t + 30, r + 20, b + 30, 10), soft("#000000", 0.5, 25))
    c.drawRect(R(l, t, r, b), fill("#f0d27a"))
    c.drawRect(R(l + 30, t + 30, r - 30, b - 30), stroke("#b8902e", 8))
    for k in range(5):   # hoạ tiết rồng mây mờ
        c.drawCircle(l + 300 + k * 380, t + 150, 60, fill("#e8c460", 0.8))
    _brush_text(c, l + 140, t + 260, r - 520, b - 120, 14, 7, seed=4)
    c.drawPath(rrect(r - 420, b - 360, r - 160, b - 100, 10), fill("#c8282e", 0.9))          # dấu son
    c.drawPath(rrect(r - 400, b - 340, r - 180, b - 120, 6), stroke("#f0d27a", 8))
    for x in (l - 40, r + 40):
        c.drawPath(rrect(x - 40, t - 60, x + 40, b + 60, 30), fill("#7a3a1a"))
        c.drawPath(rrect(x - 50, t - 90, x + 50, t - 50, 20), fill("#e0b43c"))
        c.drawPath(rrect(x - 50, b + 50, x + 50, b + 90, 20), fill("#e0b43c"))


def ins_ban_do(c):
    _bg(c, "wood")
    l, r, t, b = 300, W - 300, 200, H - 200
    c.drawRect(R(l + 20, t + 30, r + 20, b + 30), soft("#000000", 0.5, 25))
    c.drawRect(R(l, t, r, b), fill("#e6d4a8"))
    rng = random.Random(5)
    for _ in range(18):   # núi
        x, y = rng.uniform(l + 100, r - 600), rng.uniform(t + 100, b - 200)
        c.drawPath(poly([(x - 70, y + 50), (x, y - 60), (x + 70, y + 50)]), fill("#8a7a5a"))
        c.drawPath(poly([(x, y - 60), (x + 70, y + 50), (x + 20, y + 50)]), fill("#6a5a3a"))
    river = skia.Path()
    river.moveTo(l, b - 300)
    river.cubicTo(l + 700, b - 500, l + 1100, t + 300, r, t + 400)
    c.drawPath(river, stroke("#5a8aa0", 60))
    c.drawPath(river, stroke("#7aa8bc", 26))
    for k in range(12):   # bãi cọc
        x = l + 1250 + k * 45
        c.drawLine(x, t + 560 + (k % 3) * 30, x + 6, t + 500 + (k % 3) * 30, stroke("#3a2a1e", 8))
    for (x0, y0, x1, y1, col) in ((r - 200, t + 300, l + 1500, t + 520, "#2a4a7a"), (l + 300, b - 200, l + 1150, t + 650, "#b8282a"),
                                  (l + 600, t + 200, l + 1300, t + 560, "#b8282a")):
        p = skia.Path()
        p.moveTo(x0, y0)
        p.quadTo((x0 + x1) / 2, min(y0, y1) - 150, x1, y1)
        pen = stroke(col, 22)
        pen.setPathEffect(skia.DashPathEffect.Make([60, 30], 0))
        c.drawPath(p, pen)
        a = math.atan2(y1 - ((y0 + y1) / 2 - 150), x1 - (x0 + x1) / 2)
        c.drawPath(poly([(x1 + math.cos(a) * 60, y1 + math.sin(a) * 60), (x1 + math.cos(a + 2.4) * 60, y1 + math.sin(a + 2.4) * 60),
                         (x1 + math.cos(a - 2.4) * 60, y1 + math.sin(a - 2.4) * 60)]), fill(col))
    for (x, y, col) in ((l + 1200, t + 640, "#b8282a"), (r - 400, t + 280, "#2a4a7a")):
        c.drawLine(x, y, x, y - 140, stroke("#3a2418", 8))
        c.drawPath(poly([(x, y - 140), (x + 90, y - 115), (x, y - 90)]), fill(col))
    c.drawRect(R(l, t, r, b), stroke("#8a6a3a", 14))


def ins_kiem_bau(c):
    _bg(c, "silk")
    cy = H * 0.52
    for x in (W * 0.22, W * 0.78):   # giá kiếm
        c.drawPath(rrect(x - 40, cy - 40, x + 40, H - 180, 14), fill("#3a2016"))
        c.drawPath(capsule(x, cy - 30, x, cy - 120, 60, 40), fill("#4a2a1a"))
    c.drawPath(rrect(W * 0.15, H - 220, W * 0.85, H - 160, 20), fill("#2a160e"))
    l, r = W * 0.16, W * 0.86
    c.drawPath(rrect(l, cy - 70, l + 420, cy + 70, 30), fill("#5a2a1a"))                     # chuôi
    for k in range(9):
        c.drawLine(l + 30 + k * 44, cy - 70, l + 60 + k * 44, cy + 70, stroke("#2a1208", 10))
    c.drawCircle(l - 30, cy, 70, fill("#c9a04a"))
    c.drawPath(rrect(l + 420, cy - 170, l + 480, cy + 170, 20), fill("#d9b04a"))             # đốc
    blade = poly([(l + 480, cy - 55), (r - 120, cy - 45), (r, cy), (r - 120, cy + 45), (l + 480, cy + 55)])
    c.drawPath(blade, lin((0, cy - 55), (0, cy + 55), ["#f8fafc", "#9aa2aa"]))
    c.drawLine(l + 500, cy, r - 60, cy, stroke("#ffffff", 4, 0.8))
    glow(c, r - 400, cy - 30, 300, "#ffffff", 0.35)


def ins_trong_dong(c):
    _bg(c, "dark")
    cx, cy, rr = W / 2, H / 2, 620
    c.drawPath(oval(cx + 30, cy + 40, rr, rr), soft("#000000", 0.6, 30))
    c.drawCircle(cx, cy, rr, fill("#8a6a3a"))
    c.drawCircle(cx, cy, rr, stroke("#5a4224", 16))
    # mặt trời 14 cánh ở tâm
    pts = []
    for k in range(28):
        a = math.radians(k * 360 / 28 - 90)
        r_ = 170 if k % 2 == 0 else 70
        pts.append((cx + math.cos(a) * r_, cy + math.sin(a) * r_))
    c.drawPath(poly(pts), fill("#d8b060"))
    c.drawCircle(cx, cy, 60, fill("#e8c470"))
    for k, r_ in enumerate((230, 300, 400, 480, 560)):   # vành hoa văn
        c.drawCircle(cx, cy, r_, stroke("#5a4224", 8))
        if k in (1, 3):
            for j in range(48 if k == 3 else 32):
                a = math.radians(j * 360 / (48 if k == 3 else 32))
                c.drawCircle(cx + math.cos(a) * (r_ + 35), cy + math.sin(a) * (r_ + 35), 12, stroke("#c8a050", 5))
    for j in range(10):   # chim bay vòng (cách điệu)
        a = math.radians(j * 36)
        x, y = cx + math.cos(a) * 520, cy + math.sin(a) * 520
        c.save()
        c.translate(x, y)
        c.rotate(math.degrees(a) + 90)
        c.drawPath(poly([(-40, 0), (40, -10), (60, 0), (40, 10)]), fill("#c8a050"))
        c.drawPath(poly([(-10, 0), (10, -40), (20, 0)]), fill("#c8a050"))
        c.restore()
    glow(c, cx - 200, cy - 250, 500, "#ffe0a0", 0.25)


def ins_lenh_bai(c):
    _bg(c, "silk")
    cx, cy = W / 2, H / 2
    c.drawPath(rrect(cx - 280, cy - 520, cx + 300, cy + 560, 40), soft("#000000", 0.5, 30))
    c.drawPath(rrect(cx - 280, cy - 540, cx + 280, cy + 540, 40), fill("#d9b04a"))
    c.drawPath(rrect(cx - 230, cy - 490, cx + 230, cy + 490, 30), fill("#a3262a"))
    c.drawPath(circle(cx, cy - 330, 120), fill("#d9b04a"))
    c.drawPath(circle(cx, cy - 330, 80), fill("#a3262a"))
    _brush_text(c, cx - 120, cy - 150, cx + 120, cy + 420, 1, 4, col="#f0d27a", seed=9)
    c.drawLine(cx, cy - 540, cx, cy - 680, stroke("#c8282e", 16))
    for k in range(7):
        c.drawLine(cx, cy + 540, cx + (k - 3) * 18, cy + 700, stroke("#c8282e", 12))


def ins_binh_ruou(c):
    _bg(c, "wood")
    base = H * 0.8
    c.drawPath(oval(W / 2, base, 900, 90), fill("#2a160e", 0.6))
    vx = W * 0.4
    vase = smooth([(vx - 70, base - 760), (vx + 70, base - 760), (vx + 60, base - 600), (vx + 260, base - 330), (vx + 220, base - 40),
                   (vx, base), (vx - 220, base - 40), (vx - 260, base - 330), (vx - 60, base - 600)], tension=0.35)
    c.drawPath(vase, fill("#e8e4d8"))
    for k in range(3):
        c.drawPath(smooth([(vx - 240, base - 330 + k * 90), (vx, base - 360 + k * 90), (vx + 240, base - 330 + k * 90)], close=False),
                   stroke("#3a5a9a", 14))
    c.drawPath(oval(vx - 120, base - 450, 40, 120), fill("#ffffff", 0.5))
    for k, x in enumerate((W * 0.62, W * 0.72)):
        c.drawPath(smooth([(x - 110, base - 170), (x + 110, base - 170), (x + 70, base - 20), (x - 70, base - 20)], tension=0.3),
                   fill("#e8e4d8"))
        c.drawPath(oval(x, base - 170, 110, 26), fill("#8a5a2a"))
        c.drawPath(smooth([(x - 70, base - 100), (x + 70, base - 100)], close=False), stroke("#3a5a9a", 8))
    glow(c, W * 0.5, H * 0.3, 800, "#ffcc88", 0.25)


def ins_but_nghien(c):
    _bg(c, "wood")
    c.drawRect(R(260, 260, W * 0.62, H - 220), fill("#f0e8d6"))     # giấy dó
    _brush_text(c, 380, 360, W * 0.58, H - 300, 7, 6, seed=11)
    nx, ny = W * 0.78, H * 0.62
    c.drawPath(rrect(nx - 260, ny - 170, nx + 260, ny + 170, 40), fill("#2a2a2e"))          # nghiên
    c.drawPath(oval(nx, ny + 40, 180, 90), fill("#0e0e10"))
    c.drawPath(oval(nx - 40, ny + 20, 60, 20), fill("#ffffff", 0.18))
    c.save()
    c.translate(W * 0.66, H * 0.4)
    c.rotate(-30)
    c.drawPath(rrect(-500, -26, 200, 26, 20), fill("#a87a4a"))       # bút lông
    c.drawPath(rrect(-520, -30, -470, 30, 10), fill("#3a2418"))
    c.drawPath(smooth([(200, -34), (300, -20), (380, 0), (300, 20), (200, 34)], tension=0.4), fill("#1a1410"))
    c.restore()


INSERTS: dict[str, dict] = {
    "ngoc_ty": {"fn": ins_ngoc_ty, "label": "Ấn ngọc (ngọc tỷ) trên gối lụa",
                "tags": ["ấn", "ngọc tỷ", "ấn ngọc", "ấn vàng", "quốc ấn", "ấn tín", "truyền ngôi", "seal"]},
    "chieu_chi": {"fn": ins_chieu_chi, "label": "Chiếu chỉ (cuộn lụa vàng, dấu son)",
                  "tags": ["chiếu", "chiếu chỉ", "chiếu thư", "sắc phong", "thánh chỉ", "chiếu dời đô", "hịch", "biểu", "edict"]},
    "ban_do": {"fn": ins_ban_do, "label": "Bản đồ hành quân (sông, núi, mũi tên)",
               "tags": ["bản đồ", "sa bàn", "kế sách", "bày binh", "bố trận", "hành quân", "chiến lược", "map"]},
    "kiem_bau": {"fn": ins_kiem_bau, "label": "Bảo kiếm trên giá",
                 "tags": ["kiếm", "gươm", "bảo kiếm", "thanh gươm", "thanh kiếm", "gươm thần", "sword"]},
    "trong_dong": {"fn": ins_trong_dong, "label": "Mặt trống đồng (mặt trời, chim bay)",
                   "tags": ["trống đồng", "trống", "đông sơn", "văn lang", "hùng vương", "lạc việt", "bronze drum"]},
    "lenh_bai": {"fn": ins_lenh_bai, "label": "Lệnh bài (thẻ lệnh vàng đỏ)",
                 "tags": ["lệnh bài", "thẻ lệnh", "binh phù", "hổ phù", "quân lệnh", "ra lệnh", "token"]},
    "binh_ruou": {"fn": ins_binh_ruou, "label": "Bình rượu & chén (gốm men lam)",
                  "tags": ["rượu", "chén rượu", "bình rượu", "yến tiệc", "tiệc", "uống rượu", "khao quân", "wine"]},
    "but_nghien": {"fn": ins_but_nghien, "label": "Bút lông, nghiên mực, giấy dó",
                   "tags": ["bút", "bút lông", "nghiên", "mực", "viết", "thư", "bức thư", "sách", "thơ", "văn", "thi cử", "brush"]},
}


def build(out_root: Path, only: list[str] | None = None) -> list[Path]:
    out_root.mkdir(parents=True, exist_ok=True)
    res = []
    for iid, d in INSERTS.items():
        if only and iid not in only:
            continue
        s = skia.Surface(W, H)
        c = s.getCanvas()
        d["fn"](c)
        _vig(c)
        img = s.makeImageSnapshot()
        save_png(img, out_root / f"{iid}.png")
        th = skia.Surface(480, 270)
        th.getCanvas().drawImageRect(img, R(0, 0, 480, 270), skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
        (out_root / "thumbs").mkdir(exist_ok=True)
        save_png(th.makeImageSnapshot(), out_root / "thumbs" / f"{iid}.png")
        meta = {"id": iid, "label": d["label"], "tags": d["tags"], "image": f"{iid}.png", "style": "cutout",
                "camera_default": "push_in_slow", "provenance": {"kind": "procedural", "generator": "sutoon.gen.hist_inserts"}}
        (out_root / f"{iid}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        log.info("ảnh chèn: %s", iid)
        res.append(out_root / f"{iid}.png")
    return res
