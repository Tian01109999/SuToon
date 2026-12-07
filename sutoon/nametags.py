"""Thẻ tên nhân vật (overlay "nametag"): giới thiệu mỗi nhân vật một lần, khi họ xuất hiện rõ mặt lần đầu.

Chỉ nhân vật CHÍNH và QUAN TRỌNG có thẻ tên:
- GPT đánh dấu mức độ (CharacterDef.tags: main / supporting / minor / crowd): chỉ main + supporting;
- kịch bản tách offline (không có đánh dấu): nhân vật xuất hiện >= 2 shot, hoặc có thoại và là vai xuất hiện
  nhiều nhất; vai đám đông ("Quân Nam Hán", "Dân làng"...) và người hầu, lính vô danh không gắn thẻ;
- vị trí = shot đầu tiên nhân vật có mặt mà không phải toàn cảnh (wide) và không trùng thẻ chương; không có thì
  shot đầu tiên nhân vật có mặt;
- mỗi shot tối đa 2 thẻ (3 thẻ trở lên chồng nhau) — nhân vật dư được giới thiệu ở lần xuất hiện kế tiếp;
- dòng phụ = danh xưng ngắn (CharacterDef.role do GPT đặt) hoặc vế đầu mô tả, tối đa ~32 ký tự.
Thẻ tự động được đánh dấu data.auto = True và được tính lại mỗi khi storyboard đổi; thẻ người dùng tự đặt được giữ.
"""
from __future__ import annotations

import re

from .schema import Overlay, Storyboard

CROWD = re.compile(r"^(quân|lính|binh|dân|các|đám|bọn|lũ|toán|đoàn|đội|thủy quân|thuỷ quân|nghĩa quân|quần thần|"
                   r"bá quan|văn võ|cung nữ|thị vệ|người dân|dân chúng|tướng sĩ|binh sĩ)\b", re.I)
MINOR = re.compile(r"^(nội thị|thái giám|người hầu|gia nhân|gia đinh|thị nữ|tì nữ|tỳ nữ|nô tì|nô tỳ|lính|"
                   r"tên lính|người lính|sứ giả|lính truyền tin|người đưa tin|phu|chủ quán|ông lão|bà lão|"
                   r"cô gái|chàng trai|đứa trẻ|em bé|người dân|lão nông)", re.I)
MAX_PER_SHOT = 2
LEVELS = ("main", "supporting", "minor", "crowd")


def level(cd) -> str | None:
    return next((t for t in (cd.tags or []) if t in LEVELS), None)


def important(sb: Storyboard) -> set[str]:
    """id gốc các nhân vật được gắn thẻ tên."""
    appear: dict[str, int] = {}
    lines: dict[str, int] = {}
    for sh in sb.shots:
        for b in {c.id.split("@")[0] for c in sh.characters}:
            appear[b] = appear.get(b, 0) + 1
        for ln in sh.lines:
            b = ln.speaker.split("@")[0]
            lines[b] = lines.get(b, 0) + 1
    chars = [c for c in sb.characters if "@" not in c.id]
    if any(level(c) for c in chars):
        return {c.id for c in chars if level(c) in ("main", "supporting") and not is_crowd(c.name)}
    out: set[str] = set()
    top = max(appear.values(), default=0)
    for c in chars:
        n = appear.get(c.id, 0)
        if not n or is_crowd(c.name) or MINOR.match(c.name.strip()):
            continue
        if n >= 2 or (lines.get(c.id) and n == top):
            out.add(c.id)
    return out


def is_crowd(name: str) -> bool:
    return bool(CROWD.match((name or "").strip()))


def display_name(name: str) -> str:
    n = (name or "").strip()
    return n[:1].upper() + n[1:]


def role_line(desc: str | None, name: str, limit: int = 32) -> str | None:
    """Vế đầu của danh xưng/mô tả, ngắn gọn, viết hoa chữ đầu; bỏ nếu chỉ lặp lại tên."""
    d = re.split(r"[,;.(\n]", (desc or "").strip())[0].strip(" -–:")
    if not d or d.lower() == (name or "").lower():
        return None
    # mô tả dài kiểu "Vị hầu trẻ tuổi bị quân Thánh Dực giữ lại..." -> lấy phần danh xưng trước mệnh đề phụ
    if len(d) > limit:
        head = re.split(r"\s(?:bị|được|có|đang|đã|chủ trì|là|của|người|từng|cùng|trong|ở|tại)\s", d, maxsplit=1)[0]
        if len(head.split()) >= 2:
            d = head
    if len(d) > limit:
        d = d[:limit - 1].rsplit(" ", 1)[0] + "…"
    return d[:1].upper() + d[1:]


def refresh(sb: Storyboard) -> None:
    for sh in sb.shots:
        sh.overlays = [o for o in sh.overlays if not (o.kind == "nametag" and (o.data or {}).get("auto"))]
    manual = {(o.character_id or "").split("@")[0] for sh in sb.shots for o in sh.overlays if o.kind == "nametag"}

    appear: dict[str, list[int]] = {}
    for i, sh in enumerate(sb.shots):
        for c in sh.characters:
            appear.setdefault(c.id.split("@")[0], []).append(i)

    def good(i: int) -> bool:
        sh = sb.shots[i]
        return sh.framing != "wide" and not any(o.kind == "chapter_card" for o in sh.overlays)

    keep = important(sb)
    count: dict[int, int] = {}
    order = sorted(appear, key=lambda b: appear[b][0])
    for base in order:
        cd = sb.character(base)
        shots = appear[base]
        if cd is None or base in manual or base not in keep:
            continue
        prefer = [i for i in shots if good(i)] + [i for i in shots if not good(i)]
        idx = next((i for i in prefer if count.get(i, 0) < MAX_PER_SHOT), None)
        if idx is None:
            continue
        count[idx] = count.get(idx, 0) + 1
        sh = sb.shots[idx]
        cid = next(c.id for c in sh.characters if c.id.split("@")[0] == base)
        sh.overlays.append(Overlay(kind="nametag", title=display_name(cd.name),
                                   subtitle=role_line(cd.role or cd.description, cd.name),
                                   character_id=cid, data={"auto": True}))
