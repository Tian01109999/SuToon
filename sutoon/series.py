"""Bộ phim nhiều tập: các tập (mỗi tập là một dự án) dùng chung nhân vật và bộ tài nguyên.

Sổ chung của bộ phim: projects/_series/<tên bộ>.json
    {"name", "episodes": [tên dự án theo thứ tự tập],
     "characters": {tên chuẩn hoá: {name, asset_id, voice, gender, age, role, description, tags}},
     "locations":  {tên cảnh chuẩn hoá: {name, asset_id, time_of_day, description}}}
project.json của mỗi tập có "series" và "episode".

- Tách kịch bản một tập: ChatGPT được đưa danh sách nhân vật / bối cảnh đã có (prompt_text) để dùng đúng tên;
  máy ép đúng asset + giọng theo sổ (keep_for).
- Đổi ngoại hình / giọng của nhân vật (áp dụng cả phim) hay đổi bối cảnh ở tập nào -> publish(): ghi vào sổ
  rồi áp cho mọi tập khác (các shot liên quan ở tập đó thành "cần dựng lại").
- Âm thanh KHÔNG đồng bộ: mỗi tập tự chọn nhạc / tiếng nền.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

from .asset_match import nfc
from .paths import PROJECTS

log = logging.getLogger("sutoon.series")
DIR = PROJECTS / "_series"
_lock = threading.RLock()
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def key(name: str) -> str:
    return " ".join(nfc(str(name or "")).lower().split())


def _file(series: str) -> Path:
    series = (series or "").strip()
    if not series or _BAD.search(series) or series in (".", ".."):
        raise ValueError("Tên bộ phim không hợp lệ")
    return DIR / f"{series}.json"


def load(series: str) -> dict:
    try:
        d = json.loads(_file(series).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("name", series)
    d.setdefault("episodes", [])
    d.setdefault("characters", {})
    d.setdefault("locations", {})
    return d


def save(d: dict) -> None:
    from . import project as P
    DIR.mkdir(parents=True, exist_ok=True)
    P._write_json(_file(d["name"]), d)


def _meta(name: str) -> dict:
    from . import project as P
    return P._read(P.pdir(name) / "project.json")


def _set_meta(name: str, **kw) -> None:
    from . import project as P
    f = P.pdir(name) / "project.json"
    m = P._read(f)
    m.update(kw)
    P._write_json(f, m)


def series_of(name: str) -> str | None:
    try:
        s = _meta(name).get("series")
    except ValueError:
        return None
    return s if s and _file(s).exists() else None


def episodes(series: str) -> list[str]:
    from . import project as P
    return [e for e in load(series)["episodes"] if (P.pdir(e) / "project.json").exists()]


def info(name: str) -> dict | None:
    """Cho giao diện: bộ phim của dự án này, tập thứ mấy, các tập, số nhân vật / bối cảnh dùng chung."""
    s = series_of(name)
    if not s:
        return None
    d = load(s)
    eps = episodes(s)
    return {"name": s, "episode": eps.index(name) + 1 if name in eps else None, "episodes": eps,
            "characters": len(d["characters"]), "locations": len(d["locations"])}


# ------------------------------------------------------------------ tạo tập
def new_episode(name: str) -> str:
    """Tạo tập tiếp theo cho bộ phim của dự án `name`. Dự án chưa thuộc bộ nào -> lập bộ phim mới
    mang tên dự án, dự án hiện tại thành Tập 1. Trả về tên dự án của tập mới."""
    from . import project as P
    with _lock:
        s = series_of(name)
        if not s:
            s = name
            d = load(s)
            if name not in d["episodes"]:
                d["episodes"].insert(0, name)
            save(d)
            _set_meta(name, series=s)
            publish(name, propagate=False)
        d = load(s)
        d["episodes"] = episodes(s)
        n = len(d["episodes"]) + 1
        new = f"{s} - Tập {n}"
        while P.pdir(new).exists():
            n += 1
            new = f"{s} - Tập {n}"
        P.create(new)
        _set_meta(new, series=s, title=new)
        d["episodes"].append(new)
        save(d)
        for i, e in enumerate(d["episodes"]):
            _set_meta(e, episode=i + 1)
        return new


def join(name: str, series: str) -> None:
    """Đưa một dự án có sẵn vào bộ phim (làm tập cuối) và áp nhân vật / bối cảnh chung cho nó."""
    with _lock:
        if not _file(series).exists():
            raise ValueError("Không có bộ phim này")
        d = load(series)
        if name not in d["episodes"]:
            d["episodes"].append(name)
        save(d)
        _set_meta(name, series=series, episode=d["episodes"].index(name) + 1)
        apply(name)
        publish(name, propagate=False)


def leave(name: str) -> None:
    with _lock:
        s = series_of(name)
        if not s:
            return
        d = load(s)
        d["episodes"] = [e for e in d["episodes"] if e != name]
        save(d)
        _set_meta(name, series=None, episode=None)


def list_all() -> list[str]:
    return sorted(f.stem for f in DIR.glob("*.json")) if DIR.exists() else []


# ------------------------------------------------------------------ sổ chung <-> storyboard
def _bases(sb) -> list:
    return [c for c in sb.characters if "@" not in c.id]


def _shared_locs(sb) -> list:
    return [l for l in sb.locations if not re.fullmatch(r"s\d+_loc", l.id)]   # bối cảnh riêng 1 shot: không chung


def publish(name: str, propagate: bool = True) -> int:
    """Ghi nhân vật / bối cảnh của tập `name` vào sổ chung, rồi áp cho các tập khác. Trả về số tập được cập nhật."""
    from . import project as P
    s = series_of(name)
    if not s:
        return 0
    sb = P.load_sb(name)
    if sb is None:
        return 0
    with _lock:
        d = load(s)
        for c in _bases(sb):   # kể cả đám đông: các tập cùng một đạo quân thì cùng đồng phục
            if not c.asset_id:
                continue
            d["characters"][key(c.name)] = {"name": c.name, "asset_id": c.asset_id, "voice": c.voice,
                                            "gender": c.gender, "age": c.age, "role": c.role,
                                            "description": c.description[:300], "tags": list(c.tags or [])}
        for l in _shared_locs(sb):
            if l.asset_id:
                d["locations"][key(l.name)] = {"name": l.name, "asset_id": l.asset_id, "time_of_day": l.time_of_day,
                                               "description": l.description[:300]}
        if name not in d["episodes"]:
            d["episodes"].append(name)
        save(d)
        n = 0
        if propagate:
            for e in episodes(s):
                if e != name:
                    try:
                        n += apply(e)
                    except Exception:  # noqa: BLE001 — một tập lỗi không chặn các tập khác
                        log.warning("Không đồng bộ được tập %s", e, exc_info=True)
        return n


def apply(name: str) -> int:
    """Áp sổ chung vào một tập (asset + giọng nhân vật cùng tên, asset bối cảnh cùng tên). 1 nếu có thay đổi."""
    from . import asset_library as lib
    from . import project as P
    s = series_of(name)
    sb = P.load_sb(name) if s else None
    if sb is None:
        return 0
    d = load(s)
    chars, locs = set(lib.character_ids()), set(lib.location_ids())
    changed = False
    for c in _bases(sb):
        b = d["characters"].get(key(c.name))
        if not b or b.get("asset_id") not in chars:
            continue
        if c.asset_id != b["asset_id"] or c.gender != b.get("gender", c.gender):
            c.asset_id, c.asset_manual, c.gender = b["asset_id"], True, b.get("gender", c.gender)
            for cl in sb.characters:   # bản sao theo shot không đổi asset riêng, chỉ theo giới tính
                if cl.id.startswith(c.id + "@") and cl.gender != c.gender:
                    cl.voice = None
            changed = True
        if b.get("voice") and c.voice != b["voice"]:
            c.voice = b["voice"]
            for cl in sb.characters:
                if cl.id.startswith(c.id + "@") and cl.gender == c.gender:
                    cl.voice = b["voice"]
            changed = True
    for l in _shared_locs(sb):
        b = d["locations"].get(key(l.name))
        if b and b.get("asset_id") in locs and l.asset_id != b["asset_id"]:
            l.asset_id, l.time_of_day = b["asset_id"], b.get("time_of_day", l.time_of_day)
            meta = next((x for x in lib.catalog()["locations"] if x["id"] == l.asset_id), {})
            valid = set(meta.get("slots", [])) | {"left", "center", "right", "far_left", "far_right"}
            for sh in sb.shots:   # slot đặc thù của bối cảnh cũ (ngai vàng...) -> slot chung
                if sh.location == l.id:
                    for ci in sh.characters:
                        if ci.slot not in valid:
                            ci.slot = "center"
                            if ci.action == "sit":
                                ci.action = "idle"
            changed = True
    if changed:
        P.save_sb(name, sb)
    return int(changed)


def keep_for(name: str) -> tuple[dict, dict, dict]:
    """Cho bước tách kịch bản: (asset nhân vật theo tên, giọng theo tên, asset bối cảnh theo tên cảnh)."""
    s = series_of(name)
    if not s:
        return {}, {}, {}
    d = load(s)
    assets = {k: v["asset_id"] for k, v in d["characters"].items() if v.get("asset_id")}
    voices = {v["name"].lower(): v["voice"] for v in d["characters"].values() if v.get("voice")}
    locs = {k: v["asset_id"] for k, v in d["locations"].items() if v.get("asset_id")}
    return assets, voices, locs


def prompt_text(name: str) -> str:
    """Đoạn đưa vào prompt ChatGPT: nhân vật và bối cảnh đã có ở các tập khác của bộ phim."""
    s = series_of(name)
    if not s:
        return ""
    d = load(s)
    if not d["characters"] and not d["locations"]:
        return ""
    eps = episodes(s)
    no = eps.index(name) + 1 if name in eps else len(eps) + 1
    out = [f"PHIM NHIỀU TẬP — đây là tập {no} của bộ \"{s}\". Các tập phải đồng bộ:",
           "- Nhân vật đã xuất hiện ở tập khác: dùng ĐÚNG tên và mã asset dưới đây (không đổi cách gọi, không đổi asset).",
           "- Cảnh diễn ra ở nơi đã có: dùng ĐÚNG tên cảnh và asset dưới đây. Nơi mới thì đặt tên mới.",
           "- Nhân vật / nơi chốn mới của tập này thì khai báo như bình thường.",
           "Nhân vật đã có (tên · vai · asset):"]
    for v in list(d["characters"].values())[:80]:
        out.append(f"- {v['name']} · {(v.get('role') or v.get('description') or '')[:60]} · {v.get('asset_id')}")
    if d["locations"]:
        out.append("Bối cảnh đã có (tên cảnh · asset):")
        for v in list(d["locations"].values())[:60]:
            out.append(f"- {v['name']} · {v.get('asset_id')}")
    return "\n".join(out)


def overview(name: str) -> dict | None:
    """Cho giao diện: sổ chung kèm ảnh asset."""
    from . import asset_library as lib
    s = series_of(name)
    if not s:
        return None
    d = load(s)
    cat = lib.catalog()
    cl = {c["id"]: c for c in cat["characters"]}
    ll = {l["id"]: l for l in cat["locations"]}
    return {**(info(name) or {}),
            "all_series": list_all(),
            "characters": [{**v, "label": cl.get(v.get("asset_id"), {}).get("label", v.get("asset_id")),
                            "thumb": cl.get(v.get("asset_id"), {}).get("thumb")} for v in d["characters"].values()],
            "locations": [{**v, "label": ll.get(v.get("asset_id"), {}).get("label", v.get("asset_id")),
                           "thumb": ll.get(v.get("asset_id"), {}).get("thumb")} for v in d["locations"].values()]}


def forget(name: str, kind: str, item: str) -> None:
    """Bỏ một nhân vật / bối cảnh khỏi sổ chung (các tập giữ nguyên lựa chọn hiện tại, chỉ thôi đồng bộ)."""
    s = series_of(name)
    if not s:
        raise ValueError("Dự án không thuộc bộ phim nào")
    with _lock:
        d = load(s)
        d["characters" if kind == "character" else "locations"].pop(key(item), None)
        save(d)
