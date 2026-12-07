"""Đọc kịch bản người dùng đưa vào: .txt / .md / .srt (mọi bảng mã thường gặp) và .docx (Word)."""
from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_BYTES = 8 * 1024 * 1024


def _docx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    paras = []
    for p in root.iter(W + "p"):
        parts = []
        for node in p.iter():
            if node.tag == W + "t" and node.text:
                parts.append(node.text)
            elif node.tag == W + "tab":
                parts.append("\t")
            elif node.tag in (W + "br", W + "cr"):
                parts.append("\n")
        paras.append("".join(parts))
    return "\n".join(paras)


def _text(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    for enc in ("utf-8", "cp1258", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def read(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("Tệp quá lớn (tối đa 8 MB).")
    name = (filename or "").lower()
    if name.endswith(".docx"):
        try:
            text = _docx(data)
        except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
            raise ValueError("Không đọc được tệp Word (.docx).") from e
    elif name.endswith((".txt", ".md", ".srt", ".text", ".fountain")) or "." not in name:
        text = _text(data)
        if name.endswith(".srt"):   # phụ đề: bỏ số thứ tự và mốc thời gian
            text = "\n".join(l for l in text.splitlines()
                             if l.strip() and not l.strip().isdigit() and "-->" not in l)
    elif name.endswith(".doc"):
        raise ValueError("Tệp .doc (Word đời cũ) chưa hỗ trợ — hãy lưu lại thành .docx hoặc .txt.")
    else:
        raise ValueError("Chỉ hỗ trợ tệp .txt, .md, .srt hoặc .docx.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
