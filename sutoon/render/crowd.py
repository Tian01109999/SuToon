"""Người qua đường (NPC trắng không mặt) tự thêm vào shot ở nơi công cộng đông người.

Quy tắc:
  - Chỉ ở bối cảnh công cộng (chợ, phố, bến xe, bệnh viện - hành lang, trường, quán, trung tâm thương mại...).
  - Số lượng ít: toàn cảnh <= 3, trung cảnh <= 1, cận cảnh 0; tổng người trong khung (chính + NPC) <= MAX_PEOPLE.
    Shot không có nhân vật chính: chỉ toàn cảnh mới có NPC.
  - Ban đêm: chợ đêm / phố đêm giữ nguyên; bệnh viện, quán, cửa hàng bớt 1; nơi khác (trường, chợ ngày...) = 0.
  - Tên / mô tả địa điểm trong truyện là nơi kín (phòng lấy lời khai, văn phòng, phòng bệnh...): 0.
  - Cảnh vắng ("vắng tanh", "một mình", "không một bóng người", "nửa đêm"...), cảnh qua vai, cảnh CCTV chia ô:
    không có NPC.
  - Không che nhân vật chính: NPC luôn đứng SAU (vẽ trước, lùi về phía sau một chút, nhỏ hơn ~12%) và chỉ
    đứng ở khoảng trống cách xa người chính / đạo cụ.
Chọn vị trí / dáng / động tác bằng seed theo id shot -> dựng lại cho cùng kết quả.
"""
from __future__ import annotations

import json
import random
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from ..paths import CHARACTERS, LOCATIONS

PUBLIC_KINDS = {
    "banquet_hall", "bus_stop_day", "cafe", "city_street_night", "courthouse_exterior", "hospital_corridor",
    "hospital_corridor_side", "hospital_exterior", "internet_cafe", "mall_lobby", "night_market",
    "night_market_cart", "night_walkway", "nurse_station", "old_market", "phone_mall",
    "residential_street", "river_landing", "riverside", "school_entrance", "school_exterior", "shophouse_alley",
    "snack_shop_front", "store_aisle", "store_entrance_inside", "temple_yard", "wet_market",
}
# nơi đông về đêm: không bớt NPC ban đêm
NIGHT_BUSY = {"night_market", "night_market_cart", "city_street_night", "night_walkway"}
# ban đêm vẫn có người (bớt 1); nơi công cộng khác (trường, chợ ngày, chùa, bến xe...) ban đêm = vắng
NIGHT_OK = NIGHT_BUSY | {"hospital_corridor", "hospital_corridor_side", "nurse_station", "hospital_exterior", "cafe",
                         "internet_cafe", "banquet_hall", "store_aisle", "store_entrance_inside", "snack_shop_front"}
PUBLIC_WORDS = ("chợ", "market", "phố", "street", "bến xe", "bus", "nhà ga", "station", "sân bay", "airport",
                "trung tâm thương mại", "mall", "siêu thị", "quán", "cafe", "nhà hàng", "restaurant",
                "công viên", "park", "lễ hội", "festival", "bệnh viện", "hospital", "sân trường", "cổng trường")
QUIET_WORDS = ("vắng", "một mình", "không một bóng", "không có ai", "không còn ai", "chẳng có ai", "nửa đêm",
               "đêm khuya", "khuya", "đóng cửa", "trống trải", "hoang vắng", "im lặng tuyệt đối", "lặng ngắt",
               "không người", "deserted", "empty", "alone")
# tên / mô tả địa điểm TRONG TRUYỆN cho thấy nơi kín dù nền là nơi công cộng (vd nền đồn công an = phòng lấy lời khai)
PRIVATE_WORDS = ("phòng lấy lời khai", "lấy lời khai", "thẩm vấn", "hỏi cung", "phòng riêng", "văn phòng",
                 "phòng làm việc", "phòng ngủ", "phòng trọ", "ký túc", "nhà vệ sinh", "phòng tắm", "phòng bệnh",
                 "phòng giam", "nhà xác", "kho ", "tầng hầm", "interrogation", "office", "bedroom", "toilet")
NPC_IDS = ("npc_trang_nam", "npc_trang_nam_cao_gay", "npc_trang_nam_beo", "npc_trang_nu_bui_toc",
           "npc_trang_nu_toc_dai", "npc_trang_tre_em", "npc_trang_nguoi_gia")
