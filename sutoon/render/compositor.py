"""Dựng khung hình của 1 shot và xuất mp4; ghép cả phim.

Mỗi frame: [rung nhẹ] nền (lớp far/mid theo camera, đã nướng sẵn biển hiệu + chỉnh màu + blur cận cảnh)
-> nhân vật (theo slot, sắp theo chiều sâu; view back = sau gáy) -> tiền cảnh (near) -> nhân vật qua vai (mờ)
-> mưa/sương -> vignette -> [lưới CCTV 4 ô / split] -> hậu kỳ theo shot (glow, cctv, blur, lóe, fade, chuyển cảnh)
-> overlay chữ -> film grain.
Khung được vẽ thẳng vào 1 bộ đệm numpy (skia.Surface bọc mảng) rồi đẩy sang ffmpeg qua stdin.
Hiệu ứng/chuyển cảnh: storytoon/render/effects.py. Overlay: storytoon/render/overlays.py.
"""
from __future__ import annotations

import inspect
import json
import logging
import math
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np
import skia

from ..config import get
from ..paths import CHARACTERS
from ..schema import CharacterInShot, Shot, Storyboard
from . import motion, prop_motion
from .actions import Animator, load_action, seed_of
from .backend import FrameTarget, get_backend
from .camera import MOVE_STRENGTHS, Rect, Subject, base_rect, camera_at, clamp_rect, frame_violation
from .effects import ShotEffects
from .encode import FrameWriter
from .location import LocationAsset, Slot, load_location
from .overlays import OverlaySet, build_overlays
from .post import PostFX, graded_paint, grade_filter, lifeless_paint
from . import contact, crowd, furniture, handheld, interact, lie_pair, lie_spots, mounts, seats, together, troops
from .rig import Rig
from .skutil import SAMPLING, SAMPLING_FAST, color, save_png
from .timing import TimedLine, shot_duration, timed_lines

log = logging.getLogger("storytoon.render")

BLUR_SIGMA = {"wide": 0.0, "medium": 0.0, "close": 4.5, "extreme_close": 7.0}  # px khung đầu ra
# bộ phận mặt bị ẩn khi nhìn sau gáy mà puppet không có ảnh "back"
FACE_PARTS = {"face", "eyes", "mouth", "brows", "nose", "glasses", "eyebags", "blush", "beard", "mustache"}
GHOST_TAGS = {"ghost", "ma", "entity", "spirit", "hon_ma", "thuc_the"}
OVER_SHOULDER_SCALE = 1.8
OVER_SHOULDER_BLUR = 10.0       # σ px @1080p


@dataclass
class Actor:
    cis: CharacterInShot
    rig: Rig
    anim: Animator
    slot: Slot
    k: float          # px nền / đơn vị canvas nhân vật
    flip: float       # +1 nhìn phải, -1 nhìn trái
    subject: Subject
    over_shoulder: bool = False
    hair: str | None = None    # màu tóc (gáy khi view=back không có ảnh sau lưng); None = trọc/không rõ
    seat: str | None = None    # ghế vẽ dưới nhân vật đang ngồi (render/seats.py)
    # giường vẽ dưới người nằm khi bối cảnh không có chỗ nằm: (kind, x giữa, y sàn, dài px, u px, đầu ở bên +1/-1)
    bed: tuple | None = None
    depth: float = 0.0         # cộng vào slot.y khi xếp thứ tự vẽ (người nằm đè vẽ sau người nằm dưới)
    faceless: bool = False     # vai đám đông (quân lính...): hình nhân không mặt, màu đồng bộ (render/troops.py)
    row: int = 0               # hàng trong đội hình (0 = hàng đầu)
    troop: tuple | None = None # (id vai đám đông, số thứ tự người) — khung đặt vị trí
    follow: str | None = None  # dính theo người làm (render/interact.py): id người làm
    follow_size: float = 1.0   # cỡ riêng của người dính theo (khung đặt vị trí hiện %)

    def base_matrix(self, dx_units: float) -> skia.Matrix:
        rx, ry = self.rig.root_pivot
        m = skia.Matrix.Translate(self.slot.x + dx_units * self.k * self.flip, self.slot.y)
        m.preScale(self.k * self.flip, self.k)
        m.preTranslate(-rx, -ry)
        return m

    def head_at(self, t: float) -> tuple[float, float]:
        """Tâm đầu THỰC tại thời điểm t (theo tư thế động tác: ngồi, quỳ, cúi, đi...), toạ độ nền."""
        st = self.anim.frame(t)
        bm, _ = self.rig.solve(st.pose)
        p = self.rig.point(bm, "head", self.rig.head_center())
        q = self.base_matrix(st.dx).mapXY(*p)
        return q.x(), q.y()


def _cam_matrix(r: Rect, W: int) -> skia.Matrix:
    s = W / r.w
    m = skia.Matrix.Scale(s, s)
    m.preTranslate(-r.x, -r.y)
    return m


def _is_face_part(name: str) -> bool:
    n = (name or "").lower()
    return n in FACE_PARTS or n.startswith("fx_") or n.startswith("eye") or n.startswith("mouth")


