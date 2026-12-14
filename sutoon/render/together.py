"""Nhiều nhân vật cùng nhau đi / chạy tới đâu đó trong 1 shot -> đi thành nhóm sát nhau (dùng cho mọi phim).

AI thường để người đi cùng nhau ở slot left / right (cách nhau gần hết khung). Module chỉ đọc dữ liệu shot và trả về
các nhóm (danh sách id, hướng đi chung):
  - các nhân vật đang đi / chạy (walk / run) cùng hướng -> 1 nhóm;
  - khác hướng nhưng lời kể nói cùng đi ("chúng tôi", "hai đứa", "cùng", "dẫn", "đưa", "đi theo"…) -> 1 nhóm,
    cùng quay theo hướng người đầu tiên;
  - đuổi bắt / chạy trốn / "ra vào" / "đi ngang qua" hoặc đi ngược chiều không có dấu hiệu đi cùng -> không gom.
Compositor xếp nhóm quanh vị trí trung bình cũ, cách nhau GAP chiều cao người; film.shot_hash dùng cùng kết quả.
"""
from __future__ import annotations

import re

from ..schema import Shot, Storyboard

VERSION = 1
MOVE = frozenset({"walk", "run"})
GAP = 0.30          # khoảng cách 2 người đi cạnh nhau (theo chiều cao trung bình)
STAGGER = 0.012     # người kế tiếp lùi sau 1 chút (y) -> hai người không đứng trên cùng 1 đường chân
TOGETHER = re.compile(r"cùng nhau|(?<!\w)cùng(?!\w)|chúng tôi|chúng ta|chúng nó|bọn tôi|bọn họ|(?<!\w)họ(?!\w)|"
                      r"hai đứa|hai người|hai anh em|hai chị em|hai mẹ con|hai bố con|hai cha con|hai vợ chồng|"
                      r"cả nhà|cả nhóm|cả bọn|cả hai|cả ba|đi theo|theo sau|(?<!\w)dẫn(?!\w)|(?<!\w)dắt(?!\w)|"
                      r"(?<!\w)đưa(?!\w)|(?<!\w)kéo(?!\w)|nắm tay|sánh vai|song song|đám người|nhóm người", re.I)
APART = re.compile(r"đuổi|bỏ chạy|chạy trốn|lẩn trốn|tránh mặt|ra vào|qua lại|đi ngang qua|lướt qua|chạm mặt|"
                   r"đối mặt|ngược chiều|mỗi người một ngả|tản ra|chia nhau", re.I)


def _text(shot: Shot) -> str:
    return " ".join([ln.text for ln in shot.lines] + [shot.subtitle or ""] + [c.pose or "" for c in shot.characters])


def groups(shot: Shot, sb: Storyboard | None = None) -> list[tuple[list[str], str]]:
    """[(id các người trong nhóm, hướng 'left' | 'right')]."""
    if shot.location.startswith("insert:"):
        return []
    from .interact import linked_ids
    skip = linked_ids(shot)          # cặp tương tác người dùng chọn: đi theo nhau theo cách riêng
    walkers = [c for c in shot.characters if c.action in MOVE and c.pose != "over_shoulder" and c.id not in skip]
    if len(walkers) < 2:
        return []
    text = _text(shot)
    if APART.search(text):
        return []
    facings = {c.facing for c in walkers}
    if len(facings) == 1:
        return [([c.id for c in walkers], walkers[0].facing)]
    if TOGETHER.search(text):
        return [([c.id for c in walkers], walkers[0].facing)]
    return []
