"""Puppet rig: đọc character.json, forward kinematics trên cây xương, vẽ lên canvas skia bằng ma trận.

Pose = dict[bone] -> BonePose(r, x, y, sx, sy). Góc tính bằng độ (dương = theo chiều kim đồng hồ trên màn hình).
Scale của một xương KHÔNG truyền xuống xương con (chỉ dời vị trí pivot của con) — để 'sit' co đùi mà ống chân
không bị bẹp.
"""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia

from ..paths import CHARACTERS
from .skutil import SAMPLING, load_image

log = logging.getLogger("storytoon.render")


@dataclass
class BonePose:
    r: float = 0.0
    x: float = 0.0
    y: float = 0.0
    sx: float = 1.0
    sy: float = 1.0


Pose = dict[str, BonePose]


@dataclass
class Part:
    name: str
    bone: str
    offset: tuple[float, float]
    images: dict[str, skia.Image]
    slot: str | None = None
    default: str = "default"
    z: float = 0.0
    view: str | None = None      # None = mọi góc nhìn; "front" / "back" = chỉ vẽ ở góc đó
    # bộ phận uốn (cả cánh tay liền một ảnh, gồm tay áo): (xương trên, xương dưới) — ảnh chia lưới, mỗi đỉnh
    # đi theo hai xương với trọng số đổi mềm quanh khớp (khuỷu) -> tay áo cong tự nhiên, không có đường nối
    bend: tuple[str, str] | None = None
    mesh: "Mesh | None" = None
    mesh_lo: "Mesh | None" = None   # lưới thưa cho hình nhỏ trên màn (lính đám đông, cảnh xa)
    # Paint mẫu (đã gắn shader ảnh) dùng lại giữa các khung: Paint.setShader của skia-python tốn ~15 ms mỗi lần,
    # còn sao chép một Paint đã có shader thì gần như không tốn gì
    shaders: dict = field(default_factory=dict, repr=False)


@dataclass
class Mesh:
    """Lưới da của 1 bộ phận. kind "chain": chuỗi khớp (vai -> khuỷu, eo) — mỗi khớp xoay đỉnh quanh tâm khớp theo
    góc đã trộn (không bóp méo khi gập mạnh như trộn ma trận). kind "lbs": trộn ma trận nhiều xương (vạt áo theo
    hai chân)."""
    rest: np.ndarray      # (N, 3) đỉnh ở tư thế nghỉ (toạ độ canvas nhân vật, cột 3 = 1)
    tex: list             # [skia.Point] toạ độ điểm ảnh tương ứng trong ảnh bộ phận
    idx: list[int]        # tam giác
    kind: str = "chain"
    base: str = ""        # chain: xương gốc của chuỗi
    joints: list = field(default_factory=list)   # chain: [(xương cha, xương con, tâm (x, y), trọng số (N,))]
    bones: tuple = ()     # lbs: tên xương
    W: np.ndarray | None = None                  # lbs: (N, K) trọng số

@dataclass
class Bone:
    name: str
    parent: str | None
    pivot: tuple[float, float]


def _T(x: float, y: float) -> skia.Matrix:
    return skia.Matrix.Translate(x, y)


def _cat(*ms: skia.Matrix) -> skia.Matrix:
    out = ms[0]
    for m in ms[1:]:
        out = skia.Matrix.Concat(out, m)
    return out