COUNT = {"wide": 3, "medium": 1}
MAX_PEOPLE = 5
DEPTH_SCALE = 0.88          # NPC nhỏ hơn người chính (đứng sau)
DEPTH_LIFT = 0.04           # chân NPC cao hơn hàng người chính (tỉ lệ chiều cao người chính) = lùi về sau
BODY_HALF = 0.17            # nửa bề ngang thân người / chiều cao (kể cả tay đung đưa)
GAP = 0.10                  # khe hở thêm giữa NPC và người chính (tỉ lệ chiều cao người chính)
ACTIONS = ("idle", "idle", "idle", "phone_call", "cross_arms", "nod")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").lower()


@lru_cache(maxsize=256)
def location_profile(location_id: str) -> tuple[str | None, tuple[str, ...], str]:
    """(kind, tags, label) của bối cảnh trong kho (location.json -> profile)."""
    try:
        meta = json.loads((LOCATIONS / location_id / "location.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, (), ""
    prof = meta.get("profile") or {}
    return prof.get("kind"), tuple(prof.get("tags") or ()), str(prof.get("label") or meta.get("name") or "")


def public_location(location_id: str) -> bool:
    kind, tags, label = location_profile(location_id)
    return is_public(location_id, kind, list(tags), label)


def available_npcs() -> list[str]:
    return [i for i in NPC_IDS if (CHARACTERS / i / "character.json").exists()]


def is_public(location_id: str, kind: str | None, tags: list[str] | None, label: str = "") -> bool:
    if kind in PUBLIC_KINDS:
        return True
    if kind:                 # loại đã biết nhưng không công cộng (phòng ngủ, nhà tắm, phòng thẩm vấn...)
        return False
    hay = _norm(" ".join([location_id.replace("_", " "), label, " ".join(tags or [])]))
    return any(w in hay for w in PUBLIC_WORDS) or location_id.startswith("cho_")


def is_quiet(texts: list[str]) -> bool:
    hay = _norm(" ".join(texts))
    return any(w in hay for w in QUIET_WORDS)


def is_private_story_place(name: str, description: str = "") -> bool:
    hay = _norm(name + " " + description) + " "
    return any(w in hay for w in PRIVATE_WORDS)


def npc_count(framing: str, tod: str, kind: str | None, n_main: int) -> int:
    if n_main == 0 and framing != "wide":
        return 0          # không có nhân vật chính: NPC không được thành tâm điểm (chỉ toàn cảnh mới có)
    n = COUNT.get(framing, 0)
    if tod == "night" and kind not in NIGHT_BUSY:
        n = n - 1 if kind in NIGHT_OK else 0
    return max(0, min(n, MAX_PEOPLE - n_main))


@dataclass
class Placement:
    asset: str
    x: float            # điểm chân (toạ độ nền)
    y: float
    scale: float        # Slot.scale
    facing: str         # left | right
    action: str


def place(seed: str, n: int, view: tuple[float, float], row_y: float, row_scale: float, person_px: float,
          blocked: list[tuple[float, float]], available: list[str]) -> list[Placement]:
    """n NPC trong khoảng x `view` (đã trừ lề), tránh các đoạn `blocked` [(x0, x1)] (người chính, đạo cụ).
    person_px: chiều cao (px nền) người chính ở hàng row_y với scale row_scale."""
    if n <= 0 or not available:
        return []
    rng = random.Random(seed)
    lo, hi = view
    half = BODY_HALF * person_px * DEPTH_SCALE
    gap = GAP * person_px
    taken = [(a - gap - half, b + gap + half) for a, b in blocked]
    step = max(1.0, half * 0.6)
    cands = []
    x = lo + half
    while x <= hi - half:
        if not any(a <= x <= b for a, b in taken):
            cands.append(x)
        x += step
    rng.shuffle(cands)
    pool = list(available)
    rng.shuffle(pool)
    out: list[Placement] = []
    for x in cands:
        if len(out) >= n:
            break
        if any(abs(x - p.x) < 2.6 * half for p in out):
            continue
        asset = pool[len(out) % len(pool)]
        cx = (lo + hi) / 2
        facing = rng.choice(("left", "right")) if rng.random() < 0.5 else ("right" if x < cx else "left")
        out.append(Placement(asset, x, row_y - DEPTH_LIFT * person_px, row_scale * DEPTH_SCALE, facing,
                             rng.choice(ACTIONS)))
    return out
