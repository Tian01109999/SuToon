"""Seat props: a chair drawn under a sitting character (side view, original flat-vector, skia).

A character whose action is `sit` gets a seat drawn BEHIND the puppet, in the puppet's own coordinates, so it follows
slot position, scale and facing automatically:

    CharacterInShot(action="sit", seat="wooden_chair")    # explicit
    CharacterInShot(action="sit")                          # auto: DEFAULT_SEAT unless the location already has one
    CharacterInShot(action="sit", seat="none")             # nothing (sitting on a baked bench / floor edge)

Local frame used by every drawer: x forward (the way the character faces) relative to the hip, y down, `floor` = the
floor line, `seat` = top of the seat surface (where the thighs rest), `u` = 1 unit at a 1000-unit puppet height.
"""
from __future__ import annotations

import math
from typing import Callable

import skia

from .skutil import fill, oval, poly, rrect, shade, stroke

DEFAULT_SEAT = "wooden_chair"
# slot names that mean "the location already drew a seat here" -> no auto chair
BAKED_SEAT_WORDS = ("sofa", "bench", "bed", "chair", "seat", "stool", "couch", "sit", "log", "stall", "behind_desk")


def _R(l, t, r, b) -> skia.Rect:
    return skia.Rect.MakeLTRB(l, t, r, b)


def _shadow(c, x0, x1, floor, u) -> None:
    p = fill("#000000", 0.22)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 8 * u))
    c.drawOval(_R(x0, floor - 10 * u, x1, floor + 12 * u), p)


def _leg(c, x, y0, y1, w, col, splay=0.0) -> None:
    c.drawPath(poly([(x - w / 2, y0), (x + w / 2, y0), (x + w / 2 + splay, y1), (x - w / 2 + splay, y1)]), fill(col))


# ------------------------------------------------------------------ drawers
def wooden_chair(c, floor, seat, u, col="#8a5a34") -> None:
    dark, light = shade(col, -0.25), shade(col, 0.18)
    _shadow(c, -150 * u, 190 * u, floor, u)
    th = 26 * u
    _leg(c, -112 * u, seat, floor, 20 * u, dark)                       # back leg (far)
    _leg(c, 150 * u, seat, floor, 20 * u, dark)
    c.drawPath(poly([(-128 * u, seat + th), (-104 * u, seat + th), (-104 * u, seat - 330 * u), (-140 * u, seat - 340 * u)]),
               fill(col))                                              # back post
    for k in range(3):                                                 # back rails
        y = seat - (110 + k * 85) * u
        c.drawPath(rrect(-142 * u, y - 14 * u, -96 * u, y + 14 * u, 5 * u), fill(light))
    c.drawPath(rrect(-150 * u, seat - 352 * u, -92 * u, seat - 318 * u, 10 * u), fill(light))
    c.drawPath(rrect(-130 * u, seat, 175 * u, seat + th, 8 * u), fill(col))   # seat
    c.drawLine(-125 * u, seat + 3 * u, 168 * u, seat + 3 * u, stroke(light, 5 * u))
    _leg(c, -116 * u, seat + th, floor, 22 * u, col)
    _leg(c, 156 * u, seat + th, floor, 22 * u, col)
    c.drawLine(-116 * u, floor - 90 * u, 156 * u, floor - 90 * u, stroke(dark, 10 * u))


def dining_chair_white(c, floor, seat, u) -> None:
    wooden_chair(c, floor, seat, u, "#e6e0d4")


def plastic_stool(c, floor, seat, u, col="#c8352e") -> None:
    """Low-back-less street stool (wide splayed legs)."""
    dark = shade(col, -0.28)
    _shadow(c, -150 * u, 170 * u, floor, u)
    c.drawPath(poly([(-120 * u, seat), (150 * u, seat), (178 * u, floor), (120 * u, floor), (20 * u, seat + 70 * u),
                     (-80 * u, seat + 70 * u), (-90 * u, floor), (-148 * u, floor)]), fill(col))
    c.drawPath(poly([(-60 * u, seat + 110 * u), (90 * u, seat + 110 * u), (60 * u, floor - 20 * u), (-30 * u, floor - 20 * u)]),
               fill(dark, 0.55))
    c.drawPath(rrect(-135 * u, seat - 14 * u, 165 * u, seat + 22 * u, 12 * u), fill(shade(col, 0.12)))
    c.drawLine(-120 * u, seat - 4 * u, 150 * u, seat - 4 * u, stroke(shade(col, 0.35), 5 * u))