@dataclass
class Rig:
    id: str
    bones: dict[str, Bone]
    order: list[str]
    parts: list[Part]
    expressions: dict[str, dict[str, str]]
    image_scale: float = 1.0
    height: float = 1000.0
    head_box: tuple[float, float, float, float] | None = None
    hand_prop_anchor: dict | None = None
    slot_states: dict[str, list[str]] = field(default_factory=dict)
    uploaded: bool = False
    views: tuple[str, ...] = ("front",)

    @property
    def has_back(self) -> bool:
        return "back" in self.views

    # ------------------------------------------------------------ load
    @staticmethod
    def load(cid: str, root: Path = CHARACTERS) -> "Rig | None":
        d = Path(root) / cid
        try:   # khoá cache theo mtime: puppet tạo/sửa sau lần nạp đầu (UI chạy lâu) vẫn được nạp lại
            stamp = (d / "character.json").stat().st_mtime_ns
        except OSError:
            stamp = 0
        if stamp and (str(d), stamp) not in _CHECKED:
            _CHECKED.add((str(d), stamp))
            try:   # puppet cũ còn tay 2 khúc -> vẽ lại thành tay liền (1 lần, từ tham số gốc)
                from .puppetgen import upgrade_arms
                if upgrade_arms(d):
                    stamp = (d / "character.json").stat().st_mtime_ns
                    _CHECKED.add((str(d), stamp))
            except Exception:  # noqa: BLE001
                log.warning("Không nâng cấp được tay của %s", cid, exc_info=True)
        return _load_cached(str(d), stamp)

    @property
    def root_pivot(self) -> tuple[float, float]:
        return self.bones["root"].pivot if "root" in self.bones else (300.0, 1000.0)

    def head_center(self) -> tuple[float, float]:
        if self.head_box:
            l, t, r, b = self.head_box
            return (l + r) / 2, (t + b) / 2
        hb = self.bones.get("head")
        return (hb.pivot[0], hb.pivot[1] - 90) if hb else (300.0, 150.0)

    def head_top(self) -> float:
        return self.head_box[1] if self.head_box else 60.0

    def upload(self, backend) -> None:
        """Đưa ảnh bộ phận lên GPU (có mipmap) 1 lần cho cả tiến trình. backend: render.backend.Backend."""
        if self.uploaded or not getattr(backend, "gpu", False):
            return
        for part in self.parts:
            part.images = {k: backend.texture(im, mipmaps=True) for k, im in part.images.items()}
        self.uploaded = True

    # ------------------------------------------------------------ FK
    def solve(self, pose: Pose) -> tuple[dict[str, skia.Matrix], dict[str, skia.Matrix]]:
        """Trả về (ma trận xương, ma trận vẽ bộ phận) trong hệ toạ độ canvas nhân vật."""
        bm: dict[str, skia.Matrix] = {}
        pm: dict[str, skia.Matrix] = {}
        ident = BonePose()
        for name in self.order:
            b = self.bones[name]
            bp = pose.get(name, ident)
            px, py = b.pivot
            if b.parent and b.parent in bm:
                parent_m = bm[b.parent]
                pp = pose.get(b.parent, ident)
                if pp.sx != 1.0 or pp.sy != 1.0:
                    ppx, ppy = self.bones[b.parent].pivot
                    parent_m = _cat(parent_m, _T((px - ppx) * (pp.sx - 1), (py - ppy) * (pp.sy - 1)))
            else:
                parent_m = skia.Matrix()
            m = _cat(parent_m, _T(px + bp.x, py + bp.y), skia.Matrix.RotateDeg(bp.r), _T(-px, -py))
            bm[name] = m
            if bp.sx != 1.0 or bp.sy != 1.0:
                pm[name] = _cat(m, _T(px, py), skia.Matrix.Scale(bp.sx, bp.sy), _T(-px, -py))
            else:
                pm[name] = m
        return bm, pm

    def posed_bbox(self, pose: Pose) -> tuple[float, float, float, float]:
        """Khung bao (l, t, r, b) các bộ phận mặt trước ở tư thế `pose`, toạ độ canvas nhân vật."""
        _, part_m = self.solve(pose)
        inv = 1.0 / self.image_scale
        xs: list[float] = []
        ys: list[float] = []
        for part in self.parts:
            if part.view and part.view != "front":
                continue
            img = part.images.get(part.default) if part.slot else part.images.get("default")
            m = part_m.get(part.bone)
            if img is None or m is None:
                continue
            if part.mesh is not None:
                pts = self.deform(part, part_m)
                if pts is not None:
                    xs += pts[:, 0].tolist()
                    ys += pts[:, 1].tolist()
                    continue
            full = _cat(m, _T(*part.offset), skia.Matrix.Scale(inv, inv))
            w, h = img.width(), img.height()
            for cx, cy in ((0, 0), (w, 0), (0, h), (w, h)):
                p = full.mapXY(cx, cy)
                xs.append(p.x())
                ys.append(p.y())
        if not xs:
            rx, ry = self.root_pivot
            return rx - self.height * 0.15, ry - self.height, rx + self.height * 0.15, ry
        return min(xs), min(ys), max(xs), max(ys)

    def point(self, bone_m: dict[str, skia.Matrix], bone: str, pt: tuple[float, float]) -> tuple[float, float]:
        m = bone_m.get(bone)
        if m is None:
            return pt
        p = m.mapXY(pt[0], pt[1])
        return p.x(), p.y()

    # ------------------------------------------------------------ draw
    def draw(self, canvas: skia.Canvas, base: skia.Matrix, pose: Pose, slots: dict[str, str],
             paint: skia.Paint | None = None, part_m: dict[str, skia.Matrix] | None = None,
             view: str | None = None) -> None:
        """Vẽ puppet. `base` = ma trận từ canvas nhân vật -> canvas đích. `slots` = {'eyes': 'open', ...}.

        `view` ("front" | "back" | "side"; mặc định lấy `slots['view']`, rồi "front"): bộ phận có khoá `view`
        chỉ vẽ ở góc nhìn đó. Puppet không có ảnh sau lưng -> vẽ mặt trước. "side" v1 = mặt trước.
        Slot có `default` không nằm trong `images` (vd FX "off") -> ẩn khi không bật.
        """
        if part_m is None:
            _, part_m = self.solve(pose)
        v = view or slots.get("view") or "front"
        if v != "back" or not self.has_back:
            v = "front"
        for part in self.parts:
            if part.view and part.view != v:
                continue
            if part.slot:
                img = part.images.get(slots.get(part.slot, part.default)) or part.images.get(part.default)
            else:
                img = part.images.get("default")
            if img is None:
                continue
            self.draw_part(canvas, base, part, img, part_m, paint)

    def draw_part(self, canvas: skia.Canvas, base: skia.Matrix, part: Part, img: skia.Image,
                  part_m: dict[str, skia.Matrix], paint: skia.Paint | None = None) -> None:
        """Vẽ 1 ảnh bộ phận theo tư thế (bộ phận uốn -> lưới tam giác biến dạng theo 2 xương)."""
        m = part_m.get(part.bone)
        if m is None:
            return
        if part.mesh is not None:
            tm = canvas.getTotalMatrix()
            px = math.sqrt(abs(tm.getScaleX() * tm.getScaleY() - tm.getSkewX() * tm.getSkewY())
                           * abs(base.getScaleX() * base.getScaleY() - base.getSkewX() * base.getSkewY()))
            mesh = part.mesh_lo if (part.mesh_lo is not None and px < LOD_PX) else part.mesh
            pts = self.deform(part, part_m, mesh)
            if pts is not None:
                tpl = part.shaders.get(img.uniqueID())
                if tpl is None:
                    tpl = skia.Paint(AntiAlias=True)
                    tpl.setShader(img.makeShader(skia.TileMode.kDecal, skia.TileMode.kDecal, SAMPLING))
                    part.shaders[img.uniqueID()] = tpl
                p = skia.Paint(tpl)
                if paint is not None:     # lấy màu / độ trong / chế độ trộn / bộ lọc của paint gọi vào
                    p.setAlphaf(paint.getAlphaf())
                    p.setBlendMode(paint.getBlendMode())
                    for get, put in ((paint.getColorFilter, p.setColorFilter), (paint.getImageFilter, p.setImageFilter),
                                     (paint.getMaskFilter, p.setMaskFilter)):
                        v = get()
                        if v is not None:
                            put(v)
                verts = skia.Vertices(skia.Vertices.kTriangles_VertexMode,
                                      list(map(skia.Point, pts[:, 0].tolist(), pts[:, 1].tolist())), mesh.tex,
                                      None, mesh.idx)
                canvas.save()
                canvas.concat(base)
                canvas.drawVertices(verts, p)
                canvas.restore()
                return
        inv = 1.0 / self.image_scale
        canvas.save()
        canvas.concat(_cat(base, m, _T(*part.offset), skia.Matrix.Scale(inv, inv)))
        canvas.drawImage(img, 0, 0, SAMPLING, paint)
        canvas.restore()

    def deform(self, part: Part, part_m: dict[str, skia.Matrix], mesh: "Mesh | None" = None) -> "np.ndarray | None":
        """Vị trí các đỉnh lưới của bộ phận có da ở tư thế hiện tại (N, 2), toạ độ canvas nhân vật."""
        me = mesh or part.mesh
        if me.kind == "lbs":
            out = np.zeros((len(me.rest), 2))
            for k, bn in enumerate(me.bones):
                m = part_m.get(bn)
                if m is None:
                    return None
                out += (me.rest @ _np(m).T) * me.W[:, k:k + 1]
            return out
        mb = part_m.get(me.base)
        if mb is None:
            return None
        v = me.rest[:, :2]
        for par, child, c, w in reversed(me.joints):   # khớp sâu nhất trước: M_gốc · L_1(w1) · L_2(w2) · v
            mp, mc = part_m.get(par), part_m.get(child)
            if mp is None or mc is None:
                return None
            v = _blend_local(_np3(mp), _np3(mc), c, w, v)
        mb3 = _np3(mb)
        return v @ mb3[:2, :2].T + mb3[:2, 2]


