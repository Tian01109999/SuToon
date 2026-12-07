"""Ngôn ngữ của project (Việt / Thái) và xử lý chữ Thái dùng chung.

- Mỗi project một ngôn ngữ cố định, chọn khi tạo: projects/<p>/project.json {"language": "th"}; thiếu file = "vi".
- Tiếng Thái viết liền, không có dấu cách giữa các từ -> `segments()` tách điểm ngắt dòng bằng ICU có sẵn trên Windows
  (C:\\Windows\\System32\\icu.dll, gọi qua ctypes, không cần cài thêm); thiếu ICU -> ngắt giữa các cụm ký tự.
- `clusters()`: cụm chữ gốc + dấu (nguyên âm trên/dưới, dấu thanh) — không bao giờ tách dấu khỏi chữ gốc.
"""
from __future__ import annotations

import ctypes
import json
import logging
import re
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("storytoon.lang")

LANGUAGES = ("vi", "th")
LABELS = {"vi": "Tiếng Việt", "th": "Tiếng Thái"}
META_FILE = "project.json"
THAI_RE = re.compile(r"[\u0E00-\u0E7F]")
# từ / cụm Thái liền nhau gồm cả dấu (Mn) — `\w` của Python coi dấu Thái là ranh giới từ
THAI_WORD = r"[\w\u0E31\u0E34-\u0E3A\u0E47-\u0E4E]+"
WORD_VI = re.compile(r"\w+")
WORD_TH = re.compile(THAI_WORD)


def is_thai(text: str | None) -> bool:
    return bool(text) and THAI_RE.search(text) is not None


def norm(lang: str | None) -> str:
    return lang if lang in LANGUAGES else "vi"


