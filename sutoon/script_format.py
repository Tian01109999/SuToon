"""Nhận dạng kịch bản phân cảnh có cấu trúc (dạng SửToon khuyên dùng):

    # TÊN PHIM / # KỊCH BẢN ... – TẬP 01          <- phần đầu: thông tin chung (không thành shot)
    **Thời lượng dự kiến:** ... **Bối cảnh:** ...
    # PHẦN 1. KỊCH BẢN CHI TIẾT
    ## CẢNH 01: TÊN CẢNH                          <- mỗi CẢNH là một đoạn chuyển thể riêng
    **Thời lượng:** 00:00–02:00 / **Bối cảnh:** / **Thời gian:** / **Nhân vật:**
    **ÂM THANH:** ...      -> hiệu ứng / nhạc / tiếng nền (không đọc thành lời)
    **DIỄN BIẾN:** ...     -> hình ảnh (shot)
    **LỜI DẪN CHUYỆN:** ... -> lời người kể, giữ nguyên văn
    **LỜI THOẠI – TÊN:** — ... -> lời nhân vật, giữ nguyên văn
    **KẾT CẢNH:** ...
    # PHẦN 2. BẢNG KIỂM TRA ĐỐI CHIẾU ...         <- phụ lục: bỏ (không thành shot)
    # PHẦN 3. QUY ƯỚC CHUYỂN THỂ                   <- đưa cho GPT làm quy tắc chuyển thể
"""
from __future__ import annotations

import re

SCENE_RE = re.compile(r"^\s*(?:#{1,4}\s*)?\**\s*(?:CẢNH|Cảnh|PHÂN CẢNH|SCENE)\s*\d+\s*[:.\-–]?.*$", re.M)
MARKERS = ("LỜI DẪN CHUYỆN", "DIỄN BIẾN", "LỜI THOẠI", "KẾT CẢNH", "ÂM THANH")
PART_RE = re.compile(r"^\s*#{1,3}\s*PHẦN\s*(\d+)\b.*$", re.M | re.I)
NOTE_RE = re.compile(r"QUY\s*ƯỚC|LƯU\s*Ý\s*CHUYỂN\s*THỂ|GHI\s*CHÚ\s*CHUYỂN\s*THỂ", re.I)
END_RE = re.compile(r"^\s*\**\s*HẾT\s+KỊCH\s+BẢN.*$", re.M | re.I)


def detect(text: str) -> bool:
    """Có >= 2 CẢNH và các mục DIỄN BIẾN / LỜI DẪN CHUYỆN / LỜI THOẠI -> kịch bản phân cảnh."""
    up = text.upper()
    return len(SCENE_RE.findall(text)) >= 1 and sum(m in up for m in MARKERS) >= 2


def parse(text: str) -> dict:
    """-> {header, notes, scenes: [{title, text}], appendix} — appendix (bảng đối chiếu...) không chuyển thể."""
    text = END_RE.sub("", text.replace("\r\n", "\n"))
    m = list(SCENE_RE.finditer(text))
    if not m:
        return {"header": "", "notes": "", "scenes": [{"title": "", "text": text.strip()}], "appendix": ""}
    head = text[:m[0].start()]
    body = text[m[0].start():]
    # phụ lục: "# PHẦN n" xuất hiện SAU cảnh đầu tiên -> cắt ra
    appendix, notes = "", ""
    pm = next((p for p in PART_RE.finditer(body)), None)
    if pm:
        appendix = body[pm.start():]
        body = body[:pm.start()]
        parts = [(x.start(), x.group(0)) for x in PART_RE.finditer(appendix)] + [(len(appendix), "")]
        for (a, title), (b, _) in zip(parts, parts[1:]):
            if NOTE_RE.search(title):
                notes += appendix[a:b].strip() + "\n"
    # tiêu đề "# PHẦN 1. KỊCH BẢN CHI TIẾT" ở cuối phần đầu: bỏ
    head = PART_RE.sub("", head)
    scenes = []
    sm = list(SCENE_RE.finditer(body))
    for k, x in enumerate(sm):
        end = sm[k + 1].start() if k + 1 < len(sm) else len(body)
        chunk = body[x.start():end].strip()
        chunk = re.sub(r"\n-{3,}\s*$", "", chunk).strip()
        title = re.sub(r"^[#*\s]+|\**\s*$", "", x.group(0)).strip()
        scenes.append({"title": title, "text": chunk})
    return {"header": _tidy(head), "notes": _tidy(notes), "scenes": scenes, "appendix": appendix.strip()}


def _tidy(s: str) -> str:
    s = re.sub(r"^\s*-{3,}\s*$", "", s, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def chunks(text: str, small: int = 700, big: int = 6500) -> tuple[list[str], dict]:
    """Đoạn chuyển thể = từng CẢNH (cảnh quá ngắn gộp với cảnh sau; cảnh quá dài cắt theo đoạn văn)."""
    from .gpt_script import split_script
    p = parse(text)
    out: list[str] = []
    for sc in p["scenes"]:
        t = sc["text"]
        if len(t) > big:
            out += split_script(t, target=4000, hard=big)
        elif out and len(out[-1]) < small:
            out[-1] += "\n\n" + t
        else:
            out.append(t)
    return out, p
