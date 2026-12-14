"""Hai người cùng nằm trong 1 shot: nằm đè lên nhau hoặc nằm cạnh nhau (cùng giường) — dùng cho mọi phim.

AI thường để mỗi người nằm ở 1 slot (left / right), quay đầu ngược nhau. Module chỉ đọc dữ liệu storyboard và trả về
các cặp (người dưới / người trước, người trên / người sau, kiểu):
  - "stack": lời kể / tư thế "đè lên", "nằm đè", "nằm trên người"… -> cùng chiều, người trên nhô cao nửa thân, vẽ đè;
  - "beside" (mặc định khi 2 người cùng nằm: bạn bè nằm cạnh nhau, cùng bất tỉnh, nằm trên cỏ…) -> cùng chiều,
    người sau lùi 1 lớp, sát nhau / chung chỗ nằm;
  - cả hai nằm trên giường / chõng / sofa: chỉ ghép khi có dấu hiệu nằm chung — "nằm cạnh nhau", "ôm nhau ngủ",
    "cùng giường", "vợ chồng"… (shot này hoặc shot lân cận cùng bối cảnh) hoặc hai nhân vật là vợ chồng / người yêu
    (tên / vai: "Vợ ông Dũng" ↔ "Trưởng thôn Dũng"); ký túc xá, phòng bệnh… có thể mỗi người một giường;
  - "giường bên kia", "giường đối diện", "giường khác"… -> mỗi người một chỗ, không ghép.
Compositor dời người thứ hai theo người thứ nhất; film.shot_hash dùng cùng kết quả để chỉ dựng lại shot liên quan.
"""
from __future__ import annotations

import re

from ..schema import CharacterInShot, Shot, Storyboard

VERSION = 2
LYING = frozenset({"lie", "sleep", "dead"})
CONTEXT_SHOTS = 3        # số shot trước / sau cùng bối cảnh được xét lời kể

STACK = re.compile(r"đè lên|nằm đè|(?<!\w)đè(?!\w)|nằm trên người|nằm chồng lên|úp lên người", re.I)
TOGETHER = re.compile(r"nằm cạnh nhau|nằm bên nhau|ngủ cạnh nhau|ôm nhau|cùng giường|chung giường|chung chăn|"
                      r"chung một giường|nằm (?:sát |ngay )?(?:bên )?cạnh|ngủ (?:bên )?cạnh|nằm sát|"
                      r"(?<!\w)vợ chồng|ôm .{0,12}ngủ|gối đầu lên|giường đôi|"
                      # tiếng Thái (viết liền, không đặt ranh giới từ)
                      r"นอนด้วยกัน|นอนข้างกัน|นอนเคียงกัน|นอนเคียงข้าง|กอดกัน|เตียงเดียวกัน|"
                      r"สองสามีภรรยา|สองผัวเมีย|เตียงคู่", re.I)
APART = re.compile(r"giường bên kia|giường đối diện|giường khác|giường bên cạnh|giường tầng|mỗi người một giường|"
                   r"hai giường|các giường|giường của (?:mình|cô|anh|chị|em)", re.I)
# nằm trên chỗ nằm riêng (giường / chõng / sofa…): có thể mỗi người một giường -> cần dấu hiệu nằm chung
BED_WORDS = re.compile(r"giường|chõng|sofa|sô pha|ghế dài|nệm|đệm|võng|phản|sập|cáng|băng ca", re.I)
COUPLE = re.compile(r"(?<!\w)(?:vợ|chồng|người yêu|bạn trai|bạn gái|bồ|người tình|nhân tình)(?!\w)", re.I)
COUPLE_TH = re.compile(r"ภรรยา|ภริยา|เมีย|สามี|ผัว|แฟน|คู่รัก|คู่หมั้น|คนรัก")
TITLES = {"ông", "bà", "anh", "chị", "cô", "chú", "bác", "em", "thầy", "trưởng", "thôn", "bé", "cậu", "dì", "mợ",
          "lão", "của", "và", "người", "bố", "mẹ", "cha", "con"}

# vị trí (theo chiều cao người h / độ dày thân khi nằm)
BESIDE_BACK = 0.13       # người sau lùi lên (y nhỏ hơn) theo chiều cao -> vẽ trước, như nằm phía trong giường;
                         # đủ để thấy đầu + vai người phía trong (thân nằm dày ~0.3 chiều cao)
BESIDE_SHIFT = 0.05      # lệch ngang nhẹ về phía đầu để hai đầu không trùng khít
STACK_LIFT = 0.55        # người trên nâng lên theo độ dày thân người dưới


def _name(tok: str) -> str:
    """Tên trong regex: ranh giới từ cho tên Latin/Việt, không ranh giới cho tên Thái (viết liền)."""
    from .. import lang
    return lang.name_pattern(tok)


