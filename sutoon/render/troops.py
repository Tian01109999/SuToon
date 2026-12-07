"""Đội hình đám đông (quân lính, dân chúng) kiểu "hình nhân": nhân bản 1 vai đám đông thành nhiều hàng người
đồng phục, KHÔNG MẶT, cùng động tác, cùng hướng — số lượng lớn nhưng không giành chú ý với nhân vật chính.

- Vai đám đông = tên bắt đầu bằng "Quân / Lính / Binh / Dân / Đám / Thủy quân / Bá quan..." (nametags.is_crowd).
- Mỗi vai đám đông trong shot là 1 khối: trải hết bề ngang khung (nhiều khối thì chia đôi khung theo vị trí).
- Số hàng theo cỡ cảnh: toàn 3, trung 2, cận 1, đặc tả 0. Mọi hàng đứng SAU hàng nhân vật chính, lùi lên, nhỏ dần,
  tối dần (phối cảnh nhìn hơi cao) -> người chính luôn nổi bật phía trước, khối quân phía sau.
- Hàng gần nhất chừa khoảng trống quanh nhân vật chính; mọi hình nhân vẽ TRƯỚC (đứng sau) nhân vật chính.
- Vị trí xê dịch nhẹ bằng seed theo id shot -> dựng lại cho cùng kết quả.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from ..nametags import is_crowd
from ..schema import Shot, Storyboard

VERSION = 2
ROWS = {"wide": 3, "medium": 2, "close": 1, "extreme_close": 0}
ROW_LIFT = 0.10         # mỗi hàng lùi lên (tỉ lệ chiều cao người hàng chính)
ROW_SCALE = 0.84        # mỗi hàng nhỏ đi
SPACING = 0.31          # khoảng cách cột / chiều cao người ở hàng đó
JITTER = 0.10           # xê dịch ngẫu nhiên (tỉ lệ khoảng cách cột)
CLEAR = 0.24            # nửa khoảng trống quanh nhân vật chính ở hàng gần nhất (tỉ lệ chiều cao)
MAX_FIGURES = 48
ROW_DARKEN = (0.86, 0.72, 0.62, 0.54, 0.5)   # độ sáng theo hàng (0 = chính vai đám đông ở hàng trước)
DESAT = 0.35            # bớt bão hoà -> đồng bộ, không nổi hơn nhân vật chính


def crowd_ids(shot: Shot, sb: Storyboard) -> list[str]:
    out = []
    for c in shot.characters:
        cd = sb.character(c.id)
        if cd is not None and is_crowd(cd.name):
            out.append(c.id)
    return out


@dataclass
class Figure:
    group: int          # chỉ số khối (theo thứ tự `groups` truyền vào)
    x: float
    y: float
    scale: float        # Slot.scale
    row: int


def layout(seed: str, framing: str, groups: list[tuple[float, float, float, float]],
           view: tuple[float, float], clear: list[float]) -> list[Figure]:
    """groups: [(x, y chân, slot.scale, chiều cao người px)] của từng vai đám đông. view: khoảng x nhìn thấy.
    clear: x các nhân vật chính (và chính vai đám đông) — hàng đầu chừa chỗ."""
    rows = ROWS.get(framing, 0)
    if not groups or rows <= 0:
        return []
    rng = random.Random(f"troops:{seed}")
    lo, hi = view
    order = sorted(range(len(groups)), key=lambda i: groups[i][0])
    bounds: dict[int, tuple[float, float]] = {}
    for j, gi in enumerate(order):
        a = lo if j == 0 else (groups[order[j - 1]][0] + groups[gi][0]) / 2
        b = hi if j == len(order) - 1 else (groups[gi][0] + groups[order[j + 1]][0]) / 2
        bounds[gi] = (a, b)
    out: list[Figure] = []
    budget = MAX_FIGURES
    for r in range(1, rows + 1):
        for gi in order:
            x0, y0, s0, px0 = groups[gi]
            a, b = bounds[gi]
            k = ROW_SCALE ** r
            px = px0 * k
            step = SPACING * px
            y = y0 - ROW_LIFT * px0 * r
            margin = 0.12 * px
            x = a + margin + (step / 2 if r % 2 else 0.0)
            while x <= b - margin and budget > 0:
                xx = x + rng.uniform(-JITTER, JITTER) * step
                if r == 1 and any(abs(xx - c) < CLEAR * px0 for c in clear):
                    x += step
                    continue
                out.append(Figure(gi, xx, y + rng.uniform(-0.01, 0.01) * px0, s0 * k, r))
                budget -= 1
                x += step
    # xa vẽ trước
    out.sort(key=lambda f: (-f.row, f.y))
    return out


def color_matrix(row: int) -> list[float]:
    """Làm tối theo hàng + bớt bão hoà (xám đều) -> khối người đồng bộ."""
    k = ROW_DARKEN[min(row, len(ROW_DARKEN) - 1)]
    d = DESAT
    lr, lg, lb = 0.299, 0.587, 0.114
    m = []
    for ch in range(3):
        row_ = [d * lr, d * lg, d * lb]
        row_[ch] += 1 - d
        m += [v * k for v in row_] + [0, 0.0]
    return m + [0, 0, 0, 1, 0]
