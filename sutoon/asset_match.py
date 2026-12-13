"""Gán tài nguyên trong kho cho nhân vật / bối cảnh theo mô tả (vai, triều đại, giới tính, thời điểm).

Dùng khi ChatGPT trả mã không có trong kho hoặc nhân vật chưa khai báo (gpt_script.to_storyboard).
"""
from __future__ import annotations

import re
import unicodedata

from . import asset_library as lib

# (không dùng tên triều đại trùng họ người Việt như Ngô, Triệu, Minh... để tránh nhầm với tên nhân vật)
CN_HINTS = ("trung hoa", "trung quốc", "nam hán", "đông hán", "tây hán", "nhà hán", "quân hán", "hán", "tống", "nhà nguyên",
            "quân nguyên", "mông cổ", "nguyên mông", "nhà minh", "quân minh", "mãn thanh", "nhà thanh", "quân thanh", "tần",
            "tùy", "nhà đường", "giặc", "phương bắc", "bắc quốc", "tàu", "thục", "ngụy", "tam quốc",
            "trường an", "lạc dương", "biện kinh", "khiết đan")
VN_HINTS = ("việt", "đại việt", "đại cồ việt", "đại nam", "văn lang", "âu lạc", "vạn xuân", "nam", "ta", "thăng long",
            "hoa lư", "phú xuân", "lê", "lý", "trần", "nguyễn", "hồ", "đinh", "tây sơn", "hùng")
FEMALE_HINTS = ("nữ", "bà", "cô", "nàng", "mẹ", "chị", "hoàng hậu", "công chúa", "thái hậu", "phi", "tiểu thư", "thị",
                "cung nữ", "vợ", "con gái", "thôn nữ", "thiếu nữ", "nương")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").strip()


def low(s: str) -> str:
    return nfc(s).lower()


def slug(s: str) -> str:
    s = unicodedata.normalize("NFD", low(s)).replace("đ", "d")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "x"


def has_word(text: str, kw: str) -> bool:
    return re.search(r"(?<![\wÀ-ỹ])" + re.escape(kw) + r"(?![\wÀ-ỹ])", text) is not None


# =================================================================== gán asset
def guess_era(text: str) -> str | None:
    t = low(text)
    cn = sum(1 for k in CN_HINTS if has_word(t, k))
    vn = sum(1 for k in VN_HINTS if has_word(t, k))
    if cn > vn:
        return "trung"
    if vn > cn:
        return "viet"
    return None


def guess_gender(text: str) -> str:
    t = low(text)
    return "female" if any(has_word(t, k) for k in FEMALE_HINTS) else "male"


def score_character(asset: dict, text: str, era: str | None, gender: str) -> float:
    t = low(text)
    sc = 0.0
    for r in asset.get("roles", []):
        if has_word(t, r):
            sc += 3.0 + 0.5 * len(r.split())
    if era and asset.get("era") == era:
        sc += 2.0
    elif era and asset.get("era") and asset.get("era") != era:
        sc -= 2.5
    sc += 1.5 if asset.get("gender") == gender else -6.0
    if "già" in t or "lão" in t or "cụ" in t:
        sc += 1.0 if asset.get("age") == "old" else 0
    return sc


def pick_character(text: str, used: set[str], default_era: str | None = None) -> str | None:
    cat = lib.catalog()["characters"]
    if not cat:
        return None
    era = guess_era(text) or default_era
    gender = guess_gender(text)
    t = low(text)
    # kho chỉ có vài nhân vật dựng sẵn: chỉ gán khi mô tả nêu đúng vai / tên của nhân vật đó; không thì để trống
    # (dự án tạo nhân vật riêng bằng Claude)
    cat = [a for a in cat if any(has_word(t, r) for r in a.get("roles", []))]
    if not cat:
        return None
    ranked = sorted(cat, key=lambda a: -score_character(a, text, era, gender))
    best = score_character(ranked[0], text, era, gender)
    for a in ranked:   # ưu tiên asset chưa dùng nếu điểm không kém quá
        if a["id"] not in used and score_character(a, text, era, gender) >= best - 1.0:
            return a["id"]
    return ranked[0]["id"]


def pick_location(text: str, tod: str | None, default_era: str | None = None) -> str | None:
    cat = lib.catalog()["locations"]
    if not cat:
        return None
    t = low(text)
    era = guess_era(t) or default_era
    bases: dict[str, list[dict]] = {}
    for l in cat:
        bases.setdefault(l["base"], []).append(l)

    def score(group: list[dict]) -> float:
        a = group[0]
        s = sum(2.0 + len(tag.split()) for tag in a["tags"] if len(tag) > 2 and has_word(t, tag))
        if era and a["era"] == era:
            s += 1.5
        elif era and a["era"] not in ("chung", "", era):
            s -= 1.5
        return s

    base = max(bases, key=lambda b: score(bases[b]))
    if score(bases[base]) <= 1.5:   # không bối cảnh nào khớp tên nơi -> để trống (tạo riêng cho dự án)
        return None
    group = bases[base]
    if tod:
        for l in group:
            if l["variant"] == tod or (tod == "day" and l["variant"] == "indoor"):
                return l["id"]
        if tod == "night":
            for l in group:
                if l["time_of_day"] == "night":
                    return l["id"]
    return group[0]["id"]
