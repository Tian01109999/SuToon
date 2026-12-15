"""Dự án: projects/<tên>/ {project.json, script.txt, storyboard.json, shots/<id>.mp4|.png|.json, final.mp4, job.json}.

Thay tài nguyên của 1 shot:
- bối cảnh: shot trỏ tới LocationDef riêng `<shot>_loc` (asset mới) — các shot khác không đổi;
- nhân vật: chỉ shot này -> tạo bản sao CharacterDef `<cid>@<shot>` mang asset mới (đổi id trong shot, lời thoại, focus);
  mọi shot -> đổi asset_id của CharacterDef gốc (đánh dấu asset_manual, giữ khi tách lại kịch bản);
Shot nào có dữ liệu/asset khác bản đã dựng sẽ ở trạng thái "cần dựng lại".
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

from . import asset_library as lib
from .config import get
from .paths import ACTIONS, CHARACTERS, LOCATIONS, PROJECTS, PROPS
from .schema import CharacterDef, CharacterInShot, LocationDef, Storyboard

log = logging.getLogger("sutoon.project")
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
            m = _read(d / "project.json")
            out.append({"name": d.name, "title": m.get("title", d.name), "series": m.get("series"),
                        "episode": m.get("episode")})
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
    return d


_AI_REF = re.compile(r"(?<![a-z0-9_])ai_[a-z0-9_]+")


def _ai_refs(d: Path) -> set[str]:
    """Mã tài nguyên AI (ai_*) mà dữ liệu một dự án / sổ bộ phim nhắc tới: storyboard, phân tích, lịch sử AI, thumbnail…
    (đọc mọi tệp .json, trừ thư mục shots/ — chỉ là kết quả dựng)."""
    out: set[str] = set()
    files = [d] if d.is_file() else [f for f in d.rglob("*.json") if "shots" not in f.relative_to(d).parts]
    for f in files:
        try:
            out |= set(_AI_REF.findall(f.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            pass
    return out


def _check_deletable(name: str) -> Path:
    d = pdir(name)
    if not name or _BAD.search(name) or name.startswith("_") or not (d / "project.json").exists():
        raise ValueError("Không có dự án này")
    return d


def _asset_kind(aid: str) -> tuple[str, str] | None:
    """(loại cho giao diện, loại để xoá) của một mã ai_*; None = không còn trong kho."""
    from .paths import ASSETS
    if (CHARACTERS / aid / "character.json").exists():
        return "character", "character"
    if (LOCATIONS / aid).is_dir():
        return "location", "location"
    if (PROPS / f"{aid}.json").exists() or (PROPS / f"{aid}.png").exists():
        return "prop", "prop"
    if (ASSETS / "sfx" / f"{aid}.json").exists():
        return "sound", str(_read(ASSETS / "sfx" / f"{aid}.json").get("kind") or "sfx")
    if (ASSETS / "music" / f"{aid}.json").exists():
        return "sound", "music"
    return None


def delete_plan(name: str) -> dict:
    """Tài nguyên AI sẽ bị xoá cùng dự án: những mã dự án này nhắc tới mà KHÔNG dự án khác / sổ bộ phim (còn tập khác)
    nào dùng. {"delete": {loại: [{id, label}]}, "kept": số mã giữ lại vì còn dùng chung}."""
    from . import series
    d = _check_deletable(name)
    mine = _ai_refs(d)
    sname = _read(d / "project.json").get("series")
    lone = None   # sổ bộ phim chỉ còn tập này -> sẽ bị bỏ cùng dự án, không tính là "đang dùng"
    if sname:
        try:
            if not [e for e in series.load(sname).get("episodes", []) if e != name and (pdir(e) / "project.json").exists()]:
                lone = series._file(sname).resolve()
                mine |= _ai_refs(lone)   # tài nguyên dùng chung của bộ phim: tập cuối cùng mang theo
        except (OSError, ValueError):
            pass
    used: set[str] = set()
    for other in PROJECTS.iterdir():
        if other.name == name:
            continue
        if other.is_dir() and other.name == "_series":
            for f in other.glob("*.json"):
                if lone is None or f.resolve() != lone:
                    used |= _ai_refs(f)
        elif other.is_dir():
            used |= _ai_refs(other)
    cat = {}
    try:
        c = lib.catalog()
        cat = {x["id"]: x.get("label", x["id"]) for k in ("characters", "locations", "props") for x in c.get(k, [])}
    except Exception:  # noqa: BLE001
        pass
    out: dict[str, list[dict]] = {"character": [], "location": [], "prop": [], "sound": []}
    kept = 0
    for aid in sorted(mine):
        k = _asset_kind(aid)
        if k is None:
            continue
        if aid in used:   # dự án khác / sổ bộ phim còn dùng (trang phục giai đoạn ai_x__y là bộ ảnh riêng, xét riêng)
            kept += 1
            continue
        out[k[0]].append({"id": aid, "kind": k[1], "label": cat.get(aid, aid)})
    return {"delete": out, "kept": kept, "series": sname or "", "series_gone": lone is not None}


def delete_project(name: str, assets: bool = True) -> dict:
    """Xoá hẳn một dự án (kịch bản, storyboard, shot đã dựng, phim, thumbnail…). assets=True: xoá luôn tài nguyên AI
    chỉ dự án này dùng (nhân vật + trang phục giai đoạn, bối cảnh, đạo cụ, âm thanh do AI tạo — delete_plan); tài nguyên
    dự án khác / sổ bộ phim còn dùng thì giữ. Tài nguyên dựng sẵn của app (mã không bắt đầu bằng ai_) không bị xoá."""
    import shutil
    from . import ai_assets, ai_sound, series
    d = _check_deletable(name)
    if _job_state(name) == "running":
        raise RuntimeError("Dự án đang dựng phim — dừng dựng rồi mới xoá được.")
    plan = delete_plan(name) if assets else {"delete": {}, "kept": 0}
    sname = _read(d / "project.json").get("series")
    if sname:   # bộ phim: bỏ tập khỏi sổ; tập cuối cùng -> bỏ luôn sổ
        try:
            sd = series.load(sname)
            sd["episodes"] = [e for e in sd.get("episodes", []) if e != name]
            if [e for e in sd["episodes"] if (pdir(e) / "project.json").exists()]:
                series.save(sd)
            else:
                series._file(sname).unlink(missing_ok=True)
        except (OSError, ValueError) as e:
            log.warning("xoá dự án %s: sổ bộ phim %s: %s", name, sname, e)
    shutil.rmtree(d)
    n = {"character": 0, "location": 0, "prop": 0, "sound": 0, "kept": plan.get("kept", 0)}
    for group, items in plan["delete"].items():
        for it in items:
            try:
                if group == "sound":
                    ai_sound.delete(it["kind"], it["id"])
                else:
                    ai_assets.delete(group, it["id"])
                n[group] += 1
            except (OSError, ValueError) as e:
                log.warning("xoá tài nguyên %s: %s", it["id"], e)
    log.info("Đã xoá dự án %s: %s", name, n)
    return n


def load_sb(name: str) -> Storyboard | None:
    f = pdir(name) / "storyboard.json"
    if not f.exists():
        return None
    raw = f.read_text(encoding="utf-8")
    sb = Storyboard.model_validate_json(raw)
    if '"len_v"' not in raw:
        # 1.0.26: độ dài shot mặc định "vừa khít lời đọc" — chuyển một lần mọi shot "tự động" của dự án có sẵn
        # (shot tự đặt số giây giữ nguyên); các shot đổi trở thành "cần dựng lại"
        n = 0
        for sh in sb.shots:
            if not sh.duration and not sh.fit_voice:
                sh.fit_voice = True
                n += 1
        sb.len_v = 1
        save_sb(name, sb)
        logging.getLogger("sutoon.project").info("Dự án %s: %d shot chuyển sang độ dài vừa khít lời đọc", name, n)
    if '"mount_v"' not in raw:
        # 1.0.31: người cưỡi thú đứng cùng người khác không còn bị tự thu nhỏ. Cỡ voi đặt bằng chuột trước đây đã được
        # kéo to để bù -> quy đổi (nhân hệ số thu nhỏ cũ) cho hình giữ như cũ, không tràn khung. Ngựa giữ nguyên cỡ.
        from .render import mounts
        n = 0
        for sh in sb.shots:
            if len(sh.characters) < 2:
                continue
            for c in sh.characters:
                mk = mounts.resolve(c.mount) if c.mount else None
                if mk and mk.startswith("elephant") and c.pos and len(c.pos) > 2 and c.pos[2]:
                    # chỉ bù cho voi đã bị kéo to hơn 100%; không bao giờ đưa xuống dưới 100%
                    c.pos[2] = round(min(c.pos[2], max(1.0, c.pos[2] * mounts.spec(mk)["scale"])), 3)
                    n += 1
        sb.mount_v = 1
        save_sb(name, sb)
        if n:
            logging.getLogger("sutoon.project").info("Dự án %s: quy đổi cỡ %d người cưỡi voi", name, n)
    return sb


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
    """Sau khi ChatGPT chia shot: phân giọng, gắn thẻ tên, lưu, cập nhật tiêu đề dự án."""
    from . import settings
    from .audio.cast import auto_cast
    from . import nametags
    from . import series
    from .render import motion
    sb.motion = motion.LEVEL       # kịch bản mới chia shot: dùng chuyển động mượt
    auto_cast(sb, settings.tts(), {**_keep_from(old)[1], **series.keep_for(name)[1]})
    nametags.refresh(sb)
    if old is not None and old.audio and not sb.audio:   # tách lại kịch bản: giữ nhạc / tiếng nền đã chọn
        sb.audio = {k: dict(v) for k, v in old.audio.items()}
    try:
        from .audio import sound
        sound.ensure_project_audio(sb)
    except Exception:  # noqa: BLE001
        pass
    save_sb(name, sb)
    d = pdir(name)
    meta = _read(d / "project.json")
    meta["title"] = sb.title
    _write_json(d / "project.json", meta)
    _publish(name)
    return sb


def _publish(name: str) -> None:
    """Dự án là một tập của bộ phim nhiều tập: ghi nhân vật / bối cảnh vào sổ chung và áp cho các tập khác."""
    try:
        from . import series
        series.publish(name)
    except Exception:  # noqa: BLE001 — lỗi đồng bộ không làm hỏng thao tác chính
        logging.getLogger("sutoon.series").warning("Không đồng bộ được bộ phim của %s", name, exc_info=True)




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
    if "voice" in changes and "@" not in cid:
        _publish(name)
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
    chars = [c.model_dump(mode="json", exclude={"asset_manual", "stages"}) for c in sb.characters if c.id in cids]
    assets = {}
    for c in sb.characters:
        if c.id in cids:
            assets[c.id] = _mtime_tree(CHARACTERS / (c.asset_id or c.id))
            st = sb.stage_of(c.id, sh)   # giai đoạn trang phục: bộ ảnh khác bộ gốc -> đổi thì dựng lại
            if st is not None:
                assets["stage:" + c.id] = [st.asset_id, _mtime_tree(CHARACTERS / st.asset_id)]
    ld = sb.location(sh.location)
    loc = ld.model_dump(mode="json") if ld else None
    assets["loc"] = _mtime_tree(LOCATIONS / ((ld.asset_id or sh.location) if ld else sh.location))
    for c in sh.characters:
        assets["act:" + c.action] = _mtime_tree(ACTIONS / f"{c.action}.json")
        if (c.prop or "").startswith("ai_"):          # đạo cụ do Claude vẽ: vẽ lại thì dựng lại shot
            assets["prop:" + c.prop] = _mtime_tree(PROPS / f"{c.prop}.png")
    try:   # âm thanh trộn vào shot: đổi hiệu ứng / tiếng nền / kho âm thanh / âm lượng thì dựng lại
        from .audio import sound
        from . import settings
        st = settings.audio()
        assets["snd"] = {"amb": sound.shot_ambience(sb, sh), "files": sound.asset_mtimes(sound.bed_ids(sb, sh)),
                         "st": {k: v for k, v in st.items() if k != "music" and k != "music_vol"}}
    except Exception:  # noqa: BLE001
        pass
    nxt = sb.shots[idx + 1].transition if idx + 1 < len(sb.shots) else "cut"
    shot_d = sh.model_dump(mode="json", exclude={"music_mood"})
    for k in ("amb_vol", "sfx_vol"):
        if shot_d.get(k) == 1.0:
            shot_d.pop(k)
    for c in shot_d.get("characters") or []:   # trường mới để trống -> giữ nguyên hash các shot đã dựng
        for k in ("mount", "pos", "crowd_n", "crowd_pos", "interact", "partner", "stage"):
            if c.get(k) is None:
                c.pop(k, None)
    for c in shot_d.get("characters") or []:
        if c.get("prop_size") == 1.0:
            c.pop("prop_size", None)
        if c.get("prop_rot") == 0.0:
            c.pop("prop_rot", None)
        if c.get("layer") == 0:
            c.pop("layer", None)
    for p in shot_d.get("props") or []:
        if p.get("pos") is None:
            p.pop("pos", None)
        if p.get("size") == 1.0:
            p.pop("size", None)
        if p.get("rot") == 0.0:
            p.pop("rot", None)
        if p.get("layer") == 0:
            p.pop("layer", None)
        if p.get("motion") is None:
            p.pop("motion", None)
        if p.get("link") is None:
            p.pop("link", None)
        if p.get("off") is None:
            p.pop("off", None)
    for k in ("frame", "center"):
        if shot_d.get(k) is None:
            shot_d.pop(k, None)
    if shot_d.get("fit_voice") is False:
        shot_d.pop("fit_voice", None)
    for ln in shot_d.get("lines") or []:
        if ln.get("hide_sub") is False:
            ln.pop("hide_sub", None)
    payload = {"v": RENDER_VERSION, "shot": shot_d, "chars": chars, "loc": loc, "assets": assets,
               "title": sb.title, "next": nxt, "p": _render_params()}
    from .render import motion
    mi = motion.hash_info(sb, sh)
    if mi is not None:     # dự án cũ (motion = 0): không thêm gì -> hash các shot đã dựng không đổi
        payload["motion"] = mi
    if sb.hide_subs and (sh.subtitle or any(ln.text.strip() and not ln.hide_sub for ln in sh.lines)):
        payload["nosub"] = True   # chỉ shot có phụ đề mới cần dựng lại khi ẩn toàn bộ phụ đề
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
        from .render.handheld import NAMES_VI as _HELD_VI
        plab = {p["id"]: p for p in cat.get("props", [])}
        for sh in sb.shots:
            st = shot_state(name, sb, sh.id)
            meta = _read(d / "shots" / f"{sh.id}.json")
            ld = sb.location(sh.location)
            aid = ld.asset_id if ld else sh.location
            loc = {"kind": "location", "asset": aid, "name": ld.name if ld else "", "desc": ld.description if ld else "",
                   "label": llab.get(aid, {}).get("label", "") if aid else "", "thumb": llab.get(aid, {}).get("thumb"),
                   "slots": llab.get(aid, {}).get("slots", [])}
            chars = []
            for ci in sh.characters:
                cd = sb.character(ci.id)
                aid = sb.asset_of(ci.id, sh) if cd else ci.id
                cst = sb.stage_of(ci.id, sh)
                chars.append({"stage": ci.stage or "", "stage_now": cst.name if cst else "",
                              "stages": [{"id": x.id, "name": x.name} for x in (cd.stages if cd and "@" not in ci.id else [])],"id": ci.id, "name": cd.name if cd else ci.id, "asset": aid, "desc": cd.description if cd else "",
                              "role": cd.role if cd else "", "gender": cd.gender if cd else "male",
                              "age": cd.age if cd else "adult",
                              "label": clab.get(aid, {}).get("label", aid), "thumb": clab.get(aid, {}).get("thumb"),
                              "action": ci.action, "expression": ci.expression, "slot": ci.slot, "facing": ci.facing,
                              "prop": ci.prop, "prop_size": ci.prop_size, "prop_rot": ci.prop_rot,
                              "mount": ci.mount or "", "pos": ci.pos,
                              "interact": ci.interact or "", "partner": ci.partner or "",
                              "per_shot": "@" in ci.id,
                              "prop_label": (plab.get(ci.prop or "", {}).get("label") or _HELD_VI.get(ci.prop or "", ci.prop or "")),
                              "prop_thumb": plab.get(ci.prop or "", {}).get("thumb")})
            text = " ".join(l.text for l in sh.lines)
            speaker = next((l.speaker for l in sh.lines), None)
            sp = sb.character(speaker) if speaker else None
            v = meta.get("hash", "")
            try:
                from .audio import sound
                amb_now = sound.shot_ambience(sb, sh)
            except Exception:  # noqa: BLE001
                amb_now = ""
            shots.append({"lines": [{"speaker": ln.speaker, "text": ln.text, "hide_sub": ln.hide_sub} for ln in sh.lines],
                          "length": {"mode": "manual" if sh.duration else "voice" if sh.fit_voice else "auto",
                                     "sec": sh.duration, "rendered": meta.get("duration"),
                                     "voice_end": max((v[1] for v in meta.get("voice") or [] if len(v) > 1), default=None)},
                          "sfx": list(sh.sfx), "music_mood": sh.music_mood, "ambience": sh.ambience,
                          "amb_vol": sh.amb_vol, "sfx_vol": sh.sfx_vol,
                          "ambience_now": amb_now, "loc_id": sh.location,
                          "scene_props": _scene_props_view(sh, plab),
                          "id": sh.id, "state": st, "framing": sh.framing, "camera": sh.camera, "text": text,
                          "frame": sh.frame, "center": sh.center,
                          "speaker": sp.name if sp else ("Người kể" if text else ""), "location": loc, "characters": chars,
                          "overlays": [o.kind for o in sh.overlays if not (o.data or {}).get("off")],
                          "cards": [{"kind": o.kind, "title": o.title, "subtitle": o.subtitle,
                                     "character_id": o.character_id, "auto": _card_auto(o),
                                     "heading": (o.data or {}).get("heading"), "style": (o.data or {}).get("style") or "",
                                     "off": bool((o.data or {}).get("off"))}
                                    for o in sh.overlays if o.kind in ("chapter_card", "location_card", "nametag")],
                          "video": f"/files/{name}/shots/{sh.id}.mp4?v={v}" if st != "new" else None,
                          "thumb": f"/files/{name}/shots/{sh.id}.png?v={v}" if st != "new" else None})
    final = d / "final.mp4"
    return {"name": name, "title": sb.title if sb else name, "script": script, "shots": shots,
            "characters": [c.model_dump(mode="json") for c in (sb.characters if sb else []) if "@" not in c.id],
            "audio": (sb.audio if sb else {}) or {},
            "motion": int(sb.motion) if sb else 0,
            "hide_subs": bool(sb.hide_subs) if sb else False,
            "series": _series_info(name),
            "locations": [{"id": l.id, "name": l.name} for l in (sb.locations if sb else [])],
            "final": f"/files/{name}/final.mp4?v={int(final.stat().st_mtime)}" if final.exists() else None,
            "job": _read(d / "job.json")}


def set_motion(name: str, level: int) -> Storyboard:
    """Bật / tắt chuyển động mượt cho cả dự án (render/motion.py). Đổi -> mọi shot có nhân vật cần dựng lại."""
    from .render import motion
    sb = load_sb(name)
    if sb is None:
        raise ValueError("Dự án chưa có storyboard")
    sb.motion = motion.LEVEL if int(level or 0) else 0
    save_sb(name, sb)
    return sb


def set_hide_subs(name: str, hide: bool) -> Storyboard:
    """Ẩn / hiện toàn bộ phụ đề trên hình cho cả dự án. Đổi -> các shot có phụ đề cần dựng lại."""
    sb = load_sb(name)
    if sb is None:
        raise ValueError("Dự án chưa có storyboard")
    sb.hide_subs = bool(hide)
    save_sb(name, sb)
    return sb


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
        old = sb.location(sh.location)
        meta = next(l for l in lib.catalog()["locations"] if l["id"] == asset)
        if scope == "all" and old is not None:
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
            if sh.center == old_id:
                sh.center = new_id
            for o in sh.characters:
                if o.partner == old_id:
                    o.partner = new_id
            for p in sh.props:
                if p.link == old_id:
                    p.link = new_id
    elif kind == "sprop":   # đồ vật đặt trong bối cảnh: target = số thứ tự trong shot, "+" = thêm mới
        _put_scene_prop(sh, asset, target)
    elif kind == "prop":   # đạo cụ cầm tay của 1 nhân vật, chỉ trong shot này (đạo cụ khác giữ nguyên)
        if asset not in lib.prop_ids():
            raise ValueError(f"Kho không có đạo cụ '{asset}'")
        ci = next((c for c in sh.characters if c.id == target), None) or             next((c for c in sh.characters if c.id.split("@")[0] == (target or "").split("@")[0]), None)
        if ci is None:
            raise ValueError(f"Shot {sid} không có nhân vật {target}")
        ci.prop = asset
    else:
        raise ValueError(f"Loại tài nguyên không hỗ trợ: {kind}")
    _gc(sb)
    from . import nametags
    nametags.refresh(sb)      # thẻ tên theo id mới của nhân vật
    save_sb(name, sb)
    if scope == "all" and kind in ("character", "location"):
        _publish(name)
    return sb


_GENERIC_SLOTS = ("center", "left", "right", "far_left", "far_right")
MAX_SCENE_PROPS = 8


def _scene_props_view(sh, plab: dict) -> list[dict]:
    """Đồ vật trong bối cảnh của shot cho UI: tên Việt + ảnh thu nhỏ (đồ vẽ sẵn: ảnh tạo theo yêu cầu)."""
    from .render import furniture as F

    def one(k: str) -> dict:
        r = F.resolve(k) or k
        if F.is_ai(r):
            return {"kind": r, "label": plab.get(r, {}).get("label", r), "thumb": plab.get(r, {}).get("thumb")}
        return {"kind": r, "label": F.NAMES_VI.get(r, r), "thumb": f"/api/scene-prop-thumb/{r}.png"}

    return [{**one(p.kind), "i": i, "slot": p.slot, "pos": p.pos, "size": p.size, "rot": p.rot, "motion": p.motion or "", "layer": p.layer,
             "link": p.link or "", "off": p.off,
             "table": F.is_table(F.resolve(p.kind) or ""),
             "items": [one(x) for x in p.items]} for i, p in enumerate(sh.props)]


def _clean_scene_prop(d: dict):
    from .render import furniture as F
    from .render import prop_motion
    from .schema import ShotProp
    kind = F.resolve(str(d.get("kind") or ""))
    if kind is None:
        raise ValueError(f"Không có đồ vật '{d.get('kind')}'")
    items = []
    if F.is_table(kind):
        for x in d.get("items") or []:
            k = F.resolve(str(x))
            if k and not F.is_table(k) and (k not in F.FLOOR_ITEMS):
                items.append(k)
    slot = str(d.get("slot") or "") or None
    pos = _clean_pos(d.get("pos"))
    link = str(d.get("link") or "") or None
    return ShotProp(kind=kind, items=items[:F.MAX_ITEMS], slot=slot, pos=pos[:2] if pos else None,
                    size=_clean_size(d.get("size")), rot=_clean_rot(d.get("rot")),
                    motion=prop_motion.clean(d.get("motion")), layer=_clean_layer(d.get("layer")),
                    link=link, off=_clean_off(d.get("off")) if link else None)


def _clean_off(v):
    """Vị trí đồ vật so với người được gắn [dx, dy] (đơn vị chiều cao người); sai -> None (đặt cạnh mặc định)."""
    if not isinstance(v, (list, tuple)) or len(v) < 2:
        return None
    try:
        return [round(min(4.0, max(-4.0, float(a))), 4) for a in v[:2]]
    except (TypeError, ValueError):
        return None


def _fix_links(sh) -> None:
    """Đồ vật gắn với người không còn trong shot: thôi gắn."""
    ids = {c.id for c in sh.characters}
    for p in sh.props:
        if p.link and p.link not in ids:
            p.link, p.off = None, None


def _clean_layer(v) -> int:
    try:
        return max(-9, min(9, int(v or 0)))
    except (TypeError, ValueError):
        return 0


def _clean_rot(v) -> float:
    """Góc xoay (độ) về khoảng -180..180, làm tròn 1 độ."""
    try:
        a = float(v or 0.0)
    except (TypeError, ValueError):
        return 0.0
    a = (a + 180.0) % 360.0 - 180.0
    return float(round(a))


def _clean_size(v) -> float:
    try:
        return round(min(3.0, max(0.4, float(v))), 2) if v else 1.0
    except (TypeError, ValueError):
        return 1.0


def _clean_pos(v):
    """Vị trí đặt bằng chuột [x, y, cỡ, tỉ lệ gốc] (x, y theo tỉ lệ ảnh nền 0–1); rỗng / sai -> None (theo slot).
    Tỉ lệ gốc: cỡ cố định khi kéo lên / xuống (không phối cảnh); thiếu = theo độ sâu như bản cũ."""
    if not isinstance(v, (list, tuple)) or len(v) < 2:
        return None
    try:
        x, y = (round(min(1.0, max(0.0, float(a))), 4) for a in v[:2])
        size = round(min(3.0, max(0.3, float(v[2]))), 3) if len(v) > 2 and v[2] else 1.0
        base = round(min(5.0, max(0.05, float(v[3]))), 4) if len(v) > 3 and v[3] else None
    except (TypeError, ValueError):
        return None
    return [x, y, size] + ([base] if base else [])


def _set_scene_props(sh, lst: list) -> None:
    """Thay cả danh sách đồ vật trong bối cảnh: [{kind, items?, slot?}] (tối đa 8)."""
    if len(lst) > MAX_SCENE_PROPS:
        raise ValueError(f"Mỗi shot tối đa {MAX_SCENE_PROPS} đồ vật trong cảnh")
    sh.props = [_clean_scene_prop(d) for d in lst if isinstance(d, dict)]
    _fix_links(sh)


def _put_scene_prop(sh, asset: str, target: str | None) -> None:
    """Đặt đồ vật (thường là đồ Claude vừa vẽ) vào bối cảnh: thay món thứ `target` hoặc thêm mới ("+" / rỗng)."""
    new = _clean_scene_prop({"kind": asset})
    t = str(target or "+")
    if t.isdigit() and int(t) < len(sh.props):
        new.slot = sh.props[int(t)].slot
        sh.props[int(t)] = new
    else:
        if len(sh.props) >= MAX_SCENE_PROPS:
            raise ValueError(f"Mỗi shot tối đa {MAX_SCENE_PROPS} đồ vật trong cảnh")
        sh.props.append(new)


def add_character(name: str, sid: str, cid: str | None = None, asset: str | None = None,
                  label: str = "", desc: str = "") -> str:
    """Thêm 1 nhân vật vào shot: nhân vật đã có trong phim (cid) hoặc nhân vật trong kho (asset — tạo nhân vật mới
    của dự án nếu phim chưa có ai dùng asset đó). Máy tự chọn vị trí còn trống và hướng nhìn vào giữa cảnh."""
    sb = load_sb(name)
    if sb is None:
        raise ValueError("Dự án chưa có storyboard")
    sh = next((s for s in sb.shots if s.id == sid), None)
    if sh is None:
        raise ValueError(f"Không có shot {sid}")
    if len(sh.characters) >= 6:
        raise ValueError("Shot đã có 6 nhân vật — bỏ bớt trước khi thêm")
    in_shot = {c.id.split("@")[0] for c in sh.characters}
    if cid:
        cd = sb.character(cid.split("@")[0])
        if cd is None:
            raise ValueError(f"Phim không có nhân vật '{cid}'")
    else:
        if asset not in lib.character_ids():
            raise ValueError(f"Kho không có nhân vật '{asset}'")
        meta = next(c for c in lib.catalog()["characters"] if c["id"] == asset)
        cd = next((c for c in sb.characters if "@" not in c.id and c.asset_id == asset and c.id not in in_shot), None)
        if cd is None:
            base = re.sub(r"[^a-z0-9_]+", "_", asset.lower()).strip("_") or "nv"
            nid, i = base, 2
            while sb.character(nid) is not None:
                nid, i = f"{base}_{i}", i + 1
            age = meta.get("age") if meta.get("age") in ("child", "young", "adult", "old") else "adult"
            cd = CharacterDef(id=nid, name=((label or meta["label"]).split("(")[0].strip() or meta["label"])[:60], description=desc[:500],
                              gender=meta.get("gender") if meta.get("gender") in ("male", "female") else "male",
                              age=age, asset_id=asset, asset_manual=True, tags=list(meta.get("tags") or [])[:8])
            sb.characters.append(cd)
    if cd.id in in_shot:
        raise ValueError(f"{cd.name} đã có trong shot này")
    ld = sb.location(sh.location)
    lmeta = next((l for l in lib.catalog()["locations"] if ld and l["id"] == ld.asset_id), {})
    used = {c.slot for c in sh.characters}
    order = list(_GENERIC_SLOTS) if sh.characters else ["center", *_GENERIC_SLOTS]
    slot = next((s for s in order if s not in used), "center")
    if slot in ("left", "far_left"):
        facing = "right"
    elif slot in ("right", "far_right"):
        facing = "left"
    else:   # ở giữa: quay về phía đông người hơn
        lefts = sum(c.slot in ("left", "far_left") for c in sh.characters)
        rights = sum(c.slot in ("right", "far_right") for c in sh.characters)
        facing = "left" if lefts > rights else "right"
    if lmeta and slot not in _GENERIC_SLOTS and slot not in lmeta.get("slots", []):
        slot = "center"
    sh.characters.append(CharacterInShot(id=cd.id, slot=slot, facing=facing))
    from . import nametags
    nametags.refresh(sb)
    save_sb(name, sb)
    return cd.id


def duplicate_character(name: str, sid: str, target: str) -> str:
    """+1: thêm vào shot một người TƯƠNG TỰ nhân vật `target` — cùng hình (asset), cùng động tác / biểu cảm / hướng /
    thú cưỡi / đồ cầm, đứng cạnh. Là nhân vật riêng của phim ("<tên> 2", "<tên> 3"...); phim đã có bản sao cùng hình
    chưa xuất hiện trong shot thì dùng lại bản đó (giữ đồng bộ giữa các shot)."""
    sb = load_sb(name)
    sh = next((s for s in sb.shots if s.id == sid), None) if sb else None
    if sh is None:
        raise ValueError(f"Không có shot {sid}")
    ci = next((c for c in sh.characters if c.id == target), None)
    if ci is None:
        raise ValueError(f"Shot {sid} không có nhân vật {target}")
    if len(sh.characters) >= 6:
        raise ValueError("Shot đã có 6 nhân vật — bỏ bớt trước khi thêm")
    src = sb.character(ci.id) or sb.character(ci.id.split("@")[0])
    base = sb.character(ci.id.split("@")[0]) or src
    if src is None or not src.asset_id:
        raise ValueError("Nhân vật này chưa có hình trong kho — chọn hình trước rồi mới nhân bản được")
    in_shot = {c.id.split("@")[0] for c in sh.characters}
    root = re.sub(r"\s+\d+$", "", base.name).strip() or base.name
    cd = next((c for c in sb.characters if "@" not in c.id and c.asset_id == src.asset_id and c.id not in in_shot
               and re.sub(r"\s+\d+$", "", c.name).strip() == root), None)
    if cd is None:
        bid = re.sub(r"_\d+$", "", base.id)
        nid, i = f"{bid}_2", 3
        while sb.character(nid) is not None:
            nid, i = f"{bid}_{i}", i + 1
        names = {c.name for c in sb.characters}
        k = 2
        while f"{root} {k}" in names:
            k += 1
        cd = CharacterDef(id=nid, name=f"{root} {k}"[:60], role=base.role, description=base.description,
                          gender=src.gender, age=src.age, asset_id=src.asset_id, asset_manual=True,
                          tags=list(base.tags), archetype=base.archetype)
        sb.characters.append(cd)
    new = ci.model_copy(deep=True, update={"id": cd.id, "interact": None, "partner": None, "crowd_pos": None})
    if ci.pos:   # đứng cạnh: thử lần lượt phải / trái xa dần, chọn chỗ chưa có ai đứng
        p = list(ci.pos)
        taken = [c.pos[0] for c in sh.characters if c.pos]
        cands = [p[0] + k * d for k in (1, 2, 3, 4) for d in (0.12, -0.12)]
        p[0] = next((x for x in cands if 0.05 <= x <= 0.95 and all(abs(x - t) > 0.06 for t in taken)),
                    min(0.95, p[0] + 0.06))
        new.pos = p
    else:
        used = {c.slot for c in sh.characters}
        new.slot = next((x for x in _GENERIC_SLOTS if x not in used), ci.slot)
    sh.characters.insert(sh.characters.index(ci) + 1, new)
    from . import nametags
    nametags.refresh(sb)
    save_sb(name, sb)
    return cd.id


def remove_character(name: str, sid: str, target: str) -> Storyboard:
    """Bỏ 1 nhân vật khỏi shot (nhân vật đang nói thoại trong shot thì không bỏ được)."""
    sb = load_sb(name)
    sh = next((s for s in sb.shots if s.id == sid), None) if sb else None
    if sh is None:
        raise ValueError(f"Không có shot {sid}")
    ci = next((c for c in sh.characters if c.id == target), None)
    if ci is None:
        raise ValueError(f"Shot {sid} không có nhân vật {target}")
    if any(ln.speaker == ci.id for ln in sh.lines):
        cd = sb.character(ci.id)
        raise ValueError(f"{cd.name if cd else ci.id} đang nói thoại trong shot này — không bỏ được")
    sh.characters.remove(ci)
    for o in sh.characters:      # ai đang bế / cõng / ôm người bị bỏ: thôi tương tác
        if o.partner == ci.id:
            o.interact = o.partner = None
    if sh.focus == ci.id:
        sh.focus = None
    if sh.center == ci.id:
        sh.center = None
    sh.overlays = [o for o in sh.overlays if not (o.kind == "nametag" and o.character_id == ci.id)]
    _fix_links(sh)
    _gc(sb)
    from . import nametags
    nametags.refresh(sb)
    save_sb(name, sb)
    return sb


def _set_lines(sb: Storyboard, sh, lines: list) -> None:
    """Lời đọc của shot: [{speaker, text}] — người đọc là người kể hoặc nhân vật của phim; câu rỗng bị bỏ."""
    from .schema import Line
    ok = {"narrator"} | {c.id for c in sb.characters}
    out = []
    for it in lines[:12]:
        text = " ".join(str((it or {}).get("text") or "").split())[:600]
        if not text:
            continue
        spk = str(it.get("speaker") or "narrator")
        if spk not in ok:
            spk = next((c.id for c in sh.characters if c.id.split("@")[0] == spk.split("@")[0]), "narrator")
        hide = bool(it.get("hide_sub"))
        old = next((ln for ln in sh.lines if ln.speaker == spk and ln.text == text and ln not in out), None)
        if old:
            old.hide_sub = hide
        out.append(old if old else Line(speaker=spk, text=text, hide_sub=hide))
    sh.lines = out


def edit_shot(name: str, sid: str, changes: dict) -> Storyboard:
    """Chỉnh nhẹ 1 shot: framing / camera / động tác / biểu cảm / hướng / đồ cầm của nhân vật."""
    sb = load_sb(name)
    sh = next(s for s in sb.shots if s.id == sid)
    if changes.get("framing") and changes["framing"] != sh.framing:
        sh.frame = None            # đổi cỡ khung hình -> bỏ khung máy quay đã khoá
    if "center" in changes:        # tâm khung: 1 nhân vật trong shot; "" = máy tự chọn
        f = str(changes["center"] or "") or None
        if f is not None and not any(c.id == f for c in sh.characters):
            f = None
        if f != sh.center:
            sh.center = f
            sh.frame = None        # bỏ khung máy quay đã khoá để lấy tâm theo nhân vật
    for k in ("framing", "camera"):
        if changes.get(k):
            setattr(sh, k, changes[k])
    if "frame" in changes:         # khung máy quay khoá khi đặt vị trí bằng chuột: [x, y, rộng] hoặc None
        f = changes["frame"]
        try:
            sh.frame = [round(min(1.0, max(0.0, float(a))), 4) for a in f[:3]] if f and len(f) >= 3 and                 float(f[2]) > 0.05 else None
        except (TypeError, ValueError):
            sh.frame = None
    if isinstance(changes.get("prop_pos"), dict):   # {chỉ số đồ vật: [x, y, cỡ] | None}
        for i, v in changes["prop_pos"].items():
            try:
                p, pos = sh.props[int(i)], _clean_pos(v)
                p.pos = (pos[:2] + [1.0] + pos[3:4] if len(pos) > 3 else pos[:2]) if pos else None
                if pos and isinstance(v, (list, tuple)) and len(v) > 2:   # lăn chuột trong khung đặt vị trí = cỡ
                    p.size = _clean_size(v[2])
            except (ValueError, IndexError):
                pass
    if isinstance(changes.get("prop_link"), dict):   # {chỉ số đồ vật: {link?: id người | "", off?: [dx, dy] | None, size?}}
        ids = {c.id for c in sh.characters}
        for i, v in changes["prop_link"].items():
            try:
                p = sh.props[int(i)]
            except (ValueError, IndexError):
                continue
            if not isinstance(v, dict):
                continue
            if "link" in v:
                p.link = v["link"] if v["link"] in ids else None
                p.off = None          # gắn mới / đổi người: đặt cạnh trước, người dùng kéo chỉnh sau
            if "off" in v and p.link:
                p.off = _clean_off(v["off"])
            if v.get("size"):
                p.size = _clean_size(v["size"])
    if isinstance(changes.get("prop_layer"), dict):   # {chỉ số đồ vật: lớp vẽ}
        for i, v in changes["prop_layer"].items():
            try:
                sh.props[int(i)].layer = max(-9, min(9, int(v)))
            except (ValueError, IndexError, TypeError):
                pass
    if "sfx" in changes:          # hiệu ứng âm thanh: danh sách id (có thể "id@giây")
        sh.sfx = [str(x)[:40] for x in changes.get("sfx") or []][:8]
    if "music_mood" in changes:   # "" / None = giữ nhạc shot trước, "none" = tắt
        sh.music_mood = str(changes["music_mood"] or "") or None
    if "ambience" in changes:     # "" / None = tự chọn theo bối cảnh, "none" = không có
        sh.ambience = str(changes["ambience"] or "") or None
    for k in ("amb_vol", "sfx_vol"):   # âm lượng riêng shot: 0 = tắt, 1 = như mức chung, 2 = gấp đôi
        if changes.get(k) is not None:
            setattr(sh, k, round(min(2.0, max(0.0, float(changes[k]))), 2))
    if isinstance(changes.get("lines"), list):
        _set_lines(sb, sh, changes["lines"])
    if isinstance(changes.get("length"), dict):   # độ dài shot: auto (ít nhất 2.5 giây) / voice (vừa lời đọc) / manual
        mode = changes["length"].get("mode")
        if mode == "manual":
            try:
                sh.duration = round(min(60.0, max(0.5, float(changes["length"].get("sec")))), 2)
                sh.fit_voice = False
            except (TypeError, ValueError):
                pass
        elif mode in ("auto", "voice"):
            sh.duration = None
            sh.fit_voice = mode == "voice"
    if isinstance(changes.get("scene_props"), list):
        _set_scene_props(sh, changes["scene_props"])
    for cid, ch in (changes.get("characters") or {}).items():
        ci = next((c for c in sh.characters if c.id == cid), None)
        if ci is None:
            continue
        for k in ("action", "expression", "facing", "slot"):
            if ch.get(k):
                setattr(ci, k, ch[k])
        if "prop" in ch:
            ci.prop = ch["prop"] or None
        if ch.get("prop_size"):    # cỡ đồ cầm tay
            ci.prop_size = _clean_size(ch["prop_size"])
        if "prop_rot" in ch:       # xoay đồ cầm tay
            ci.prop_rot = _clean_rot(ch["prop_rot"])
        if "pos" in ch:            # đặt bằng chuột; None = về slot
            ci.pos = _clean_pos(ch["pos"])
        if "layer" in ch:          # lớp vẽ (▲ / ▼ trong khung đặt vị trí)
            try:
                ci.layer = max(-9, min(9, int(ch["layer"])))
            except (TypeError, ValueError):
                pass
        if "crowd_n" in ch:        # vai đám đông: số người (None = tự động)
            try:
                ci.crowd_n = None if ch["crowd_n"] is None else max(0, min(60, int(ch["crowd_n"])))
            except (TypeError, ValueError):
                pass
        if "crowd_pos" in ch:      # vai đám đông: {k: [x, y] | None} gộp vào; None = bỏ hết vị trí kéo tay
            cp = ch["crowd_pos"]
            if cp is None:
                ci.crowd_pos = None
            elif isinstance(cp, dict):
                cur = dict(ci.crowd_pos or {})
                for k, v in cp.items():
                    p = _clean_pos(v)
                    if p is None:
                        cur.pop(str(k), None)
                    else:
                        cur[str(int(k))] = p[:2]
                ci.crowd_pos = cur or None
        if "stage" in ch:          # trang phục / giai đoạn: "" = tự theo giai đoạn, "base" = gốc, id giai đoạn
            v = ch["stage"] or None
            cdef = sb.character(ci.id)
            if v in (None, "base") or (cdef is not None and any(x.id == v for x in cdef.stages)):
                ci.stage = v
        if "mount" in ch:          # thú cưỡi: "" = đi bộ
            from .render import mounts
            ci.mount = mounts.resolve(ch["mount"])
        if "interact" in ch or "partner" in ch:   # tương tác (bế / cõng / ôm…) với 1 người khác trong shot
            from .render import interact
            kind = ch.get("interact", ci.interact) or None
            pid = ch.get("partner", ci.partner) or None
            pid = pid if pid and pid != ci.id and any(c.id == pid for c in sh.characters) else None
            kind = kind if kind in interact.KINDS else None
            if not kind:
                pid = None
            elif not pid:
                pid = next((c.id for c in sh.characters if c.id != ci.id), None)
                kind = kind if pid else None
            changed = (kind, pid) != (ci.interact, ci.partner)   # giao diện gửi lại mọi dòng: chỉ xử lý dòng đổi
            ci.interact, ci.partner = kind, pid
            if changed and ci.interact and ci.partner:
                for o in sh.characters:   # người kia chỉ dính theo 1 người; hai người không dính vòng
                    if o is not ci and (o.partner == ci.partner or (o.id == ci.partner and o.partner == ci.id)):
                        o.interact = o.partner = None
    from . import nametags
    if changes.get("cards_reset"):
        nametags.reset_cards(sb, sid)
    elif "cards" in changes:   # thẻ trên shot: tiêu đề cảnh / địa điểm / tên nhân vật
        nametags.set_cards(sb, sid, list(changes.get("cards") or []))
    nametags.location_cards(sb)
    nametags.refresh(sb)      # đổi khung hình có thể đổi shot giới thiệu nhân vật
    sb = Storyboard.model_validate(sb.model_dump())   # kiểm tra giá trị hợp lệ
    save_sb(name, sb)
    return sb


def set_audio(name: str, changes: dict) -> Storyboard:
    """Âm thanh chung cả dự án: {"music": {mood: track|""}, "ambience": {location_id: amb|"none"|""}}.
    "" = bỏ lựa chọn (tự chọn lại). {"from": "<dự án khác>"}: chép nhạc + tiếng nền (khớp theo tên bối cảnh)
    để các tập / phần của cùng bộ phim nghe đồng bộ."""
    from .audio import sound
    sb = load_sb(name)
    a = {"music": dict((sb.audio or {}).get("music") or {}), "ambience": dict((sb.audio or {}).get("ambience") or {})}
    src = changes.get("from")
    if src:
        other = load_sb(str(src))
        if other is None:
            raise ValueError("Không tìm thấy dự án nguồn")
        oa = other.audio or {}
        a["music"].update(oa.get("music") or {})
        by_name = {low_name(l.name): oa.get("ambience", {}).get(l.id) for l in other.locations}
        for l in sb.locations:
            v = by_name.get(low_name(l.name))
            if v:
                a["ambience"][l.id] = v
    lib_ = sound.library()
    tracks, ambs = {t["id"] for t in lib_["tracks"]}, {x["id"] for x in lib_["ambience"]}
    for mood, tid in (changes.get("music") or {}).items():
        if not tid:
            a["music"].pop(mood, None)
        elif tid in tracks:
            a["music"][str(mood)] = tid
    for lid, amb in (changes.get("ambience") or {}).items():
        if not amb:
            a["ambience"].pop(lid, None)
        elif amb in ambs or amb == "none":
            a["ambience"][str(lid)] = amb
    sb.audio = a
    sound.ensure_project_audio(sb)
    save_sb(name, sb)
    return sb


def _card_auto(o) -> bool:
    from . import nametags
    return nametags.is_auto(o)


def _series_info(name: str) -> dict | None:
    try:
        from . import series
        return series.info(name)
    except Exception:  # noqa: BLE001
        return None


def low_name(s: str) -> str:
    return " ".join(str(s).lower().split())


def _gc(sb: Storyboard) -> None:
    """Bỏ LocationDef / bản sao nhân vật không còn shot nào dùng."""
    used_l = {s.location for s in sb.shots}
    sb.locations = [l for l in sb.locations if l.id in used_l or not l.id.endswith("_loc")]
    used_c = {c.id for s in sb.shots for c in s.characters}
    sb.characters = [c for c in sb.characters if "@" not in c.id or c.id in used_c]