def plastic_stool_blue(c, floor, seat, u) -> None:
    plastic_stool(c, floor, seat, u, "#3a78c2")


def plastic_chair(c, floor, seat, u, col="#f2f0ea") -> None:
    """Monobloc garden chair with a curved back."""
    dark = shade(col, -0.22)
    _shadow(c, -170 * u, 190 * u, floor, u)
    for x, sp in ((-128 * u, -14 * u), (150 * u, 18 * u)):
        _leg(c, x, seat + 10 * u, floor, 26 * u, dark, sp)
    back = skia.Path()
    back.moveTo(-100 * u, seat + 10 * u)
    back.cubicTo(-150 * u, seat - 120 * u, -170 * u, seat - 260 * u, -150 * u, seat - 330 * u)
    back.lineTo(-110 * u, seat - 330 * u)
    back.cubicTo(-120 * u, seat - 250 * u, -100 * u, seat - 120 * u, -60 * u, seat + 10 * u)
    back.close()
    c.drawPath(back, fill(col))
    c.drawPath(rrect(-130 * u, seat - 6 * u, 178 * u, seat + 26 * u, 14 * u), fill(col))
    c.drawLine(-120 * u, seat + 22 * u, 170 * u, seat + 22 * u, stroke(dark, 4 * u))
    c.drawPath(rrect(-120 * u, seat - 160 * u, 60 * u, seat - 138 * u, 10 * u), fill(col))   # armrest
    _leg(c, 40 * u, seat - 140 * u, seat, 18 * u, col)


def plastic_chair_blue(c, floor, seat, u) -> None:
    plastic_chair(c, floor, seat, u, "#4a86c8")


def plastic_chair_red(c, floor, seat, u) -> None:
    """Ghế nhựa đỏ có tựa (quán nhậu, đám cưới / đám giỗ ở quê)."""
    plastic_chair(c, floor, seat, u, "#c8352e")


def armchair(c, floor, seat, u, col="#6a8a5a") -> None:
    """Upholstered armchair: thick back, rolled arm, short wooden feet."""
    dark, light = shade(col, -0.25), shade(col, 0.15)
    _shadow(c, -200 * u, 220 * u, floor, u)
    for x in (-160 * u, 170 * u):
        _leg(c, x, floor - 40 * u, floor, 22 * u, "#5a3a22")
    c.drawPath(rrect(-205 * u, seat - 380 * u, -95 * u, floor - 40 * u, 50 * u), fill(dark))      # back
    c.drawPath(rrect(-185 * u, floor - 160 * u, 200 * u, floor - 38 * u, 26 * u), fill(dark))     # base
    c.drawPath(rrect(-140 * u, seat - 10 * u, 195 * u, seat + 70 * u, 30 * u), fill(col))        # cushion
    c.drawLine(-120 * u, seat + 6 * u, 180 * u, seat + 6 * u, stroke(light, 6 * u))
    c.drawPath(rrect(-170 * u, seat - 150 * u, 120 * u, seat - 70 * u, 40 * u), fill(light))      # arm (far side)
    c.drawCircle(120 * u, seat - 110 * u, 40 * u, fill(col))


def sofa(c, floor, seat, u, col="#3a5a4a") -> None:
    """Sofa section (side view): wooden frame, deep seat cushion, tall back cushion."""
    dark, light, wood = shade(col, -0.25), shade(col, 0.15), "#7a5232"
    _shadow(c, -220 * u, 240 * u, floor, u)
    c.drawPath(rrect(-215 * u, floor - 210 * u, 230 * u, floor - 120 * u, 14 * u), fill(wood))
    for x in (-195 * u, 210 * u):
        _leg(c, x, floor - 130 * u, floor, 26 * u, shade(wood, -0.2))
    c.drawPath(rrect(-215 * u, seat - 360 * u, -120 * u, floor - 120 * u, 18 * u), fill(wood))
    c.drawPath(rrect(-175 * u, seat - 320 * u, -60 * u, seat + 10 * u, 40 * u), fill(dark))       # back cushion
    c.drawPath(rrect(-150 * u, seat - 6 * u, 225 * u, floor - 200 * u, 26 * u), fill(col))      # seat cushion
    c.drawLine(-130 * u, seat + 8 * u, 210 * u, seat + 8 * u, stroke(light, 6 * u))


