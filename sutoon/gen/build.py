"""Sinh kho assets lịch sử: ghi vào sutoon.paths.ASSETS (characters/ locations/ inserts/ actions/)."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from ..paths import ACTIONS, ASSETS, CHARACTERS, INSERTS, LOCATIONS, LOGS

log = logging.getLogger("sutoon.gen")


def build_characters(only: list[str] | None = None) -> list[Path]:
    from ..render import puppetgen as pg
    from . import hist_chars as hc
    hc.register()
    out = []
    for cid, d in hc.CHARACTERS.items():
        if only and cid not in only:
            continue
        meta = {"label": d["label"], "tags": d.get("roles", []), "library": True}
        path = pg.make_character(cid, dict(d["params"]), CHARACTERS, meta=meta, preview=True)
        data = json.loads(path.read_text(encoding="utf-8"))
        prof = data.setdefault("profile", {})
        prof.update({"label": d["label"], "era": d["era"], "roles": d.get("roles", []),
                     "tags": list(dict.fromkeys(d.get("roles", []) + prof.get("tags", []))),
                     "gender": d["params"].get("gender", "male"), "age": d["params"].get("age", "adult")})
        data["provenance"] = {"kind": "procedural", "generator": "sutoon.gen.hist_chars",
                              "note": "Nhân vật lịch sử gốc, vẽ bằng code."}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        log.info("nhân vật: %s", cid)
        out.append(path)
    return out


def build_locations(only: list[str] | None = None) -> list[Path]:
    from . import hist_locs as hl
    return hl.build(LOCATIONS, only)


def build_inserts(only: list[str] | None = None) -> list[Path]:
    from . import hist_inserts as hi
    return hi.build(INSERTS, only)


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
