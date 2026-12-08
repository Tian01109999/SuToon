"""Kho assets của SửToon: liệt kê nhân vật / bối cảnh / ảnh chèn (cho UI + gán tự động) và kiểm tra storyboard."""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

from .paths import CHARACTERS, INSERTS, LOCATIONS, PROPS
from .schema import Storyboard

log = logging.getLogger("sutoon.library")


def _read(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _stamp() -> float:
    best = 0.0
    for d in (CHARACTERS, LOCATIONS, INSERTS, PROPS):
        try:
            best = max(best, d.stat().st_mtime, *(p.stat().st_mtime for p in d.iterdir()))
        except (OSError, ValueError):
            pass
    return best


def _ai(d: dict, f: Path) -> dict:
    """Tài nguyên do ChatGPT tạo (mã ai_*): đánh dấu + mô tả gốc (để làm lại) + phiên bản ảnh (tránh cache)."""
    if (d.get("provenance") or {}).get("kind") != "ai_recipe":
        return {}
    rec = d.get("recipe") or {}
    try:
        v = int(f.stat().st_mtime)
    except OSError:
        v = 0
    return {"ai": True, "request": str(rec.get("request") or ""), "project": str(rec.get("project") or ""), "v": v}


@lru_cache(maxsize=4)
def _catalog(_stamp_v: float) -> dict:
    chars, locs, ins = [], [], []
    for f in sorted(CHARACTERS.glob("*/character.json")):
        d = _read(f)
        prof = d.get("profile", {})
        chars.append({"id": f.parent.name, "label": prof.get("label", f.parent.name), "era": prof.get("era", ""),
                      "roles": prof.get("roles", []), "tags": prof.get("tags", []),
                      "gender": prof.get("gender", "male"), "age": prof.get("age", "adult"),
                      "thumb": f"/assets/characters/{f.parent.name}/preview.png", **_ai(d, f)})
    for f in sorted(LOCATIONS.glob("*/location.json")):
        d = _read(f)
        prof = d.get("profile", {})
        locs.append({"id": f.parent.name, "label": prof.get("label", d.get("name", f.parent.name)),
                     "base": prof.get("base", f.parent.name.split("__")[0]), "variant": prof.get("variant", ""),
                     "era": prof.get("era", ""), "tags": prof.get("tags", []), "time_of_day": d.get("time_of_day", "day"),
                     "slots": sorted((d.get("slots") or {}).keys()),
                     "thumb": f"/assets/locations/{f.parent.name}/thumb.png", **_ai(d, f)})
    for f in sorted(INSERTS.glob("*.json")):
        d = _read(f)
        ins.append({"id": f.stem, "label": d.get("label", f.stem), "tags": d.get("tags", []),
                    "thumb": f"/assets/inserts/thumbs/{f.stem}.png", **_ai(d, f)})
    props = []
    for f in sorted(PROPS.glob("*.json")) if PROPS.exists() else []:
        d = _read(f)
        props.append({"id": f.stem, "label": d.get("label", f.stem), "tags": d.get("tags", []),
                      "thumb": f"/assets/props/thumbs/{f.stem}.png", **_ai(d, f)})
    return {"characters": chars, "locations": locs, "inserts": ins, "props": props}


def prop_ids() -> set[str]:
    return {p["id"] for p in catalog()["props"]}


def catalog() -> dict:
    return _catalog(_stamp())


def character_ids() -> set[str]:
    return {c["id"] for c in catalog()["characters"]}


def location_ids() -> set[str]:
    return {l["id"] for l in catalog()["locations"]}


def insert_ids() -> set[str]:
    return {i["id"] for i in catalog()["inserts"]}


def validate(sb: Storyboard) -> None:
    """Báo lỗi rõ ràng nếu shot dùng asset không có trong kho (không dựng bằng asset sai)."""
    chars, locs, ins = character_ids(), location_ids(), insert_ids()
    missing = []
    for sh in sb.shots:
        if sh.location.startswith("insert:"):
            if sh.location[7:] not in ins:
                missing.append(f"{sh.id}: ảnh chèn '{sh.location[7:]}'")
        else:
            ld = sb.location(sh.location)
            lid = (ld.asset_id or sh.location) if ld else sh.location
            if lid not in locs:
                missing.append(f"{sh.id}: bối cảnh '{lid}'")
        for ci in sh.characters:
            cd = sb.character(ci.id)
            aid = (cd.asset_id or ci.id) if cd else ci.id
            if aid not in chars:
                missing.append(f"{sh.id}: nhân vật '{aid}'")
    if missing:
        raise ValueError("Thiếu asset trong kho — " + "; ".join(missing[:8]))