def office_chair(c, floor, seat, u, col="#2a2c32") -> None:
    light = shade(col, 0.25)
    _shadow(c, -170 * u, 190 * u, floor, u)
    c.drawLine(10 * u, seat + 40 * u, 10 * u, floor - 60 * u, stroke("#8a8e96", 22 * u))       # gas lift
    for dx in (-150, -40, 70, 170):                                                         # star base + casters
        c.drawLine(10 * u, floor - 60 * u, dx * u, floor - 28 * u, stroke(col, 16 * u))
        c.drawCircle(dx * u, floor - 16 * u, 16 * u, fill("#15161a"))
    c.drawPath(rrect(-120 * u, seat - 8 * u, 170 * u, seat + 40 * u, 16 * u), fill(col))
    c.drawLine(-100 * u, seat + 4 * u, 150 * u, seat + 4 * u, stroke(light, 5 * u))
    c.drawLine(-90 * u, seat + 20 * u, -140 * u, seat - 120 * u, stroke("#6a6e76", 14 * u))
    c.drawPath(rrect(-185 * u, seat - 380 * u, -110 * u, seat - 100 * u, 36 * u), fill(col))
    for k in range(6):
        y = seat - (360 - k * 45) * u
        c.drawLine(-176 * u, y, -118 * u, y, stroke(light, 3 * u, 0.5))
    c.drawPath(rrect(-60 * u, seat - 120 * u, 110 * u, seat - 100 * u, 8 * u), fill(col))      # armrest
    c.drawLine(20 * u, seat - 100 * u, 20 * u, seat, stroke(col, 14 * u))


def bench(c, floor, seat, u, col="#9a6a40") -> None:
    """Plain plank bench, no back (long: extends both ways)."""
    dark = shade(col, -0.25)
    _shadow(c, -330 * u, 330 * u, floor, u)
    c.drawPath(rrect(-320 * u, seat, 320 * u, seat + 34 * u, 6 * u), fill(col))
    c.drawLine(-315 * u, seat + 4 * u, 315 * u, seat + 4 * u, stroke(shade(col, 0.2), 5 * u))
    for x in (-270 * u, 270 * u):
        _leg(c, x, seat + 34 * u, floor, 34 * u, dark)
    c.drawLine(-270 * u, floor - 80 * u, 270 * u, floor - 80 * u, stroke(dark, 12 * u))


def park_bench(c, floor, seat, u, col="#3a6a48") -> None:
    wood = "#a8743e"
    _shadow(c, -330 * u, 330 * u, floor, u)
    for x in (-260 * u, 260 * u):
        _leg(c, x, seat, floor, 22 * u, col)
    c.drawLine(-150 * u, seat + 10 * u, -175 * u, seat - 300 * u, stroke(col, 18 * u))
    for k in range(3):
        y = seat - (110 + k * 70) * u
        c.drawPath(rrect(-205 * u, y - 18 * u, -130 * u, y + 18 * u, 6 * u), fill(wood))
    for k in range(3):
        c.drawPath(rrect(-170 * u + k * 6 * u, seat + k * 12 * u - 6 * u, 230 * u, seat + k * 12 * u + 8 * u, 4 * u),
                   fill(shade(wood, -0.08 * k)))
    c.drawPath(rrect(-20 * u, seat - 120 * u, 160 * u, seat - 100 * u, 8 * u), fill(col))
    c.drawLine(140 * u, seat - 110 * u, 160 * u, seat, stroke(col, 14 * u))