def _name_tokens(sb: Storyboard, cid: str) -> list[str]:
    c = sb.character(cid)
    from .. import lang
    name = c.name if c and c.name else cid.replace("_", " ")
    words = lang.WORD_TH.findall(name) if lang.is_thai(name) else re.findall(r"\w+", name)
    return [w for w in words if len(w) >= 2 and w.lower() not in TITLES]


def couple(sb: Storyboard, a: str, b: str) -> bool:
    """a là vợ / chồng / người yêu của b (hoặc ngược lại) theo tên + vai trong danh sách nhân vật."""
    for x, y in ((a, b), (b, a)):
        cx = sb.character(x)
        if not cx:
            continue
        own = f"{cx.name or ''} {cx.role or ''}"
        for tok in _name_tokens(sb, y):
            if re.search(rf"{COUPLE.pattern}\s+(?:\S+\s+){{0,2}}?{_name(tok)}", own, re.I):
                return True
            # "ภรรยาผู้ใหญ่สมชาย" ↔ "ผู้ใหญ่สมชาย" (tiếng Thái viết liền)
            if re.search(rf"(?:{COUPLE_TH.pattern})\s*(?:ของ\s*)?{_name(tok)}", own):
                return True
    return False


def _asset_id(shot: Shot, sb: Storyboard) -> str:
    ldef = sb.location(shot.location)
    return (ldef.asset_id or shot.location) if ldef else shot.location


def same_spot(shot: Shot, sb: Storyboard, a: CharacterInShot, b: CharacterInShot) -> bool:
    """Cả hai nằm trên giường và bối cảnh chỉ có 1 chỗ nằm vẽ sẵn -> compositor sẽ đặt cả hai vào cùng chỗ đó,
    nên phải ghép (cùng chiều) thay vì chồng khít ngược chiều nhau."""
    from . import lie_spots
    if not lie_spots.spot_for(_asset_id(shot, sb)):
        return False
    lines = " ".join(ln.text for ln in shot.lines)
    return all(lie_spots.wants_bed(c.action, f"{c.pose or ''} {lines}") for c in (a, b))


def _text(shot: Shot) -> str:
    return " ".join([ln.text for ln in shot.lines] + [shot.subtitle or ""] + [c.pose or "" for c in shot.characters])


def _context(shot: Shot, sb: Storyboard) -> str:
    idx = next((i for i, s in enumerate(sb.shots) if s.id == shot.id), None)
    if idx is None:
        return ""
    near = sb.shots[max(0, idx - CONTEXT_SHOTS): idx] + sb.shots[idx + 1: idx + 1 + CONTEXT_SHOTS]
    return " ".join(_text(s) for s in near if s.location == shot.location)


def _own(shot: Shot, sb: Storyboard, c: CharacterInShot) -> str:
    """pose + lời kể ngay sau tên nhân vật."""
    parts = [c.pose or ""]
    toks = _name_tokens(sb, c.id)
    for ln in shot.lines:
        for t in toks:
            for m in re.finditer(_name(t), ln.text, re.I):
                parts.append(ln.text[m.end(): m.end() + 50])
    return " ".join(parts)


def pairs(shot: Shot, sb: Storyboard) -> list[tuple[str, str, str]]:
    """[(id người dưới / trước, id người trên / sau, 'stack' | 'beside')]; mỗi người thuộc tối đa 1 cặp."""
    if shot.location.startswith("insert:"):
        return []
    from .interact import linked_ids
    skip = linked_ids(shot)          # cặp tương tác người dùng chọn (bế ngang…): không ghép nằm cạnh
    lying = [c for c in shot.characters if c.action in LYING and c.id not in skip]
    if len(lying) < 2:
        return []
    here = _text(shot)
    ctx = _context(shot, sb)
    if APART.search(here) or (APART.search(ctx) and not TOGETHER.search(here) and not STACK.search(here)):
        return []
    out: list[tuple[str, str, str]] = []
    used: set[str] = set()
    for i, a in enumerate(lying):
        for b in lying[i + 1:]:
            if a.id in used or b.id in used:
                continue
            if STACK.search(here):
                tops = [c for c in (a, b) if STACK.search(_own(shot, sb, c))]
                if len(tops) != 1:
                    ga, gb = sb.character(a.id), sb.character(b.id)
                    male_a = bool(ga and ga.gender == "male")
                    male_b = bool(gb and gb.gender == "male")
                    tops = [a] if male_a and not male_b else [b]
                top = tops[0]
                bottom = b if top is a else a
                out.append((bottom.id, top.id, "stack"))
            elif (TOGETHER.search(here) or TOGETHER.search(ctx) or couple(sb, a.id, b.id)
                  or same_spot(shot, sb, a, b)):
                out.append((a.id, b.id, "beside"))
            elif not (BED_WORDS.search(a.pose or "") or BED_WORDS.search(b.pose or "")):
                # mặc định: cùng nằm trong 1 khung (bạn bè nằm cạnh nhau, cùng bất tỉnh, nằm trên cỏ…) -> sát nhau
                out.append((a.id, b.id, "beside"))
            else:
                continue
            used.update((a.id, b.id))
    return out
