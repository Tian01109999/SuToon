"""Nhân vật chính phải NHẬN RA NGAY: tạo hình khác biệt đáng kể so với mọi nhân vật khác trong phim.

Máy rà công thức chibi của nhân vật chính (costumes._mains: AI chuyển thể gắn "main", không có thì người xuất hiện
nhiều nhất) với mọi nhân vật khác của dự án rồi chỉnh tối thiểu cho đủ các điều kiện:
- đầu trần hoặc mũ lộ tóc (không quấn khăn che mất kiểu tóc);
- KIỂU TÓC không ai khác trong phim có;
- KIỂU RÂU (nếu có râu) không ai khác trong phim có;
- một MÓN ĐỒ KÈM đặc trưng (kiếm, đại đao, quạt lông...) không ai khác mang.
Mắt, mày, nét trên mặt giữ nguyên (không cần nét riêng). Vai phụ / đám đông (bộ ảnh riêng của dự án) trùng tóc / râu
với nhân vật chính -> đổi tóc / râu của vai đó, giữ nét nhận diện của nhân vật chính.

Bộ ảnh riêng của dự án (ai_*, không phim ngoài bộ phim dùng) vẽ lại tại chỗ; bộ ảnh dùng chung -> vẽ bản riêng
cho dự án rồi gắn vào. Các giai đoạn trang phục của nhân vật vẽ lại theo khuôn mặt mới (mang theo món đồ đặc trưng).
project.json "distinct" ghi {nhân vật: bộ ảnh đã xét} — đổi bộ ảnh khác thì xét lại.
"""
from __future__ import annotations

import copy
import json
import logging

from .paths import CHARACTERS

log = logging.getLogger("sutoon.distinct")

HIDE_HATS = {"turban", "scarf", "headband", "hood", "kerchief"}
HAIR = {
    ("male", "child"): ["tuft", "fringe", "topknot", "spiky", "bob", "side_swept"],
    ("male", "old"): ["balding", "high_forehead", "long_wild", "messy_bun", "topknot", "low_tail", "half_up", "long_slick",
                      "ribbon_bun"],
    ("male", ""): ["ponytail", "side_locks", "half_up", "ribbon_bun", "side_swept", "spiky", "messy_bun", "topknot", "long_wild",
                   "wild", "low_tail", "crop", "long_fringe", "long_slick", "slick", "fringe", "curly"],
    ("female", "child"): ["twin_buns", "bob", "loops", "braids", "tuft"],
    ("female", "old"): ["side_bun", "coiled", "low_tail", "bun_f", "high_bun"],
    ("female", ""): ["high_bun", "loops", "side_braid", "long_waves", "braids", "long_center", "bun_f", "coiled", "ponytail",
                     "twin_buns", "side_bun", "half_up", "long_slick", "bob"],
}
BEARD = {"military": ["full", "sideburns", "tiger", "fork", "mustache_goatee", "walrus", "curled", "braided", "long", "stubble",
                      "goatee", "mustache", "flowing", "thin3"],
         "civil": ["thin3", "long", "fork", "goatee", "mustache_goatee", "flowing", "curled", "walrus", "mustache", "stubble",
                   "full", "sideburns", "tiger", "braided"]}
MILITARY = {"armor", "robe_armor", "plate"}
WEAPONS = ["sword", "guandao", "halberd", "snake_spear", "spear"]
ITEMS = {"military": ["guandao", "halberd", "snake_spear", "spear", "sword"],
         "civil": ["fan", "sword"], "female": ["sword", "fan"]}
NO_ITEM_STAGE = ("tu_nhan", "nha_su")   # giai đoạn bị bắt / xuất gia: không mang đồ đặc trưng