def rocking_chair(c, floor, seat, u, col="#6a4426") -> None:
    dark, light = shade(col, -0.25), shade(col, 0.2)
    _shadow(c, -220 * u, 230 * u, floor, u)
    run = skia.Path()
    run.moveTo(-230 * u, floor - 70 * u)
    run.quadTo(0, floor + 40 * u, 230 * u, floor - 70 * u)
    c.drawPath(run, stroke(dark, 22 * u))
    for x in (-110 * u, 150 * u):
        c.drawLine(x, seat + 20 * u, x * 1.05, floor - 18 * u, stroke(col, 20 * u))
    c.drawLine(-120 * u, seat + 20 * u, -190 * u, seat - 380 * u, stroke(col, 22 * u))
    c.drawLine(-80 * u, seat + 10 * u, -140 * u, seat - 360 * u, stroke(col, 14 * u))
    for k in range(5):
        y = seat - (60 + k * 64) * u
        x = -120 * u - (y - seat) * -0.17
        c.drawLine(x - 50 * u, y, x + 8 * u, y, stroke(light, 8 * u))
    c.drawPath(rrect(-130 * u, seat - 2 * u, 170 * u, seat + 26 * u, 8 * u), fill(col))
    c.drawPath(rrect(-150 * u, seat - 150 * u, 110 * u, seat - 128 * u, 10 * u), fill(col))
    c.drawLine(90 * u, seat - 132 * u, 110 * u, seat, stroke(col, 14 * u))


def rattan_chair(c, floor, seat, u, col="#c8a060") -> None:
    dark = shade(col, -0.25)
    _shadow(c, -200 * u, 200 * u, floor, u)
    body = skia.Path()
    body.moveTo(-180 * u, seat - 360 * u)
    body.cubicTo(-230 * u, seat - 100 * u, -170 * u, seat + 40 * u, -40 * u, seat + 50 * u)
    body.lineTo(180 * u, seat + 40 * u)
    body.lineTo(175 * u, seat - 10 * u)
    body.lineTo(-90 * u, seat - 10 * u)
    body.cubicTo(-130 * u, seat - 80 * u, -120 * u, seat - 250 * u, -110 * u, seat - 360 * u)
    body.close()
    c.drawPath(body, fill(col))
    c.save()
    c.clipPath(body, doAntiAlias=True)
    for k in range(-20, 20):
        c.drawLine(k * 24 * u, seat - 400 * u, k * 24 * u + 200 * u, seat + 60 * u, stroke(dark, 3 * u, 0.5))
        c.drawLine(k * 24 * u, seat + 60 * u, k * 24 * u + 200 * u, seat - 400 * u, stroke(dark, 3 * u, 0.5))
    c.restore()
    for x in (-110 * u, 140 * u):
        _leg(c, x, seat + 40 * u, floor, 20 * u, dark)
    c.drawLine(-110 * u, floor - 70 * u, 140 * u, floor - 70 * u, stroke(dark, 8 * u))


def visitor_chair(c, floor, seat, u, col="#3a6a8a") -> None:
    """Hospital / waiting-room chair: chrome tube frame, vinyl pads."""
    metal = "#a8aeb6"
    _shadow(c, -170 * u, 190 * u, floor, u)
    frame = skia.Path()
    frame.moveTo(-120 * u, floor)
    frame.lineTo(-110 * u, seat + 20 * u)
    frame.lineTo(-150 * u, seat - 320 * u)
    frame.moveTo(160 * u, floor)
    frame.lineTo(150 * u, seat + 20 * u)
    frame.moveTo(-110 * u, seat - 130 * u)
    frame.lineTo(130 * u, seat - 130 * u)
    frame.lineTo(150 * u, seat + 20 * u)
    c.drawPath(frame, stroke(metal, 16 * u))
    c.drawPath(rrect(-135 * u, seat - 6 * u, 175 * u, seat + 30 * u, 12 * u), fill(col))
    c.drawPath(rrect(-190 * u, seat - 330 * u, -120 * u, seat - 160 * u, 20 * u), fill(col))


