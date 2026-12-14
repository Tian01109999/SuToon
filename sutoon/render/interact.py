"""Tương tác do người dùng chọn giữa 2 nhân vật trong shot: bế, bế ngang, cõng, ôm, đứng sát, dìu, đối mặt.

Khai báo ở người làm (CharacterInShot.interact + .partner). Người kia (partner) DÍNH theo người làm:
  - vị trí của cả cặp = vị trí người làm (slot hoặc đặt bằng chuột); kéo ai trong khung đặt vị trí cũng dời cả cặp;
  - người làm đi / chạy thì người kia trôi theo cùng tốc độ;
  - cỡ người kia chỉnh riêng (pos[2] của họ, chỉ dùng phần cỡ), mặc định theo kiểu tương tác (người được bế nhỏ hơn);
    tỉ lệ gốc theo độ sâu của người làm (không ăn theo cỡ phóng to / thu nhỏ của người làm).
Nhân vật chibi không có tay chân -> tương tác thể hiện bằng vị trí chồng lấn + hướng nhìn + nghiêng thân (lean_in).

Khoảng cách tính theo d = khoảng từ điểm chân tới tâm đầu của người làm (đúng cả khi người làm ngồi / quỳ).
"""
from __future__ import annotations

from ..schema import Shot

VERSION = 1
LEAN = "lean_in"     # nghiêng thân về phía trước (hist_actions): ôm, dìu
LYING = frozenset({"lie", "sleep", "dead", "lie_wounded"})
MOVE = frozenset({"walk", "run"})

# kiểu: nhãn, dx (theo d, + = phía trước mặt người làm), lift (theo d, nâng chân người kia lên), hướng người kia
# ("same" = cùng hướng người làm, "face" = quay về phía người làm), cỡ mặc định, vẽ trước (+1) / sau (-1) người làm,
# nằm ngang?, người làm / người kia nghiêng thân (lean_in)
KINDS: dict[str, dict] = {
    "carry":      {"label": "Bế (trước ngực)", "dx": 0.22, "lift": 0.30, "turn": "face", "size": 0.58, "z": 1},
    "carry_lie":  {"label": "Bế ngang (trên tay)", "dx": 0.02, "lift": 0.30, "turn": "same", "size": 0.55, "z": 1,
                   "lie": True},
    "piggyback":  {"label": "Cõng (trên lưng)", "dx": -0.20, "lift": 0.58, "turn": "same", "size": 0.78, "z": -1},
    "hug":        {"label": "Ôm nhau", "dx": 0.50, "lift": 0.0, "turn": "face", "size": 1.0, "z": 1,
                   "lean_a": True, "lean_b": True},
    "side":       {"label": "Đứng sát cạnh (khoác vai, nắm tay)", "dx": -0.58, "lift": 0.0, "turn": "same",
                   "size": 1.0, "z": -1},
    "support":    {"label": "Dìu (người kia tựa vào)", "dx": -0.52, "lift": 0.0, "turn": "same", "size": 1.0, "z": -1,
                   "lean_b": True},
    "face":       {"label": "Đứng đối mặt (sát nhau)", "dx": 0.85, "lift": 0.0, "turn": "face", "size": 1.0, "z": 1},
}
LABELS = {k: v["label"] for k, v in KINDS.items()}
# chỉ thay động tác "đứng yên" bằng nghiêng thân — động tác người dùng chọn khác thì giữ
LEAN_FROM = frozenset({"idle"})
# người được bế / cõng không tự đi: động tác đi / chạy -> đứng yên (trôi theo người làm)
CARRIED = frozenset({"carry", "carry_lie", "piggyback"})


def links(shot: Shot) -> list[tuple[str, str, str]]:
    """[(id người làm, id người kia, kiểu)] hợp lệ: người kia có trong shot, mỗi người chỉ thuộc 1 cặp,
    không dính vòng (người kia không đồng thời là người làm của cặp khác)."""
    if shot.location.startswith("insert:"):
        return []
    ids = {c.id for c in shot.characters}
    out: list[tuple[str, str, str]] = []
    used: set[str] = set()
    for c in shot.characters:
        if c.interact not in KINDS or not c.partner or c.partner == c.id or c.partner not in ids:
            continue
        if c.id in used or c.partner in used:
            continue
        out.append((c.id, c.partner, c.interact))
        used |= {c.id, c.partner}
    return out


def linked_ids(shot: Shot) -> set[str]:
    """Mọi nhân vật đang trong 1 cặp tương tác (các bước tự xếp — đi cùng, chạm, nằm cạnh — bỏ qua họ)."""
    return {x for a, b, _k in links(shot) for x in (a, b)}


def partner_size(cis, kind: str) -> float:
    """Cỡ người kia: người dùng chỉnh (pos[2]) hoặc mặc định theo kiểu."""
    if cis.pos and len(cis.pos) > 2 and cis.pos[2]:
        return max(0.3, min(3.0, float(cis.pos[2])))
    return KINDS[kind]["size"]