def _recipe(aid: str) -> dict | None:
    try:
        d = json.loads((CHARACTERS / aid / "character.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    r = d.get("recipe")
    return r if r and "outfit" in r else None


def _trait(r: dict) -> dict:
    return {"hair": (r.get("hair") or {}).get("style"), "eyes": r.get("eyes"), "brows": r.get("brows"),
            "adorn": set(r.get("adorn") or []), "extras": set(r.get("extras") or []),
            "skin": r.get("skin"), "beard": r.get("beard")}


def _others(sb, cid: str) -> list[tuple[str, dict]]:
    """(tên, công thức gốc) của mọi nhân vật khác trong phim có bộ ảnh chibi (kể cả đám đông)."""
    out, seen = [], set()
    for c in sb.characters:
        base = c.id.split("@")[0]
        if base == cid or not c.asset_id or c.asset_id in seen:
            continue
        seen.add(c.asset_id)
        r = _recipe(c.asset_id)
        if r:
            out.append((c.name, r))
    return out


def _get(r: dict, key: str):
    return (r.get("hair") or {}).get("style") if key == "hair" else (r.get("beard") or "none")


def _set(r: dict, key: str, v: str) -> None:
    if key == "hair":
        r.setdefault("hair", {})["style"] = v
    else:
        r["beard"] = v


def _pick(cands: list[str], used: set, keep: str | None = None) -> str | None:
    if keep and keep not in used:
        return keep
    return next((x for x in cands if x not in used), None)


def plan_fix(cd, rec: dict, others: list[dict], reserved: set[str] = frozenset()) -> tuple[dict, list[str]]:
    """Chỉnh công thức `rec` của nhân vật chính `cd` cho khác `others` (công thức các nhân vật khác).
    `reserved`: nét đã dành cho nhân vật chính khác (tóc / nét riêng / đồ kèm). Trả về (công thức mới, mô tả thay đổi)."""
    r = copy.deepcopy(rec)
    ch: list[str] = []
    g = cd.gender if cd.gender in ("male", "female") else "male"
    age = cd.age if cd.age in ("child", "old") else ""
    ot = [_trait(o) for o in others]
    # 1) mũ che tóc -> đầu trần
    hat = r.get("hat") or {}
    if hat.get("style") in HIDE_HATS:
        r["hat"] = {"style": "none"}
        ch.append("bỏ khăn che tóc")
    # 2) kiểu tóc riêng
    used = {t["hair"] for t in ot} | {x[5:] for x in reserved if x.startswith("hair:")}
    cur = (r.get("hair") or {}).get("style")
    if cur in used or cur == "bald" and g == "female":
        new = _pick(HAIR.get((g, age)) or HAIR[(g, "")], used) or _pick(HAIR[(g, "")], used)
        if new and new != cur:
            r.setdefault("hair", {})["style"] = new
            ch.append(f"kiểu tóc riêng ({new})")
    # 3) kiểu râu riêng (chỉ khi có râu: nhân vật trẻ không râu giữ nguyên)
    beard = r.get("beard") or "none"
    if g == "male" and beard != "none":
        used = {t["beard"] for t in ot} | {x[6:] for x in reserved if x.startswith("beard:")}
        if beard in used:
            kind = "military" if (r.get("outfit") or {}).get("style") in MILITARY else "civil"
            nb = _pick(BEARD[kind], used)
            if nb:
                r["beard"] = nb
                ch.append(f"kiểu râu riêng ({nb})")
    # 4) món đồ kèm đặc trưng không ai mang
    taken = set().union(*(t["extras"] for t in ot)) | {x[6:] for x in reserved if x.startswith("extra:")}
    ex = list(r.get("extras") or [])
    if not any(x in ITEMS["military"] + ITEMS["civil"] and x not in taken for x in ex):
        kind = "female" if g == "female" else "military" if (r.get("outfit") or {}).get("style") in MILITARY else "civil"
        it = _pick(ITEMS[kind], taken) or _pick(ITEMS["military"] + ITEMS["civil"], taken)
        if it:
            if any(x in WEAPONS for x in ex) and it in WEAPONS:   # một món vũ khí: thay món đang trùng
                ex = [x for x in ex if x not in WEAPONS]
            r["extras"] = (ex + [it])[-3:]
            ch.append(f"đồ kèm đặc trưng ({it})")
    return r, ch


def signature(rec: dict, others: list[dict]) -> dict:
    """Nét riêng của nhân vật chính (để mang sang các giai đoạn + dặn AI không dùng cho nhân vật mới)."""
    ot = [_trait(o) for o in others]
    extras = set().union(*(t["extras"] for t in ot)) if ot else set()
    return {"hair": (rec.get("hair") or {}).get("style"), "beard": rec.get("beard") or "none",
            "extra": next((x for x in rec.get("extras") or [] if x in ITEMS["military"] + ITEMS["civil"]
                           and x not in extras), None)}


# ------------------------------------------------------------------ áp vào dự án
def _exclusive(project: str, aid: str) -> bool:
    """Bộ ảnh chỉ dự án này (và các tập cùng bộ phim) dùng -> vẽ lại tại chỗ được."""
    if not aid.startswith("ai_"):
        return False
    from . import project as P
    from . import series as S
    ser = S.series_of(project)
    mine = (set(S.episodes(ser)) | {project}) if ser else {project}
    root = P.pdir(project).parent
    pat = f'"{aid}"'
    for f in root.glob("*/storyboard.json"):
        if f.parent.name in mine:
            continue
        try:
            if pat in f.read_text(encoding="utf-8"):
                return False
        except OSError:
            continue
    return True


def _render(aid: str, rec: dict, note: str) -> None:
    from .render import chibi
    d = json.loads((CHARACTERS / aid / "character.json").read_text(encoding="utf-8"))
    prov = dict(d.get("provenance") or {})
    prov["distinct"] = note
    chibi.make_character(aid, rec, CHARACTERS, d.get("profile") or {}, prov)


def _fresh_id(root: str, project: str) -> str:
    from .costumes import _slug
    base = f"{root if root.startswith('ai_') else 'ai_' + root}_{_slug(project)[:12]}"
    aid, n = base, 2
    while (CHARACTERS / aid).exists():
        aid, n = f"{base}_{n}", n + 1
    return aid


def pending(project: str) -> list[str]:
    from . import project as P
    from .costumes import _mains
    try:
        sb = P.load_sb(project)
    except (OSError, ValueError):
        return []
    if sb is None:
        return []
    memo = P._read(P.pdir(project) / "project.json").get("distinct") or {}
    return [c.id for c in _mains(sb) if memo.get(c.id) != c.asset_id and _recipe(c.asset_id)]


def apply(project: str, cids: list[str] | None = None, on_msg=None) -> list[dict]:
    """Chỉnh tạo hình các nhân vật chính cho khác biệt. Trả về [{name, changes}] (chỉ người có thay đổi)."""
    from . import asset_library as lib
    from . import project as P
    from .costumes import FACE_KEYS, _mains
    sb = P.load_sb(project)
    if sb is None:
        return []
    todo = cids if cids is not None else pending(project)
    mains = [c for c in _mains(sb) if c.id in todo]
    reserved: set[str] = set()
    out = []
    for cd in mains:
        rec = _recipe(cd.asset_id)
        if rec is None:
            continue
        # tóc / râu là nét nhận diện: vai phụ / đám đông (bộ ảnh riêng của dự án) trùng -> đổi tóc / râu vai đó,
        # giữ nguyên của nhân vật chính
        main_ids = {c.id for c in _mains(sb)}
        for key in ("hair", "beard"):
            val = _get(rec, key)
            if key == "beard" and val == "none":
                continue
            clash = [c for c in sb.characters if "@" not in c.id and c.id != cd.id and c.asset_id
                     and c.asset_id != cd.asset_id and _get(_recipe(c.asset_id) or {}, key) == val]
            if not clash or f"{key}:{val}" in reserved or not all(
                    c.id not in main_ids and _exclusive(project, c.asset_id) for c in clash):
                continue
            avoid = {val} | {x.split(":", 1)[1] for x in reserved if x.startswith(key + ":")} | {
                _get(_recipe(m.asset_id) or {}, key) for m in _mains(sb) if m.asset_id}
            for c in clash:
                r2 = copy.deepcopy(_recipe(c.asset_id))
                g2 = c.gender if c.gender in ("male", "female") else "male"
                a2 = c.age if c.age in ("child", "old") else ""
                if key == "hair":
                    nv = _pick(HAIR.get((g2, a2)) or HAIR[(g2, "")], avoid) or _pick(HAIR[(g2, "")], avoid)
                else:
                    kind = "military" if (r2.get("outfit") or {}).get("style") in MILITARY else "civil"
                    nv = _pick(BEARD[kind], avoid) or "none"
                if not nv:
                    continue
                what = "kiểu tóc" if key == "hair" else "kiểu râu"
                if on_msg:
                    on_msg(f"Đang đổi {what} {c.name} (trùng nhân vật chính {cd.name})…")
                _set(r2, key, nv)
                _render(c.asset_id, r2, f"Đổi {what} để khác nhân vật chính {cd.name}")
                for st in c.stages:
                    vr = _recipe(st.asset_id) if st.asset_id != c.asset_id else None
                    if vr and _exclusive(project, st.asset_id):
                        vr = copy.deepcopy(vr)
                        _set(vr, key, nv)
                        _render(st.asset_id, vr, f"Đổi {what} để khác nhân vật chính {cd.name}")
                out.append({"name": c.name, "changes": [f"đổi {what} sang {nv} (trùng {cd.name})"]})
            if hasattr(lib, "invalidate"):
                lib.invalidate()
        others = [r for _n, r in _others(sb, cd.id)]
        new, changes = plan_fix(cd, rec, others, reserved)
        sig = signature(new, others)
        reserved |= {f"hair:{sig['hair']}"} | ({f"beard:{sig['beard']}"} if sig["beard"] != "none" else set()) | (
            {f"extra:{sig['extra']}"} if sig["extra"] else set())
        aid = old_aid = cd.asset_id
        if changes:
            if on_msg:
                on_msg(f"Đang vẽ lại {cd.name} cho khác biệt: {', '.join(changes)}…")
            note = "Nhân vật chính: " + ", ".join(changes)
            if _exclusive(project, aid):
                _render(aid, new, note)
            else:   # bộ ảnh dùng chung với phim khác: vẽ bản riêng cho dự án rồi gắn vào
                from .render import chibi
                d = json.loads((CHARACTERS / aid / "character.json").read_text(encoding="utf-8"))
                naid = _fresh_id(aid.split("__")[0], project)
                new = {**new, "id": naid}
                chibi.make_character(naid, new, CHARACTERS, copy.deepcopy(d.get("profile") or {}),
                                     {"kind": "ai_recipe", "generator": "sutoon.distinct", "from": aid,
                                      "project": project, "distinct": note})
                sh = next((s for s in sb.shots for c in s.characters if c.id.split("@")[0] == cd.id), None)
                if sh is not None:
                    ci = next(c for c in sh.characters if c.id.split("@")[0] == cd.id)
                    P.replace(project, sh.id, "character", naid, ci.id, "all")
                aid = naid
            out.append({"name": cd.name, "changes": changes})
        # các giai đoạn trang phục: cùng khuôn mặt / tóc với bộ ảnh gốc hiện tại + món đồ đặc trưng
        note = "Nhân vật chính: " + (", ".join(changes) or "đồng bộ khuôn mặt với bộ ảnh gốc")
        sb = P.load_sb(project)
        cd = sb.character(cd.id)
        moved = False
        for st in cd.stages:
            if st.asset_id == old_aid and aid != old_aid:   # giai đoạn "trang phục gốc" -> bộ ảnh gốc mới
                st.asset_id, moved = aid, True
                continue
            if st.asset_id == aid or not (CHARACTERS / st.asset_id).exists():
                continue
            vr0 = _recipe(st.asset_id)
            if vr0 is None:
                continue
            vr = copy.deepcopy(vr0)
            vr.update({k: copy.deepcopy(new[k]) for k in FACE_KEYS if k in new})
            ex = list(vr.get("extras") or [])
            if sig["extra"] and sig["extra"] not in ex and st.costume not in NO_ITEM_STAGE:
                if sig["extra"] in WEAPONS:
                    ex = [x for x in ex if x not in WEAPONS]
                ex = (ex + [sig["extra"]])[-3:]
            vr["extras"] = ex
            if vr == vr0:
                continue
            if _exclusive(project, st.asset_id):
                _render(st.asset_id, vr, note)
            else:   # bộ ảnh giai đoạn dùng chung với phim khác: vẽ bản riêng, không vẽ đè
                from .render import chibi
                d = json.loads((CHARACTERS / st.asset_id / "character.json").read_text(encoding="utf-8"))
                nid = _fresh_id(st.asset_id, project)
                chibi.make_character(nid, {**vr, "id": nid}, CHARACTERS, copy.deepcopy(d.get("profile") or {}),
                                     {**(d.get("provenance") or {}), "from": st.asset_id, "project": project,
                                      "distinct": note})
                st.asset_id, moved = nid, True
        if moved:
            P.save_sb(project, sb)
        if hasattr(lib, "invalidate"):
            lib.invalidate()
        f = P.pdir(project) / "project.json"
        meta = P._read(f)
        meta["distinct"] = {**(meta.get("distinct") or {}), cd.id: aid}
        P._write_json(f, meta)
        sb = P.load_sb(project)
    return out


def prompt_hint(project: str) -> str:
    """Dặn AI khi vẽ nhân vật mới cho dự án: nét riêng của nhân vật chính không được dùng lại, và tổ hợp mặt / tóc
    của các nhân vật đã có."""
    from . import project as P
    from .costumes import _mains
    try:
        sb = P.load_sb(project)
    except (OSError, ValueError):
        return ""
    if sb is None:
        return ""
    lines = []
    mains = {c.id for c in _mains(sb)}
    for c in sb.characters:
        if "@" in c.id or not c.asset_id:
            continue
        r = _recipe(c.asset_id)
        if not r:
            continue
        t = _trait(r)
        lines.append(f"- {'★ NHÂN VẬT CHÍNH ' if c.id in mains else ''}{c.name}: tóc {t['hair']}, mắt {t['eyes']}, "
                     f"râu {t['beard']}, "
                     f"đồ kèm {','.join(t['extras']) or 'không'}")
    if not lines:
        return ""
    return "\n".join(["NHÂN VẬT ĐÃ CÓ TRONG PHIM — nhân vật mới phải KHÁC RÕ: không dùng kiểu tóc, kiểu râu, đồ kèm",
                      "đặc trưng của nhân vật chính (★); hạn chế trùng tổ hợp kiểu tóc + râu với người khác:", *lines[:40]])


MAIN_NOTE = ("NHÂN VẬT CHÍNH của phim — phải nhận ra ngay giữa mọi nhân vật khác, chủ yếu nhờ KIỂU TÓC và KIỂU RÂU "
             "(nếu có râu) không ai trong phim có, cùng một món đồ kèm đặc trưng (kiếm, đại đao, kích, quạt lông...); "
             "đầu trần hoặc mũ lộ tóc. Mắt, mày tự nhiên theo mô tả, không cần nét riêng trên mặt. ")


def is_main(project: str, cid: str) -> bool:
    from . import project as P
    from .costumes import _mains
    try:
        sb = P.load_sb(project)
    except (OSError, ValueError):
        return False
    return sb is not None and any(c.id == cid for c in _mains(sb))

