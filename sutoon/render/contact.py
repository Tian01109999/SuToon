"""Tương tác chạm giữa hai nhân vật trong cùng shot (ôm, đỡ, lay, nắm tay, quỳ bên xác…) — dùng cho mọi phim.

AI thường ghi đúng hành động trong `pose` ("quỳ sát bên Linh, ôm lấy con") nhưng vẫn để hai người ở hai slot xa nhau
(left / right). Module này chỉ đọc dữ liệu shot (pose + lời kể ngay sau tên nhân vật) và trả về cặp
(người làm → người bị chạm); compositor dời người làm tới sát người kia, quay mặt về phía họ; người kia nằm dưới sàn
thì đổi sang tư thế quỳ ôm. Dùng chung cho film.shot_hash để chỉ shot có tương tác mới phải dựng lại.

Quy tắc nhận diện (không gắn với phim / tên cụ thể):
  - động từ chạm rõ ràng (ôm, đỡ, lay, nắm tay, túm, tát, bóp cổ…): người kia = người được nhắc tên, hoặc thi thể
    / người nằm nếu nhắc "xác", hoặc người duy nhất còn lại trong khung;
  - từ chỉ vị trí gần / động từ hay dùng cho chính mình (bên, cạnh, sát, vuốt, xoa, chạm, hôn…): chỉ tính khi
    tên người kia (hoặc "xác/thi thể", hoặc chăn/giường/chõng của người đang nằm) đứng ngay sau, cách ≤ 3 từ;
  - "ôm bụng / ôm đầu / ôm mặt / ôm túi…" là động tác với chính mình hoặc đồ vật -> không tính.
"""
from __future__ import annotations

import re

from ..schema import Shot, Storyboard

VERSION = 1
LYING = frozenset({"lie", "sleep", "dead"})
# bộ phận của chính mình / đồ vật sau "ôm", "nắm": không phải chạm người khác
_SELF = (r"(?:lấy\s+)?(?:cái\s+|chiếc\s+)?(?:bụng|đầu|mặt|ngực|gối|đầu gối|chân|chăn|mền|túi|cặp|ba lô|balo|hộp|"
         r"đồ|bó|di ảnh|ảnh|khung ảnh|điện thoại|con mèo|con chó|thú bông|búp bê|vai mình|tay mình|người mình|"
         r"vali|va li|sách|vở|bình|chai|cốc|ly|cột)(?!\w)")
STRONG = re.compile(
    rf"(?<!\w)(?:ôm(?!\s+{_SELF})(?: chầm| chặt| lấy)?|ghì|đỡ|lay|vỗ vai|vỗ về|"
    r"nắm(?: lấy| chặt)? (?:bàn )?tay(?! thành)|kéo tay|níu|xốc|bế|cõng|áp tai|áp má|bắt mạch|kiểm tra hơi thở|"
    r"lau nước mắt cho|tát|bóp cổ|siết cổ|túm|giằng|"
    # "kéo cô ấy sang một bên" (cần người ở giữa) — không bắt "quân Thanh kéo sang" (kéo quân đi đánh)
    r"kéo (?!quân|binh|sang)\S+(?: \S+){0,2} sang (?:một )?(?:bên|góc|chỗ|phía))(?!\w)", re.I)
# từ cần tên người kia đứng ngay sau (≤ 3 từ)
NEAR_WORDS = (r"(?:sát bên|bên cạnh|cạnh|bên|sát|vuốt|xoa|chạm|sờ|hôn|đẩy|tựa vào|dựa vào|nắm|"
              r"(?:cúi|nghiêng|đổ|ngả)(?: người)? về phía)")
BODY = re.compile(r"thi thể|(?<!\w)xác(?!\w)|người nằm", re.I)
LYING_PLACES = r"(?:thi thể|xác|chăn|mền|giường|chõng|nệm|chiếu)"
EMBRACE_WORDS = re.compile(rf"(?<!\w)(?:ôm(?!\s+{_SELF})|ghì)(?!\w)", re.I)
# người làm không thể di chuyển / đang ở thế khác
FIXED_ACTIONS = LYING | {"sit"}

