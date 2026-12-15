"""Khung đặt vị trí bằng chuột: ảnh tĩnh của shot (máy quay đứng yên ở khung gốc) + hộp bao từng nhân vật /
đồ vật trong toạ độ ảnh, để UI cho kéo thả. Toạ độ trả về theo pixel của ảnh (W x H); `cam` = khung máy quay
theo tỉ lệ ảnh nền [x, y, rộng, cao] để UI đổi vị trí chuột -> vị trí trên nền (CharacterInShot.pos)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..schema import Shot, Storyboard
from . import furniture, mounts
from .compositor import ShotRenderer


def build(shot: Shot, sb: Storyboard, project_dir: Path | None, width: int = 960,
          height: int = 540) -> tuple[np.ndarray, dict]:
    from .backend import cpu_only
    with cpu_only():
        return _build(shot, sb, project_dir, width, height)


def _build(shot: Shot, sb: Storyboard, project_dir: Path | None, width: int, height: int) -> tuple[np.ndarray, dict]:
    r = ShotRenderer(shot, sb, project_dir, width=width, height=height, validate_assets=False)
    bw, bh = r.loc.size
    if r.loc.is_insert:
        r.render_at(0.0)
        return r.target.rgb(), {"insert": True, "W": width, "H": height, "items": []}
    r.move = "static"
    t = min(0.6, r.duration * 0.4)
    r._render_scene(r.canvas, t, 0)
    r.target.read()
    img = r.target.rgb()                      # RGB đúng thứ tự kênh (CPU vẽ BGRA)
    cam = r.camera(t)
    s = width / cam.w

    def fx(x: float) -> float:
        return round((x - cam.x) * s, 1)

    def fy(y: float) -> float:
        return round((y - cam.y) * s, 1)

    items = []
    names = {c.id: c.name for c in sb.characters}
    for a in r.scene_actors + r.os_actors:
        st = a.anim.frame(t)
        foot_x = a.slot.x + st.dx * a.k * a.flip
        _, hy = a.head_at(t)
        top = hy - (a.subject.head_y - a.subject.top_y)
        h = max(20.0, a.slot.y - top)
        w = 0.42 * a.rig.height * a.k
        lr = a.anim.lie_root
        if lr is not None:   # nằm: khung ngang dài bằng thân, cao bằng bề dày thân
            hx, _ = a.head_at(t)
            w = max(2 * abs(hx - foot_x) + 0.12 * lr["len"] * a.k, lr["len"] * a.k * 0.9)
            h = max(20.0, lr["thick"] * a.k * 1.05)
        if a.anim.mount:
            w = max(w, mounts.spec(a.anim.mount)["length"] * a.rig.height * a.k)
        items.append({"type": "char", "id": a.cis.id, "name": names.get(a.cis.id.split("@")[0], a.cis.id),
                      "x": fx(foot_x), "y": fy(a.slot.y), "w": round(w * s, 1), "h": round(h * s, 1),
                      "size": (a.cis.pos[2] if a.cis.pos and len(a.cis.pos) > 2 else 1.0),
                      "manual": bool(a.cis.pos), "lying": a.anim.lie_root is not None,
                      "layer": int(a.cis.layer or 0),
                      # gốc để tính vị trí đồ vật gắn theo người này: [x chân, y chân, đơn vị chiều cao] (px ảnh)
                      "ref": [fx(foot_x), fy(a.slot.y), round(a.k * 1000.0 * s, 2)]})
        it = items[-1]
        if a.follow:   # dính theo người làm (bế / cõng / ôm…): kéo -> dời cả cặp, cỡ vẫn riêng
            it["follow"] = a.follow
            it["size"] = round(a.follow_size, 3)
            it["manual"] = bool(a.cis.pos)
        it["base"] = round(a.slot.scale / (it["size"] or 1.0), 4)   # tỉ lệ gốc: kéo đi đâu cỡ vẫn giữ
        if a.cis.id in r.crowd_ids:   # vai đám đông: số người trong đội hình (chỉnh ở thanh trên)
            it["crowd"] = True
            it["crowd_n"] = sum(1 for tr in r.troops if tr.troop and tr.troop[0] == a.cis.id)
            it["crowd_auto"] = a.cis.crowd_n is None
            it["crowd_moved"] = bool(a.cis.crowd_pos)
    for a in r.troops:   # từng người trong đội hình: kéo được (cỡ theo độ sâu, không phóng to riêng)
        if not a.troop:
            continue
        lead, k = a.troop
        st = a.anim.frame(t)
        _, hy = a.head_at(t)
        top = hy - (a.subject.head_y - a.subject.top_y)
        items.append({"type": "troop", "id": lead, "k": k, "name": f"{names.get(lead.split('@')[0], lead)} #{k + 1}",
                      "x": fx(a.slot.x + st.dx * a.k * a.flip), "y": fy(a.slot.y),
                      "w": round(0.42 * a.rig.height * a.k * s, 1), "h": round(max(20.0, a.slot.y - top) * s, 1),
                      "size": 1.0, "manual": str(k) in (a.cis.crowd_pos or {}), "layer": 0, "row": a.row})
    for j, ((kind, x, y, u, _it, width_px), pi) in enumerate(zip(r.props, getattr(r, "prop_src", []))):
        w = width_px or furniture.item_width(kind) * u
        p = shot.props[pi]
        x += r.prop_shift(j, t)
        linked = r.prop_actor[j] is not None
        items.append({"type": "prop", "i": pi, "name": furniture.NAMES_VI.get(kind, kind) if not furniture.is_ai(kind)
                      else kind, "x": fx(x), "y": fy(y), "w": round(w * s, 1), "h": round(min(w, 700 * u) * s * 0.9, 1),
                      "size": p.size or 1.0, "manual": bool(p.off) if linked else bool(p.pos), "layer": int(p.layer or 0),
                      "link": r.prop_actor[j].cis.id if linked else "",
                      "base": round(u / (p.size or 1.0) / r.loc.char_px_per_unit, 4)})
    info = {"insert": False, "W": width, "H": height, "items": items,
            "cam": [cam.x / bw, cam.y / bh, cam.w / bw, cam.h / bh], "locked": bool(shot.frame)}
    return img, info