def folding_chair(c, floor, seat, u, col="#5a5e66") -> None:
    _shadow(c, -170 * u, 190 * u, floor, u)
    c.drawLine(-130 * u, floor, 150 * u, seat + 10 * u, stroke(col, 16 * u))
    c.drawLine(160 * u, floor, -110 * u, seat + 10 * u, stroke(col, 16 * u))
    c.drawLine(-110 * u, seat + 10 * u, -150 * u, seat - 320 * u, stroke(col, 16 * u))
    c.drawPath(rrect(-190 * u, seat - 330 * u, -125 * u, seat - 190 * u, 10 * u), fill(shade(col, 0.15)))
    c.drawPath(rrect(-130 * u, seat - 4 * u, 170 * u, seat + 22 * u, 8 * u), fill(shade(col, 0.15)))


def wheelchair(c, floor, seat, u, col="#2a2c34") -> None:
    metal = "#b8bec6"
    _shadow(c, -260 * u, 220 * u, floor, u)
    R = 230 * u
    cx, cy = -40 * u, floor - R
    c.drawCircle(cx, cy, R, stroke("#1a1b20", 26 * u))
    c.drawCircle(cx, cy, R - 30 * u, stroke(metal, 6 * u))
    for k in range(12):
        a = math.radians(k * 30)
        c.drawLine(cx, cy, cx + math.cos(a) * (R - 30 * u), cy + math.sin(a) * (R - 30 * u), stroke(metal, 3 * u))
    c.drawCircle(cx, cy, 18 * u, fill(metal))
    c.drawLine(-150 * u, seat - 330 * u, -120 * u, seat + 20 * u, stroke(metal, 16 * u))
    c.drawLine(-150 * u, seat - 330 * u, -210 * u, seat - 340 * u, stroke("#1a1b20", 20 * u))
    c.drawPath(rrect(-185 * u, seat - 320 * u, -125 * u, seat - 80 * u, 14 * u), fill(col))
    c.drawPath(rrect(-130 * u, seat - 4 * u, 170 * u, seat + 30 * u, 10 * u), fill(col))
    c.drawLine(150 * u, seat + 30 * u, 210 * u, floor - 60 * u, stroke(metal, 14 * u))
    c.drawCircle(200 * u, floor - 34 * u, 34 * u, fill("#1a1b20"))
    c.drawPath(rrect(170 * u, floor - 90 * u, 270 * u, floor - 70 * u, 6 * u), fill(metal))
    c.drawPath(rrect(-130 * u, seat - 140 * u, 110 * u, seat - 120 * u, 8 * u), fill(col))


def carved_chair(c, floor, seat, u, col="#5a2e18") -> None:
    """Old carved wooden armchair (ancient / temple scenes), gold trim."""
    gold, light = "#c8a040", shade(col, 0.2)
    _shadow(c, -190 * u, 210 * u, floor, u)
    c.drawPath(rrect(-200 * u, seat - 420 * u, -110 * u, floor, 16 * u), fill(col))
    c.drawPath(poly([(-205 * u, seat - 420 * u), (-155 * u, seat - 480 * u), (-105 * u, seat - 420 * u)]), fill(gold))
    c.drawPath(rrect(-190 * u, seat - 390 * u, -120 * u, seat - 40 * u, 10 * u), stroke(gold, 6 * u))
    c.drawPath(rrect(-130 * u, seat - 4 * u, 185 * u, seat + 46 * u, 8 * u), fill(col))
    c.drawLine(-125 * u, seat + 40 * u, 180 * u, seat + 40 * u, stroke(gold, 5 * u))
    _leg(c, 165 * u, seat + 46 * u, floor, 30 * u, col)
    c.drawPath(rrect(155 * u, floor - 24 * u, 200 * u, floor, 6 * u), fill(gold))
    c.drawPath(rrect(-150 * u, seat - 170 * u, 150 * u, seat - 140 * u, 12 * u), fill(light))
    c.drawCircle(150 * u, seat - 155 * u, 26 * u, fill(gold))
    _leg(c, 130 * u, seat - 145 * u, seat, 22 * u, col)


def log_stump(c, floor, seat, u, col="#7a5032") -> None:
    _shadow(c, -150 * u, 170 * u, floor, u)
    c.drawPath(rrect(-130 * u, seat + 10 * u, 160 * u, floor, 20 * u), fill(col))
    for k in range(5):
        x = -100 * u + k * 60 * u
        c.drawLine(x, seat + 30 * u, x + 6 * u, floor - 10 * u, stroke(shade(col, -0.25), 5 * u))
    c.drawPath(oval(15 * u, seat + 10 * u, 145 * u, 26 * u), fill(shade(col, 0.35)))
    for f in (0.7, 0.4):
        c.drawPath(oval(15 * u, seat + 10 * u, 145 * u * f, 26 * u * f), stroke(shade(col, 0.1), 3 * u))


