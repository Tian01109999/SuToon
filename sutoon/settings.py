"""Cài đặt người dùng chỉnh trong app (tab Tài khoản & Cài đặt) -> settings.json cạnh config.yaml.

config.yaml giữ cấu hình kỹ thuật (độ phân giải, ffmpeg...); settings.json giữ lựa chọn của người dùng (giọng đọc, GPT).
"""
from __future__ import annotations

import copy
import json
import threading

from .paths import ROOT

FILE = ROOT / "settings.json"
_lock = threading.Lock()

DEFAULTS = {
    "tts": {
        "enabled": True,                                  # lồng tiếng khi dựng
        "narrator": "ICL_uranus_vi_male_xinluyin",        # CapCut · Người Kể Điềm Tĩnh
        "male": "ICL_uranus_vi_male_yuenan6",             # CapCut · Anh Trầm Ấm
        "female": "ICL_uranus_vi_female_yuenan2",         # CapCut · Chị Trưởng Thành
        "rate": "+0%",
        "lipsync": True,                                  # nhép miệng theo tiếng (Rhubarb)
        "auto_cast": True,                                # tự phân giọng khác nhau cho từng nhân vật
    },
    "gpt": {
        "use": True,                                      # tách kịch bản bằng ChatGPT khi đã đăng nhập
        "model": "",                                      # trống = mặc định của tài khoản
        "effort": "medium",                               # mức suy luận (low/medium/high...), trống = mặc định mô hình
        "style": "film",                                  # film: chuyển thể ít lời dẫn · balanced · faithful: giữ nguyên văn
        "pace_ref": "",                                   # hồ sơ nhịp phim từ video mẫu (tab 🎬 Video mẫu), trống = không dùng
    },
    "ai": {                                               # tạo tài nguyên mới (nhân vật / bối cảnh / đạo cụ)
        "engine": "claude",                               # tạo tài nguyên chỉ dùng Claude Code (GPT chỉ chuyển thể kịch bản)
        "claude_model": "",                               # trống = mặc định của tài khoản Claude (vd: sonnet, opus)
        "claude_effort": "",
        "claude_path": "",                                # trống = tự tìm claude.exe
    },
    "audio": {                                            # hiệu ứng âm thanh / tiếng nền / nhạc nền (assets/sfx, music)
        "sfx": True,
        "auto_sfx": True,                                 # tự thêm tiếng theo động tác (vung kiếm, bước chân...)
        "ambience": True,
        "music": True,
        "sfx_vol": 1.0,
        "amb_vol": 1.0,
        "music_vol": 1.0,
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        elif k in out:
            out[k] = v
    return out


def load() -> dict:
    with _lock:
        try:
            data = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
    return _merge(DEFAULTS, data)


def save(patch: dict) -> dict:
    data = _merge(load(), patch)
    with _lock:
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(FILE)
    return data


def tts() -> dict:
    return load()["tts"]


def gpt() -> dict:
    return load()["gpt"]


def audio() -> dict:
    return load()["audio"]


def ai() -> dict:
    return load()["ai"]
