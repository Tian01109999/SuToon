"""Danh mục giọng đọc tiếng Việt: CapCut TTS (vendor/capcut_tts/voices/vi.json) + Microsoft Edge TTS."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "capcut_tts"
SAMPLE = "Năm ấy, giặc phương Bắc kéo sang. Muôn dân một lòng đứng lên giữ nước."
EDGE = [("Nam Minh", "vi-VN-NamMinhNeural", "nam"), ("Hoài My", "vi-VN-HoaiMyNeural", "nu")]

# Thứ tự ưu tiên khi tự phân giọng cho nhân vật (giọng hợp phim lịch sử lên trước)
CAST_MALE = ["ICL_uranus_vi_male_yuenan6", "ICL_uranus_vi_male_kbpb", "BV075_streaming", "ICL_uranus_vi_male_yuenan8",
             "ICL_uranus_vi_male_jtcf", "BV560_streaming", "ICL_uranus_vi_male_cfzc", "ICL_uranus_vi_male_yuenan9",
             "ICL_uranus_vi_male_shenchendiyu", "ICL_uranus_vi_male_byns"]
CAST_FEMALE = ["ICL_uranus_vi_female_yuenan2", "vi_female_huong", "ICL_uranus_vi_female_housangnvsheng", "BV562_streaming",
               "ICL_uranus_vi_female_yuenan4", "ICL_uranus_vi_female_wnns", "ICL_uranus_vi_female_gushinv",
               "ICL_uranus_vi_female_yuenan1"]
CAST_OLD = {"male": "ICL_uranus_vi_male_shenchendiyu", "female": "ICL_uranus_vi_female_gushinv"}
CAST_YOUNG = {"male": "ICL_uranus_vi_male_yuenan9", "female": "ICL_uranus_vi_female_housangnvsheng"}


@lru_cache(maxsize=1)
def catalog() -> list[dict]:
    """[{id, engine, label, gender: nam|nu, region, desc}]"""
    out = []
    for v in json.loads((VENDOR / "voices" / "vi.json").read_text(encoding="utf-8")):
        gender = "nu" if v.get("gioi") in ("nu", "nữ") else "nam"
        out.append({"id": v["id"], "engine": "capcut", "label": v.get("tenCapcut") or v["ten"], "gender": gender,
                    "region": v.get("vungMien", ""), "desc": v.get("mauGiong") or v.get("moTa", "")})
    for name, vid, g in EDGE:
        out.append({"id": vid, "engine": "edge", "label": name, "gender": g, "region": "", "desc": "Microsoft Edge"})
    return out


def get(voice: str | None) -> dict | None:
    return next((v for v in catalog() if v["id"] == voice), None) if voice else None


def engine_of(voice: str | None) -> str | None:
    v = get(voice)
    return v["engine"] if v else None


def fallback(gender: str) -> str:
    """Giọng Edge cùng giới — dùng khi CapCut lỗi mạng."""
    return EDGE[1][1] if gender in ("female", "nu") else EDGE[0][1]


def label(voice: str | None) -> str:
    v = get(voice)
    if not v:
        return ""
    eng = "CapCut" if v["engine"] == "capcut" else "Edge"
    return " · ".join(x for x in (eng, v["label"], "Nữ" if v["gender"] == "nu" else "Nam", v["region"], v["desc"]) if x)