SEATS: dict[str, Callable] = {
    "wooden_chair": wooden_chair, "dining_chair_white": dining_chair_white,
    "plastic_stool": plastic_stool, "plastic_stool_blue": plastic_stool_blue,
    "plastic_chair": plastic_chair, "plastic_chair_blue": plastic_chair_blue, "plastic_chair_red": plastic_chair_red,
    "armchair": armchair, "sofa": sofa, "office_chair": office_chair,
    "bench": bench, "park_bench": park_bench, "rocking_chair": rocking_chair, "rattan_chair": rattan_chair,
    "visitor_chair": visitor_chair, "folding_chair": folding_chair, "wheelchair": wheelchair,
    "carved_chair": carved_chair, "log_stump": log_stump,
}
SEAT_NAMES_VI = {
    "wooden_chair": "ghế gỗ tựa", "dining_chair_white": "ghế ăn trắng", "plastic_stool": "ghế đẩu nhựa đỏ",
    "plastic_stool_blue": "ghế đẩu nhựa xanh", "plastic_chair": "ghế nhựa tựa trắng", "plastic_chair_blue": "ghế nhựa tựa xanh",
    "plastic_chair_red": "ghế nhựa tựa đỏ",
    "armchair": "ghế bành bọc nệm", "sofa": "sofa", "office_chair": "ghế văn phòng", "bench": "ghế băng gỗ",
    "park_bench": "ghế công viên", "rocking_chair": "ghế bập bênh", "rattan_chair": "ghế mây",
    "visitor_chair": "ghế chờ bệnh viện", "folding_chair": "ghế xếp", "wheelchair": "xe lăn",
    "carved_chair": "ghế gỗ chạm cổ", "log_stump": "gốc cây / khúc gỗ",
}
ALIASES = {"chair": "wooden_chair", "stool": "plastic_stool", "couch": "sofa", "ghe": "wooden_chair",
           "ghe_dau": "plastic_stool", "ghe_nhua": "plastic_chair", "throne": "carved_chair", "stump": "log_stump",
           "hospital_chair": "visitor_chair", "waiting_chair": "visitor_chair", "desk_chair": "office_chair",
           "red_chair": "plastic_chair_red", "ghe_do": "plastic_chair_red", "ghe_nhua_do": "plastic_chair_red"}


def resolve(name: str | None) -> str | None:
    """Seat id from a free name (None / 'none' / unknown -> None)."""
    if not name:
        return None
    n = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    if n in ("none", "no", "floor", "off"):
        return None
    n = ALIASES.get(n, n)
    return n if n in SEATS else None


def wants_auto_seat(slot_name: str, clip_bottom) -> bool:
    """Auto chair only where the location has not already drawn a seat for this slot."""
    if clip_bottom is not None:
        return False
    s = (slot_name or "").lower()
    return not any(w in s for w in BAKED_SEAT_WORDS)


def draw_seat(c: skia.Canvas, kind: str, hip_x: float, floor: float, seat_top: float, height: float = 1000.0) -> None:
    """Draw seat `kind` in puppet coordinates (caller has concatenated the puppet base matrix)."""
    fn = SEATS.get(kind)
    if fn is None:
        return
    c.save()
    c.translate(hip_x, 0)
    fn(c, floor, seat_top, height / 1000.0)
    c.restore()


def render_seat_preview(kind: str, w: int = 600, h: int = 560) -> skia.Image:
    """Stand-alone preview of one seat (for review sheets)."""
    s = skia.Surface(w, h)
    c = s.getCanvas()
    c.clear(skia.Color4f(0.93, 0.92, 0.89, 1).toColor())
    c.translate(w / 2, 0)
    c.scale(0.9, 0.9)
    draw_seat(c, kind, 0, h / 0.9 - 40, h / 0.9 - 40 - 230)
    return s.makeImageSnapshot()