# vị trí (theo chiều cao người làm h)
LYING_GAP = 0.04       # quỳ ngay sau đầu người nằm (phía đầu), hơi vượt ra ngoài đầu
BED_GAP = 0.16         # người nằm trên giường / chõng: đứng cúi cạnh đầu giường
BEHIND = 0.012         # lùi sau thân người nằm 1 chút -> người nằm vẽ đè lên đầu gối người quỳ
HUG_GAP = 0.24         # ôm người đứng / ngồi: khoảng cách 2 điểm chân (theo chiều cao trung bình 2 người)
NEAR_GAP = 0.30        # đỡ / lay / nắm tay người đứng
# động tác thay thế
KNEEL_EMBRACE = "kneel_embrace"    # quỳ, cúi, hai tay đưa xuống ôm người nằm
EMBRACE = "embrace"                # đứng ôm: hai tay vòng ra trước
KEEP_ACTIONS = frozenset({"squat"})                                  # đã ở thế thấp: giữ nguyên
REPLACE_FOR_HUG = frozenset({"idle", "talk", "walk", "run", "scared", "cry", "kneel", "nod", "cover_mouth",
                             "cover_face", "hand_on_chest", "shake_head"})


def _names(sb: Storyboard, cid: str) -> list[str]:
    c = sb.character(cid)
    out = [cid.replace("_", " ")]
    if c and c.name:
        out.append(c.name)
        out += [p.strip() for p in re.split(r"[()/,]", c.name) if len(p.strip()) >= 2]
    return [n for n in dict.fromkeys(out) if len(n) >= 2]


def _name_re(names: list[str]) -> str:
    """Mẫu tên có ranh giới từ (tên Thái: không ranh giới — lang.name_pattern)."""
    from .. import lang
    return "(?:" + "|".join(lang.name_pattern(n) for n in sorted(names, key=len, reverse=True)) + ")"


def _mentions(text: str, names: list[str]) -> bool:
    return bool(re.search(_name_re(names), text, re.I))


def _near(text: str, names: list[str], lying: bool) -> bool:
    """Từ chỉ vị trí gần / chạm nhẹ, ngay sau là tên người kia (≤ 3 từ); người nằm: cả xác / chăn / giường."""
    target = _name_re(names) + (f"|{LYING_PLACES}" if lying else "")
    return bool(re.search(rf"(?<!\w){NEAR_WORDS}\s+(?:\S+\s+){{0,3}}?(?:{target})", text, re.I))


def _own_text(shot: Shot, cid: str, names: list[str]) -> str:
    """pose của nhân vật + đoạn lời kể ngay sau tên nhân vật ("ông Hậu đã lao tới ôm lấy thi thể…")."""
    c = next(x for x in shot.characters if x.id == cid)
    parts = [c.pose or ""]
    for ln in shot.lines:
        for m in re.finditer(_name_re(names), ln.text, re.I):
            parts.append(ln.text[m.end(): m.end() + 60])
    return " ".join(p for p in parts if p)


def pairs(shot: Shot, sb: Storyboard) -> dict[str, tuple[str, bool]]:
    """{id người làm: (id người bị chạm, ôm?)} — mỗi người bị chạm có tối đa 1 người tới sát."""
    from .interact import linked_ids
    skip = linked_ids(shot)          # cặp tương tác người dùng chọn (bế, ôm…): không tự dời nữa
    chars = [c for c in shot.characters if c.id not in skip]
    if len(chars) < 2 or shot.location.startswith("insert:"):
        return {}
    out: dict[str, tuple[str, bool]] = {}
    taken: set[str] = set()
    for c in chars:
        if c.action in FIXED_ACTIONS or c.pose == "over_shoulder" or c.pos:   # đặt bằng chuột: giữ chỗ người dùng
            continue
        text = _own_text(shot, c.id, _names(sb, c.id))
        if not text:
            continue
        others = [o for o in chars if o.id != c.id and o.id not in out and o.id not in taken]
        strong = STRONG.search(text)
        target = next((o for o in others if _near(text, _names(sb, o.id), o.action in LYING)), None)
        if target is None and strong:
            target = next((o for o in others if _mentions(text, _names(sb, o.id))), None)
            if target is None and BODY.search(text):
                target = next((o for o in others if o.action in LYING), None)
            if target is None and len(others) == 1:
                target = others[0]
        if target is None:
            continue
        out[c.id] = (target.id, bool(EMBRACE_WORDS.search(text)))
        taken.add(target.id)
    return out
