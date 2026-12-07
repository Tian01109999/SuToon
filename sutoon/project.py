"""Dự án: projects/<tên>/ {project.json, script.txt, storyboard.json, shots/<id>.mp4|.png|.json, final.mp4, job.json}.

Thay tài nguyên của 1 shot:
- bối cảnh: shot trỏ tới LocationDef riêng `<shot>_loc` (asset mới) — các shot khác không đổi;
- nhân vật: chỉ shot này -> tạo bản sao CharacterDef `<cid>@<shot>` mang asset mới (đổi id trong shot, lời thoại, focus);
  mọi shot -> đổi asset_id của CharacterDef gốc (đánh dấu asset_manual, giữ khi tách lại kịch bản);
- ảnh chèn: shot.location = insert:<id>.
Shot nào có dữ liệu/asset khác bản đã dựng sẽ ở trạng thái "cần dựng lại".
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

from . import asset_library as lib
from .config import get
from .paths import ACTIONS, CHARACTERS, INSERTS, LOCATIONS, PROJECTS
from .schema import CharacterDef, LocationDef, Storyboard

RENDER_VERSION = "sutoon-1"
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _render_params() -> dict:
    from . import settings
    st = settings.tts()
    tts = {k: st.get(k) for k in ("enabled", "narrator", "male", "female", "rate", "lipsync")} if st.get("enabled") else False
    return {"w": int(get("render.width", 1280)), "h": int(get("render.height", 720)), "fps": int(get("render.fps", 24)),
            "wm": str(get("render.watermark", "") or ""), "tts": tts}


def pdir(name: str) -> Path:
    name = (name or "").strip()
    if not name or _BAD.search(name) or name in (".", ".."):
        raise ValueError("Tên dự án không hợp lệ")
    return PROJECTS / name


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def list_projects() -> list[dict]:
    PROJECTS.mkdir(parents=True, exist_ok=True)
    out = []
    for d in sorted(PROJECTS.iterdir(), key=lambda p: -p.stat().st_mtime):
        if d.is_dir() and (d / "project.json").exists():
            out.append({"name": d.name, "title": _read(d / "project.json").get("title", d.name)})
    return out


def _read(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _job_state(name: str) -> str:
    return str(_read(pdir(name) / "job.json").get("state") or "")


def create(name: str, script: str = "") -> Path:
    d = pdir(name)
    if d.exists():
        raise ValueError(f"Dự án '{name}' đã có")
    (d / "shots").mkdir(parents=True)
    _write_json(d / "project.json", {"title": name, "created": time.strftime("%Y-%m-%d %H:%M"), "language": "vi"})
    (d / "script.txt").write_text(script, encoding="utf-8")
    if script.strip():
        save_script(name, script)
    return d


def load_sb(name: str) -> Storyboard | None:
    f = pdir(name) / "storyboard.json"
    if not f.exists():
        return None
    return Storyboard.model_validate_json(f.read_text(encoding="utf-8"))


def save_sb(name: str, sb: Storyboard) -> None:
    _write_json(pdir(name) / "storyboard.json", sb.model_dump(mode="json"))


def _keep_from(old: Storyboard | None) -> tuple[dict, dict]:
    """Lựa chọn của người dùng cần giữ khi tách lại: asset tự chọn + giọng (theo tên nhân vật)."""
    if not old:
        return {}, {}
    bases = [c for c in old.characters if "@" not in c.id]
    assets = {c.name.lower(): c.asset_id for c in bases if c.asset_manual and c.asset_id}
    voices = {c.name.lower(): c.voice for c in bases if c.voice}
    return assets, voices


def finish_storyboard(name: str, sb: Storyboard, old: Storyboard | None) -> Storyboard:
    """Sau khi tách (offline hoặc GPT): phân giọng, lưu, cập nhật tiêu đề dự án."""
    from . import settings
    from .audio.cast import auto_cast
    from . import nametags
    auto_cast(sb, settings.tts(), _keep_from(old)[1])
    nametags.refresh(sb)
    save_sb(name, sb)
    d = pdir(name)
    meta = _read(d / "project.json")
    meta["title"] = sb.title
    _write_json(d / "project.json", meta)
    return sb


def save_script(name: str, text: str) -> tuple[Storyboard, list[str]]:
    from .script import parse
    d = pdir(name)
    (d / "script.txt").write_text(text, encoding="utf-8")
    old = load_sb(name)
    sb, warns = parse(text, _keep_from(old)[0])
    finish_storyboard(name, sb, old)
    return sb, warns


def set_character(name: str, cid: str, changes: dict) -> Storyboard:
    """Đổi giọng (và/hoặc mô tả) của một vai — áp dụng cho mọi shot của vai đó."""
    from .audio import voices
    sb = load_sb(name)
    if sb is None:
        raise ValueError("Dự án chưa có storyboard")
    cd = sb.character(cid)
    if cd is None:
        raise ValueError(f"Không có nhân vật {cid}")
    if "voice" in changes:
        v = changes["voice"] or None
        if v and voices.get(v) is None:
            raise ValueError("Không có giọng này")
        for c in sb.characters:
            if c.id == cid or (c.id.startswith(cid + "@") and c.gender == cd.gender):
                c.voice = v
    save_sb(name, sb)
    return sb


# ------------------------------------------------------------------ trạng thái dựng
def _mtime_tree(p: Path) -> float:
    best = 0.0
    if p.is_file():
        return round(p.stat().st_mtime, 3)
    for root, _d, files in os.walk(p):
        for f in files:
            try:
                best = max(best, os.stat(os.path.join(root, f)).st_mtime)
            except OSError:
                pass
    return round(best, 3)


def shot_hash(sb: Storyboard, sid: str) -> str:
    idx = next(i for i, s in enumerate(sb.shots) if s.id == sid)
    sh = sb.shots[idx]
    cids = {c.id for c in sh.characters}
    chars = [c.model_dump(mode="json", exclude={"asset_manual"}) for c in sb.characters if c.id in cids]
    assets = {}
    for c in sb.characters:
        if c.id in cids:
            assets[c.id] = _mtime_tree(CHARACTERS / (c.asset_id or c.id))
    loc = None
    if sh.location.startswith("insert:"):
        assets["ins"] = _mtime_tree(INSERTS / f"{sh.location[7:]}.png")
    else:
        ld = sb.location(sh.location)
        loc = ld.model_dump(mode="json") if ld else None
        assets["loc"] = _mtime_tree(LOCATIONS / ((ld.asset_id or sh.location) if ld else sh.location))
    for c in sh.characters:
        assets["act:" + c.action] = _mtime_tree(ACTIONS / f"{c.action}.json")
    nxt = sb.shots[idx + 1].transition if idx + 1 < len(sb.shots) else "cut"
    payload = {"v": RENDER_VERSION, "shot": sh.model_dump(mode="json"), "chars": chars, "loc": loc, "assets": assets,
               "title": sb.title, "next": nxt, "p": _render_params()}
    return hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def shot_state(name: str, sb: Storyboard, sid: str) -> str:
    sd = pdir(name) / "shots"
    if not (sd / f"{sid}.mp4").exists():
        return "new"
    return "ok" if _read(sd / f"{sid}.json").get("hash") == shot_hash(sb, sid) else "stale"


def summary(name: str) -> dict:
    d = pdir(name)
    sb = load_sb(name)
    script = (d / "script.txt").read_text(encoding="utf-8") if (d / "script.txt").exists() else ""
    shots = []
    if sb:
        cat = lib.catalog()
        clab = {c["id"]: c for c in cat["characters"]}
        llab = {l["id"]: l for l in cat["locations"]}
        ilab = {i["id"]: i for i in cat["inserts"]}
        for sh in sb.shots:
            st = shot_state(name, sb, sh.id)
            meta = _read(d / "shots" / f"{sh.id}.json")
            if sh.location.startswith("insert:"):
                iid = sh.location[7:]
                loc = {"kind": "insert", "asset": iid, "label": ilab.get(iid, {}).get("label", iid),
                       "thumb": ilab.get(iid, {}).get("thumb")}
            else:
                ld = sb.location(sh.location)
                aid = ld.asset_id if ld else sh.location
                loc = {"kind": "location", "asset": aid, "name": ld.name if ld else "", "label": llab.get(aid, {}).get("label", aid),
                       "thumb": llab.get(aid, {}).get("thumb"), "slots": llab.get(aid, {}).get("slots", [])}
            chars = []
            for ci in sh.characters:
                cd = sb.character(ci.id)
                aid = cd.asset_id if cd else ci.id
                chars.append({"id": ci.id, "name": cd.name if cd else ci.id, "asset": aid,
                              "label": clab.get(aid, {}).get("label", aid), "thumb": clab.get(aid, {}).get("thumb"),
                              "action": ci.action, "expression": ci.expression, "slot": ci.slot, "facing": ci.facing,
                              "prop": ci.prop, "per_shot": "@" in ci.id})
            text = " ".join(l.text for l in sh.lines)
            speaker = next((l.speaker for l in sh.lines), None)
            sp = sb.character(speaker) if speaker else None
            v = meta.get("hash", "")
            shots.append({"id": sh.id, "state": st, "framing": sh.framing, "camera": sh.camera, "text": text,
                          "speaker": sp.name if sp else ("Người kể" if text else ""), "location": loc, "characters": chars,
                          "overlays": [o.kind for o in sh.overlays],
                          "video": f"/files/{name}/shots/{sh.id}.mp4?v={v}" if st != "new" else None,
                          "thumb": f"/files/{name}/shots/{sh.id}.png?v={v}" if st != "new" else None})
    final = d / "final.mp4"
    return {"name": name, "title": sb.title if sb else name, "script": script, "shots": shots,
            "characters": [c.model_dump(mode="json") for c in (sb.characters if sb else []) if "@" not in c.id],
            "final": f"/files/{name}/final.mp4?v={int(final.stat().st_mtime)}" if final.exists() else None,
            "job": _read(d / "job.json")}


# ------------------------------------------------------------------ thay tài nguyên
def replace(name: str, sid: str, kind: str, asset: str, target: str | None = None, scope: str = "shot") -> Storyboard:
    sb = load_sb(name)
    if sb is None:
        raise ValueError("Dự án chưa có storyboard")
    sh = next((s for s in sb.shots if s.id == sid), None)
    if sh is None:
        raise ValueError(f"Không có shot {sid}")
    if kind == "location":
        if asset not in lib.location_ids():
            raise ValueError(f"Kho không có bối cảnh '{asset}'")
        if sh.location.startswith("insert:"):
            base = next((s.location for s in reversed(sb.shots[:sb.shots.index(sh)]) if not s.location.startswith("insert:")), None)
            old = sb.location(base) if base else None
        else:
            old = sb.location(sh.location)
        meta = next(l for l in lib.catalog()["locations"] if l["id"] == asset)
        if scope == "all" and old is not None and not sh.location.startswith("insert:"):
            old.asset_id, old.time_of_day = asset, meta["time_of_day"]
        else:
            lid = f"{sid}_loc"
            sb.locations = [l for l in sb.locations if l.id != lid]
            sb.locations.append(LocationDef(id=lid, name=old.name if old else meta["label"], asset_id=asset,
                                            time_of_day=meta["time_of_day"]))
            sh.location = lid
        valid = set(meta.get("slots", [])) | {"left", "center", "right", "far_left", "far_right"}
        for ci in sh.characters:   # slot đặc thù của bối cảnh cũ (ngai vàng...) -> slot chung
            if ci.slot not in valid:
                ci.slot = "center"
                if ci.action == "sit":
                    ci.action = "idle"
    elif kind == "insert":
        if asset not in lib.insert_ids():
            raise ValueError(f"Kho không có ảnh chèn '{asset}'")
        sh.location = f"insert:{asset}"
        sh.characters = []
    elif kind == "character":
        if asset not in lib.character_ids():
            raise ValueError(f"Kho không có nhân vật '{asset}'")
        ci = next((c for c in sh.characters if c.id == target), None)
        if ci is None:
            raise ValueError(f"Shot {sid} không có nhân vật {target}")
        cd = sb.character(ci.id)
        if cd is None:
            raise ValueError("Nhân vật không có trong storyboard")
        meta = next(c for c in lib.catalog()["characters"] if c["id"] == asset)
        base_id = ci.id.split("@")[0]
        if scope == "all":
            base = sb.character(base_id)
            base.asset_id, base.asset_manual = asset, True
            if base.gender != meta["gender"]:
                base.voice = None
            base.gender = meta["gender"]
            # mọi bản sao theo shot của nhân vật này cũng theo asset mới
            for c in sb.characters:
                if c.id.startswith(base_id + "@"):
                    c.asset_id = asset
        else:
            new_id = f"{base_id}@{sid}"
            sb.characters = [c for c in sb.characters if c.id != new_id]
            clone = cd.model_copy(update={"id": new_id, "asset_id": asset, "asset_manual": True, "gender": meta["gender"],
                                          "voice": cd.voice if cd.gender == meta["gender"] else None})
            sb.characters.append(clone)
            old_id = ci.id
            ci.id = new_id
            for ln in sh.lines:
                if ln.speaker == old_id:
                    ln.speaker = new_id
            if sh.focus == old_id:
                sh.focus = new_id
    else:
        raise ValueError(f"Loại tài nguyên không hỗ trợ: {kind}")
    _gc(sb)
    from . import nametags
    nametags.refresh(sb)      # thẻ tên theo id mới của nhân vật / chuyển sang shot khác nếu shot cũ thành ảnh chèn
    save_sb(name, sb)
    return sb


def edit_shot(name: str, sid: str, changes: dict) -> Storyboard:
    """Chỉnh nhẹ 1 shot: framing / camera / động tác / biểu cảm / hướng / đồ cầm của nhân vật."""
    sb = load_sb(name)
    sh = next(s for s in sb.shots if s.id == sid)
    for k in ("framing", "camera"):
        if changes.get(k):
            setattr(sh, k, changes[k])
    for cid, ch in (changes.get("characters") or {}).items():
        ci = next((c for c in sh.characters if c.id == cid), None)
        if ci is None:
            continue
        for k in ("action", "expression", "facing", "slot"):
            if ch.get(k):
                setattr(ci, k, ch[k])
        if "prop" in ch:
            ci.prop = ch["prop"] or None
    from . import nametags
    nametags.refresh(sb)      # đổi khung hình có thể đổi shot giới thiệu nhân vật
    sb = Storyboard.model_validate(sb.model_dump())   # kiểm tra giá trị hợp lệ
    save_sb(name, sb)
    return sb


def _gc(sb: Storyboard) -> None:
    """Bỏ LocationDef / bản sao nhân vật không còn shot nào dùng."""
    used_l = {s.location for s in sb.shots}
    sb.locations = [l for l in sb.locations if l.id in used_l or not l.id.endswith("_loc")]
    used_c = {c.id for s in sb.shots for c in s.characters}
    sb.characters = [c for c in sb.characters if "@" not in c.id or c.id in used_c]
