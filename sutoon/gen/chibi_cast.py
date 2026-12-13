"""Nhân vật mẫu dựng sẵn theo phong cách chibi (công thức cho render.chibi): chỉ bộ Tam Quốc.

Các nhân vật khác do người dùng tạo theo từng dự án (Claude viết công thức -> ai_assets.render_character).
Mỗi mục: (mã, công thức, meta{label, era, roles, gender, age}).
"""
from __future__ import annotations

from pathlib import Path

# ------------------------------------------------------------------ Tam Quốc (mẫu dựng sẵn duy nhất)
TAM_QUOC = {
    "lu_bo": (
        {"skin": "sang", "look": .25, "eyes": "fierce", "brows": "fierce", "beard": "none",
         "hair": {"style": "long_slick", "color": "#26212a"},
         "hat": {"style": "pheasant", "color": "#5a3f7a", "trim": "#e8b93a", "jewel": "#d23c4b", "feather": "#efe2c4", "bar": "#7a4a2a"},
         "outfit": {"style": "armor", "main": "#c99a3a", "second": "#a8283a", "trim": "#f0c75a", "belt": "#5a3f7a",
                    "hem": "#a8283a", "chest": "beast", "pauldrons": True},
         "extras": ["cape", "halberd"], "cape": "#a8283a", "pole": "#7a2230"},
        {"label": "Lữ Bố (tử kim quan lông trĩ, phương thiên họa kích)", "era": "trung", "gender": "male", "age": "adult",
         "roles": ["lữ bố", "lã bố", "phụng tiên", "ôn hầu"]}),
    "quan_vu": (
        {"skin": "do", "look": .2, "eyes": "phoenix", "brows": "silkworm", "beard": "flowing", "beard_color": "#1f1b20",
         "hair": {"style": "slick", "color": "#1f1b20"}, "hat": {"style": "scarf", "color": "#2f7a4a", "trim": "#e8b93a", "jewel": "#f2efe4"},
         "outfit": {"style": "robe_armor", "main": "#2f7a4a", "second": "#1f5a36", "armor": "#c9a243", "trim": "#e8b93a",
                    "belt": "#c8323a", "skirt": "#2f7a4a", "hem": "#1f5a36", "pauldrons": True, "pauldron_color": "#c9a243"},
         "extras": ["guandao"], "pole": "#2f5a3a"},
        {"label": "Quan Vũ (mặt đỏ, râu dài, thanh long đao)", "era": "trung", "gender": "male", "age": "adult",
         "roles": ["quan vũ", "quan công", "vân trường", "quan vân trường", "mỹ nhiêm công"]}),
    "truong_phi": (
        {"skin": "den", "look": .2, "eyes": "glare", "brows": "wild", "beard": "tiger", "beard_color": "#1b181c", "mouth": "shout",
         "hair": {"style": "slick", "color": "#1b181c"}, "hat": {"style": "helmet", "color": "#3d4257", "trim": "#c49a44", "plume": "#c8323a"},
         "outfit": {"style": "armor", "main": "#3d4257", "second": "#6a2a2a", "trim": "#c49a44", "belt": "#6a2a2a",
                    "hem": "#2f3240", "chest": "beast", "pauldrons": True, "pauldron_color": "#55596b"},
         "extras": ["snake_spear", "cape"], "cape": "#6a2a2a"},
        {"label": "Trương Phi (râu hùm, bát xà mâu)", "era": "trung", "gender": "male", "age": "adult",
         "roles": ["trương phi", "dực đức", "trương dực đức"]}),
    "gia_cat_luong": (
        {"skin": "sang", "look": .15, "eyes": "phoenix", "brows": "thin", "beard": "thin3", "beard_color": "#2a2428", "mouth": "smile",
         "hair": {"style": "slick", "color": "#2a2428"}, "hat": {"style": "luan", "color": "#2c3146", "trim": "#2c3146"},
         "outfit": {"style": "robe", "main": "#f2efe6", "second": "#2c3146", "trim": "#2c3146", "skirt": "#f2efe6",
                    "hem": "#2c3146", "belt": "#3a5a8c"}, "extras": ["fan"]},
        {"label": "Gia Cát Lượng (khăn luân, quạt lông vũ)", "era": "trung", "gender": "male", "age": "adult",
         "roles": ["gia cát lượng", "khổng minh", "ngọa long", "gia cát khổng minh"]}),
}

CAST: dict[str, tuple[dict, dict]] = dict(TAM_QUOC)


def entries() -> list[tuple[str, dict, dict]]:
    return [(cid, rc, meta) for cid, (rc, meta) in CAST.items()]


def profile(meta: dict) -> dict:
    roles = list(meta.get("roles", []))
    return {"label": meta["label"], "era": meta.get("era", ""), "roles": roles,
            "gender": meta.get("gender", "male"), "age": meta.get("age", "adult"),
            "description": ", ".join(roles), "tags": roles + [meta.get("gender", "male"), meta.get("age", "adult")],
            "provenance": "procedural_library"}


def build(out: Path, only: list[str] | None = None) -> list[Path]:
    from ..render import chibi
    res = []
    for cid, rc, meta in entries():
        if only and cid not in only:
            continue
        rc = dict(rc, id=cid, name=meta["label"].split(" (")[0])
        res.append(chibi.make_character(cid, rc, out, profile(meta),
                                        {"kind": "procedural", "generator": "sutoon.gen.chibi_cast",
                                         "note": "Nhân vật chibi vẽ bằng code."}))
    return res
