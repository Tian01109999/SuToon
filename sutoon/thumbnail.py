"""Tab Thumbnail: ảnh bìa YouTube 1280×720 ghép từ bối cảnh + nhân vật của phim + chữ (font tiếng Việt).

Máy chủ chỉ vẽ từng LỚP riêng (ảnh nền cả bối cảnh; từng nhân vật nền trong suốt, cắt sát) và lưu cache trong
`projects/<tên>/thumbnail/layers`. Giao diện tự ghép trên canvas (kéo thả, phóng to, viền, chữ, màu...) rồi gửi ảnh
JPEG đã ghép về để lưu `projects/<tên>/thumbnail.jpg` kèm trạng thái (`thumbnail/state.json`) để mở lại chỉnh tiếp.

Nhân vật vẽ bằng chính ShotRenderer (shot ảo 1 người) nên đúng như trong phim: động tác, biểu cảm, đồ cầm tay,
thú cưỡi, nằm, người chết đen trắng. Chạy trên backend CPU (`cpu_only`) như khung đặt vị trí.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from .paths import ASSETS, CHARACTERS, LOCATIONS
from .schema import CharacterInShot, Shot, Storyboard

VERSION = 1
W, H = 1280, 720
CHAR_PX = 1100              # chiều cao (px) ảnh lớp của 1 người lớn đứng; giao diện quy đổi tỉ lệ theo số này
BG_MAX_W = 2560
MAX_UPLOAD = 8 * 1024 * 1024
FONTS_DIR = ASSETS / "thumb_fonts"

_LOCK = threading.Lock()


# ======================================================================= gợi ý
def suggest(sb: Storyboard) -> dict[str, Any]:
    """Bối cảnh dùng nhiều + kịch tính nhất, nhân vật xếp theo số câu thoại / số shot, kèm động tác, biểu cảm,
    thú cưỡi, đồ cầm tay hay dùng nhất của từng người."""
    lines: Counter[str] = Counter()
    shots: Counter[str] = Counter()
    n_loc: Counter[str] = Counter()
    drama: Counter[str] = Counter()
    acts: dict[str, Counter[str]] = {}
    exprs: dict[str, Counter[str]] = {}
    mounts_: dict[str, Counter[str]] = {}
    props: dict[str, Counter[str]] = {}
    hot = {"angry", "shocked", "scared", "evil", "surprised", "crying"}
    for s in sb.shots:
        for ln in s.lines:
            if ln.speaker and ln.speaker != "narrator":
                lines[ln.speaker] += 1
        ldef = sb.location(s.location)
        if ldef is not None and ldef.asset_id:
            n_loc[s.location] += 1
            drama[s.location] += (1.0 * bool({c.action for c in s.characters} & {"dead", "lie_wounded"})
                                  + 0.5 * bool({c.expression for c in s.characters} & hot)
                                  + 0.5 * bool(s.effects) + 0.3 * len(s.characters) ** 0.5)
        for c in s.characters:
            shots[c.id] += 1
            acts.setdefault(c.id, Counter())[c.action or "idle"] += 1
            exprs.setdefault(c.id, Counter())[c.expression] += 1
            if c.mount:
                mounts_.setdefault(c.id, Counter())[c.mount] += 1
            if c.prop:
                props.setdefault(c.id, Counter())[c.prop] += 1
    rank = sorted((d for d in sb.characters if d.asset_id),
                  key=lambda d: (-(lines[d.id] * 2 + shots[d.id]), d.name))
    chars = []
    for i, d in enumerate(rank):
        ex = exprs.get(d.id, Counter())
        strong = [e for e in ex if e in hot]
        expr = max(strong, key=lambda e: (ex[e], e)) if strong else (ex.most_common(1)[0][0] if ex else "neutral")
        ac = acts.get(d.id, Counter())
        good = [a for a in ac if a not in ("idle", "talk", "walk", "walk_in", "walk_out", "sit", "listen", "nod",
                                          "shake_head", "blink", "look_around", "sit_talk")]
        action = max(good, key=lambda a: (ac[a], a)) if good else "idle"
        mt = mounts_.get(d.id)
        pr = props.get(d.id)
        chars.append({"id": d.id, "asset": d.asset_id, "name": d.name, "role": d.role, "lines": lines[d.id], "shots": shots[d.id],
                      "action": action, "expression": expr,
                      "mount": mt.most_common(1)[0][0] if mt else None,
                      "prop": pr.most_common(1)[0][0] if pr else None, "on": i < 2})
    score = {lid: 2.0 * n ** 0.5 + drama[lid] for lid, n in n_loc.items()}
    locs = [{"id": loc.id, "asset": loc.asset_id, "name": loc.name, "time_of_day": loc.time_of_day,
             "score": round(score.get(loc.id, 0.0), 1)}
            for loc in sb.locations if loc.asset_id]
    locs.sort(key=lambda x: -x["score"])
    return {"title": sb.title, "location": locs[0]["id"] if locs else None, "locations": locs, "characters": chars}


def fonts() -> dict[str, Any]:
    try:
        cat = json.loads((FONTS_DIR / "catalog.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"groups": {}, "fonts": []}
    cat["fonts"] = [{**f, "url": f"/assets/thumb_fonts/{f['file']}"} for f in cat.get("fonts", [])
                    if (FONTS_DIR / f["file"]).exists()]
    return cat


# ======================================================================= vẽ lớp
def folder(project_dir: Path) -> Path:
    return Path(project_dir) / "thumbnail"


def _key(*parts: Any) -> str:
    return hashlib.sha1("|".join(str(p) for p in (VERSION, *parts)).encode("utf-8")).hexdigest()[:16]


def _stamp(d: Path) -> int:
    try:
        return max([d.stat().st_mtime_ns] + [f.stat().st_mtime_ns for f in d.iterdir() if f.is_file()])
    except OSError:
        return 0


def _size(p: Path) -> tuple[int, int] | None:
    if not p.exists():
        return None
    try:
        from PIL import Image
        with Image.open(p) as im:
            return im.size
    except OSError:
        return None


def _render_character(sb: Storyboard, project_dir: Path, cid: str, action: str, expression: str,
                      mount: str | None, prop: str | None, out: Path,
                      prop_out: Path | None = None) -> tuple[int, int]:
    """Một nhân vật trên nền trong suốt (không bóng đổ), cắt sát theo kênh alpha, cao ~CHAR_PX px khi đứng.
    `prop_out`: tách đồ cầm tay thành lớp riêng (ảnh PNG + tệp .json ghi vị trí tâm so với tâm lớp nhân vật),
    lớp nhân vật khi đó không có đồ cầm."""
    import numpy as np
    import skia
    from PIL import Image

    from .render import compositor as comp
    from .render import handheld
    from .render.backend import cpu_only
    from .render.compositor import ShotRenderer
    from .render.post import graded_paint
    loc = next((x.id for x in sb.locations if x.asset_id), None) or (sb.locations[0].id if sb.locations else "")
    cis = CharacterInShot(id=cid, action=action or "idle", expression=expression or "neutral",
                          mount=mount or None, prop=prop or None, pos=[0.5, 0.9, 1.0, 1.0])
    shot = Shot(id=f"thumb_{cid}", location=loc, framing="wide", characters=[cis], duration=4.0)
    with cpu_only():
        r = ShotRenderer(shot, sb, project_dir, width=64, height=36, validate_assets=False, crowd_enabled=False)
        a = next((x for x in r.actors if x.cis.id == cid), None)
        if a is None:
            raise ValueError("Không dựng được nhân vật này (thiếu ảnh nhân vật?)")
        a.faceless = False
        r.char_paint = graded_paint("day", for_character=True)      # màu chuẩn ban ngày, không theo bối cảnh
        r._lifeless_paint = None
        r.shadow_paint = skia.Paint(AntiAlias=True, Color=skia.ColorTRANSPARENT)
        r.badges = {}
        t = min(r.duration * 0.55, 2.4)
        hw = a.rig.height * a.k                                   # chiều cao người (px nền)
        s = CHAR_PX / max(1.0, hw)
        x0, y0 = a.slot.x - 2.2 * hw, a.slot.y - 2.3 * hw        # đủ chỗ cho voi / ngựa, người nằm, giơ vũ khí
        w, h = int(4.4 * hw * s), int(2.6 * hw * s)
        surf = skia.Surface(w, h)
        c = surf.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        cam = skia.Matrix.Scale(s, s)
        cam.preTranslate(-x0, -y0)
        psurf = skia.Surface(w, h) if prop_out is not None else None
        orig = comp._draw_hold
        if psurf is not None:
            psurf.getCanvas().clear(skia.ColorTRANSPARENT)

            def _held(_c, rig, base, pose, kind, size=1.0, rot=0.0):   # đồ cầm vẽ sang lớp riêng
                handheld.draw_held(psurf.getCanvas(), rig, base, pose, kind, size=size, rot=rot)
            comp._draw_hold = _held
        try:
            r._draw_actor(c, a, t, cam)
        finally:
            comp._draw_hold = orig
        arr = surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType,
                                               alphaType=skia.kUnpremul_AlphaType)
        parr = psurf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType,
                                                 alphaType=skia.kUnpremul_AlphaType) if psurf is not None else None
    box = _crop(arr)
    if box is None:
        raise ValueError("Ảnh nhân vật trống")
    l, tp, rt, bt = box
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.ascontiguousarray(arr[tp:bt, l:rt]), "RGBA").save(out, optimize=False)
    if prop_out is not None:
        pb = _crop(parr)
        info = None
        if pb is not None:
            pl, pt, pr, pbm = pb
            Image.fromarray(np.ascontiguousarray(parr[pt:pbm, pl:pr]), "RGBA").save(prop_out, optimize=False)
            info = {"w": int(pr - pl), "h": int(pbm - pt),
                    "dx": round((pl + pr) / 2 - (l + rt) / 2, 1), "dy": round((pt + pbm) / 2 - (tp + bt) / 2, 1)}
        prop_out.with_suffix(".json").write_text(json.dumps(info), encoding="utf-8")
    return int(rt - l), int(bt - tp)


def _crop(arr, pad: int = 6):
    """Khung (trái, trên, phải, dưới) bao phần có hình (alpha > 6) + lề `pad`; None nếu trống."""
    import numpy as np
    ys, xs = np.nonzero(arr[..., 3] > 6)
    if not len(xs):
        return None
    h, w = arr.shape[:2]
    return (int(max(0, xs.min() - pad)), int(max(0, ys.min() - pad)),
            int(min(w, xs.max() + 1 + pad)), int(min(h, ys.max() + 1 + pad)))


def _render_background(asset_id: str, time_of_day: str | None, out: Path) -> tuple[int, int]:
    """Cả bối cảnh (nền + tiền cảnh), chỉnh màu như trong phim, tối đa 2560 px ngang. JPEG."""
    import numpy as np
    import skia
    from PIL import Image

    from .render.backend import cpu_only
    from .render.location import load_location
    from .render.post import graded_paint
    from .render.skutil import SAMPLING
    with cpu_only():
        loc = load_location(asset_id, None, time_of_day)
        bw, bh = loc.size
        sc = min(1.0, BG_MAX_W / bw)
        w, h = max(1, round(bw * sc)), max(1, round(bh * sc))
        surf = skia.Surface(w, h)
        c = surf.getCanvas()
        c.clear(skia.ColorBLACK)
        p = graded_paint(loc.time_of_day if not loc.is_insert else "neutral")
        for im, _par in loc.layers + loc.near:
            im = im.makeRasterImage() if im.isTextureBacked() else im
            c.drawImageRect(im, skia.Rect.MakeWH(bw, bh), skia.Rect.MakeWH(w, h), SAMPLING, p,
                            skia.Canvas.kFast_SrcRectConstraint)
        arr = surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType,
                                               alphaType=skia.kUnpremul_AlphaType)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.ascontiguousarray(arr[..., :3]), "RGB").save(out, "JPEG", quality=92)
    return w, h


def background(sb: Storyboard, project_dir: Path, location: str | None = None,
               asset: str | None = None) -> dict[str, Any]:
    """Ảnh nền: bối cảnh của phim (`location`, giữ thời điểm ngày/đêm như trong phim) hoặc bất kỳ bối cảnh nào
    trong kho (`asset`, như hộp chọn bối cảnh của shot)."""
    ldef = sb.location(location) if location else None
    if asset:
        if not asset.replace("_", "").replace("-", "").isalnum() or not (Path(LOCATIONS) / asset).is_dir():
            raise ValueError("Không có bối cảnh này trong kho.")
        if ldef is None or ldef.asset_id != asset:     # bối cảnh trong kho đang dùng trong phim: lấy thời điểm của phim
            ldef = next((x for x in sb.locations if x.asset_id == asset), None)
        tod = ldef.time_of_day if ldef else None
        name = ldef.name if ldef else asset
    else:
        if ldef is None or not ldef.asset_id:
            raise ValueError("Bối cảnh chưa có trong phim hoặc chưa gán ảnh.")
        asset, tod, name = ldef.asset_id, ldef.time_of_day, ldef.name
    d = folder(project_dir) / "layers"
    with _LOCK:
        key = _key("bg", asset, tod, _stamp(Path(LOCATIONS) / asset))
        f = d / f"bg_{key}.jpg"
        size = _size(f) or _render_background(asset, tod, f)
    return {"file": f.name, "w": size[0], "h": size[1], "location": ldef.id if ldef else None, "asset": asset,
            "name": name}


def character(sb: Storyboard, project_dir: Path, sel: dict[str, Any]) -> dict[str, Any]:
    """Nhân vật của phim (`id`) hoặc bất kỳ nhân vật nào trong kho (`asset`, như hộp chọn nhân vật của shot)."""
    d = sb.character(str(sel.get("id") or "")) if sel.get("id") else None
    asset = str(sel.get("asset") or "") or None
    if asset and (d is None or d.asset_id != asset):
        d = next((x for x in sb.characters if x.asset_id == asset), None)   # nhân vật trong phim dùng ảnh này
        if d is None:
            if not asset.replace("_", "").replace("-", "").isalnum() or not (Path(CHARACTERS) / asset).is_dir():
                raise ValueError("Không có nhân vật này trong kho.")
            from .schema import CharacterDef
            d = CharacterDef(id="kho_" + _safe(asset), name=str(sel.get("name") or asset)[:80], asset_id=asset)
            sb = sb.model_copy(update={"characters": [*sb.characters, d]})
    if d is None or not d.asset_id:
        raise ValueError("Nhân vật chưa có trong phim hoặc chưa gán ảnh.")
    action = str(sel.get("action") or "idle")
    expr = str(sel.get("expression") or "neutral")
    mount = str(sel.get("mount") or "") or None
    prop = str(sel.get("prop") or "") or None
    from .render.actions import load_action
    try:
        lying = bool(load_action(action).lie)
    except Exception:  # noqa: BLE001
        action, lying = "idle", False
    split = bool(sel.get("split")) and bool(prop)
    folder_ = folder(project_dir) / "layers"
    with _LOCK:
        key = _key("char", d.asset_id, action, expr, mount, prop, split, _stamp(Path(CHARACTERS) / d.asset_id),
                   _stamp(ASSETS / "actions"), _stamp(ASSETS / "props") if split else 0)
        f = folder_ / f"char_{_safe(d.id)}_{key}.png"
        pf = folder_ / f"prop_{_safe(d.id)}_{key}.png" if split else None
        size = _size(f) if pf is None or pf.with_suffix(".json").exists() else None
        size = size or _render_character(sb, project_dir, d.id, action, expr, mount, prop, f, pf)
    out = {"id": d.id, "asset": d.asset_id, "name": d.name, "file": f.name, "w": size[0], "h": size[1],
           "action": action, "expression": expr, "mount": mount, "prop": prop, "lying": lying, "ref": CHAR_PX}
    if pf is not None:
        try:
            info = json.loads(pf.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info = None
        out["prop_layer"] = {**info, "file": pf.name, "prop": prop} if info and pf.exists() else None
    return out


def prop(sb: Storyboard, project_dir: Path, name: str) -> dict[str, Any]:
    """Một đạo cụ cầm tay đứng riêng (lớp PNG), vẽ đúng cỡ như khi nhân vật chính của phim cầm."""
    from .render import handheld
    kind = handheld.resolve(name)
    if not kind:
        raise ValueError("Không có đạo cụ này.")
    who = next((c for c in suggest(sb)["characters"]), None)
    if who is None:
        raise ValueError("Phim chưa có nhân vật nào để làm mẫu cỡ đạo cụ.")
    r = character(sb, project_dir, {"id": who["id"], "action": "idle", "expression": "neutral", "prop": kind,
                                    "split": True})
    if not r.get("prop_layer"):
        raise ValueError("Không vẽ được đạo cụ này.")
    return {**r["prop_layer"], "ref": CHAR_PX}


def _safe(s: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in s)[:40]


def layer_file(project_dir: Path, name: str) -> Path | None:
    if not name or "/" in name or "\\" in name or ".." in name:
        return None
    for sub in ("layers", "uploads"):
        f = folder(project_dir) / sub / name
        if f.is_file():
            return f
    return None


def _decode(data_url: str) -> bytes:
    head, _, b64 = str(data_url or "").partition(",")
    if head not in ("data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64") or not b64:
        raise ValueError("Ảnh không hợp lệ (chỉ nhận JPG, PNG, WEBP).")
    if len(b64) > MAX_UPLOAD * 4 // 3:
        raise ValueError("Ảnh quá lớn (tối đa 8 MB).")
    return base64.b64decode(b64, validate=True)


def upload(project_dir: Path, data_url: str) -> dict[str, Any]:
    """Ảnh người dùng tự thêm (logo, chân dung, hoạ tiết...) -> PNG trong thumbnail/uploads (tối đa 2560 px)."""
    from PIL import Image
    raw = _decode(data_url)
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        im = im.convert("RGBA")
    im.thumbnail((2560, 2560))
    f = folder(project_dir) / "uploads" / f"up_{hashlib.sha1(raw).hexdigest()[:16]}.png"
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        im.save(f)
    return {"file": f.name, "w": im.width, "h": im.height}


# ======================================================================= lưu
def output_file(project_dir: Path) -> Path:
    return Path(project_dir) / "thumbnail.jpg"


def load_state(project_dir: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((folder(project_dir) / "state.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save(project_dir: Path, image_data_url: str, state: dict[str, Any] | None) -> Path:
    """Ảnh đã ghép (JPEG/PNG data URL, đúng 1280×720) -> thumbnail.jpg dưới 2 MB (giới hạn của YouTube)."""
    from PIL import Image
    raw = _decode(image_data_url)
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        if im.size != (W, H):
            raise ValueError(f"Ảnh thumbnail phải đúng {W}×{H}.")
        rgb = im.convert("RGB")
    out = output_file(project_dir)
    tmp = out.with_suffix(".tmp.jpg")
    q = 93
    while True:
        rgb.save(tmp, "JPEG", quality=q, optimize=True)
        if tmp.stat().st_size <= 2 * 1024 * 1024 - 4096 or q <= 60:
            break
        q -= 8
    tmp.replace(out)
    if isinstance(state, dict):
        save_state(project_dir, state)
    return out


def save_state(project_dir: Path, state: dict[str, Any]) -> None:
    f = folder(project_dir) / "state.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
