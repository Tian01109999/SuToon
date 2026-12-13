"""Sinh kho assets lịch sử: ghi vào sutoon.paths.ASSETS (characters/ actions/).

Bối cảnh / ảnh chèn phong cách chibi chưa có bộ sinh sẵn: tạo bằng Claude (ai_assets) hoặc nhập ảnh."""
from __future__ import annotations

import logging
from pathlib import Path

from ..paths import ACTIONS, CHARACTERS, LOGS

log = logging.getLogger("sutoon.gen")


def build_characters(only: list[str] | None = None) -> list[Path]:
    """Nhân vật thư viện theo phong cách chibi (gen.chibi_cast -> render.chibi)."""
    from . import chibi_cast
    out = []
    for d in chibi_cast.build(CHARACTERS, only):
        log.info("nhân vật: %s", d.name)
        out.append(d / "character.json")
    return out


def build_actions() -> list[Path]:
    from . import hist_actions as ha
    return ha.build(ACTIONS)


def contact_sheet(ids: list[str] | None = None) -> Path:
    """Ghép preview.png các nhân vật thành logs/characters_sheet.png để duyệt nhanh."""
    from PIL import Image
    files = sorted(p for p in CHARACTERS.glob("*/preview.png") if not ids or p.parent.name in ids)
    ims = [Image.open(p).convert("RGBA") for p in files]
    if not ims:
        raise FileNotFoundError("Chưa có preview nhân vật")
    w = max(i.width for i in ims)
    h = max(i.height for i in ims)
    cols = min(8, len(ims))
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * w, rows * h), (236, 230, 218, 255))
    for k, im in enumerate(ims):
        sheet.alpha_composite(im, ((k % cols) * w + (w - im.width) // 2, (k // cols) * h + (h - im.height)))
    LOGS.mkdir(parents=True, exist_ok=True)
    out = LOGS / "characters_sheet.png"
    sheet.save(out)
    return out
