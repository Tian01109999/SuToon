"""Đồ cầm tay vẽ ở tay phải nhân vật: điện thoại, đèn pin (có luồng sáng), đèn dầu (có quầng sáng).

Nguồn: `Action.hold` (động tác phone_call / hold_flashlight / hold_lamp) hoặc `CharacterInShot.prop`
(vd. đi bộ cầm đèn pin: action="walk", prop="flashlight").

Đèn pin và đèn dầu đặt tại điểm cầm của bàn tay (rig.hand_prop_anchor) nhưng luôn THẲNG ĐỨNG / hướng về phía
nhân vật nhìn (không xoay theo cổ tay) nên đúng với mọi tư thế tay. Vẽ trong toạ độ puppet (đã nhân ma trận gốc
của nhân vật, gồm cả lật trái/phải), tỉ lệ theo chiều cao puppet.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache

import skia

from ..paths import PROPS
from .skutil import color, fill, rrect

HELD = ("flashlight", "oil_lamp", "phone", "cane", "knife", "cigarette",
        # SửToon: đồ cầm cổ trang
        "sword", "spear", "scroll", "fan", "flag", "torch_fire", "hot")
# vẽ trực tiếp trên tay (không đổi sang ảnh chèn cận cảnh); điện thoại giữ cách cũ
DRAWN = ("flashlight", "oil_lamp", "cane", "knife", "cigarette",
         "sword", "spear", "scroll", "fan", "flag", "torch_fire", "hot")
ALIASES = {"torch": "flashlight", "den_pin": "flashlight", "flash_light": "flashlight", "lamp": "oil_lamp",
           "lantern": "oil_lamp", "kerosene_lamp": "oil_lamp", "den_dau": "oil_lamp", "oil_lantern": "oil_lamp",
           "mobile": "phone", "cellphone": "phone", "smartphone": "phone", "dien_thoai": "phone",
           "walking_stick": "cane", "stick": "cane", "gay": "cane", "gay_chong": "cane",
           "kitchen_knife": "knife", "dao": "knife", "blade": "knife", "machete": "knife",
           "cigarettes": "cigarette", "smoke": "cigarette", "thuoc_la": "cigarette", "dieu_thuoc": "cigarette",
           "kiem": "sword", "guom": "sword", "dao_kiem": "sword", "giao": "spear", "thuong": "spear", "lance": "spear",
           "chieu_chi": "scroll", "sac_phong": "scroll", "edict": "scroll", "cuon_giay": "scroll", "quat": "fan",
           "quat_long": "fan", "co": "flag", "co_lenh": "flag", "banner": "flag", "duoc": "torch_fire",
           "bo_duoc": "torch_fire", "hot_ngoc": "hot", "tablet": "hot", "ho": "hot"}
NAMES_VI = {"flashlight": "đèn pin (có luồng sáng)", "oil_lamp": "đèn dầu (có quầng sáng)", "phone": "điện thoại",
            "cane": "gậy chống (chống xuống đất)", "knife": "con dao", "cigarette": "điếu thuốc (có khói)",
            "sword": "thanh kiếm", "spear": "ngọn giáo (chống đất)", "scroll": "cuộn chiếu chỉ", "fan": "quạt lông",
            "flag": "cờ lệnh (chống đất)", "torch_fire": "bó đuốc (có lửa)", "hot": "thẻ hốt (quan cầm chầu)"}


def resolve(name: str | None) -> str | None:
    if not name:
        return None
    n = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    if n.startswith("ai_"):              # đạo cụ do Claude thiết kế (assets/props)
        return n if (PROPS / f"{n}.json").exists() else None
    n = ALIASES.get(n, n)
    return n if n in HELD else None


def ai_prop(aid: str):
    """(ảnh, meta) của đạo cụ AI; đọc lại khi tệp đổi."""
    f = PROPS / f"{aid}.json"
    try:
        return _ai_prop(aid, f.stat().st_mtime)
    except OSError:
        return None


@lru_cache(maxsize=32)
def _ai_prop(aid: str, _mt: float):
    meta = json.loads((PROPS / f"{aid}.json").read_text(encoding="utf-8"))
    img = skia.Image.open(str(PROPS / meta.get("image", f"{aid}.png")))
    return img, meta


def draw_ai_prop(c, aid: str, x: float, y: float, H: float, floor_y: float) -> None:
    """Đạo cụ AI: hộp vuông `size` x chiều cao người, điểm cầm (grip) đặt đúng tay; chống đất thì kéo cho chạm sàn."""
    got = ai_prop(aid)
    if got is None:
        return
    img, m = got
    size = float(m.get("size", 0.45)) * H
    gx, gy = (m.get("grip") or [0.5, 0.7])[:2]
    angle = float(m.get("angle", 0) or 0)
    if m.get("grounded"):
        bottom = float((m.get("box") or [0, 0, 1, 1])[3])
        if bottom - gy > 0.05 and floor_y > y:
            size = max(size * 0.5, min(size * 2.0, (floor_y - y) / (bottom - gy)))
        angle = 0.0
    c.save()
    c.translate(x, y)
    if angle:
        c.rotate(angle)
    c.drawImageRect(img, skia.Rect.MakeLTRB(-gx * size, -gy * size, (1 - gx) * size, (1 - gy) * size),
                    skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
    c.restore()


def grip_point(rig, bm) -> tuple[float, float]:
    """Điểm cầm của tay phải sau khi giải tư thế (toạ độ puppet)."""
    anchor = (rig.hand_prop_anchor or {}).get("point")
    if anchor:
        return bm["hand_r"].mapXY(*anchor)
    wx, wy = rig.bones["hand_r"].pivot
    return bm["hand_r"].mapXY(wx, wy + rig.height * 0.045)


def _beam(c, x, y, length, spread_deg, tilt_deg, w0) -> None:
    """Luồng sáng hình nón từ (x, y) hướng +x, nghiêng xuống tilt_deg; cộng sáng (screen)."""
    c.save()
    c.translate(x, y)
    c.rotate(tilt_deg)
    t = math.tan(math.radians(spread_deg))
    cone = skia.Path()
    cone.moveTo(0, -w0)
    cone.lineTo(length, -length * t - w0)
    cone.lineTo(length, length * t + w0)
    cone.lineTo(0, w0)
    cone.close()
    p = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, 0), skia.Point(length, 0)], [color("#fff4cc", 0.55), color("#fff4cc", 0.18), color("#fff4cc", 0)],
        [0, 0.55, 1]))
    p.setBlendMode(skia.BlendMode.kScreen)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, w0 * 0.8))
    c.drawPath(cone, p)
    core = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        skia.Point(0, 0), w0 * 4, [color("#ffffff", 0.9), color("#fff4cc", 0.4), color("#fff4cc", 0)], [0, 0.3, 1]))
    core.setBlendMode(skia.BlendMode.kScreen)
    c.drawCircle(0, 0, w0 * 4, core)
    c.restore()


def draw_flashlight(c, x, y, H, beam=True) -> None:
    """Đèn pin cầm ngang ở (x, y), đầu đèn hướng +x (phía nhân vật nhìn), hơi chúc xuống."""
    L, r = H * 0.12, H * 0.016
    tilt = 8.0
    c.save()
    c.translate(x, y)
    c.rotate(tilt)
    c.drawPath(rrect(-L * 0.35, -r, L * 0.45, r, r * 0.7), fill("#2a2c32"))                  # thân
    c.drawPath(skia.Path().addPoly([skia.Point(L * 0.43, -r), skia.Point(L * 0.65, -r * 1.6),
                                    skia.Point(L * 0.65, r * 1.6), skia.Point(L * 0.43, r)], True), fill("#9aa0a8"))
    c.drawPath(rrect(L * 0.63, -r * 1.6, L * 0.69, r * 1.6, r * 0.2), fill("#f4f8fa"))         # kính đèn
    c.drawPath(rrect(-L * 0.02, -r * 1.3, L * 0.12, -r * 0.8, r * 0.2), fill("#c8352e"))      # công tắc
    c.drawLine(-L * 0.3, -r * 0.45, L * 0.4, -r * 0.45, skia.Paint(AntiAlias=True, Color=color("#ffffff", 0.22),
                                                                   StrokeWidth=r * 0.3))
    c.restore()
    if beam:
        hx = x + math.cos(math.radians(tilt)) * L * 0.69
        hy = y + math.sin(math.radians(tilt)) * L * 0.69
        _beam(c, hx, hy, H * 1.9, 13.0, tilt + 4.0, r * 1.4)


def draw_oil_lamp(c, x, y, H) -> None:
    """Đèn dầu hột vịt đứng trên lòng bàn tay tại (x, y)."""
    from .furniture import oil_lamp
    c.save()
    c.translate(x, 0)
    oil_lamp(c, y - H * 0.004, H / 1000.0 * 0.95, lit=True)
    c.restore()


def draw_phone(c, rig, base, bm) -> None:
    """Điện thoại thẳng đứng nhô khỏi nắm tay (xoay theo bàn tay)."""
    wx, wy = rig.bones["hand_r"].pivot
    anchor = (rig.hand_prop_anchor or {}).get("point")
    hl = (anchor[1] - wy) * 2 if anchor else rig.height * 0.06
    w, h = rig.height * 0.05, rig.height * 0.105
    cy = wy + hl * 0.95
    c.save()
    c.concat(skia.Matrix.Concat(base, bm["hand_r"]))
    r = skia.Rect.MakeLTRB(wx - w / 2, cy - h * 0.15, wx + w / 2, cy + h * 0.85)
    c.drawRRect(skia.RRect.MakeRectXY(r, w * 0.22, w * 0.22), skia.Paint(AntiAlias=True, Color=color("#1e2230")))
    inner = skia.Rect.MakeLTRB(r.left() + w * 0.1, r.top() + w * 0.12, r.right() - w * 0.1, r.bottom() - w * 0.12)
    c.drawRRect(skia.RRect.MakeRectXY(inner, w * 0.15, w * 0.15), skia.Paint(AntiAlias=True, Color=color("#3a6aa8")))
    c.restore()


def draw_cane(c, x, y, H, floor_y) -> None:
    """Gậy chống gỗ: tay cầm cong ở nắm tay (x, y), thân gậy chạm đất trước mũi chân một chút."""
    tip = (x + H * 0.05, floor_y)
    col = "#6a4628"
    c.drawLine(x, y - H * 0.01, tip[0], tip[1], skia.Paint(AntiAlias=True, Color=color(col), StrokeWidth=H * 0.016,
                                                          StrokeCap=skia.Paint.kRound_Cap))
    hook = skia.Path()
    hook.moveTo(x, y - H * 0.01)
    hook.quadTo(x - H * 0.005, y - H * 0.05, x - H * 0.035, y - H * 0.04)
    c.drawPath(hook, skia.Paint(AntiAlias=True, Color=color(col), StrokeWidth=H * 0.016, Style=skia.Paint.kStroke_Style,
                                StrokeCap=skia.Paint.kRound_Cap))
    c.drawCircle(tip[0], tip[1] - H * 0.004, H * 0.009, fill("#3a2a1a"))


def draw_knife(c, x, y, H) -> None:
    """Con dao cầm trong nắm tay, lưỡi chĩa xuống phía trước (+x)."""
    c.save()
    c.translate(x, y)
    c.rotate(70)
    L = H * 0.17
    c.drawPath(rrect(-L * 0.32, -H * 0.011, L * 0.05, H * 0.011, H * 0.005), fill("#3a2416"))   # cán
    blade = skia.Path()
    blade.moveTo(L * 0.05, -H * 0.014)
    blade.lineTo(L * 0.62, -H * 0.014)
    blade.lineTo(L * 0.72, H * 0.004)
    blade.lineTo(L * 0.05, H * 0.014)
    blade.close()
    c.drawPath(blade, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, -H * 0.014), skia.Point(0, H * 0.014)], [color("#eef2f6"), color("#8a929a")], None)))
    c.restore()


def draw_cigarette(c, x, y, H) -> None:
    """Điếu thuốc kẹp giữa ngón tay, đầu cháy đỏ, sợi khói mảnh bay lên."""
    L = H * 0.05
    c.drawPath(rrect(x, y - H * 0.004, x + L, y + H * 0.004, H * 0.003), fill("#f4f2ec"))
    c.drawPath(rrect(x, y - H * 0.004, x + L * 0.3, y + H * 0.004, H * 0.003), fill("#d8a060"))
    c.drawCircle(x + L, y, H * 0.005, fill("#ff5a2a"))
    s = skia.Path()
    s.moveTo(x + L, y - H * 0.006)
    s.cubicTo(x + L + H * 0.03, y - H * 0.06, x + L - H * 0.03, y - H * 0.1, x + L + H * 0.01, y - H * 0.16)
    p = skia.Paint(AntiAlias=True, Color=color("#e0e0e0", 0.4), StrokeWidth=H * 0.006, Style=skia.Paint.kStroke_Style)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, H * 0.004))
    c.drawPath(s, p)


def _stroke(col, w):
    return skia.Paint(AntiAlias=True, Color=color(col), StrokeWidth=w, Style=skia.Paint.kStroke_Style,
                      StrokeCap=skia.Paint.kRound_Cap)


def draw_sword(c, x, y, H) -> None:
    """Kiếm thẳng cầm dựng chéo lên trước: chuôi bọc dây, đốc đồng, lưỡi sáng."""
    c.save()
    c.translate(x, y)
    c.rotate(-60)
    L = H * 0.36
    c.drawPath(rrect(-H * 0.05, -H * 0.009, H * 0.02, H * 0.009, H * 0.004), fill("#5a2a1a"))
    for k in range(4):
        c.drawLine(-H * 0.045 + k * H * 0.016, -H * 0.009, -H * 0.037 + k * H * 0.016, H * 0.009, _stroke("#2a140c", H * 0.003))
    c.drawPath(rrect(H * 0.018, -H * 0.03, H * 0.03, H * 0.03, H * 0.005), fill("#c9a04a"))
    blade = skia.Path()
    blade.moveTo(H * 0.03, -H * 0.011)
    blade.lineTo(L * 0.92, -H * 0.009)
    blade.lineTo(L, 0)
    blade.lineTo(L * 0.92, H * 0.009)
    blade.lineTo(H * 0.03, H * 0.011)
    blade.close()
    c.drawPath(blade, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, -H * 0.011), skia.Point(0, H * 0.011)], [color("#f4f6f8"), color("#8f98a2")], None)))
    c.drawLine(H * 0.04, 0, L * 0.9, 0, _stroke("#ffffff", H * 0.002))
    c.restore()


def draw_spear(c, x, y, H, floor_y) -> None:
    """Giáo dài chống đất cạnh người: cán gỗ thẳng đứng, mũi sắt + tua đỏ."""
    top = y - H * 0.55
    c.drawLine(x, floor_y, x, top, _stroke("#7a5230", H * 0.012))
    tip = skia.Path()
    tip.moveTo(x - H * 0.014, top)
    tip.lineTo(x, top - H * 0.09)
    tip.lineTo(x + H * 0.014, top)
    tip.close()
    c.drawPath(tip, fill("#d6dbe0"))
    c.drawLine(x, top, x, top - H * 0.085, _stroke("#8f98a2", H * 0.002))
    for k in range(5):
        c.drawLine(x, top + H * 0.006, x + (k - 2) * H * 0.008, top + H * 0.06, _stroke("#c8282e", H * 0.006))
    c.drawPath(rrect(x - H * 0.01, top - H * 0.002, x + H * 0.01, top + H * 0.012, H * 0.003), fill("#c9a04a"))


def draw_flag(c, x, y, H, floor_y) -> None:
    """Cờ lệnh: cán dài chống đất, lá cờ tam giác đỏ viền vàng (không chữ)."""
    top = y - H * 0.6
    c.drawLine(x, floor_y, x, top, _stroke("#6a4628", H * 0.011))
    c.drawCircle(x, top - H * 0.008, H * 0.009, fill("#c9a04a"))
    f = skia.Path()
    f.moveTo(x, top + H * 0.005)
    f.cubicTo(x + H * 0.12, top + H * 0.02, x + H * 0.2, top + H * 0.05, x + H * 0.24, top + H * 0.08)
    f.lineTo(x, top + H * 0.2)
    f.close()
    c.drawPath(f, fill("#c8282e"))
    c.drawPath(f, _stroke("#e8c04a", H * 0.006))
    c.drawCircle(x + H * 0.07, top + H * 0.085, H * 0.022, fill("#e8c04a", 0.9))


def draw_scroll(c, x, y, H) -> None:
    """Cuộn chiếu chỉ vàng hai trục gỗ, cầm ngang trước ngực."""
    w, h = H * 0.13, H * 0.05
    c.drawPath(rrect(x - w * 0.1, y - h * 0.5, x + w, y + h * 0.5, H * 0.004), fill("#f0d27a"))
    for k in range(3):
        yy = y - h * 0.25 + k * h * 0.25
        c.drawLine(x + w * 0.1, yy, x + w * 0.85, yy, _stroke("#b8902e", H * 0.003))
    for xx in (x - w * 0.1, x + w):
        c.drawPath(rrect(xx - H * 0.007, y - h * 0.62, xx + H * 0.007, y + h * 0.62, H * 0.005), fill("#7a3a1a"))


def draw_fan(c, x, y, H) -> None:
    """Quạt lông trắng (quân sư) cầm dựng lên."""
    r = H * 0.09
    c.drawLine(x, y, x, y - H * 0.05, _stroke("#6a4628", H * 0.008))
    cx, cy = x, y - H * 0.05 - r * 0.8
    p = skia.Path()
    p.addOval(skia.Rect.MakeLTRB(cx - r * 0.75, cy - r, cx + r * 0.75, cy + r * 0.9))
    c.drawPath(p, fill("#f4f2ea"))
    for k in range(-3, 4):
        c.drawLine(x, y - H * 0.05, cx + k * r * 0.2, cy - r * 0.85, _stroke("#cfcac0", H * 0.0025))
    c.drawPath(p, _stroke("#bdb7aa", H * 0.003))


def draw_torch_fire(c, x, y, H) -> None:
    """Bó đuốc: cán gỗ chéo, đầu quấn vải, lửa cam có quầng sáng."""
    tx, ty = x + H * 0.03, y - H * 0.14
    c.drawLine(x, y + H * 0.03, tx, ty, _stroke("#6a4628", H * 0.012))
    c.drawPath(rrect(tx - H * 0.014, ty - H * 0.01, tx + H * 0.014, ty + H * 0.02, H * 0.006), fill("#4a3424"))
    glow = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        skia.Point(tx, ty - H * 0.04), H * 0.16, [color("#ffb04a", 0.55), color("#ff7a2a", 0.0)], None))
    glow.setBlendMode(skia.BlendMode.kScreen)
    c.drawCircle(tx, ty - H * 0.04, H * 0.16, glow)
    for (k, col) in ((1.0, "#ff6a1a"), (0.66, "#ffb43a"), (0.36, "#fff0a0")):
        f = skia.Path()
        f.moveTo(tx - H * 0.025 * k, ty - H * 0.008)
        f.cubicTo(tx - H * 0.03 * k, ty - H * 0.05 * k, tx, ty - H * 0.07 * k, tx + H * 0.004, ty - H * 0.1 * k)
        f.cubicTo(tx + H * 0.02 * k, ty - H * 0.06 * k, tx + H * 0.03 * k, ty - H * 0.03 * k, tx + H * 0.025 * k, ty - H * 0.008)
        f.close()
        c.drawPath(f, fill(col))


def draw_hot(c, x, y, H) -> None:
    """Thẻ hốt ngà (quan cầm khi chầu): thanh dẹt dựng đứng."""
    c.save()
    c.translate(x, y)
    c.rotate(-8)
    c.drawPath(rrect(-H * 0.012, -H * 0.11, H * 0.012, H * 0.02, H * 0.008), fill("#efe6cf"))
    c.drawPath(rrect(-H * 0.012, -H * 0.11, H * 0.012, H * 0.02, H * 0.008), _stroke("#c9bc98", H * 0.002))
    c.restore()


def draw_held(c, rig, base: skia.Matrix, pose, kind: str, beam: bool = True, size: float = 1.0,
              rot: float = 0.0) -> None:
    """Vẽ đồ cầm ở tay phải. `base` = ma trận puppet -> canvas (đã gồm camera / lật hướng).
    `size`: phóng to / thu nhỏ quanh điểm cầm; đồ chống đất (gậy, giáo, cờ...) vẫn chạm sàn."""
    if "hand_r" not in rig.bones or (kind not in HELD and not kind.startswith("ai_")):
        return
    bm, _ = rig.solve(pose)
    if kind == "phone":
        draw_phone(c, rig, base, bm)
        return
    gx, gy = grip_point(rig, bm)
    size = max(0.4, min(3.0, float(size or 1.0)))
    c.save()
    c.concat(base)
    floor = rig.root_pivot[1]
    if rot:   # xoay quanh điểm cầm (toạ độ puppet: dương = nghiêng về phía nhân vật nhìn)
        c.translate(gx, gy)
        c.rotate(float(rot))
        c.translate(-gx, -gy)
    if abs(size - 1.0) > 1e-3:
        c.translate(gx, gy)
        c.scale(size, size)
        c.translate(-gx, -gy)
        floor = gy + (floor - gy) / size        # sàn thật trong toạ độ đã phóng
    if kind.startswith("ai_"):
        draw_ai_prop(c, kind, gx, gy, rig.height, floor)
    elif kind == "flashlight":
        draw_flashlight(c, gx, gy, rig.height, beam)
    elif kind == "cane":
        draw_cane(c, gx, gy, rig.height, floor)
    elif kind == "knife":
        draw_knife(c, gx, gy, rig.height)
    elif kind == "cigarette":
        draw_cigarette(c, gx, gy, rig.height)
    elif kind == "sword":
        draw_sword(c, gx, gy, rig.height)
    elif kind == "spear":
        draw_spear(c, gx, gy, rig.height, floor)
    elif kind == "flag":
        draw_flag(c, gx, gy, rig.height, floor)
    elif kind == "scroll":
        draw_scroll(c, gx, gy, rig.height)
    elif kind == "fan":
        draw_fan(c, gx, gy, rig.height)
    elif kind == "torch_fire":
        draw_torch_fire(c, gx, gy, rig.height)
    elif kind == "hot":
        draw_hot(c, gx, gy, rig.height)
    else:
        draw_oil_lamp(c, gx, gy, rig.height)
    c.restore()