class ShotRenderer:
    """Trạng thái dựng sẵn của 1 shot. `frame(i)` trả về mảng RGBA (H, W, 4) — dùng lại cùng bộ đệm."""

    def __init__(self, shot: Shot, sb: Storyboard, project_dir: Path | None, *, width: int = 1920,
                 height: int = 1080, fps: int = 30, n_frames: int | None = None,
                 watermark: str | None = None, grain: float = 0.09, vignette: float = 0.72,
                 validate_assets: bool = True, crowd_enabled: bool = True) -> None:
        """crowd_enabled: tự thêm người qua đường (NPC trắng) ở nơi công cộng."""
        self.shot, self.sb = shot, sb
        if validate_assets:
            from ..asset_library import validate
            validate(sb.model_copy(update={'shots': [shot]}))
        self.be = get_backend()
        self.W, self.H, self.fps = int(width), int(height), int(fps)
        self.duration = shot_duration(shot)
        self.n = n_frames if n_frames is not None else max(1, round(self.duration * fps))
        self.seed = seed_of(shot.id)
        ldef = sb.location(shot.location)
        location_id = (ldef.asset_id or shot.location) if ldef else shot.location
        self.loc: LocationAsset = load_location(location_id, None, ldef.time_of_day if ldef else None)
        self.tod = self.loc.time_of_day if not self.loc.is_insert else "neutral"
        if ldef and not self.loc.is_insert and ldef.time_of_day and self.loc.placeholder:
            self.tod = ldef.time_of_day
        self.tls: list[TimedLine] = timed_lines(shot)
        self.actors = [] if self.loc.is_insert else self._make_actors()
        self.crowd_ids = set(troops.crowd_ids(shot, sb)) if self.actors else set()
        for a in self.actors:
            a.faceless = a.cis.id in self.crowd_ids
        self._mark_over_shoulder()
        self.scene_actors = [a for a in self.actors if not a.over_shoulder]
        self.os_actors = [a for a in self.actors if a.over_shoulder]
        self.focus = self._pick_focus()
        self.props = [] if self.loc.is_insert else self._make_props()
        self.char_paint = graded_paint(self.tod, for_character=True)
        self.back_paint = skia.Paint(AntiAlias=True, ColorFilter=skia.ColorFilters.Compose(
            skia.ColorFilters.Matrix(_darken(0.5)), grade_filter(self.tod, True)))
        bw, bh = self.loc.size
        aspect = self.W / self.H
        if self.loc.is_insert:
            self.base = clamp_rect(_cover_rect(bw, bh, aspect), bw, bh)
            self.move = "push_in_slow" if shot.camera == "static" else shot.camera
        else:
            fx_frac = None
            if self.os_actors and self.focus is not None:
                fx_frac = 0.36 if self._os_side() > 0 else 0.64
            # người dùng chọn "Tâm khung" = 1 nhân vật trong shot -> đặt người đó giữa khung
            center = bool(shot.center) and self.focus is not None and self.focus.cis.id == shot.center
            self.base = base_rect(shot.framing, bw, bh, aspect, [a.subject for a in self.scene_actors],
                                  self.focus.subject if self.focus else None, None if center else fx_frac,
                                  center=center)
            fr = getattr(shot, "frame", None)
            if fr and len(fr) >= 3 and fr[2] > 0:   # khung đã khoá khi đặt vị trí bằng chuột
                w = min(bw, fr[2] * bw)
                self.base = clamp_rect(Rect(fr[0] * bw, fr[1] * bh, w, w / aspect), bw, bh)
            self.move = shot.camera
        if self.focus:
            self.anchor = (self.focus.subject.head_x, self.focus.subject.head_y)
        elif self.scene_actors:
            xs = [a.subject.head_x for a in self.scene_actors]
            self.anchor = ((min(xs) + max(xs)) / 2,
                           sum(a.subject.head_y for a in self.scene_actors) / len(self.scene_actors))
        else:
            self.anchor = None
        self.move_strength = 1.0
        if not self.loc.is_insert:
            self._keep_in_frame()
        self.r0 = self.camera(0.0)
        # hiệu ứng + chuyển cảnh (chuyển cảnh của shot sau = phần đuôi shot này)
        idx = next((i for i, s in enumerate(sb.shots) if s.id == shot.id), None)
        nxt = sb.shots[idx + 1].transition if idx is not None and idx + 1 < len(sb.shots) else "cut"
        self.cctv_data: dict | None = None
        self._prepare_background()
        from .. import lang as _lang
        wm = watermark if watermark is not None else _lang.watermark(sb.language or "vi")
        self.overlays: OverlaySet = build_overlays(shot, sb, self.tls, self.duration, self.W, self.H,
                                                   self._nametag_anchor, watermark=wm or None, seed=self.seed)
        self.cctv_data = self.overlays.cctv
        self.grid = bool(self.cctv_data) and int(self.cctv_data.get("grid", 1) or 1) == 4
        self.split = isinstance((self.cctv_data or {}).get("split"), dict)
        self.fx = ShotEffects(shot.effects, shot.transition, self.W, self.H, self.duration, self.seed, self.be,
                              next_transition=nxt, end=(self.n - 1) / self.fps, fisheye=not self.grid)
        self.post = PostFX(self.W, self.H, self.tod if self.tod != "neutral" else "day", grain=grain,
                           vignette=vignette * (0.75 if self.loc.is_insert else 1.0))
        # đưa mọi ảnh dựng sẵn lên GPU 1 lần
        self.overlays.upload(self.be)
        if self.post.vig is not None:
            self.post.vig = self.be.texture(self.post.vig, cache=True)
        self.post.grain = tuple(self.be.texture(g, cache=True) for g in self.post.grain)
        self.target = FrameTarget(self.be, self.W, self.H)
        self.canvas = self.target.canvas
        self.shadow_paint = skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(120, 0, 0, 0),
                                       MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14.0))
        self.troop_shadow = skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(70, 0, 0, 0))
        self.badges = {}
        for b in self.overlays.badges:
            self.badges.setdefault(b.character_id, []).append(b)
        self.hidden_split = self._split_hidden() if self.split else set()
        self.cells = self._prepare_cells() if self.grid else []
        self.uses_surface = self.fx.needs_surface or self.grid or self.split or any(
            l.backdrop for l in self.overlays.layers)
        self.troop_paints: dict[int, skia.Paint] = {}
        self.troops: list[Actor] = self._make_troops()
        self.npcs: list[Actor] = self._make_npcs() if crowd_enabled and not self.troops else []

    # ------------------------------------------------------------------ dựng
    def _troop_paint(self, row: int) -> skia.Paint:
        p = self.troop_paints.get(row)
        if p is None:
            p = skia.Paint(AntiAlias=True, ColorFilter=skia.ColorFilters.Compose(
                skia.ColorFilters.Matrix(troops.color_matrix(row)), grade_filter(self.tod, True)))
            self.troop_paints[row] = p
        return p

    def _make_troops(self) -> list[Actor]:
        """Vai đám đông -> đội hình hình nhân nhiều hàng phía sau (render/troops.py)."""
        if not self.crowd_ids or self.loc.is_insert or self.grid or self.split:
            return []
        groups, leads = [], []
        for a in self.scene_actors:
            if a.cis.id in self.crowd_ids and a.anim.lie_root is None and a.slot.clip_bottom is None:
                groups.append((a.slot.x, a.slot.y, a.slot.scale, a.rig.height * a.k))
                leads.append(a)
        if not groups:
            return []
        r0, r1 = self.camera(0.0), self.camera(self.duration)
        lo, hi = min(r0.x, r1.x), max(r0.x + r0.w, r1.x + r1.w)
        clear = [a.slot.x for a in self.scene_actors]
        counts = [getattr(a.cis, "crowd_n", None) for a in leads]
        figs = troops.layout(self.shot.id, self.shot.framing, groups, (lo, hi), clear, counts)
        bw, bh = self.loc.size
        moved = False
        for f in figs:   # người kéo tay: điểm chân mới, cỡ theo độ sâu mới (giữ tỉ lệ hàng)
            p = (getattr(leads[f.group].cis, "crowd_pos", None) or {}).get(str(f.idx))
            if p and len(p) >= 2:
                nx, ny = min(1.0, max(0.0, p[0])) * bw, min(1.0, max(0.0, p[1])) * bh
                f.scale *= self._scale_at(ny) / max(1e-6, self._scale_at(f.y))
                f.x, f.y, moved = nx, ny, True
        if moved:
            figs.sort(key=lambda f: f.y)
        out: list[Actor] = []
        for i, f in enumerate(figs):
            lead = leads[f.group]
            cis = lead.cis.model_copy(update={"id": f"{lead.cis.id}#t{i}"})
            slot = Slot(f.x, f.y, f.scale)
            k = slot.scale * self.loc.char_px_per_unit
            rig = lead.rig
            anim = Animator(rig, cis, self.shot.id, [], self.duration)
            rx, ry = rig.root_pivot
            hx, hy = rig.head_center()
            subj = Subject(cis.id, slot.x, slot.y, slot.x + (hx - rx) * k * lead.flip, slot.y + (hy - ry) * k,
                           slot.y + (rig.head_top() - ry) * k, rig.height * k, int(lead.flip))
            out.append(Actor(cis, rig, anim, slot, k, lead.flip, subj, faceless=True, row=f.row))
            out[-1].troop = (lead.cis.id, f.idx)
        if out:
            log.info("Shot %s: đội hình %d hình nhân (%s)", self.shot.id, len(out), ", ".join(a.cis.id for a in leads))
        return out

    def _draw_troop(self, c: skia.Canvas, a: Actor, t: float, cam: skia.Matrix) -> None:
        st = a.anim.frame(t)
        base = skia.Matrix.Concat(cam, a.base_matrix(st.dx))
        fx = a.slot.x + st.dx * a.k * a.flip
        w = 110 * a.k
        c.save()
        c.concat(cam)
        c.drawOval(skia.Rect.MakeLTRB(fx - w, a.slot.y - 12 * a.k, fx + w, a.slot.y + 10 * a.k), self.troop_shadow)
        c.restore()
        self._draw_rig(c, a, base, st, self._troop_paint(a.row))
        held = a.anim.action.hold or handheld.resolve(a.cis.prop)
        if held:
            own = held == handheld.resolve(a.cis.prop)
            _draw_hold(c, a.rig, base, st.pose, held, a.cis.prop_size if own else 1.0, a.cis.prop_rot if own else 0.0)

    def _make_npcs(self) -> list[Actor]:
        """Người qua đường trắng không mặt ở nơi công cộng (render/crowd.py): ít người, luôn đứng sau và tránh
        xa nhân vật chính + đạo cụ để không che ai."""
        shot = self.shot
        if self.loc.is_insert or self.os_actors or self.grid or self.split or shot.framing not in crowd.COUNT:
            return []
        if not crowd.public_location(self.loc.id):
            return []
        ldef = self.sb.location(shot.location)
        texts = [ln.text for ln in shot.lines] + [shot.subtitle or ""]
        if ldef:
            texts += [ldef.name or "", ldef.description or ""]
            if crowd.is_private_story_place(ldef.name or "", ldef.description or ""):
                return []
        if crowd.is_quiet(texts):
            return []
        kind = crowd.location_profile(self.loc.id)[0]
        n = crowd.npc_count(shot.framing, self.tod, kind, len(self.actors))
        avail = crowd.available_npcs()
        if not n or not avail:
            return []
        standing = [a for a in self.actors if a.slot.clip_bottom is None and a.anim.lie_root is None]
        if standing:
            row_y = sum(a.slot.y for a in standing) / len(standing)
            row_scale = sum(a.slot.scale for a in standing) / len(standing)
            person_px = sum(a.rig.height * a.k for a in standing) / len(standing)
        else:
            s = self.loc.slot("center")
            row_y, row_scale = s.y, s.scale
            ref = Rig.load(avail[0])
            person_px = (ref.height if ref else 1000.0) * s.scale * self.loc.char_px_per_unit
        # chỉ đặt trong phần khung nhìn thấy suốt shot (giao của khung đầu và cuối)
        r0, r1 = self.camera(0.0), self.camera(self.duration)
        lo, hi = max(r0.x, r1.x), min(r0.x + r0.w, r1.x + r1.w)
        lo, hi = lo + 0.06 * (hi - lo), hi - 0.06 * (hi - lo)
        blocked: list[tuple[float, float]] = []
        for a in self.actors:
            hpx = a.rig.height * a.k
            if a.anim.lie_root is not None:
                half = 0.5 * a.anim.lie_root["len"] * a.k
                cx = a.subject.body_x if a.subject.body_x is not None else a.slot.x
            else:
                half = crowd.BODY_HALF * hpx
                cx = a.slot.x
            xs = [cx + a.anim.frame(t).dx * a.k * a.flip for t in (0.0, self.duration * 0.5, self.duration)]
            blocked.append((min(xs) - half, max(xs) + half))
            if a.bed:
                blocked.append((a.bed[1] - a.bed[3] / 2, a.bed[1] + a.bed[3] / 2))
        for _kind, px, _fy, u, _items, width in self.props:
            half = (width or 300.0 * u) / 2
            blocked.append((px - half, px + half))
        # chỗ ngồi / quầy vẽ sẵn trong nền (slot có pose hoặc clip_bottom): không để NPC đứng chồng lên
        for s in self.loc.slots.values():
            if s.pose or s.clip_bottom is not None:
                half = 1.2 * crowd.BODY_HALF * person_px
                blocked.append((s.x - half, s.x + half))
        out: list[Actor] = []
        for i, p in enumerate(crowd.place(shot.id, n, (lo, hi), row_y, row_scale, person_px, blocked, avail)):
            rig = Rig.load(p.asset)
            if rig is None:
                continue
            rig.upload(self.be)
            cis = CharacterInShot(id=f"npc_{i}", slot="center", action=p.action, expression="neutral",
                                  facing=p.facing)
            slot = Slot(p.x, p.y, p.scale)
            k = slot.scale * self.loc.char_px_per_unit
            flip = 1.0 if p.facing == "right" else -1.0
            anim = Animator(rig, cis, f"{shot.id}:{cis.id}", [], self.duration)
            rx, ry = rig.root_pivot
            hx, hy = rig.head_center()
            subj = Subject(cis.id, slot.x, slot.y, slot.x + (hx - rx) * k * flip, slot.y + (hy - ry) * k,
                           slot.y + (rig.head_top() - ry) * k, rig.height * k, int(flip))
            out.append(Actor(cis, rig, anim, slot, k, flip, subj))
        out.sort(key=lambda a: a.slot.y)
        return out


    def _make_actors(self) -> list[Actor]:
        out: list[Actor] = []
        used: dict[str, int] = {}
        crowd = set(troops.crowd_ids(self.shot, self.sb))
        for cis in self.shot.characters:
            if cis.mount and cis.id in crowd:   # đội hình đám đông: không cưỡi (hàng lính sẽ che người cưỡi)
                cis = cis.model_copy(update={"mount": None})
            out.append(self._build_actor(cis, used))
        out = self._apply_lie_pairs(out)
        out = self._apply_walk_groups(out)
        out = self._apply_contact(out)
        out = self._apply_interact(out)
        out.sort(key=lambda a: a.slot.y + a.depth)  # xa (y nhỏ) vẽ trước
        return out

    def _apply_walk_groups(self, actors: list[Actor]) -> list[Actor]:
        """Cùng nhau đi / chạy (render/together.py): xếp nhóm sát nhau quanh vị trí trung bình cũ, cùng hướng,
        giữ thứ tự trái → phải như AI đặt; người kế tiếp lùi sau 1 chút để không chung 1 đường chân."""
        found = together.groups(self.shot, self.sb)
        if not found:
            return actors
        by_id = {a.cis.id: a for a in actors}
        for ids, facing in found:
            grp = [by_id[i] for i in ids if i in by_id and by_id[i].slot.clip_bottom is None
                   and by_id[i].anim.lie_root is None and not by_id[i].cis.pos]
            if len(grp) < 2:
                continue
            grp.sort(key=lambda a: a.slot.x)
            h = sum(a.rig.height * a.k for a in grp) / len(grp)
            cx = sum(a.slot.x for a in grp) / len(grp)
            y = sum(a.slot.y for a in grp) / len(grp)
            scale = sum(a.slot.scale for a in grp) / len(grp)
            gap = together.GAP * h * max([1.0] + [mounts.spec(a.anim.mount)["length"] / together.GAP * 0.8
                                                  for a in grp if a.anim.mount])
            x0 = cx - gap * (len(grp) - 1) / 2
            for j, a in enumerate(grp):
                slot = Slot(x0 + j * gap, y - (j % 2) * together.STAGGER * h, scale, None, None)
                by_id[a.cis.id] = self._build_actor(a.cis.model_copy(update={"facing": facing}), {}, slot)
            log.info("Shot %s: %s đi cùng nhau", self.shot.id, ", ".join(a.cis.id for a in grp))
        return [by_id[a.cis.id] for a in actors]

    def _apply_lie_pairs(self, actors: list[Actor]) -> list[Actor]:
        """Hai người cùng nằm (render/lie_pair.py): người thứ hai nằm cùng chiều, sát người thứ nhất —
        'stack' = nằm đè (nâng lên nửa thân, vẽ đè lên), 'beside' = nằm cạnh (lùi 1 lớp phía sau, chung chỗ nằm)."""
        found = lie_pair.pairs(self.shot, self.sb)
        if not found:
            return actors
        by_id = {a.cis.id: a for a in actors}
        for base_id, other_id, mode in found:
            b, o = by_id.get(base_id), by_id.get(other_id)
            if b is None or o is None or b.anim.lie_root is None or b.slot.clip_bottom is not None:
                continue        # người dưới không nằm ngang (giường nhìn từ cuối giường) -> giữ nguyên
            h = o.rig.height * o.k
            head_side = 1.0 if b.subject.head_x >= b.slot.x else -1.0
            if mode == "stack":
                lift = lie_pair.STACK_LIFT * b.anim.lie_root["thick"] * b.k
                slot = Slot(b.slot.x, b.slot.y - lift, b.slot.scale, None, None)
                depth = lift + 1.0                       # vẽ sau người dưới dù y nhỏ hơn
            else:
                slot = Slot(b.slot.x + head_side * lie_pair.BESIDE_SHIFT * h,
                            b.slot.y - lie_pair.BESIDE_BACK * h, b.slot.scale, None, None)
                depth = 0.0                              # y nhỏ hơn -> vẽ trước = nằm phía trong
            cis = o.cis.model_copy(update={"facing": b.cis.facing, "view": b.cis.view})
            new = self._build_actor(cis, {}, slot)
            new.depth = depth
            by_id[other_id] = new
            log.info("Shot %s: %s nằm %s %s", self.shot.id, other_id, "đè lên" if mode == "stack" else "cạnh",
                     base_id)
        return [by_id[a.cis.id] for a in actors]

    def _apply_contact(self, actors: list[Actor]) -> list[Actor]:
        """Ôm / đỡ / lay / quỳ bên… (render/contact.py): dời người làm tới sát người bị chạm, quay mặt về họ.
        Người bị chạm đang nằm -> người làm quỳ ôm (kneel_embrace) ở phía đầu, đứng sau thân người nằm."""
        found = contact.pairs(self.shot, self.sb)
        if not found:
            return actors
        by_id = {a.cis.id: a for a in actors}
        for cid, (tid, embrace) in found.items():
            a, t = by_id.get(cid), by_id.get(tid)
            if a is None or t is None or a.slot.clip_bottom is not None:
                continue
            h = a.rig.height * a.k
            if t.anim.lie_root is not None:
                head_x = t.subject.head_x
                hd = 1.0 if head_x >= t.slot.x else -1.0               # phía đầu người nằm
                facing = "left" if hd > 0 else "right"                # nhìn về phía thân người nằm
                on_floor = t.bed is None and t.slot.pose != "lie" and t.slot.clip_bottom is None
                if on_floor:
                    x = head_x + hd * contact.LYING_GAP * h
                    y = t.slot.y - contact.BEHIND * h                 # sau thân -> người nằm vẽ đè lên đầu gối
                    action = contact.KNEEL_EMBRACE if a.cis.action not in contact.KEEP_ACTIONS else a.cis.action
                else:                                                 # giường / chõng / sofa: đứng cạnh đầu giường
                    x = head_x + hd * contact.BED_GAP * h
                    y = max(t.slot.y, (t.bed[2] if t.bed else t.slot.y)) + 0.002 * h
                    action = a.cis.action
            else:
                side = 1.0 if a.slot.x >= t.slot.x else -1.0          # giữ bên cũ của người làm
                gap = (contact.HUG_GAP if embrace else contact.NEAR_GAP) * (h + t.rig.height * t.k) / 2
                x, y = t.slot.x + side * gap, t.slot.y + 0.002 * h
                facing = "left" if side > 0 else "right"
                action = contact.EMBRACE if embrace and a.cis.action in contact.REPLACE_FOR_HUG else a.cis.action
            cis = a.cis.model_copy(update={"facing": facing, "action": action})
            slot = Slot(x, y, t.slot.scale, None, None)
            by_id[cid] = self._build_actor(cis, {}, slot)
            log.info("Shot %s: %s tới sát %s (%s)", self.shot.id, cid, tid, action)
        return [by_id[a.cis.id] for a in actors]

    def _apply_interact(self, actors: list[Actor]) -> list[Actor]:
        """Tương tác người dùng chọn (render/interact.py): người kia dính theo người làm — bế, cõng, ôm, đứng sát…
        Vị trí theo người làm, cỡ người kia riêng; người làm đi / chạy thì người kia trôi theo."""
        found = interact.links(self.shot)
        if not found:
            return actors
        by_id = {a.cis.id: a for a in actors}
        for aid, bid, kind in found:
            a, b = by_id.get(aid), by_id.get(bid)
            if a is None or b is None or a.slot.clip_bottom is not None:
                continue
            spec = interact.KINDS[kind]
            if spec.get("lean_a") and a.cis.action in interact.LEAN_FROM and a.anim.lie_root is None:
                lean = self._build_actor(a.cis.model_copy(update={"action": interact.LEAN}), {}, a.slot)
                lean.depth = a.depth
                a = by_id[aid] = lean
            # d: chân -> tâm đầu người làm (đúng cả khi ngồi / quỳ); người làm nằm: theo chiều cao
            d = a.slot.y - a.subject.head_y if a.anim.lie_root is None else 0.75 * a.rig.height * a.k
            d = max(d, 0.3 * a.rig.height * a.k)
            own = a.cis.pos[2] if a.cis.pos and len(a.cis.pos) > 2 and a.cis.pos[2] else 1.0
            base = a.slot.scale / max(0.3, min(3.0, float(own)))       # tỉ lệ theo độ sâu, bỏ cỡ riêng người làm
            size = interact.partner_size(b.cis, kind)
            f = a.flip
            x, y = a.slot.x + f * spec["dx"] * d, a.slot.y - spec["lift"] * d
            facing = a.cis.facing if spec["turn"] == "same" else ("left" if f > 0 else "right")
            upd = {"facing": facing, "layer": a.cis.layer, "pos": None}
            act = b.cis.action
            if spec.get("lie"):
                act = act if act in interact.LYING else "lie"
            elif kind in interact.CARRIED:
                act = "idle" if act in interact.MOVE or act in interact.LYING or load_action(act).sit else act
                upd["mount"] = None
            if spec.get("lean_b") and act in interact.LEAN_FROM:
                act = interact.LEAN
            upd["action"] = act
            new = self._build_actor(b.cis.model_copy(update=upd), {}, Slot(x, y, base * size, None, None))
            new.cis = new.cis.model_copy(update={"pos": b.cis.pos})   # khung đặt vị trí đọc cỡ riêng từ pos
            new.depth = (a.slot.y + a.depth - new.slot.y) + 0.5 * spec["z"]   # vẽ trước / sau người làm
            new.follow, new.follow_size = aid, size
            if a.anim.move_x:     # người làm đi / chạy: người kia trôi cùng tốc độ trên nền
                new.anim.move_x = a.anim.move_x * a.k * a.flip / (new.k * new.flip)
            by_id[bid] = new
            log.info("Shot %s: %s %s %s", self.shot.id, aid, interact.LABELS[kind].lower(), bid)
        return [by_id[a.cis.id] for a in actors]

    def _build_actor(self, cis: CharacterInShot, used: dict[str, int], fixed: Slot | None = None) -> Actor:
        """Dựng 1 nhân vật tại slot của nó (`used` đếm người cùng slot để xếp lệch) hoặc tại vị trí `fixed`."""
        definition = self.sb.character(cis.id)
        rig = Rig.load(definition.asset_id if definition and definition.asset_id else cis.id)
        if rig is None:
            raise FileNotFoundError(f"Shot {self.shot.id}: không đọc được asset nhân vật {cis.id}")
        slot = fixed or self.loc.slot(cis.slot)
        manual = fixed is None and bool(cis.pos) and len(cis.pos) >= 2
        if manual:   # đặt bằng chuột: điểm chân theo tỉ lệ ảnh nền, cỡ theo phối cảnh (slot của bối cảnh)
            slot = self._pos_slot(cis.pos)
        act = load_action(cis.action or "idle")
        lie_mode, fit_len, bed_kind, bed = "flat", None, None, None
        if act.lie and fixed is None and not manual:       # vị trí ép sẵn (nằm cạnh / đè người khác): không chọn chỗ nằm, không vẽ giường
            slot, lie_mode, fit_len = self._lying_slot(cis, act.name, slot)
            bed_kind = self._bed_kind
        n = used.get(cis.slot, 0) if fixed is None and not manual else 0
        if not manual:
            used[cis.slot] = n + 1
        if n:  # hai nhân vật cùng slot -> xếp lệch nhau
            slot = Slot(slot.x + (1 if n % 2 else -1) * 260 * ((n + 1) // 2) * slot.scale, slot.y, slot.scale,
                        slot.clip_bottom, slot.pose)
        k = slot.scale * self.loc.char_px_per_unit
        mk = mounts.resolve(getattr(cis, "mount", None)) if not act.lie else None
        # người cưỡi thú luôn giữ 100% cỡ như người đi bộ (không tự thu nhỏ); khung máy quay tự lùi cho vừa
        flip = 1.0 if cis.facing == "right" else -1.0
        rx, ry = rig.root_pivot
        hx, hy = rig.head_center()
        if lie_mode == "upright" and slot.clip_bottom is not None:
            # giường nhìn từ cuối giường: hạ người để mép chăn (clip_bottom) cắt ngang ngực -> chỉ thấy đầu, vai
            chin = rig.head_box[3] if rig.head_box else hy + 0.06 * rig.height
            chest = chin + 0.09 * rig.height
            slot = Slot(slot.x, slot.clip_bottom + (ry - chest) * k, slot.scale, slot.clip_bottom, slot.pose)
        rig.upload(self.be)
        smooth = motion.enabled(self.sb)
        anim = Animator(rig, cis, self.shot.id, self.tls, self.duration, lie_mode=lie_mode, smooth=smooth,
                        t_offset=motion.time_offset(self.sb, self.shot, cis.id) if smooth else 0.0)
        if anim.lie_root is not None:
            lr = anim.lie_root
            if fit_len:   # giường/sofa: người nằm không dài quá chỗ nằm
                k = min(k, 0.94 * fit_len / max(1.0, lr["len"]))
            # tâm đầu sau khi xoay nằm: (x, y) -> (rx + (y - ry) + X, ry - (x - rx) + Y)
            lx, ly = rx + (hy - ry) + lr["x"], ry - (hx - rx) + lr["y"]
            if bed_kind:  # bối cảnh không có chỗ nằm: vẽ giường, nâng người lên mặt nệm
                u = rig.height * k / 1000.0
                head_dir = 1 if (lx - rx) * flip > 0 else -1
                body = lr["len"] * k
                head_x = slot.x + (lx - rx) * k * flip
                # thân chạy từ đỉnh đầu (~0.1 thân phía ngoài tâm đầu) về phía chân -> tâm giường theo thân thật
                cx = head_x + head_dir * 0.1 * body - head_dir * body / 2
                bed = (bed_kind, cx, slot.y, body * 1.22, u, head_dir, lr["thick"] * k)
                slot = Slot(slot.x, slot.y - furniture.BED_TOP[bed_kind] * u, slot.scale, None, slot.pose)
            subj = Subject(cis.id, slot.x, slot.y, slot.x + (lx - rx) * k * flip, slot.y + (ly - ry) * k,
                           slot.y - lr["thick"] * k, lr["thick"] * k, int(flip), lying=True, body_x=slot.x)
        else:
            subj = Subject(cis.id, slot.x, slot.y, slot.x + (hx - rx) * k * flip, slot.y + (hy - ry) * k,
                           slot.y + (rig.head_top() - ry) * k, rig.height * k, int(flip))
        hair = _hair_color(definition.asset_id if definition and definition.asset_id else cis.id) \
            if cis.view == "back" else None
        actor = Actor(cis, rig, anim, slot, k, flip, subj, hair=hair,
                      seat=_seat_for(cis, anim, slot, cis.slot in self.loc.slots), bed=bed)
        if anim.lie_root is None:
            # camera ngắm đầu theo tư thế động tác (ngồi / quỳ / cúi hạ đầu thấp hơn lúc đứng)
            hx2, hy2 = actor.head_at(min(self.duration * 0.5, 0.6))
            subj.top_y += hy2 - subj.head_y
            subj.head_x, subj.head_y = hx2, hy2
        return actor

    def _make_props(self) -> list[tuple[str, float, float, float, list[str], float | None]]:
        """Đạo cụ (bàn / chai / cốc) -> [(kind, x, floor_y, u, items, width)] trong toạ độ bối cảnh.

        Vị trí: slot chỉ định; không thì bàn đặt giữa hai người ngồi đối diện (đủ gần), hoặc trước mặt người
        ngồi; vật đứng riêng đặt cạnh nhóm người (phải, trái, phải xa...); không có ai thì giữa khung.
        Tỉ lệ theo chiều cao nhân vật."""
        out = []
        self.prop_src: list[int] = []             # chỉ số trong shot.props của từng đạo cụ đã đặt
        self.prop_actor: list = []                # người mà đạo cụ gắn theo (None = đứng yên trong cảnh)
        by_id = {a.cis.id: a for a in self.scene_actors + self.os_actors}
        people = [a for a in self.scene_actors if a.anim.lie_root is None]
        ref_h = (sum(a.rig.height * a.k for a in people) / len(people)) if people else None
        solo = 0                                  # số vật đứng riêng đã đặt (xen kẽ phải / trái nhóm người)
        cursor: dict | None = None                # vị trí trống kế tiếp mỗi bên nhóm người
        for pi, p in enumerate(self.shot.props):
            kind = furniture.resolve(p.kind)
            if kind is None:
                log.warning("Shot %s: không có đạo cụ '%s' — bỏ qua", self.shot.id, p.kind)
                continue
            items = [n for n in (furniture.resolve(x) for x in p.items) if n and not furniture.is_table(n)]
            width = None
            pair = None
            if not p.slot and len(people) >= 2:
                ps = sorted(people, key=lambda a: a.slot.x)
                a, b = ps[0], ps[-1]
                # cặp quay mặt vào nhau gần nhất: người hướng phải xa nhất bên trái + người hướng trái gần nhất
                rights = [q for q in ps if q.flip > 0]
                lefts = [q for q in ps if q.flip < 0]
                if rights and lefts and rights[-1].slot.x < lefts[0].slot.x:
                    a, b = rights[-1], lefts[0]
                h = (a.rig.height * a.k + b.rig.height * b.k) / 2
                if abs(b.slot.x - a.slot.x) - 0.2 * h <= 1.0 * h:   # đủ gần để ngồi chung 1 bàn
                    pair = (a, b, h)
            la = by_id.get(getattr(p, "link", None) or "")
            if la is not None:   # gắn với nhân vật: vị trí tính từ chân người đó, cỡ theo người đó
                h = la.k * 1000.0
                off = p.off if getattr(p, "off", None) else [la.flip * 0.36, 0.0]
                x, y = la.slot.x + off[0] * h, la.slot.y + off[1] * h
            elif p.pos and len(p.pos) >= 2:   # đặt bằng chuột (cỡ riêng ở p.size)
                s = self._pos_slot([p.pos[0], p.pos[1], 1.0] + list(p.pos[3:4]))
                x, y = s.x, s.y
                h = s.scale * self.loc.char_px_per_unit * 1000
            elif p.slot:
                s = self.loc.slot(p.slot)
                x, y = s.x, s.y
                h = ref_h if ref_h else s.scale * self.loc.char_px_per_unit * 1000
            elif not furniture.is_table(kind) and people:
                # vật đứng riêng (quạt, xô, ba lô, chai...): cạnh nhóm người, lần lượt phải / trái, không đè người
                ps = sorted(people, key=lambda q: q.slot.x)
                h = ref_h
                if cursor is None:   # mép phải / trái của nhóm người (tính cả bàn rộng nếu có ở giữa)
                    cursor = {1: ps[-1].slot.x + 0.28 * h, -1: ps[0].slot.x - 0.28 * h}
                side = 1 if solo % 2 == 0 else -1
                solo += 1
                w = furniture.item_width(kind) * h / 1000.0
                x = cursor[side] + side * w / 2
                cursor[side] += side * (w + 0.06 * h)
                y = (ps[-1] if side > 0 else ps[0]).slot.y
            elif pair:
                a, b, h = pair
                x, y = (a.slot.x + b.slot.x) / 2, (a.slot.y + b.slot.y) / 2
                if furniture.is_table(kind):   # mép bàn che đầu gối hai người ngồi đối diện
                    width = max(0.32 * h, abs(b.slot.x - a.slot.x) - 0.2 * h)
            elif people:
                # xa nhau / chỉ 1 người: trước mặt người đang ngồi (ưu tiên), rồi người được lấy nét
                a = next((q for q in people if q.anim.action.sit), None) or \
                    (self.focus if self.focus in people else people[0])
                h = a.rig.height * a.k
                x, y = a.slot.x + a.flip * (0.42 if a.anim.action.sit else 0.36) * h, a.slot.y
            else:
                s = self.loc.slot("center")
                x, y = s.x, s.y
                h = s.scale * self.loc.char_px_per_unit * 1000
            k = max(0.4, min(3.0, float(getattr(p, "size", 1.0) or 1.0)))
            out.append((kind, x, y, h * k / 1000.0, items, width * k if width else width))
            self.prop_src.append(pi)
            self.prop_actor.append(la)
        return out

    def _scale_at(self, y: float) -> float:
        """Tỉ lệ nhân vật ở độ sâu y (toạ độ nền): nội suy tuyến tính theo các slot của bối cảnh (xa = nhỏ)."""
        from .location import default_slots
        pts = [(s.y, s.scale) for s in self.loc.slots.values() if s.clip_bottom is None] or               [(s.y, s.scale) for s in default_slots(self.loc.size, self.loc.floor_y).values()]
        ys = [p[0] for p in pts]
        mean_s = sum(p[1] for p in pts) / len(pts)
        if len(pts) < 2 or max(ys) - min(ys) < 30:
            return mean_s
        my = sum(ys) / len(ys)
        b = sum((py - my) * (ps - mean_s) for py, ps in pts) / sum((py - my) ** 2 for py in ys)
        return max(0.3, min(2.0, mean_s + b * (y - my)))

    def _pos_slot(self, pos: list[float]) -> Slot:
        bw, bh = self.loc.size
        x, y = min(1.0, max(0.0, pos[0])) * bw, min(1.0, max(0.0, pos[1])) * bh
        size = pos[2] if len(pos) > 2 and pos[2] else 1.0
        # tỉ lệ gốc có sẵn: cỡ cố định dù kéo lên / xuống (không phối cảnh); bản cũ: theo độ sâu y
        base = pos[3] if len(pos) > 3 and pos[3] and pos[3] > 0 else self._scale_at(y)
        return Slot(x, y, base * max(0.3, min(3.0, size)), None, None)

    def prop_shift(self, j: int, t: float) -> float:
        """Đạo cụ gắn với người đang đi / chạy: dời ngang cùng người đó tại thời điểm t."""
        acts = getattr(self, "prop_actor", [])
        a = acts[j] if j < len(acts) else None
        return a.anim.move_x * t * a.k * a.flip if a is not None else 0.0

    def _prop_layer(self, j: int) -> int:
        src = getattr(self, "prop_src", [])
        if j < len(src) and src[j] < len(self.shot.props):
            return int(getattr(self.shot.props[src[j]], "layer", 0) or 0)
        return 0

    def _draw_props(self, c: skia.Canvas, cam: skia.Matrix, only: set | None = None, t: float = 0.0) -> None:
        if not self.props:
            return
        c.save()
        c.resetMatrix()
        c.concat(cam)
        c.saveLayer(None, self.char_paint)        # cùng chỉnh màu ngày/đêm với nhân vật
        for j, ((kind, x, y, u, items, width), pi) in enumerate(zip(self.props, getattr(self, "prop_src", []))):
            if only is not None and j not in only:
                continue
            sp = self.shot.props[pi] if pi < len(self.shot.props) else None
            x += self.prop_shift(j, t)
            rot = getattr(sp, "rot", 0.0) if sp else 0.0
            mv = getattr(sp, "motion", None) if sp else None
            if mv:
                c.save()
                prop_motion.apply(c, mv, t, self.duration, x, y, u,
                                  furniture.prop_bounds(kind, tuple(items), round(width / u, 1) if width else None))
            furniture.draw_prop_rot(c, kind, x, y, u, tuple(items), width, rot)
            if mv:
                c.restore()
        c.restore()
        c.restore()

    def _context_text(self) -> str:
        """Lời kể shot này + shot liền trước / sau (bệnh tình thường được kể ở shot trước)."""
        shots = self.sb.shots
        idx = next((i for i, s in enumerate(shots) if s.id == self.shot.id), None)
        near = [shots[j] for j in ((idx - 1, idx + 1) if idx is not None else ()) if 0 <= j < len(shots)]
        return " ".join(ln.text for s in near for ln in s.lines)

    def _lying_slot(self, cis: CharacterInShot, action: str, slot: Slot) -> tuple[Slot, str, float | None]:
        """Chỗ nằm: (slot, lie_mode, chiều dài chỗ nằm px | None). Đặt self._bed_kind khi cần vẽ thêm giường.

        Lời kể / mô tả tư thế nói giường-sofa, đang ngủ, hoặc bệnh / hấp hối -> chỗ nằm vẽ sẵn của bối cảnh
        (lie_spots); bối cảnh chỉ có giường nhìn từ cuối giường (slot 'bed' có clip_bottom) -> người thẳng sau
        mép chăn, nhắm mắt ("upright"); bối cảnh không có chỗ nằm -> vẽ thêm giường (giường bệnh viện nếu là
        bệnh viện). Còn lại nằm sàn tại slot của nhân vật (bỏ clip_bottom: không nằm sau quầy)."""
        self._bed_kind = None
        own = " ".join([cis.pose or ""] + [ln.text for ln in self.shot.lines])
        text = own if lie_spots.FLOOR_WORDS.search(own) else own + " " + self._context_text()
        if lie_spots.wants_bed(action, text):
            spot = lie_spots.spot_for(self.loc.id)
            if spot:
                return Slot(spot["x"], spot["y"], slot.scale, None, "lie"), "flat", spot["length"]
            for name, s in self.loc.slots.items():
                if s.clip_bottom is not None and ("bed" in name or "giuong" in name):
                    return s, "upright", None
            self._bed_kind = lie_spots.bed_kind(text, self.loc.id)
        return Slot(slot.x, slot.y, slot.scale, None, slot.pose), "flat", None

    def _mark_over_shoulder(self) -> None:
        """view='back' + framing không phải wide + có người đối diện (view≠back) -> tiền cảnh qua vai.
        `pose='over_shoulder'` ép chế độ này."""
        fronts = [a for a in self.actors if a.cis.view != "back"]
        for a in self.actors:
            if a.anim.lie_root is not None:
                continue        # người đang nằm không bao giờ là tiền cảnh qua vai
            if a.cis.pose == "over_shoulder" or (a.cis.view == "back" and self.shot.framing != "wide" and fronts):
                if len(self.actors) > 1:
                    a.over_shoulder = True

    def _os_side(self) -> float:
        """+1: người qua vai đặt bên phải khung; -1: bên trái (mặc định)."""
        if not self.os_actors:
            return -1.0
        a = self.os_actors[0]
        if self.focus is not None:
            return 1.0 if a.slot.x > self.focus.slot.x else -1.0
        return -1.0

    def _pick_focus(self) -> Actor | None:
        by_id = {a.cis.id: a for a in self.scene_actors}
        if getattr(self.shot, "center", None) in by_id:     # người dùng chọn làm tâm khung
            return by_id[self.shot.center]
        if self.shot.focus and self.shot.focus in by_id:
            return by_id[self.shot.focus]
        if self.shot.framing in ("close", "extreme_close", "medium"):
            for tl in self.tls:
                if tl.line.speaker in by_id:
                    return by_id[tl.line.speaker]
            if self.shot.framing != "medium" and self.scene_actors:
                return self.scene_actors[0]
            if self.os_actors and self.scene_actors:
                return self.scene_actors[0]
        return None

    def _split_hidden(self) -> set[str]:
        sp = (self.cctv_data or {}).get("split") or {}
        hide = sp.get("hide")
        if isinstance(hide, list):
            return {str(h) for h in hide}
        out = set()
        for a in self.actors:
            d = self.sb.character(a.cis.id)
            tags = {t.lower() for t in (d.tags if d else [])}
            arch = (d.archetype or "").lower() if d else ""
            if tags & GHOST_TAGS or "ghost" in arch or arch.startswith("ma_") or "entity" in arch:
                out.add(a.cis.id)
        if not out:
            log.info("Shot %s: split CCTV không có nhân vật ma (tags 'ghost' hoặc split.hide) — hai nửa như nhau",
                     self.shot.id)
        return out

    def _prepare_cells(self) -> list[tuple[skia.Image, skia.Rect]]:
        """Lưới CCTV 2×2: ô 1 = cảnh chính; ô 2-4 = plate tĩnh của location từng ô (mặc định = location shot)."""
        cells = (self.cctv_data or {}).get("cells") or []
        W2, H2 = self.W // 2, self.H // 2
        crops = [(0.5, 0.55, 0.7), (0.28, 0.6, 0.55), (0.72, 0.5, 0.6), (0.5, 0.42, 0.85)]
        out = []
        for i in range(1, 4):
            cell = cells[i] if i < len(cells) and isinstance(cells[i], dict) else {}
            lid = cell.get("location") or None
            try:
                if lid:
                    ldef = self.sb.location(lid)
                    loc = load_location((ldef.asset_id or lid) if ldef else lid, None,
                                        ldef.time_of_day if ldef else None)
                else:
                    loc = self.loc
            except FileNotFoundError as e:
                log.warning("Shot %s: ô CCTV %d thiếu nền (%s) — dùng nền shot", self.shot.id, i + 1, e)
                loc = self.loc
            bw, bh = loc.size
            ax, ay, fr = crops[i]
            if lid:
                ax, ay, fr = 0.5, 0.55, 0.9
            w = bw * fr
            h = w * self.H / self.W
            if h > bh:
                h = bh
                w = h * self.W / self.H
            r = clamp_rect(Rect(bw * ax - w / 2, bh * ay - h / 2, w, h), bw, bh)
            surf = self.be.surface(W2, H2)
            c = surf.getCanvas()
            c.clear(skia.ColorBLACK)
            tod = loc.time_of_day if not loc.is_insert else "neutral"
            for im, _par in loc.layers + loc.near:
                im = self.be.texture(im, mipmaps=True, cache=True)
                c.drawImageRect(im, skia.Rect.MakeXYWH(r.x, r.y, r.w, r.h), skia.Rect.MakeWH(W2, H2), SAMPLING,
                                graded_paint(tod), skia.Canvas.kFast_SrcRectConstraint)
            vig = self.be.texture(PostFX(W2, H2, "night", grain=0, vignette=0.8).vig)
            c.drawImage(vig, 0, 0)
            out.append((surf.makeImageSnapshot(), skia.Rect.MakeXYWH((i % 2) * W2, (i // 2) * H2, W2, H2)))
        return out

    def camera(self, t: float) -> Rect:
        bw, bh = self.loc.size
        return camera_at(self.move, self.base, t, self.duration, bw, bh, self.seed, self.anchor,
                         self.move_strength)

    def _key_actors(self) -> list[Actor]:
        """Nhân vật camera phải giữ trong khung: người được focus; không có thì cả nhóm (toàn / trung cảnh)
        hoặc người đầu tiên (cận cảnh) — khớp cách base_rect chọn."""
        if self.focus is not None:
            return [self.focus]
        if not self.scene_actors:
            return []
        if self.shot.framing in ("close", "extreme_close"):
            return [self.scene_actors[0]]
        return [a for a in self.scene_actors if a.anim.lie_root is None] or self.scene_actors[:1]

    def _keep_in_frame(self) -> None:
        """Lia / zoom / rung không được đẩy đầu nhân vật chính ra mép khung: giảm dần biên độ chuyển động,
        cuối cùng đứng yên nếu vẫn lệch. Đi bộ (dịch theo thời gian) được tính theo từng thời điểm."""
        keys = [a for a in self._key_actors() if a.anim.lie_root is None]
        if not keys or self.move == "static":
            return
        bw, bh = self.loc.size
        times = [self.duration * i / 6 for i in range(7)]
        heads = [[a.head_at(t) for a in keys] for t in times]

        def worst(move: str, strength: float) -> float:
            return max(frame_violation(camera_at(move, self.base, t, self.duration, bw, bh, self.seed,
                                                 self.anchor, strength), hs) for t, hs in zip(times, heads))
        cands = [(self.move, s) for s in MOVE_STRENGTHS] + [("static", 0.0)]
        best, best_v = cands[0], None
        for move, s in cands:
            v = worst(move, s)
            if v <= 1e-6:
                best = (move, s)
                break
            if best_v is None or v < best_v - 1e-6:
                best, best_v = (move, s), v
        if best != (self.move, 1.0):
            log.debug("Shot %s: camera %s -> %s x%.2f để giữ nhân vật trong khung",
                      self.shot.id, self.move, best[0], best[1])
        self.move, self.move_strength = best

    def _prepare_background(self) -> None:
        """Co + blur + chỉnh màu các lớp nền 1 lần cho cả shot (vùng camera quét qua)."""
        bw, bh = self.loc.size
        samples = [self.camera(self.duration * i / 24) for i in range(25)]
        if self.move == "shake":
            samples += [self.camera(self.duration * i / 240) for i in range(241)]
        min_w = min(r.w for r in samples)
        self.static = self.move == "static"
        sigma_out = 0.0 if self.loc.is_insert else BLUR_SIGMA.get(self.shot.framing, 0.0)
        self.work: list[tuple[skia.Image, Rect, float, float]] = []   # (ảnh, vùng nền, scale, parallax)
        self.work_near: list[tuple[skia.Image, Rect, float, float]] = []
        r0 = self.r0
        for dst, layers in ((self.work, self.loc.layers), (self.work_near, self.loc.near)):
            for im, par in layers:
                rects = [self._par_rect(r, r0, par) for r in samples]
                x0 = max(0.0, min(r.x for r in rects) - 8)
                y0 = max(0.0, min(r.y for r in rects) - 8)
                x1 = min(float(bw), max(r.x + r.w for r in rects) + 8)
                y1 = min(float(bh), max(r.y + r.h for r in rects) + 8)
                region = Rect(x0, y0, x1 - x0, y1 - y0)
                s = min(1.0, self.W / max(1.0, min(r.w for r in rects)) * 1.0)
                sigma = sigma_out * (min_w * s) / self.W * (1.6 if dst is self.work_near else 1.0)
                dst.append((self._bake(im, region, s, sigma), region, s, par))
        if self.static:
            self.plate = self._render_layers(self.work, self.r0)
            self.plate_near = self._render_layers(self.work_near, self.r0) if self.work_near else None

    def _bake(self, im: skia.Image, region: Rect, s: float, sigma: float) -> skia.Image:
        w, h = max(1, math.ceil(region.w * s)), max(1, math.ceil(region.h * s))
        im = self.be.texture(im, mipmaps=True, cache=True)
        surf = self.be.surface(w, h)
        c = surf.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        p = graded_paint(self.tod)
        if sigma > 0.3:
            p.setImageFilter(skia.ImageFilters.Blur(sigma, sigma, skia.TileMode.kClamp, None))
        c.drawImageRect(im, skia.Rect.MakeXYWH(region.x, region.y, region.w, region.h), skia.Rect.MakeWH(w, h),
                        SAMPLING, p, skia.Canvas.kFast_SrcRectConstraint)
        return surf.makeImageSnapshot()

    @staticmethod
    def _par_rect(r: Rect, r0: Rect, par: float) -> Rect:
        if par == 1.0:
            return r
        return Rect(r0.x + (r.x - r0.x) * par, r0.y + (r.y - r0.y) * par, r0.w + (r.w - r0.w) * par,
                    r0.h + (r.h - r0.h) * par)

    def _draw_layers(self, c: skia.Canvas, layers: list[tuple[skia.Image, Rect, float, float]], r: Rect) -> None:
        r0 = self.r0
        dst = skia.Rect.MakeWH(self.W, self.H)
        for img, region, s, par in layers:
            pr = self._par_rect(r, r0, par)
            src = skia.Rect.MakeXYWH((pr.x - region.x) * s, (pr.y - region.y) * s, pr.w * s, pr.h * s)
            c.drawImageRect(img, src, dst, SAMPLING_FAST, None, skia.Canvas.kFast_SrcRectConstraint)

    def _render_layers(self, layers, r: Rect) -> skia.Image:
        surf = self.be.surface(self.W, self.H)
        c = surf.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        self._draw_layers(c, layers, r)
        return surf.makeImageSnapshot()

    # ------------------------------------------------------------------ overlay helpers
    def _nametag_anchor(self, cid: str, t: float, iw: int, ih: int) -> tuple[float, float] | None:
        a = next((x for x in self.scene_actors if x.cis.id == cid), None)
        if a is None:
            return None
        r = self.camera(t)
        s = self.W / r.w

        def walk_dx(x: Actor) -> float:  # nhân vật đang đi (walk) dịch root theo thời gian -> nametag đi theo đầu
            return x.anim.move_x * t * x.k * x.flip

        hx = (a.subject.head_x + walk_dx(a) - r.x) * s
        hy = (a.subject.head_y - r.y) * s
        head_w = (a.subject.height * 0.13) * s
        # cạnh đầu, ngang tầm cằm; chọn bên không đè lên nhân vật khác và còn chỗ trong khung
        mx = self.W * 0.02
        cands = [hx + head_w * 1.25, hx - head_w * 1.25 - iw]
        if hx >= self.W * 0.5:
            cands.reverse()
        others = [(o.subject.head_x + walk_dx(o) - r.x) * s for o in self.scene_actors if o is not a]

        # thẻ tên khác đã đặt trong shot: không để hai thẻ đè lên nhau
        boxes: dict[str, tuple[float, float, int, int]] = self.__dict__.setdefault("_tag_box", {})
        y0 = hy + head_w * 0.2 - ih / 2
        lo, hi = self.H * 0.16, self.H * 0.72 - ih

        def clamp(x: float, y: float) -> tuple[float, float]:
            return min(max(x, mx), self.W - iw - mx), min(max(y, lo), hi)

        def overlap(x: float, y: float) -> float:
            x, y = clamp(x, y)
            gap = 0.01 * self.H
            return sum(max(0.0, min(x + iw, bx + bw) - max(x, bx) + gap) * max(0.0, min(y + ih, by + bh) - max(y, by) + gap)
                       for c2, (bx, by, bw, bh) in boxes.items() if c2 != cid) / max(1.0, ih)

        def cost(x: float) -> float:
            out = max(0.0, mx - x) + max(0.0, x + iw - (self.W - mx))
            hit = sum(1.0 for ox in others if x - head_w < ox < x + iw + head_w)
            return out * 4 + hit * iw + overlap(x, y0) * 2
        # chọn bên (và độ lệch dọc nếu vẫn đè thẻ khác) 1 lần cho cả shot: nhân vật đi -> thẻ không nhảy giữa chừng
        side_cache: dict[str, float] = self.__dict__.setdefault("_tag_side", {})
        dy_cache: dict[str, float] = self.__dict__.setdefault("_tag_dy", {})
        if cid not in side_cache:
            best = min(cands, key=cost)  # min() ổn định: hoà thì giữ ứng viên đầu (phía giữa khung)
            side_cache[cid] = 1.0 if best > hx else -1.0
            bx = hx + head_w * 1.25 if side_cache[cid] > 0 else hx - head_w * 1.25 - iw
            step = ih * 1.12
            dys = [0.0, step, -step, 2 * step, -2 * step]
            dy_cache[cid] = min(dys, key=lambda d: (overlap(bx, y0 + d) > 0.5, abs(d)))
        x = hx + head_w * 1.25 if side_cache[cid] > 0 else hx - head_w * 1.25 - iw
        x, y = clamp(x, y0 + dy_cache[cid])
        boxes[cid] = (x, y, iw, ih)
        return x, y

    # ------------------------------------------------------------------ vẽ
    def _draw_rig(self, c: skia.Canvas, a: Actor, base: skia.Matrix, st, paint: skia.Paint) -> None:
        """Vẽ puppet theo `cis.view`. back: dùng ảnh 'back' của puppet nếu có (hoặc Rig.draw(view=) của gói A),
        không có thì vẽ thân trước tối đi + ẩn mặt (bóng sau gáy)."""
        rig = a.rig
        if a.faceless and a.cis.view != "back":
            _, part_m = rig.solve(st.pose)
            for part in rig.parts:
                if getattr(part, "view", None) not in (None, "front"):
                    continue
                if _is_face_part(part.name) or _is_face_part(part.slot or ""):
                    continue
                img = (part.images.get(st.slots.get(part.slot, part.default)) or part.images.get(part.default)) \
                    if part.slot else part.images.get("default")
                if img is not None:
                    rig.draw_part(c, base, part, img, part_m, paint)
            return
        if a.cis.view != "back":
            rig.draw(c, base, st.pose, st.slots, paint)
            return
        if getattr(rig, "has_back", False) and _rig_supports_view(rig):   # puppet có bộ phận view="back"
            rig.draw(c, base, st.pose, st.slots, paint, view="back")
            return
        has_back = any("back" in p.images for p in rig.parts)
        bpaint = paint if has_back else self._back_paint_for(paint)
        _, part_m = rig.solve(st.pose)
        for part in rig.parts:
            if getattr(part, "view", None) not in (None, "front"):
                continue
            img = part.images.get("back") if has_back else None
            if img is None:
                if _is_face_part(part.name) or _is_face_part(part.slot or ""):
                    continue
                if part.slot:
                    img = part.images.get(st.slots.get(part.slot, part.default)) or part.images.get(part.default)
                else:
                    img = part.images.get("default")
            if img is None:
                continue
            p = bpaint
            if not has_back and a.hair and (part.name or "").lower() == "head":
                # gáy: tô khối đầu bằng màu tóc (rồi làm tối như phần còn lại)
                p = skia.Paint(bpaint)
                p.setColorFilter(skia.ColorFilters.Compose(
                    bpaint.getColorFilter(), skia.ColorFilters.Blend(color(a.hair), skia.BlendMode.kSrcIn)))
            rig.draw_part(c, base, part, img, part_m, p)

    def _actor_paint(self, a: Actor) -> skia.Paint:
        """Paint vẽ nhân vật: chết -> đen trắng (vẫn giữ chỉnh màu theo thời điểm)."""
        if not getattr(a.anim, "lifeless", False):
            return self.char_paint
        if getattr(self, "_lifeless_paint", None) is None:
            self._lifeless_paint = lifeless_paint(self.char_paint)
        return self._lifeless_paint

    def _back_paint_for(self, paint: skia.Paint) -> skia.Paint:
        if paint is self.char_paint:
            return self.back_paint
        p = skia.Paint(paint)
        cf = paint.getColorFilter()
        dk = skia.ColorFilters.Matrix(_darken(0.5))
        p.setColorFilter(skia.ColorFilters.Compose(dk, cf) if cf is not None else dk)
        return p

    def _draw_badges(self, c: skia.Canvas, a: Actor, base: skia.Matrix, st) -> None:
        specs = self.badges.get(a.cis.id)
        if not specs or a.cis.view == "back" or a.faceless:
            return
        rig = a.rig
        bm, _ = rig.solve(st.pose)
        torso = "torso" if "torso" in rig.bones else ("hip" if "hip" in rig.bones else "root")
        neck_b = rig.bones.get("neck") or rig.bones.get("head")
        neck_y = neck_b.pivot[1] if neck_b else rig.head_center()[1] + 90
        tor_y = rig.bones[torso].pivot[1]
        if tor_y <= neck_y + 10:
            tor_y = neck_y + rig.height * 0.18
        if rig.head_box:
            hl, _ht, hr, _hb = rig.head_box
            hw = hr - hl
        else:
            hw = rig.height * 0.17
        cx = rig.bones[torso].pivot[0]
        for i, b in enumerate(specs):
            bw = min(b.w_frac * rig.height, 0.5 * hw)
            bh = bw * b.h_frac / max(1e-3, b.w_frac)
            x = cx + 0.34 * hw
            y = neck_y + (tor_y - neck_y) * 0.42 + i * bh * 1.3
            m = skia.Matrix.Concat(base, bm.get(torso, skia.Matrix()))
            c.save()
            c.concat(m)
            c.drawImageRect(b.image, skia.Rect.MakeXYWH(x - bw / 2, y - bh / 2, bw, bh), SAMPLING,
                            self._actor_paint(a))
            c.restore()

    def _draw_actor(self, c: skia.Canvas, a: Actor, t: float, cam: skia.Matrix) -> None:
        st = a.anim.frame(t)
        base = skia.Matrix.Concat(cam, a.base_matrix(st.dx))
        if a.bed:                                  # giường dưới người nằm (bối cảnh không có chỗ nằm)
            self._draw_bed(c, a, cam, blanket=False)
        c.save()
        c.concat(cam)
        if a.slot.clip_bottom is not None:
            c.clipRect(skia.Rect.MakeLTRB(-1e5, -1e5, 1e5, a.slot.clip_bottom), skia.ClipOp.kIntersect, True)
        elif not a.anim.mount:  # bóng đổ dưới chân (người nằm: bóng dài theo thân); thú cưỡi tự vẽ bóng
            fx = a.slot.x + st.dx * a.k * a.flip
            if a.anim.lie_root is not None:
                w = 0.47 * a.anim.lie_root["len"] * a.k
            else:
                w = 120 * a.k * (1.0 if not a.anim.action.sit else 1.3)
            self.shadow_paint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 10 * a.k))
            c.drawOval(skia.Rect.MakeLTRB(fx - w, a.slot.y - 16 * a.k, fx + w, a.slot.y + 14 * a.k), self.shadow_paint)
        c.restore()
        if a.anim.mount and a.slot.clip_bottom is None:
            rx, ry = a.rig.root_pivot
            hb = a.rig.bones.get("hip")
            c.save()
            c.concat(base)
            mounts.draw(c, a.anim.mount, hb.pivot[0] if hb else rx, ry, a.rig.height / 1000.0, t, a.anim.gait,
                        a.anim.phase)
            c.restore()
        # ghế tự vẽ chỉ cho puppet có chân; chibi (không chân) ngồi bệt = hạ thấp thân
        if a.seat and a.anim.action.sit and a.cis.view != "back" and "leg_l_up" in a.rig.bones:
            rig = a.rig
            hb = rig.bones.get("hip") or rig.bones.get("leg_l_up")
            rx, ry = rig.root_pivot
            hip_y = (hb.pivot[1] if hb else ry - rig.height * 0.44) + a.anim.sit_drop
            c.save()
            c.concat(base)
            seats.draw_seat(c, a.seat, rx, ry, hip_y + rig.height * 0.035, rig.height)
            c.restore()
        c.save()
        if a.slot.clip_bottom is not None:
            c.concat(cam)
            c.clipRect(skia.Rect.MakeLTRB(-1e5, -1e5, 1e5, a.slot.clip_bottom), skia.ClipOp.kIntersect, True)
            c.resetMatrix()
        self._draw_rig(c, a, base, st, self._troop_paint(0) if a.faceless else self._actor_paint(a))
        held = a.anim.action.hold or handheld.resolve(a.cis.prop)
        if held and a.cis.view != "back":
            own = held == handheld.resolve(a.cis.prop)
            _draw_hold(c, a.rig, base, st.pose, held, a.cis.prop_size if own else 1.0, a.cis.prop_rot if own else 0.0)
        if self.badges:
            self._draw_badges(c, a, base, st)
        c.restore()
        if a.bed:                                  # chăn đắp từ chân tới ngực
            self._draw_bed(c, a, cam, blanket=True)

    def _draw_bed(self, c: skia.Canvas, a: Actor, cam: skia.Matrix, blanket: bool) -> None:
        kind, x, floor, length, u, head_dir, thick = a.bed
        c.save()
        c.resetMatrix()
        c.concat(cam)
        c.saveLayer(None, self.char_paint)
        if blanket:
            furniture.draw_blanket(c, kind, x, floor, u, length, head_dir, thick)
        else:
            furniture.draw_bed(c, kind, x, floor, u, length, head_dir)
        c.restore()
        c.restore()

    def _draw_over_shoulder(self, c: skia.Canvas, a: Actor, t: float, r: Rect, base_m: skia.Matrix | None) -> None:
        """Tiền cảnh qua vai: sau gáy, phóng to ×1.8 so với người đối diện, góc dưới, mờ σ≈10."""
        st = a.anim.frame(t)
        rig = a.rig
        side = self._os_side()
        if self.focus is not None:
            s = self.W / r.w * self.focus.k * OVER_SHOULDER_SCALE
        else:
            s = self.H * 1.4 / rig.height
        hx, hy = rig.head_center()
        tx = self.W * (0.83 if side > 0 else 0.17)
        ty = self.H * 0.66
        flip = -1.0 if side > 0 else 1.0       # quay mặt (lưng) về phía người đối diện
        m = skia.Matrix.Translate(tx, ty)
        m.preScale(s * flip, s)
        m.preTranslate(-hx, -hy)
        if base_m is not None:
            m = skia.Matrix.Concat(base_m, m)
        sig = OVER_SHOULDER_BLUR * self.H / 1080
        c.saveLayer(None, skia.Paint(ImageFilter=skia.ImageFilters.Blur(sig, sig, skia.TileMode.kDecal, None)))
        self._draw_rig(c, a, m, st, self._actor_paint(a))
        c.restore()

    def _render_scene(self, c: skia.Canvas, t: float, frame_index: int, hide: set[str] | None = None) -> None:
        r = self.camera(t)
        shake_m, _ = self.fx.frame_transform(t) if self.fx.active else (None, 0.0)
        if shake_m is not None:
            c.clear(skia.ColorBLACK)
            c.save()
            c.concat(shake_m)
        if self.static:
            c.drawImage(self.plate, 0, 0)
        else:
            if shake_m is None:
                c.clear(skia.ColorBLACK)
            self._draw_layers(c, self.work, r)
        cam = _cam_matrix(r, self.W)
        if shake_m is not None:
            cam = skia.Matrix.Concat(shake_m, cam)
        if self.fx.active:
            self.fx.pre_chars(c, t)
        # đội hình hình nhân + người qua đường vẽ TRƯỚC (đứng sau) nhân vật chính -> không che người chính
        for a in self.troops:
            if shake_m is not None:
                c.save()
                c.resetMatrix()
                self._draw_troop(c, a, t, cam)
                c.restore()
            else:
                self._draw_troop(c, a, t, cam)
        # thứ tự vẽ: lớp (người dùng đổi bằng ▲ / ▼) -> cùng lớp: người (xa trước) rồi đồ vật (bàn che đầu gối)
        order = [(0 if a in self.npcs else int(getattr(a.cis, "layer", 0) or 0), 0, i, a)
                 for i, a in enumerate(self.npcs + self.scene_actors)]
        order += [(self._prop_layer(j), 1, j, None) for j in range(len(self.props))]
        seq = sorted(order, key=lambda o: o[:3])
        for n, (_l, kind, i, a) in enumerate(seq):
            if kind == 1:
                if n == 0 or seq[n - 1][1] != 1:     # các đồ vật liền nhau vẽ chung 1 lớp màu như trước
                    run = set()
                    for o in seq[n:]:
                        if o[1] != 1:
                            break
                        run.add(o[2])
                    self._draw_props(c, cam, only=run, t=t)
                continue
            if hide and a.cis.id in hide:
                continue
            if shake_m is not None:
                c.save()
                c.resetMatrix()
                self._draw_actor(c, a, t, cam)
                c.restore()
            else:
                self._draw_actor(c, a, t, cam)
        if self.work_near:
            if self.static and self.plate_near is not None:
                c.drawImage(self.plate_near, 0, 0)
            else:
                self._draw_layers(c, self.work_near, r)
        for a in self.os_actors:
            if hide and a.cis.id in hide:
                continue
            c.save()
            c.resetMatrix()
            self._draw_over_shoulder(c, a, t, r, shake_m)
            c.restore()
        if self.fx.active:
            self.fx.post_chars(c, t, frame_index)
        if shake_m is not None:
            c.restore()
        self.post.vignette(c)

    def render_at(self, t: float, frame_index: int = 0) -> np.ndarray:
        c = self.canvas
        surf = self.target.surface if self.uses_surface else None
        W, H = self.W, self.H
        if self.split:
            self._render_scene(c, t, frame_index)
            self.fx.apply_cctv(c, surf, t, frame_index)
            snap_a = surf.makeImageSnapshot()
            self._render_scene(c, t, frame_index, self.hidden_split)
            snap_b = surf.makeImageSnapshot()
            c.clear(skia.ColorBLACK)
            src = skia.Rect.MakeXYWH(W / 4, 0, W / 2, H)
            c.drawImageRect(snap_a, src, skia.Rect.MakeXYWH(0, 0, W / 2, H), SAMPLING_FAST, None,
                            skia.Canvas.kFast_SrcRectConstraint)
            c.drawImageRect(snap_b, src, skia.Rect.MakeXYWH(W / 2, 0, W / 2, H), SAMPLING_FAST, None,
                            skia.Canvas.kFast_SrcRectConstraint)
            if self.fx.active:
                self.fx.post_grade(c, t, surf, frame_index, skip_cctv=True)
        elif self.grid:
            self._render_scene(c, t, frame_index)
            snap = surf.makeImageSnapshot()
            c.clear(skia.ColorBLACK)
            c.drawImageRect(snap, skia.Rect.MakeWH(W, H), skia.Rect.MakeWH(W // 2, H // 2), SAMPLING, None,
                            skia.Canvas.kFast_SrcRectConstraint)
            for img, dst in self.cells:
                c.drawImage(img, dst.left(), dst.top())
            if self.fx.active:
                self.fx.post_grade(c, t, surf, frame_index)
            g = max(2.0, 4 * H / 1080)
            black = skia.Paint(Color=skia.ColorBLACK)
            c.drawRect(skia.Rect.MakeXYWH(W / 2 - g / 2, 0, g, H), black)
            c.drawRect(skia.Rect.MakeXYWH(0, H / 2 - g / 2, W, g), black)
        else:
            self._render_scene(c, t, frame_index)
            if self.fx.active:
                self.fx.post_grade(c, t, surf, frame_index)
        self.overlays.draw(c, t, surf)
        self.post.film_grain(c, frame_index + self.seed % 97)
        return self.target.read()

    def frame(self, i: int) -> np.ndarray:
        return self.render_at(i / self.fps, i)


def _darken(k: float) -> list[float]:
    """Ma trận làm tối (nhân k) + ám lạnh nhẹ — thân người nhìn từ sau, ngược sáng."""
    return [k * 0.95, 0, 0, 0, 0.0, 0, k * 0.98, 0, 0, 0.0, 0, 0, k * 1.06, 0, 0.0, 0, 0, 0, 1, 0]


def _draw_hold(c: skia.Canvas, rig: Rig, base: skia.Matrix, pose, kind: str, size: float = 1.0,
               rot: float = 0.0) -> None:
    """Vật cầm ở tay phải: phone / flashlight (có luồng sáng) / oil_lamp (có quầng sáng) — render/handheld.py."""
    handheld.draw_held(c, rig, base, pose, kind, size=size, rot=rot)


def _seat_for(cis: CharacterInShot, anim: Animator, slot: Slot, slot_exists: bool = True) -> str | None:
    """Ghế cho nhân vật đang ngồi: seat chỉ định > tự động (trừ slot bối cảnh đã có chỗ ngồi) > không.
    `slot_exists` = bối cảnh thật sự có slot tên đó (tên "sofa" mà bối cảnh không có -> không coi là ghế vẽ sẵn)."""
    if not anim.action.sit or anim.mount:
        return None
    baked = slot.pose == "sit" or slot.clip_bottom is not None or (
        slot_exists and not seats.wants_auto_seat(cis.slot, None))
    raw = getattr(cis, "seat", None)
    if raw:
        kind = seats.resolve(raw)
        if kind:
            return kind
        if baked:
            return None          # "none" + bối cảnh có chỗ ngồi vẽ sẵn ở slot này
        # "none" / tên lạ nhưng slot KHÔNG có ghế vẽ sẵn -> vẫn vẽ ghế (không để ngồi lơ lửng)
        return seats.DEFAULT_SEAT
    return None if baked else seats.DEFAULT_SEAT


@lru_cache(maxsize=64)
def _hair_color(asset_id: str) -> str | None:
    """Màu tóc từ character.json (generator.params / profile); None nếu trọc hoặc không rõ."""
    try:
        data = json.loads((CHARACTERS / asset_id / "character.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    params = (data.get("generator") or {}).get("params") or {}
    prof = data.get("profile") or {}
    style = str(params.get("hair_style") or prof.get("hair_style") or "")
    if style in ("bald", "none_entity"):
        return None
    col = params.get("hair_color") or prof.get("hair_color")
    return str(col) if isinstance(col, str) and col.startswith("#") else "#1c1b1f"


def _rig_supports_view(rig: Rig) -> bool:
    try:
        return "view" in inspect.signature(rig.draw).parameters
    except (TypeError, ValueError):
        return False


def _hex(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _cover_rect(bw: float, bh: float, aspect: float) -> Rect:
    if bw / bh > aspect:
        w = bh * aspect
        return Rect((bw - w) / 2, 0, w, bh)
    h = bw / aspect
    return Rect(0, (bh - h) / 2, bw, h)


# ====================================================================== API
def render_shot(shot: Shot, sb: Storyboard, project_dir: Path | None, out_mp4: Path, *, width: int = 1920,
                height: int = 1080, fps: int = 30, n_frames: int | None = None,
                progress: Callable[[int, int], None] | None = None, stills: dict[int, Path] | None = None,
                **kw) -> Path:
    """Render 1 shot ra mp4 (không tiếng). `stills` = {frame_index: png_path} để xuất thêm ảnh tĩnh."""
    t0 = time.perf_counter()
    r = ShotRenderer(shot, sb, Path(project_dir) if project_dir else None, width=width, height=height, fps=fps,
                     n_frames=n_frames, **kw)
    t_prep = time.perf_counter() - t0
    w = FrameWriter(Path(out_mp4), r.W, r.H, r.fps, pix_fmt=r.target.pix_fmt)
    try:
        for i in range(r.n):
            buf = r.frame(i)
            w.write(buf.tobytes())
            if stills and i in stills:
                save_png(r.target.rgb(), stills[i])
            if progress and (i % 15 == 0 or i == r.n - 1):
                progress(i + 1, r.n)
        w.close()
    except BaseException:
        w.abort()
        raise
    dt = time.perf_counter() - t0
    log.info("Shot %s: %d frame trong %.1fs (chuẩn bị %.2fs, %.1f fps, %s)", shot.id, r.n, dt, t_prep,
             r.n / max(1e-6, dt - t_prep), w.encoder)
    return Path(out_mp4)