# ------------------------------------------------------------------ ngôn ngữ của project
def project_language(project_dir: Path | str | None) -> str:
    if project_dir is None:
        return "vi"
    try:
        data = json.loads((Path(project_dir) / META_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "vi"
    return norm(data.get("language") if isinstance(data, dict) else None)


def set_project_language(project_dir: Path | str, lang: str) -> None:
    f = Path(project_dir) / META_FILE
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    data["language"] = norm(lang)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def word_re(lang: str | None) -> re.Pattern:
    return WORD_TH if lang == "th" else WORD_VI


def name_pattern(name: str) -> str:
    """Mẫu regex tìm một tên trong văn bản: tên Latin/Việt có ranh giới từ (?<!\\w)…(?!\\w) như cũ; tên Thái không
    đặt ranh giới (tiếng Thái viết liền, và `\\w` coi dấu Thái là ranh giới)."""
    if is_thai(name):
        return re.escape(name)
    return rf"(?<!\w){re.escape(name)}(?!\w)"


# ------------------------------------------------------------------ cụm ký tự
def _is_mark(ch: str) -> bool:
    return unicodedata.category(ch) in ("Mn", "Mc", "Me")


def clusters(text: str) -> list[str]:
    """Chữ gốc + các dấu đi theo (không tách dấu Thái / dấu tổ hợp khỏi chữ gốc)."""
    out: list[str] = []
    for ch in text:
        if out and _is_mark(ch):
            out[-1] += ch
        else:
            out.append(ch)
    return out


# ------------------------------------------------------------------ ICU (tách từ tiếng Thái)
_UBRK_LINE = 2
_UBRK_DONE = -1
_icu_lock = threading.Lock()


@lru_cache(maxsize=1)
def _icu():
    """Hàm ICU của Windows (icu.dll, Windows 10 1903+). None nếu không có."""
    try:
        dll = ctypes.WinDLL("icu.dll")
    except (OSError, AttributeError):
        return None
    try:
        open_ = dll.ubrk_open
        open_.restype = ctypes.c_void_p
        open_.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int32,
                          ctypes.POINTER(ctypes.c_int)]
        for name in ("ubrk_first", "ubrk_next"):
            fn = getattr(dll, name)
            fn.restype = ctypes.c_int32
            fn.argtypes = [ctypes.c_void_p]
        dll.ubrk_close.restype = None
        dll.ubrk_close.argtypes = [ctypes.c_void_p]
    except AttributeError:
        return None
    return dll


def _icu_breaks(text: str) -> list[int] | None:
    """Vị trí (theo ký tự Python) được phép ngắt dòng, kể cả 0 và len(text); None nếu ICU lỗi."""
    dll = _icu()
    if dll is None:
        return None
    data = text.encode("utf-16-le")
    n16 = len(data) // 2
    buf = ctypes.create_string_buffer(data, len(data) + 2)
    status = ctypes.c_int(0)
    with _icu_lock:
        it = dll.ubrk_open(_UBRK_LINE, b"th", buf, n16, ctypes.byref(status))
        if not it or status.value > 0:
            return None
        try:
            units = [dll.ubrk_first(it)]
            while True:
                b = dll.ubrk_next(it)
                if b == _UBRK_DONE:
                    break
                units.append(b)
        finally:
            dll.ubrk_close(it)
    # chỉ số UTF-16 -> chỉ số ký tự Python (ký tự ngoài BMP chiếm 2 đơn vị)
    to_char, u = {}, 0
    for i, ch in enumerate(text):
        to_char[u] = i
        u += 2 if ord(ch) > 0xFFFF else 1
    to_char[u] = len(text)
    return [to_char[x] for x in units if x in to_char]


@lru_cache(maxsize=4096)
def _segments_cached(text: str) -> tuple[str, ...]:
    breaks = _icu_breaks(text)
    if not breaks:
        return tuple(clusters(text))          # không có ICU: ngắt được giữa mọi cụm ký tự
    pieces = [text[a:b] for a, b in zip(breaks, breaks[1:]) if b > a]
    out: list[str] = []
    for p in pieces:                          # an toàn: mảnh không bắt đầu bằng dấu (dính vào mảnh trước)
        if out and p and _is_mark(p[0]):
            out[-1] += p
        else:
            out.append(p)
    return tuple(out)


def segments(text: str) -> list[str]:
    """Các mảnh ghép lại đúng `text`, chỉ ngắt dòng được giữa các mảnh. Mảnh có thể kèm khoảng trắng ở cuối
    (vd "บ้าน " ) — khi xuống dòng nên rstrip. Chuỗi không có chữ Thái: tách theo khoảng trắng như cũ."""
    if not text:
        return []
    if not is_thai(text):
        return re.findall(r"\S+\s*|\s+", text)
    return list(_segments_cached(text))


def wrap_units(text: str) -> list[str]:
    """Đơn vị để ngắt dòng / chia phụ đề: từ (Việt) hoặc mảnh ICU (Thái), đã bỏ khoảng trắng hai đầu."""
    return [s.strip() for s in segments(text) if s.strip()]


def join_units(units: list[str], text: str) -> str:
    """Ghép lại các đơn vị theo kiểu của văn bản gốc: Việt nối bằng dấu cách; Thái nối liền, chỉ thêm dấu cách
    ở chỗ văn bản gốc có dấu cách."""
    if not is_thai(text):
        return " ".join(units)
    out, pos = "", 0
    for u in units:
        i = text.find(u, pos)
        if out and i > pos and text[pos:i].strip() == "" and text[pos:i]:
            out += " "
        out += u
        pos = (i + len(u)) if i >= 0 else pos
    return out


def watermark(language: str | None) -> str:
    """Tên kênh (watermark) cho ngôn ngữ của project: render.watermarks.<lang> nếu đã lưu riêng, không thì
    render.watermark chung (tiếng Việt / project cũ giữ đúng như trước). Chuỗi rỗng = không hiện tên kênh."""
    from .config import get
    per = get("render.watermarks")
    if isinstance(per, dict) and language and language in per and per[language] is not None:
        return str(per[language]).strip()
    wm = get("render.watermark", "StoryToon")
    return "" if wm is None else str(wm).strip()