_CHECKED: set[tuple[str, int]] = set()


@lru_cache(maxsize=64)
def _load_cached(dir_str: str, _stamp: int = 0) -> Rig | None:
    d = Path(dir_str)
    f = d / "character.json"
    if not f.exists():
        log.warning("Không tìm thấy nhân vật '%s' (%s) — bỏ qua", d.name, f)
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        log.warning("character.json lỗi (%s): %s", f, e)
        return None
    bones: dict[str, Bone] = {}
    for name, b in (data.get("bones") or {}).items():
        bones[name] = Bone(name, b.get("parent"), tuple(b.get("pivot", (0, 0))))
    if "root" not in bones:
        bones["root"] = Bone("root", None, (data.get("canvas", [600, 1000])[0] / 2, data.get("height_px", 1000)))
    # thứ tự topo
    order: list[str] = []
    seen: set[str] = set()

    def visit(n: str, depth: int = 0) -> None:
        if n in seen or depth > 64:
            return
        p = bones[n].parent
        if p and p in bones:
            visit(p, depth + 1)
        elif p and p not in bones:
            bones[n].parent = "root"
            visit("root", depth + 1)
        seen.add(n)
        order.append(n)

    for n in bones:
        visit(n)

    parts: list[Part] = []
    slot_states: dict[str, list[str]] = {}
    for pd in data.get("parts", []):
        bone = pd.get("bone", "root")
        if bone not in bones:
            bone = "root"
        off = tuple(pd.get("offset", (0, 0)))
        if "images" in pd:
            imgs = {}
            for k, rel in pd["images"].items():
                im = load_image(d / rel)
                if im is not None:
                    imgs[k] = im.withDefaultMipmaps()
            if not imgs:
                continue
            slot = pd.get("slot") or pd.get("name") or bone
            if "default" in pd:   # khai báo rõ (vd FX: "off" = ẩn mặc định)
                default = str(pd["default"])
            else:
                default = {"eyes": "open", "brows": "neutral", "mouth": "X"}.get(slot) or next(iter(imgs))
                if default not in imgs:
                    default = next(iter(imgs))
            parts.append(Part(pd.get("name", slot), bone, off, imgs, slot, default, float(pd.get("z", 0)),
                              pd.get("view")))
            slot_states[slot] = list(imgs)
        elif "image" in pd:
            im = load_image(d / pd["image"])
            if im is None:
                continue
            bend = pd.get("bend")
            parts.append(Part(pd.get("name", bone), bone, off, {"default": im.withDefaultMipmaps()},
                              z=float(pd.get("z", 0)), view=pd.get("view"),
                              bend=tuple(bend) if isinstance(bend, list) and len(bend) == 2 else None))
    parts.sort(key=lambda p: p.z)  # sort ổn định: giữ thứ tự mảng khi z bằng nhau
    views = tuple(dict.fromkeys(["front"] + [p.view for p in parts if p.view]))
    scale = float(data.get("image_scale", 1.0))
    puppet = (data.get("generator") or {}).get("kind") == "puppetgen"
    for part in parts:
        build = None
        if part.bend:
            build = _build_mesh
        elif puppet and part.bone == "torso" and part.name in ("torso", "torso_back") and not part.slot:
            build = _build_waist
        elif puppet and part.bone == "hip" and part.name in ("pelvis", "pelvis_back") and not part.slot:
            build = _build_skirt
        if build is not None:
            part.mesh = build(bones, part, scale)
            part.mesh_lo = build(bones, part, scale, LOD_STEP) if part.mesh is not None else None
        if part.bend and part.mesh is None:
            part.bend = None
    return Rig(id=data.get("id", d.name), bones=bones, order=order, parts=parts,
               expressions=data.get("expressions") or {}, image_scale=scale,
               height=float(data.get("height_px", 1000)), head_box=tuple(data["head_box"]) if data.get("head_box") else None,
               hand_prop_anchor=data.get("hand_prop_anchor"), slot_states=slot_states, views=views)


