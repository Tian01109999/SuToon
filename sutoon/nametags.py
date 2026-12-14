"""Thẻ tên nhân vật (overlay "nametag"): giới thiệu mỗi nhân vật một lần, khi họ xuất hiện rõ mặt lần đầu.

Chỉ nhân vật CHÍNH và QUAN TRỌNG có thẻ tên:
- GPT đánh dấu mức độ (CharacterDef.tags: main / supporting / minor / crowd): chỉ main + supporting;
- dự án cũ chưa có đánh dấu: nhân vật xuất hiện >= 2 shot, hoặc có thoại và là vai xuất hiện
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


CARD_KINDS = ("chapter_card", "location_card", "nametag")


def is_auto(o) -> bool:
    """Thẻ do máy đặt (được tính lại). Thẻ người dùng sửa / thêm có data.manual, thẻ đã ẩn có data.off."""
    d = o.data or {}
    if d.get("manual") or d.get("off"):
        return False
    if o.kind == "nametag":
        return bool(d.get("auto"))
    return o.kind == "location_card"   # thẻ địa điểm cũ (chưa đánh dấu) coi như tự động


# đuôi chỉ thời điểm trong tên cảnh ("Cung riêng ban đêm", "Sân phủ lúc chiều") -> cùng một nơi
_TOD_TAIL = re.compile(r"\s*[-–,(]?\s*(ban|lúc|buổi|vào|về)?\s*(đêm|ngày|sáng|chiều|tối|trưa|hoàng hôn|rạng sáng|"
                       r"bình minh|sớm)(\s+(khuya|muộn|sớm))?\s*\)?\s*$", re.I)
LOC_MIN_SHOTS = 5        # nơi dùng ít nhất từng này shot mới là bối cảnh quan trọng
LOC_PER_SHOTS = 30       # tối đa ~1 thẻ địa điểm tự động cho mỗi 30 shot
LOC_MAX = 6


def place_name(name: str) -> str:
    """Tên nơi chốn, bỏ đuôi thời điểm: "Cung riêng ban đêm" -> "Cung riêng"."""
    s = " ".join((name or "").split())
    for _ in range(2):
        s2 = _TOD_TAIL.sub("", s).strip()
        if not s2 or s2 == s:
            break
        s = s2
    return s


def location_cards(sb: Storyboard) -> None:
    """Thẻ tên địa điểm tự động — chỉ ở các bối cảnh QUAN TRỌNG, đặt ở lần đầu nơi đó xuất hiện:
    nơi mở đầu phim, và những nơi dùng ít nhất LOC_MIN_SHOTS shot (cùng nơi khác giờ tính chung), nhiều shot trước;
    cả phim tối đa ~1 thẻ / LOC_PER_SHOTS shot (≤ LOC_MAX). Nơi người dùng đã tự đặt / ẩn thẻ: giữ nguyên ý họ."""
    from collections import Counter

    from .asset_match import low
    for sh in sb.shots:
        sh.overlays = [o for o in sh.overlays if not (o.kind == "location_card" and is_auto(o))]
    seen: set[str] = set()
    manual = 0
    for sh in sb.shots:
        for o in sh.overlays:
            if o.kind == "location_card":
                ld = sb.location(sh.location) if not sh.location.startswith("insert:") else None
                seen.add(low(place_name((o.data or {}).get("place") or (ld.name if ld else o.title))))
                manual += 0 if (o.data or {}).get("off") else 1
    real = [(sh, ld) for sh in sb.shots if not sh.location.startswith("insert:")
            for ld in [sb.location(sh.location)] if ld is not None]
    if not real:
        return
    key = lambda ld: low(place_name(ld.name))  # noqa: E731
    total = Counter(key(ld) for _, ld in real)
    first: dict[str, tuple] = {}
    for sh, ld in real:
        first.setdefault(key(ld), (sh, ld))
    opening = key(real[0][1])
    cap = max(1, min(LOC_MAX, round(len(real) / LOC_PER_SHOTS))) - manual
    cands = [k for k in first if k not in seen and (total[k] >= LOC_MIN_SHOTS or k == opening)]
    cands.sort(key=lambda k: (k != opening, -total[k]))
    from .schema import Overlay as _O
    tod = {"night": "Đêm", "dusk": "Hoàng hôn", "fog": "Sương sớm"}
    for k in cands[:max(0, cap)]:
        sh, ld = first[k]
        sh.overlays.append(_O(kind="location_card", title=place_name(ld.name), subtitle=tod.get(ld.time_of_day),
                              data={"auto": True}))


def set_cards(sb: Storyboard, sid: str, items: list[dict]) -> None:
    """Thay thẻ của một shot theo danh sách từ giao diện: [{kind, title, subtitle, character_id, auto, off}].
    Thẻ tự động chưa sửa (auto, không off) bỏ qua -> máy tự đặt lại; còn lại lưu thành thẻ tay hoặc dấu ẩn."""
    from .schema import Overlay as _O
    sh = next(s for s in sb.shots if s.id == sid)
    ids = {c.id for c in sh.characters}
    ld = sb.location(sh.location) if not sh.location.startswith("insert:") else None
    keep = [o for o in sh.overlays if o.kind not in CARD_KINDS]
    for it in items[:8]:
        kind = it.get("kind")
        if kind not in CARD_KINDS:
            continue
        off = bool(it.get("off"))
        if it.get("auto") and not off:
            continue
        title = str(it.get("title") or "").strip()[:200]
        sub = str(it.get("subtitle") or "").strip()[:80] or None
        cid = it.get("character_id") if kind == "nametag" else None
        if kind == "nametag" and sub is None:
            sub = ""                 # danh xưng để trống = không hiện dòng danh xưng (không lấy role mặc định)
        if kind == "nametag" and cid not in ids:
            continue
        heading = it.get("heading")
        if not title and not off:
            if kind == "chapter_card":       # thẻ chỉ có dòng lớn (tiêu đề trống) vẫn là thẻ hợp lệ
                if not str(heading if heading is not None else sb.title or "").strip():
                    continue
            elif kind != "nametag":
                continue
            cd = sb.character(cid)
            title = display_name(cd.name) if cd else ""
        data = {"off": True} if off else {"manual": True}
        if kind == "chapter_card":   # dòng lớn (mặc định = tên phim; "" = bỏ) + kiểu thẻ
            if it.get("heading") is not None:
                data["heading"] = str(it.get("heading")).strip()[:120]
            if it.get("style") == "text_on_black":
                data["style"] = "text_on_black"
        if kind == "location_card" and ld:
            data["place"] = ld.name
        keep.append(_O(kind=kind, title=title or ("" if kind == "chapter_card" else "-"), subtitle=sub,
                       character_id=cid, data=data))
    sh.overlays = keep


def reset_cards(sb: Storyboard, sid: str) -> None:
    """Bỏ mọi chỉnh tay của thẻ trong shot (thẻ tay, dấu ẩn) -> máy tự đặt lại."""
    sh = next(s for s in sb.shots if s.id == sid)
    sh.overlays = [o for o in sh.overlays
                   if not (o.kind in ("location_card", "nametag") and ((o.data or {}).get("manual") or (o.data or {}).get("off")))]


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