def _np(m: skia.Matrix) -> np.ndarray:
    return np.array([[m.getScaleX(), m.getSkewX(), m.getTranslateX()],
                     [m.getSkewY(), m.getScaleY(), m.getTranslateY()]], dtype=np.float64)


def _np3(m: skia.Matrix) -> np.ndarray:
    return np.array([[m.getScaleX(), m.getSkewX(), m.getTranslateX()],
                     [m.getSkewY(), m.getScaleY(), m.getTranslateY()], [0.0, 0.0, 1.0]], dtype=np.float64)


def _blend_local(mp: np.ndarray, mc: np.ndarray, c: tuple[float, float], w: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Biến đổi cục bộ của xương con so với xương cha (L = Mp⁻¹·Mc, ở toạ độ nghỉ) tách thành xoay φ + co giãn
    (sx, sy) quanh tâm khớp c + dời δ; mỗi đỉnh nhận phần w của nó: xoay w·φ, co giãn 1 + w·(s - 1), dời w·δ."""
    L = np.linalg.solve(mp, mc)
    A = L[:2, :2]
    phi = math.atan2(A[1, 0], A[0, 0])
    co, si = math.cos(phi), math.sin(phi)
    sx = math.hypot(A[0, 0], A[1, 0])
    sy = -A[0, 1] * si + A[1, 1] * co
    cx, cy = c
    dx = A[0, 0] * cx + A[0, 1] * cy + L[0, 2] - cx
    dy = A[1, 0] * cx + A[1, 1] * cy + L[1, 2] - cy
    ang = w * phi
    cw, sw = np.cos(ang), np.sin(ang)
    px = (v[:, 0] - cx) * (1 + w * (sx - 1))
    py = (v[:, 1] - cy) * (1 + w * (sy - 1))
    return np.stack([cx + w * dx + cw * px - sw * py, cy + w * dy + sw * px + cw * py], axis=1)


def _smooth(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


LOD_STEP = 3.0       # lưới thưa: ô lớn gấp 3
LOD_PX = 0.35        # dưới 0,35 điểm ảnh / đơn vị puppet (người cao < ~350 px) thì dùng lưới thưa
MESH_STEP = 4.0       # cạnh ô lưới dọc chi (đơn vị puppet) — dày để mép ngoài khuỷu gập mạnh vẫn tròn
ELBOW_BAND = 0.24     # nửa bề rộng vùng uốn ở khuỷu, theo tỉ lệ đoạn chi ngắn hơn
SHOULDER_BAND = 0.3   # nửa bề rộng vùng uốn ở vai, theo tỉ lệ bắp tay
SHOULDER_FLOOR = 0.35 # phần xoay theo cánh tay của chỏm vai (0 = dính chặt vào thân, 1 = xoay cứng như cũ)
WAIST_BAND = 0.14     # nửa bề rộng vùng uốn ở eo, theo tỉ lệ thân (eo -> cổ)
SKIRT_FOLLOW = 0.85   # vạt áo ở gấu theo chân bao nhiêu (phần còn lại theo hông: vải không dính vào chân)


def _grid(part: Part, scale: float, step: float) -> tuple[np.ndarray, list, list[int]] | None:
    img = part.images.get("default") or part.images.get(part.default) or next(iter(part.images.values()), None)
    if img is None:
        return None
    iw, ih = img.width(), img.height()
    wu, hu = iw / scale, ih / scale
    nx = max(2, math.ceil(wu / (step * 1.6)))
    ny = max(2, math.ceil(hu / step))
    ox, oy = part.offset
    rest, tex = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            u, v = i / nx, j / ny
            rest.append((ox + u * wu, oy + v * hu, 1.0))
            tex.append(skia.Point(u * iw, v * ih))
    idx: list[int] = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            b, c, d = a + 1, a + nx + 1, a + nx + 2
            idx += [a, b, c, b, d, c]
    return np.array(rest, dtype=np.float64), tex, idx


def _build_mesh(bones: dict[str, Bone], part: Part, scale: float, k: float = 1.0) -> "Mesh | None":
    """Cánh tay liền: vai (thân -> bắp tay) + khuỷu (bắp tay -> cẳng tay). Trọng số mỗi khớp = smoothstep theo
    khoảng cách có dấu tới khớp, đo dọc chi (vai) / dọc phân giác hai đoạn chi (khuỷu)."""
    up, low = part.bend
    if up not in bones or low not in bones:
        return None
    g = _grid(part, scale, MESH_STEP * k)
    if g is None:
        return None
    rest, tex, idx = g
    S, E = bones[up].pivot, bones[low].pivot
    child = next((b for b in bones.values() if b.parent == low), None)
    Wp = child.pivot if child else (2 * E[0] - S[0], 2 * E[1] - S[1])
    L1, L2 = math.dist(S, E), math.dist(E, Wp)
    if L1 < 1 or L2 < 1:
        return None
    d1 = np.array([(E[0] - S[0]) / L1, (E[1] - S[1]) / L1])
    d2 = np.array([(Wp[0] - E[0]) / L2, (Wp[1] - E[1]) / L2])
    n = d1 + d2
    n /= np.linalg.norm(n) or 1.0
    xy = rest[:, :2]
    be = ELBOW_BAND * min(L1, L2)
    wb = _smooth(((xy - E) @ n + be) / (2 * be))
    joints = [(up, low, (float(E[0]), float(E[1])), wb)]
    base = up
    par = bones[up].parent
    if par and par in bones:
        bs = SHOULDER_BAND * L1
        wa = SHOULDER_FLOOR + (1 - SHOULDER_FLOOR) * _smooth(((xy - S) @ d1 + bs) / (2 * bs))
        joints.insert(0, (par, up, (float(S[0]), float(S[1])), wa))
        base = par
    return Mesh(rest, tex, idx, "chain", base, joints)


def _build_waist(bones: dict[str, Bone], part: Part, scale: float, k: float = 1.0) -> "Mesh | None":
    """Thân áo: phần dưới eo theo hông, phần trên theo thân, uốn mềm ở eo (cúi chào không gãy gập ở thắt lưng)."""
    if "torso" not in bones or "hip" not in bones:
        return None
    g = _grid(part, scale, MESH_STEP * 2.5 * k)
    if g is None:
        return None
    rest, tex, idx = g
    c = bones["torso"].pivot
    top = bones["neck"].pivot if "neck" in bones else (c[0], c[1] - 200)
    band = max(6.0, WAIST_BAND * abs(c[1] - top[1]))
    w = _smooth((c[1] - rest[:, 1] + band) / (2 * band))
    return Mesh(rest, tex, idx, "chain", "hip", [("hip", "torso", (float(c[0]), float(c[1])), w)])


def _build_skirt(bones: dict[str, Bone], part: Part, scale: float, k: float = 1.0) -> "Mesh | None":
    """Vạt áo / váy / quần trên hông: từ eo xuống gấu, vải theo hai chân dần dần (đùi rồi cẳng), bên trái theo
    chân trái, bên phải theo chân phải, giữa trộn đều -> đi thì vạt áo đung đưa theo bước, quỳ / ngồi thì phủ đùi."""
    need = ("hip", "leg_l_up", "leg_l_low", "leg_r_up", "leg_r_low")
    if any(b not in bones for b in need):
        return None
    g = _grid(part, scale, MESH_STEP * 2.5 * k)
    if g is None:
        return None
    rest, tex, idx = g
    hip = bones["hip"].pivot
    hl, hr = bones["leg_l_up"].pivot, bones["leg_r_up"].pivot
    kl, kr = bones["leg_l_low"].pivot, bones["leg_r_low"].pivot
    hy, ky = (hl[1] + hr[1]) / 2, (kl[1] + kr[1]) / 2
    thigh = max(10.0, ky - hy)
    x, y = rest[:, 0], rest[:, 1]
    k = SKIRT_FOLLOW * _smooth((y - hy) / (1.6 * thigh)) ** 0.8          # càng xuống càng theo chân
    gap = max(8.0, abs(hr[0] - hl[0]))
    lo, hi = sorted((hl[0], hr[0]))
    sr = _smooth((x - lo + gap * 0.25) / (hi - lo + gap * 0.5))           # 0 = phía chân có x nhỏ, 1 = x lớn
    if hl[0] > hr[0]:
        sr = 1 - sr
    q = _smooth((y - ky + 0.25 * thigh) / (0.5 * thigh))                 # qua đầu gối: theo cẳng chân
    W = np.stack([1 - k, k * (1 - sr) * (1 - q), k * (1 - sr) * q, k * sr * (1 - q), k * sr * q], axis=1)
    _ = hip
    return Mesh(rest, tex, idx, "lbs", bones=need, W=W)
