"""Giai đoạn trang phục của nhân vật: cùng một người qua nhiều thời kỳ (khởi binh mặc thường phục -> lên ngôi mặc long
bào...). MẶT và TÓC giữ nguyên (da, mắt, mày, miệng, râu, tóc, nốt ruồi / sẹo...), chỉ thay mũ, áo / giáp, đồ mang theo.

Mỗi giai đoạn = một bộ ảnh nhân vật mới trong kho (ai_<gốc>__<giai đoạn>, vẽ từ công thức gốc + trang phục mới) và
CharacterDef.stages[] trỏ tới nó kèm shot bắt đầu; Storyboard.asset_of() chọn bộ ảnh theo shot khi dựng.
Trang phục lấy từ mẫu có sẵn (PRESETS, không cần AI) hoặc nhờ AI thiết kế theo mô tả (chỉ lấy phần trang phục).
"""
from __future__ import annotations

import copy
import json
import logging
import re
import threading
import time
import unicodedata

from .paths import CHARACTERS

log = logging.getLogger("sutoon.costumes")

FACE_KEYS = ("skin", "look", "eyes", "brows", "mouth", "beard", "beard_color", "blush", "hair", "adorn")   # giữ nguyên
COSTUME_KEYS = ("hat", "outfit", "extras", "cape", "pole", "flag")                                     # thay theo giai đoạn

# mẫu trang phục: (tên, dành cho nữ?, công thức trang phục). Mũ ưu tiên kiểu còn lộ tóc (đặc điểm nhận diện).
PRESETS: dict[str, tuple[str, bool | None, dict]] = {
    "thuong_phuc": ("Thường phục (áo vải nâu, đầu trần)", None, {
        "hat": {"style": "none"},
        "outfit": {"style": "peasant", "main": "#8a6a4a", "second": "#5a4632", "trim": "#c9a36a", "belt": "#5a3a22"},
        "extras": []}),
    "nghia_quan": ("Nghĩa quân khởi binh (áo vải, khăn đỏ, kiếm)", False, {
        "hat": {"style": "headband", "color": "#b8282a", "trim": "#b8282a"},
        "outfit": {"style": "peasant", "main": "#6a5a42", "second": "#b8282a", "trim": "#e0b43c", "belt": "#b8282a"},
        "extras": ["sword"]}),
    "nho_si": ("Nho sĩ / thư sinh (áo bào trắng, khăn vuông)", False, {
        "hat": {"style": "scholar", "color": "#2a2a36", "trim": "#2a2a36"},
        "outfit": {"style": "robe", "main": "#ece6d4", "second": "#2a4a8a", "trim": "#2a4a8a", "belt": "#2a4a8a",
                   "hem": "#2a4a8a"},
        "extras": []}),
    "vo_tuong": ("Võ tướng (bào khoác giáp, kim quan, áo choàng)", False, {
        "hat": {"style": "guan", "color": "#e0b43c", "trim": "#e0b43c", "jewel": "#b8282a"},
        "outfit": {"style": "robe_armor", "main": "#b8282a", "second": "#7a1e22", "armor": "#c9a243", "trim": "#e0b43c",
                   "belt": "#5a3a22", "skirt": "#b8282a", "hem": "#7a1e22", "pauldrons": True, "pauldron_color": "#c9a243",
                   "chest": "beast"},
        "extras": ["cape", "sword"], "cape": "#b8282a"}),
    "dai_tuong": ("Đại tướng (minh quang giáp, mũ trụ, cờ lệnh)", False, {
        "hat": {"style": "winged_helmet", "color": "#b9b4a8", "trim": "#e0b43c", "plume": "#b8282a"},
        "outfit": {"style": "plate", "main": "#c9a243", "second": "#7a1e22", "trim": "#e0b43c", "belt": "#7a1e22",
                   "hem": "#7a1e22", "pauldrons": True, "pauldron_color": "#c9a243"},
        "extras": ["cape", "flag"], "cape": "#7a1e22", "flag": {"color": "#b8282a", "border": "#e0b43c", "mark": True}}),
    "vua": ("Vua (long bào vàng, mũ vua)", False, {
        "hat": {"style": "crown", "color": "#e0b43c", "trim": "#f5d76e", "jewel": "#b8282a"},
        "outfit": {"style": "dragon", "main": "#e0b43c", "second": "#b8282a", "trim": "#f5d76e", "belt": "#4fa37a",
                   "hem": "#2a4a8a"},
        "extras": []}),
    "hoang_de": ("Hoàng đế đại lễ (long bào, mũ miện chuỗi ngọc)", False, {
        "hat": {"style": "mian", "color": "#1d1b22", "trim": "#e0b43c", "jewel": "#e0b43c"},
        "outfit": {"style": "dragon", "main": "#e0b43c", "second": "#b8282a", "trim": "#f5d76e", "belt": "#4fa37a",
                   "hem": "#2a4a8a"},
        "extras": ["tassels"]}),
    "vuong_hau": ("Vương / hầu (áo bào đỏ, kim quan)", False, {
        "hat": {"style": "guan", "color": "#e0b43c", "trim": "#e0b43c", "jewel": "#4fa37a"},
        "outfit": {"style": "robe", "main": "#b8282a", "second": "#e0b43c", "trim": "#e0b43c", "belt": "#e0b43c",
                   "hem": "#7a1e22"},
        "extras": []}),
    "quan_van": ("Quan văn (quan phục bổ tử, khăn phốc đầu)", False, {
        "hat": {"style": "futou", "color": "#1d1b22", "trim": "#1d1b22"},
        "outfit": {"style": "court", "main": "#2a4a8a", "second": "#e0b43c", "trim": "#e0b43c", "belt": "#e0b43c"},
        "extras": []}),
    "nha_su": ("Nhà sư (áo nâu sồng, cà sa)", None, {
        "hat": {"style": "none"},
        "outfit": {"style": "monk", "main": "#9a6a3a", "second": "#b8562a", "trim": "#e0b43c"},
        "extras": []}),
    "dao_si": ("Đạo sĩ / ẩn sĩ (đạo bào, liên hoa quan)", False, {
        "hat": {"style": "lotus", "color": "#e0b43c", "trim": "#e0b43c"},
        "outfit": {"style": "taoist", "main": "#3a5a6a", "second": "#ece6d4", "trim": "#ece6d4", "belt": "#ece6d4"},
        "extras": []}),
    "tu_nhan": ("Tù nhân (áo vải xám rách, đầu trần)", None, {
        "hat": {"style": "none"},
        "outfit": {"style": "peasant", "main": "#8a8478", "second": "#5a564e", "trim": "#5a564e", "belt": "#5a564e"},
        "extras": []}),
    "hoang_hau": ("Hoàng hậu (áo váy đỏ vàng, phượng quan)", True, {
        "hat": {"style": "phoenix", "color": "#e0b43c", "trim": "#f5d76e", "jewel": "#b8282a"},
        "outfit": {"style": "ruqun", "main": "#b8282a", "second": "#e0b43c", "trim": "#f5d76e", "belt": "#e0b43c",
                   "skirt": "#e0b43c"},
        "extras": []}),
    "thon_nu": ("Thôn nữ (áo tứ thân, đầu trần)", True, {
        "hat": {"style": "none"},
        "outfit": {"style": "tu_than", "main": "#8a6a4a", "second": "#b8282a", "trim": "#e0b43c", "belt": "#4fa37a"},
        "extras": []}),
    "nu_tuong": ("Nữ tướng (giáp, áo choàng, kiếm)", True, {
        "hat": {"style": "none"},
        "outfit": {"style": "armor", "main": "#c9a243", "second": "#b8282a", "trim": "#e0b43c", "belt": "#b8282a",
                   "hem": "#b8282a", "chest": "mirror", "pauldrons": True},
        "extras": ["cape", "sword"], "cape": "#b8282a"}),
}

# đọc lời kể / thoại để gợi ý giai đoạn: (mẫu trang phục, tên giai đoạn, biểu thức)
CUES = [
    ("hoang_de", "Xưng đế", r"xưng đế|lên ngôi hoàng đế|đăng cơ|làm hoàng đế"),
    ("vua", "Lên ngôi", r"lên ngôi|đăng quang|xưng vương|lên làm vua|tức vị|lên ngai|làm vua"),
    ("hoang_hau", "Làm hoàng hậu", r"phong (?:làm )?hoàng hậu|lập (?:làm )?hoàng hậu|lên ngôi hoàng hậu"),
    ("nghia_quan", "Khởi binh", r"khởi binh|khởi nghĩa|dấy binh|tụ nghĩa|phất cờ|tụ tập nghĩa sĩ|chiêu mộ"),
    ("vo_tuong", "Cầm quân", r"phong (?:làm )?tướng|bái tướng|làm tướng|cầm quân|thống lĩnh|xuất quân|ra trận|kéo quân|đem quân|"
                              r"dẫn(?: [\wÀ-ỹ]+){0,3} (?:quân|binh)"),
    ("quan_van", "Làm quan", r"thi đỗ|đỗ (?:trạng nguyên|tiến sĩ|đạt)|làm quan|nhậm chức|ra làm quan"),
    ("nha_su", "Xuất gia", r"xuất gia|đi tu|quy y|cắt tóc đi tu"),
    ("tu_nhan", "Bị bắt", r"bị bắt|bị giam|vào ngục|ngồi tù|bị cầm tù|bị xiềng"),
]


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:24] or "gd"


def _read(aid: str) -> dict:
    p = CHARACTERS / aid / "character.json"
    if not p.is_file():
        raise ValueError(f"Kho không có nhân vật '{aid}'")
    return json.loads(p.read_text(encoding="utf-8"))


def base_recipe(aid: str) -> dict:
    """Công thức chibi của nhân vật gốc (lưu kèm character.json)."""
    rec = _read(aid).get("recipe")
    if not rec or "outfit" not in rec:
        raise ValueError("Nhân vật này không có công thức để vẽ lại (chỉ nhân vật chibi mới thay đồ được).")
    return rec


def make_variant(base_aid: str, costume: dict, stage_name: str, note: str = "") -> str:
    """Vẽ nhân vật `base_aid` mặc trang phục `costume` (khoá trong COSTUME_KEYS) -> mã bộ ảnh mới trong kho."""
    from .render import chibi
    d = _read(base_aid)
    rec = copy.deepcopy(base_recipe(base_aid))
    for k in COSTUME_KEYS:
        rec.pop(k, None)
    rec.update(copy.deepcopy({k: v for k, v in costume.items() if k in COSTUME_KEYS}))
    rec.setdefault("hat", {"style": "none"})
    rec.setdefault("extras", [])
    root = base_aid.split("__")[0]
    root = root if root.startswith("ai_") else "ai_" + root
    aid, n = f"{root}__{_slug(stage_name)}", 2
    while (CHARACTERS / aid).exists():
        aid, n = f"{root}__{_slug(stage_name)}_{n}", n + 1
    prof = copy.deepcopy(d.get("profile") or {})
    base_label = str(prof.get("label") or rec.get("name") or base_aid).split(" (")[0]
    prof["label"] = f"{base_label} ({stage_name})"
    prof["outfit"] = rec["outfit"].get("style", "")
    prof["costume_of"] = base_aid
    rec.update(id=aid, name=base_label)
    chibi.make_character(aid, rec, CHARACTERS, prof,
                         {"kind": "ai_recipe", "generator": "sutoon.costumes", "costume_of": base_aid,
                          "note": note or f"Trang phục giai đoạn '{stage_name}' của {base_label} (giữ mặt, tóc)."})
    from . import asset_library as lib
    if hasattr(lib, "invalidate"):
        lib.invalidate()
    return aid


def preset_costume(key: str) -> dict:
    if key not in PRESETS:
        raise ValueError("Không có mẫu trang phục này.")
    return copy.deepcopy(PRESETS[key][2])


def design_ai(base_aid: str, desc: str, project: str = "", eng: str | None = None) -> dict:
    """Nhờ AI thiết kế trang phục theo mô tả; chỉ lấy phần trang phục (mặt / tóc của nhân vật gốc giữ nguyên)."""
    from . import ai_assets as A
    d = _read(base_aid)
    prof = d.get("profile") or {}
    label = str(prof.get("label") or base_aid)
    ask = (f"CÙNG MỘT NGƯỜI với nhân vật đã có: {label}. Giữ nguyên khuôn mặt, kiểu tóc, râu (sẽ lấy lại từ nhân vật cũ); "
           f"CHỈ THIẾT KẾ TRANG PHỤC cho giai đoạn mới: {desc.strip()}. Chọn hat / outfit / màu / extras đúng vai trò và "
           "thời kỳ đó; ưu tiên mũ còn lộ tóc (guan, crown, futou, lotus...) hoặc đầu trần.")
    eng = eng or A.engine()
    r = A._generate(A.build_prompt("character", ask, prof.get("era", ""), "", None, project), A.schema("character"), eng)
    chibi = A.clean_character(r)["chibi"]
    return {k: chibi[k] for k in COSTUME_KEYS if k in chibi}


BASE = "goc"   # mẫu đặc biệt: trang phục gốc của nhân vật (không vẽ mới) — vd gốc đã là long bào: "Lên ngôi" = gốc
# trang phục gốc đã đúng giai đoạn này -> gợi ý giai đoạn TRƯỚC đó mặc đồ khác, từ shot sự kiện về đồ gốc
SAME_OUTFIT = {"vua": {"dragon"}, "hoang_de": {"dragon"}, "vo_tuong": {"armor", "robe_armor", "plate"},
               "dai_tuong": {"armor", "robe_armor", "plate"}, "quan_van": {"court"}, "nha_su": {"monk"},
               "hoang_hau": {"ruqun"}, "nghia_quan": {"peasant"}}
BEFORE = {"vua": "vuong_hau", "hoang_de": "vuong_hau", "hoang_hau": "thon_nu"}   # đồ mặc trước sự kiện (mặc định thường phục)


def presets_view(gender: str = "") -> list[dict]:
    out = [{"id": BASE, "label": "Trang phục gốc của nhân vật (không vẽ mới)"}]
    for k, (label, female, _c) in PRESETS.items():
        if female is None or gender not in ("male", "female") or female == (gender == "female"):
            out.append({"id": k, "label": label})
    return out


# ------------------------------------------------------------------ giai đoạn trong dự án
def _sb(project: str):
    from . import project as P
    sb = P.load_sb(project)
    if sb is None:
        raise ValueError("Dự án chưa có storyboard")
    return P, sb


def _base(sb, cid: str):
    cd = sb.character(cid.split("@")[0])
    if cd is None:
        raise ValueError(f"Không có nhân vật {cid}")
    if not cd.asset_id:
        raise ValueError(f"{cd.name} chưa có tài nguyên — tạo nhân vật trước rồi mới thêm giai đoạn.")
    return cd


def add_stage(project: str, cid: str, name: str, from_shot: str | None, preset: str = "", desc: str = "",
              eng: str | None = None, costume: dict | None = None) -> dict:
    """Thêm giai đoạn: vẽ trang phục (mẫu có sẵn hoặc AI theo mô tả) rồi gắn vào nhân vật. Trả về giai đoạn mới."""
    from .schema import CharacterStage
    P, sb = _sb(project)
    cd = _base(sb, cid)
    name = (name or "").strip()[:40] or (PRESETS[preset][0].split(" (")[0] if preset in PRESETS else
                                          "Trang phục gốc" if preset == BASE else "Giai đoạn mới")
    if from_shot and not any(s.id == from_shot for s in sb.shots):
        raise ValueError("Không có shot này")
    if costume is not None:   # trang phục tự lập từ mô tả nhân vật (auto_plan)
        how = preset or "auto"
    elif preset == BASE:
        costume, how = None, BASE
    elif preset:
        costume, how = preset_costume(preset), preset
    elif desc.strip():
        costume, how = design_ai(cd.asset_id, desc, project, eng), desc.strip()[:300]
    else:
        raise ValueError("Chọn một mẫu trang phục hoặc mô tả trang phục cho AI vẽ.")
    aid = cd.asset_id if costume is None else make_variant(cd.asset_id, costume, name)
    P2, sb = _sb(project)   # đọc lại: AI chạy lâu, người dùng có thể đã sửa dự án
    cd = _base(sb, cid)
    sid = f"g{int(time.time() * 1000) % 10_000_000}"
    st = CharacterStage(id=sid, name=name, asset_id=aid, from_shot=from_shot or None, costume=how)
    cd.stages.append(st)
    P.save_sb(project, sb)
    return st.model_dump(mode="json")


def update_stage(project: str, cid: str, stage_id: str, changes: dict) -> None:
    P, sb = _sb(project)
    cd = _base(sb, cid)
    st = next((x for x in cd.stages if x.id == stage_id), None)
    if st is None:
        raise ValueError("Không có giai đoạn này")
    if "name" in changes:
        st.name = str(changes["name"] or st.name).strip()[:40] or st.name
    if "from_shot" in changes:
        v = changes["from_shot"] or None
        if v and not any(s.id == v for s in sb.shots):
            raise ValueError("Không có shot này")
        st.from_shot = v
    P.save_sb(project, sb)


def remove_stage(project: str, cid: str, stage_id: str) -> None:
    """Bỏ giai đoạn khỏi nhân vật (bộ ảnh vẫn ở kho, xoá ở tab Kho nếu muốn). Shot đang ép giai đoạn này về tự động."""
    P, sb = _sb(project)
    cd = _base(sb, cid)
    cd.stages = [x for x in cd.stages if x.id != stage_id]
    for sh in sb.shots:
        for ci in sh.characters:
            if ci.stage == stage_id:
                ci.stage = None
    P.save_sb(project, sb)


def set_shot_stage(project: str, sid: str, cid: str, stage: str | None) -> None:
    """Trang phục của nhân vật trong một shot: None / "" = tự theo giai đoạn, "base" = gốc, hoặc id giai đoạn."""
    P, sb = _sb(project)
    sh = next((s for s in sb.shots if s.id == sid), None)
    if sh is None:
        raise ValueError("Không có shot này")
    ci = next((c for c in sh.characters if c.id == cid), None)
    if ci is None:
        raise ValueError(f"Shot {sid} không có nhân vật {cid}")
    cd = _base(sb, cid)
    if stage and stage != "base" and not any(x.id == stage for x in cd.stages):
        raise ValueError("Không có giai đoạn này")
    ci.stage = stage or None
    P.save_sb(project, sb)


TITLES = {"vua", "hoàng", "đế", "chúa", "tướng", "quận", "công", "hầu", "vương", "thái", "tử", "hoàng hậu", "bà", "ông",
          "quan", "tể", "tướng", "đại", "tiên", "sinh", "tiểu", "thư", "công chúa", "nguyên", "phi"}
CROWD = re.compile(r"^(quân|lính|dân|đám|bọn|toán|đoàn|binh|nghĩa quân|quan lại|cung nữ|thị vệ|người)\b", re.I)
PRONOUN = r"(?:ông|bà|hắn|y|ngài|người|chàng|nàng|cậu|anh)"


def _aliases(cd, others: set[str]) -> list[str]:
    """Tên gọi của nhân vật trong lời kể: tên đầy đủ, tên riêng (chữ cuối, nếu không trùng người khác), tên hiệu trong vai
    ("Hoàng đế Quang Trung" -> "quang trung")."""
    out = {cd.name.lower()}
    last = cd.name.split()[-1].lower() if cd.name.split() else ""
    if last and last not in others:
        out.add(last)
    for run in re.findall(r"(?:[A-ZÀ-Ỹ][\wÀ-ỹ]*\s?)+", cd.role or ""):
        w = run.split()
        while w and w[0].lower() in TITLES:
            w = w[1:]
        if len(w) >= 2:
            out.add(" ".join(w).lower())
            out.add(" ".join(w[-2:]).lower())
    return sorted(out, key=len, reverse=True)


def _outfit(aid: str | None) -> str:
    try:
        return str(((_read(aid or "").get("recipe") or {}).get("outfit") or {}).get("style") or "")
    except (OSError, ValueError):
        return ""


def _find(alias: str, text: str) -> list[re.Match]:
    """Chỗ nhắc tên trong `text` (giữ hoa / thường như lời kể). Tên một âm tiết (Huệ, Chỉnh...) dễ trùng từ thường
    ("tế cáo", "bảo") -> phải viết hoa và không dính vào tên riêng khác ("Bảo Lạc")."""
    out = []
    for m in re.finditer(r"(?<![\wÀ-ỹ])" + re.escape(alias) + r"(?![\wÀ-ỹ])", text, re.I):
        if " " not in alias:
            if not m.group(0)[:1].isupper():
                continue
            nxt = text[m.end():].lstrip()[:1]
            prv = text[:m.start()].rstrip()[-1:]
            if nxt.isupper() or (prv.isalpha() and prv.isupper()):
                continue
        out.append(m)
    return out


def _events(sb) -> list[dict]:
    """Sự kiện đổi trang phục trong lời kể [{cd, key, label, i, sid, quote}]. Đọc lời kể / thoại theo thứ tự shot, từng câu: câu có "lên ngôi", "khởi binh", "cầm quân"... -> tìm NGƯỜI ĐƯỢC KỂ:
    tên gần nhất phía trước từ khoá trong cùng mệnh đề, hoặc tên đứng đầu một mệnh đề trước đó (chủ ngữ: "Nguyễn Huệ tế
    cáo trời đất, lên ngôi hoàng đế"), hoặc "ông / ngài..." khi shot chỉ có một nhân vật chính -> gợi ý giai đoạn bắt
    đầu từ shot đó. Bỏ vai đám đông, giai đoạn đã có, gợi ý trùng."""
    cands = [cd for cd in sb.characters if "@" not in cd.id and cd.asset_id and not CROWD.match(cd.name.strip())]
    # tên kiểu quan hệ ("Bà nội Trịnh Cán") chứa trọn tên người khác: không giành tên riêng ("Cán") của người đó
    rel = {cd.id for cd in cands if any(o.id != cd.id and o.name.lower() in cd.name.lower() for o in cands)}
    lasts: dict[str, int] = {}
    for cd in cands:
        if cd.name.split() and cd.id not in rel:
            k = cd.name.split()[-1].lower()
            lasts[k] = lasts.get(k, 0) + 1
    dup = {k for k, n in lasts.items() if n > 1}
    names = {cd.id: _aliases(cd, dup | ({cd.name.split()[-1].lower()} if cd.id in rel else set())) for cd in cands}
    title = r"^\s*(?:(?:vua|chúa|tướng|quận|hoàng đế|thái tử|công chúa|bà|ông)\s+)?"

    def nearest(text: str):
        who, best = None, -1
        for cd in cands:
            for al in names[cd.id]:
                for m in _find(al, text):
                    if m.end() > best:
                        who, best = cd, m.end()
        return who

    def opener(clause: str):
        for cd in cands:
            for al in names[cd.id]:
                if any(re.match(title + r"$", clause[:m.start()], re.I) for m in _find(al, clause)):
                    return cd
        return None

    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for i, sh in enumerate(sb.shots):
        mains = {c.id.split("@")[0] for c in sh.characters if any(cd.id == c.id.split("@")[0] for cd in cands)}
        for sent in re.split(r"[.!?;:\n]+", " ".join(ln.text for ln in sh.lines)):
            for key, label, pat in CUES:
                m = re.search(r"(?<![\wÀ-ỹ])(?:" + pat + r")(?![\wÀ-ỹ])", sent, re.I)
                if not m:
                    continue
                clauses = sent[:m.start()].split(",")
                who = nearest(clauses[-1])
                if who is None:
                    for cl in reversed(clauses[:-1]):
                        who = opener(cl)
                        if who is not None or nearest(cl) is not None:
                            break   # mệnh đề có người khác làm chủ ngữ / tân ngữ: không đoán tiếp
                if who is None and len(mains) == 1 and re.search(r"(?<![\wÀ-ỹ])" + PRONOUN + r"\s+(?:\S+\s+){0,2}$",
                                                                clauses[-1], re.I):
                    who = sb.character(next(iter(mains)))
                if who is None or (who.id, key) in seen:
                    continue
                if key in ("hoang_hau", "vua", "hoang_de") and (key == "hoang_hau") != (who.gender == "female"):
                    continue
                seen.add((who.id, key))
                out.append({"cd": who, "key": key, "label": label, "i": i, "sid": sh.id, "quote": sent.strip()[:160]})
                break   # một câu một sự kiện ("lên ngôi hoàng đế" khớp cả Xưng đế lẫn Lên ngôi)
    return out



# ------------------------------------------------------------------ kế hoạch giai đoạn (mô tả nhân vật + sự kiện)
COLORS = [("xanh chàm", "#2a3f6e"), ("xanh lam", "#2a4a8a"), ("xanh lá", "#3a6a3a"), ("xanh lục", "#3a6a3a"),
          ("xanh đen", "#23303a"), ("chàm", "#2a3f6e"), ("nâu", "#6a4a2a"), ("đỏ", "#b8282a"), ("trắng", "#ece6d4"),
          ("đen", "#2a2a2e"), ("vàng", "#e0b43c"), ("xám", "#8a8478"), ("tím", "#5a3f7a"), ("lam", "#2a4a8a"),
          ("lục", "#3a6a3a"), ("hồng", "#d87a8a"), ("cam", "#d8783a"), ("sẫm", "#3a3330"), ("gấm", "#c9a243")]
_COL = "|".join(re.escape(k) for k, _ in COLORS)
EARLY = r"ban đầu|lúc đầu|thuở (?:nhỏ|hàn vi|trẻ|thiếu thời)|khi còn (?:trẻ|nhỏ|nghèo|hàn vi|là)|thời trẻ"


def _sentences(desc: str) -> list[str]:
    return [x.strip() for x in re.split(r"[.;\n]+", desc or "") if x.strip()]


def _phase_text(desc: str, pat: str) -> str:
    """Câu trong mô tả nhân vật nói về giai đoạn `pat` và có trang phục ("Khi lên ngôi mặc áo gấm, vẫn đeo gươm")."""
    for x in _sentences(desc):
        if re.search(pat, x, re.I) and re.search(r"mặc|áo|giáp|bào|khăn|mũ|đeo", x, re.I):
            return x
    return ""


def _tune(costume: dict, text: str, base_extras: list[str], keep_sword: bool) -> dict:
    """Chỉnh trang phục mẫu theo câu mô tả giai đoạn: màu áo (áo vải chàm), màu đai (đai nâu), đeo gươm / kiếm."""
    c = copy.deepcopy(costume)
    o = c.setdefault("outfit", {})
    col = dict(COLORS)
    m = re.search(r"(?:áo|bào|giáp)(?: [\wÀ-ỹ]+){0,2}? (" + _COL + r")(?![\wÀ-ỹ])", text, re.I)
    if m:
        o["main"] = col[m.group(1).lower()]
        o["second"] = _dark(o["main"])
    m = re.search(r"(?:đai|thắt lưng)(?: [\wÀ-ỹ]+){0,1}? (" + _COL + r")(?![\wÀ-ỹ])", text, re.I)
    if m:
        o["belt"] = col[m.group(1).lower()]
    ex = list(c.get("extras") or [])
    if (keep_sword or re.search(r"gươm|kiếm", text, re.I)) and "sword" in base_extras and "sword" not in ex:
        ex.append("sword")
    c["extras"] = ex[:3]
    return c


def _dark(h: str, k: float = .3) -> str:
    h = h.lstrip("#")
    return "#%02x%02x%02x" % tuple(int(int(h[i:i + 2], 16) * (1 - k)) for i in (0, 2, 4))


CUE_PAT = {k: p for k, _l, p in CUES}


def plan_for(sb, cd, evs: list[dict]) -> list[dict]:
    """Các giai đoạn nên có của một nhân vật theo thứ tự shot. Trang phục gốc khớp sự kiện nào thì sự kiện đó dùng
    đồ gốc (không vẽ mới), các giai đoạn trước / sau vẽ mới; mô tả nhân vật ("Ban đầu mặc áo vải chàm và đai nâu",
    "Khi lên ngôi mặc áo gấm, vẫn đeo gươm") chỉnh màu / gươm cho từng bộ."""
    have = {x.costume for x in cd.stages}
    evs = sorted((e for e in evs if e["cd"].id == cd.id and e["key"] not in have), key=lambda e: e["i"])
    if not evs:
        return []
    shots = [k for k, x in enumerate(sb.shots) if any(c.id.split("@")[0] == cd.id for c in x.characters)]
    first = shots[0] if shots else evs[0]["i"]
    base_style = _outfit(cd.asset_id)
    try:
        base_extras = list(base_recipe(cd.asset_id).get("extras") or [])
    except (OSError, ValueError):
        base_extras = []
    k = next((j for j, e in enumerate(evs) if base_style in SAME_OUTFIT.get(e["key"], ())), None)

    def item(e: dict | None, preset: str, stage: str, i: int, quote: str, costume: dict | None = None) -> dict:
        return {"cid": cd.id, "name": cd.name, "preset": preset,
                "preset_label": "trang phục gốc, không vẽ mới" if preset == BASE else PRESETS[preset][0],
                "stage": stage, "from_shot": sb.shots[i].id, "shot_no": i + 1, "quote": quote, "costume": costume}

    out = []
    if k is not None and first < evs[0]["i"]:   # trước sự kiện đầu tiên: đồ khác đồ gốc ("Ban đầu mặc áo vải chàm")
        pre = BEFORE.get(evs[k]["key"], "thuong_phuc")
        if cd.gender == "female" and pre == "vuong_hau":
            pre = "thon_nu"
        txt = _phase_text(cd.description, EARLY)
        out.append(item(None, pre, "Thuở đầu" if txt else f"Trước khi {evs[k]['label'].lower()}", first,
                        txt or "(lần đầu xuất hiện)", _tune(preset_costume(pre), txt, base_extras, False)))
    for j, e in enumerate(evs):
        if j == k:
            out.append(item(e, BASE, e["label"], e["i"], e["quote"]))
            continue
        txt = _phase_text(cd.description, CUE_PAT[e["key"]])
        military = e["key"] in ("vo_tuong", "dai_tuong", "nghia_quan")
        out.append(item(e, e["key"], e["label"], e["i"], e["quote"],
                        _tune(preset_costume(e["key"]), txt, base_extras, military)))
    return out


# ------------------------------------------------------------------ AI đọc diễn biến -> chia giai đoạn
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _shot_text(sh, n: int = 120) -> str:
    t = " ".join(x.text for x in sh.lines if x.text) or (sh.subtitle or "")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n] + ("…" if len(t) > n else "")


def _ai_schema() -> dict:
    s = {"type": "string"}
    return {"type": "object", "properties": {"chars": {"type": "array", "items": {"type": "object", "properties": {
        "id": s, "stages": {"type": "array", "items": {"type": "object", "properties": {
            "name": s, "from": {"type": "integer"}, "preset": {"type": "string", "enum": [*PRESETS, BASE]},
            "main": s, "belt": s, "sword": {"type": "boolean"}, "reason": s},
            "required": ["name", "from", "preset"]}}}, "required": ["id", "stages"]}}}, "required": ["chars"]}


def ai_prompt(sb, cds: list) -> str:
    mark = {cd.id: chr(65 + k) for k, cd in enumerate(cds)}
    rows = []
    for k, sh in enumerate(sb.shots):
        who = "".join(sorted({mark[c.id.split("@")[0]] for c in sh.characters if c.id.split("@")[0] in mark}))
        rows.append(f"{k + 1}{' [' + who + ']' if who else ''}: {_shot_text(sh)}")
    def one(cd) -> str:
        try:
            r = base_recipe(cd.asset_id)
        except (OSError, ValueError):
            r = {}
        o = r.get("outfit") or {}
        return (f"- {mark[cd.id]} = id {cd.id}: {cd.name} ({'nữ' if cd.gender == 'female' else 'nam'}) | vai: "
                f"{cd.role or '-'} | mô tả: {cd.description or '-'} | TRANG PHỤC GỐC đang vẽ: kiểu {o.get('style', '?')}, "
                f"màu {o.get('main', '?')}, mũ {(r.get('hat') or {}).get('style', 'none')}, mang {r.get('extras') or []}")
    return "\n".join([
        f"Bạn là nhà thiết kế phục trang của phim hoạt hình lịch sử \"{sb.title}\". Đọc DIỄN BIẾN từng shot dưới đây,",
        "hiểu bối cảnh lịch sử, rồi chia GIAI ĐOẠN TRANG PHỤC cho từng nhân vật chính. Mặt, tóc giữ nguyên — chỉ thay đồ.",
        "Chỉ trả về JSON đúng schema.", "",
        "NHÂN VẬT CHÍNH (chữ cái dùng để đánh dấu shot có mặt người đó):", *map(one, cds), "",
        "MẪU TRANG PHỤC (preset):", *[f"- {k}: {v[0]}{' (nữ)' if v[1] else ''}" for k, v in PRESETS.items()],
        f"- {BASE}: trang phục gốc đang vẽ (không vẽ mới)", "",
        "DIỄN BIẾN (số shot [nhân vật có mặt]: lời kể / thoại):", *rows, "",
        "QUY TẮC:",
        "- Đổi trang phục khi thân phận / hoàn cảnh THẬT SỰ đổi theo câu chuyện: thường dân -> khởi binh -> cầm quân ->",
        "  lên ngôi, xuất gia, bị bắt, cải trang... Nhắc lại / hồi tưởng / dự định chưa xảy ra thì KHÔNG đổi.",
        "- from = số shot bắt đầu giai đoạn (shot đầu tiên của giai đoạn đó mà nhân vật có mặt). Xếp tăng dần.",
        "- Giai đoạn đầu tiên bắt đầu ở lần xuất hiện đầu tiên của nhân vật. Trang phục gốc hợp giai đoạn nào thì giai",
        f"  đoạn đó dùng preset={BASE}. Cả phim chỉ một trang phục thì stages = [].",
        "- main / belt: màu áo / đai dạng #rrggbb khi mô tả nhân vật hoặc lời kể nêu rõ (áo vải chàm, áo gấm...), không thì",
        "  để rỗng. sword = có đeo gươm / kiếm trong giai đoạn đó. name: tên giai đoạn ngắn tiếng Việt. reason: 1 câu,",
        "  trích ý lời kể ở shot bắt đầu. Tối đa 5 giai đoạn mỗi người; nhân vật nữ không dùng mẫu nam và ngược lại.",
    ])


def _ai_costume(preset: str, it: dict, base_extras: list[str]) -> dict | None:
    if preset == BASE:
        return None
    c = preset_costume(preset)
    o = c.setdefault("outfit", {})
    if _HEX.match(str(it.get("main") or "")):
        o["main"] = it["main"].lower()
        o["second"] = _dark(o["main"])
    if _HEX.match(str(it.get("belt") or "")):
        o["belt"] = it["belt"].lower()
    ex = [x for x in (c.get("extras") or []) if x != "sword"]
    if it.get("sword") is True or (it.get("sword") is None and "sword" in (c.get("extras") or [])):
        ex.append("sword")
    c["extras"] = ex[:3]
    return c


def ai_plan(project: str, cids: list[str], eng: str | None = None) -> dict[str, list[dict]]:
    """AI đọc diễn biến cả phim -> giai đoạn trang phục của các nhân vật chính (cùng dạng plan_for). Máy kiểm tra lại:
    shot bắt đầu phải có mặt nhân vật, bỏ giai đoạn lặp trang phục liền kề, bỏ "gốc" đứng đầu (mặc định đã là gốc)."""
    from . import ai_assets as A
    _P, sb = _sb(project)
    cds = [cd for c in cids for cd in [sb.character(c)] if cd is not None and cd.asset_id]
    if not cds:
        return {}
    r = A._generate(ai_prompt(sb, cds), _ai_schema(), eng)
    out: dict[str, list[dict]] = {cd.id: [] for cd in cds}
    for ch in r.get("chars") or []:
        cd = next((c for c in cds if c.id == str(ch.get("id") or "").strip()), None)
        if cd is None:
            continue
        idx = [k for k, x in enumerate(sb.shots) if any(c.id.split("@")[0] == cd.id for c in x.characters)]
        if not idx:
            continue
        try:
            base_extras = list(base_recipe(cd.asset_id).get("extras") or [])
        except (OSError, ValueError):
            base_extras = []
        items, last = [], BASE
        for it in sorted(ch.get("stages") or [], key=lambda x: int(x.get("from") or 0))[:6]:
            pr = str(it.get("preset") or "")
            if pr not in PRESETS and pr != BASE:
                continue
            if pr in PRESETS and PRESETS[pr][1] is not None and PRESETS[pr][1] != (cd.gender == "female"):
                continue   # mẫu nam cho nhân vật nữ / ngược lại
            n = int(it.get("from") or 1) - 1
            i = next((k for k in idx if k >= n), None)
            if i is None or (items and i <= items[-1]["_i"]):
                continue
            key = (pr, str(it.get("main") or ""), bool(it.get("sword")))
            if (pr == BASE and last == BASE) or (items and key == items[-1]["_key"]):
                continue
            name = str(it.get("name") or "").strip()[:40] or (PRESETS[pr][0].split(" (")[0] if pr in PRESETS else "Trang phục gốc")
            items.append({"cid": cd.id, "name": cd.name, "preset": pr,
                          "preset_label": "trang phục gốc, không vẽ mới" if pr == BASE else PRESETS[pr][0],
                          "stage": name, "from_shot": sb.shots[i].id, "shot_no": i + 1,
                          "quote": str(it.get("reason") or "")[:200] or _shot_text(sb.shots[i], 160),
                          "costume": _ai_costume(pr, it, base_extras), "_i": i, "_key": key})
            last = pr
        if len(items) == 1 and items[0]["preset"] == BASE:
            items = []
        for x in items:
            x.pop("_i"), x.pop("_key")
        out[cd.id] = items
    return out


def _engine_ok() -> str | None:
    from . import ai_assets as A
    try:
        eng = A.engine()
        A.check_engine(eng)
        return eng
    except Exception:  # noqa: BLE001
        return None


def suggest(project: str) -> list[dict]:
    """Gợi ý giai đoạn cho các nhân vật (giao diện cho bỏ chọn từng mục). Có bộ AI: AI đọc diễn biến cả phim
    (ai_plan) cho tối đa 6 nhân vật xuất hiện nhiều nhất chưa có giai đoạn; không có / lỗi: dò từ khoá (plan_for)."""
    _P, sb = _sb(project)
    eng = _engine_ok()
    if eng:
        cnt: dict[str, int] = {}
        for sh in sb.shots:
            for c in {c.id.split("@")[0] for c in sh.characters}:
                cnt[c] = cnt.get(c, 0) + 1
        cds = sorted((c for c in sb.characters if "@" not in c.id and c.asset_id and not c.stages
                      and not CROWD.match(c.name.strip()) and cnt.get(c.id, 0) >= 3), key=lambda c: -cnt[c.id])[:6]
        try:
            plans = ai_plan(project, [c.id for c in cds], eng) if cds else {}
            return [x for c in cds for x in plans.get(c.id) or []]
        except Exception:  # noqa: BLE001
            log.exception("AI gợi ý giai đoạn lỗi — dùng dò từ khoá")
    evs = _events(sb)
    out = []
    for cd in sb.characters:
        out += plan_for(sb, cd, evs)
    return out


def _mains(sb) -> list:
    """Nhân vật chính (tags "main"; không có thì 3 người xuất hiện nhiều nhất) đã có bộ ảnh, chưa có giai đoạn."""
    cnt: dict[str, int] = {}
    for sh in sb.shots:
        for c in sh.characters:
            cnt[c.id.split("@")[0]] = cnt.get(c.id.split("@")[0], 0) + 1
    chars = [c for c in sb.characters if "@" not in c.id and c.asset_id and not CROWD.match(c.name.strip())]
    main = [c for c in chars if "main" in (c.tags or [])]
    if not main:
        main = sorted(chars, key=lambda c: -cnt.get(c.id, 0))[:3]
    return [c for c in main if cnt.get(c.id, 0) >= 3]


def pending(project: str) -> list[str]:
    """Nhân vật chính chưa được tự lập giai đoạn (project.json "stages_auto" ghi người đã xét — người dùng bỏ giai
    đoạn đi thì không tạo lại)."""
    from . import project as P
    try:
        sb = P.load_sb(project)
    except (OSError, ValueError):
        return []
    if sb is None:
        return []
    done = set(P._read(P.pdir(project) / "project.json").get("stages_auto") or [])
    return [c.id for c in _mains(sb) if c.id not in done and not c.stages]


def auto_apply(project: str, cids: list[str] | None = None, eng: str | None = None, on_msg=None) -> int:
    """Tự lập + vẽ giai đoạn trang phục cho nhân vật chính. Có bộ AI đăng nhập: AI đọc diễn biến cả phim để chia giai
    đoạn (ai_plan); không có / AI lỗi: dò từ khoá lời kể (plan_for). Trả về số giai đoạn đã thêm."""
    from . import project as P
    _P, sb = _sb(project)
    todo = cids if cids is not None else pending(project)
    plans: dict[str, list[dict]] | None = None
    if eng and todo:
        if on_msg:
            on_msg("AI đang đọc diễn biến cả phim để chia giai đoạn trang phục cho nhân vật chính…")
        try:
            plans = ai_plan(project, todo, eng)
        except Exception:  # noqa: BLE001
            log.exception("AI chia giai đoạn trang phục lỗi — dùng dò từ khoá")
    if plans is None:
        evs = _events(sb)
        plans = {cid: plan_for(sb, cd, evs) for cid in todo for cd in [sb.character(cid)] if cd is not None}
    n = 0
    for cid in todo:
        for it in plans.get(cid) or []:
            if on_msg:
                on_msg(f"Đang vẽ trang phục {it['name']} — {it['stage']}…")
            add_stage(project, cid, it["stage"], it["from_shot"], it["preset"], costume=it["costume"])
            n += 1
        f = P.pdir(project) / "project.json"
        meta = P._read(f)
        meta["stages_auto"] = sorted(set(meta.get("stages_auto") or []) | {cid})
        P._write_json(f, meta)
    return n


def ensure_auto(project: str) -> bool:
    """Mở dự án: nhân vật chính chưa xét -> tự tạo giai đoạn ở nền (dùng chung _job để giao diện theo dõi)."""
    global _job
    from . import distinct
    todo = pending(project)
    todo_d = distinct.pending(project)
    if not todo and not todo_d:
        return False
    with _jlock:
        if _job.get("state") == "running":
            return False
        _job = {"state": "running", "project": project, "auto": True, "started": time.time(),
                "message": "Đang làm tạo hình nhân vật chính khác biệt…" if todo_d else
                "Đang vẽ trang phục theo từng giai đoạn cho nhân vật chính…"}
    eng = _engine_ok()

    def msg(m: str) -> None:
        global _job
        with _jlock:
            _job = {**_job, "message": m}

    def run() -> None:
        global _job
        try:
            parts = []
            if todo_d:   # trước: khuôn mặt / tóc mới của nhân vật chính rồi mới vẽ các giai đoạn
                ch = distinct.apply(project, todo_d, msg)
                if ch:
                    parts.append("Tạo hình nhân vật chính cho khác biệt: " + "; ".join(
                        f"{x['name']} — {', '.join(x['changes'])}" for x in ch))
            n = auto_apply(project, todo, eng, msg) if todo else 0
            if n:
                parts.append(f"Đã thêm {n} giai đoạn trang phục cho nhân vật chính")
            res = {"state": "done", "message": ". ".join(parts) or "Nhân vật chính đã đủ khác biệt, không đổi gì"}
        except Exception as e:  # noqa: BLE001
            log.exception("Tự tạo giai đoạn trang phục lỗi")
            res = {"state": "error", "message": str(e)}
        with _jlock:
            _job = {**_job, **res, "ended": time.time()}

    threading.Thread(target=run, daemon=True).start()
    return True


# ------------------------------------------------------------------ chạy nền (AI thiết kế lâu)
_job: dict = {}
_jlock = threading.Lock()


def job() -> dict:
    with _jlock:
        return dict(_job)


def _clean_costume(c) -> dict | None:
    """Trang phục gửi từ giao diện (gợi ý của AI): chỉ giữ khoá trang phục, màu hợp lệ."""
    if not isinstance(c, dict) or not isinstance(c.get("outfit"), dict):
        return None
    out = {k: copy.deepcopy(c[k]) for k in COSTUME_KEYS if k in c}
    out["extras"] = [str(x) for x in out.get("extras") or [] if isinstance(x, str)][:3]
    return out


def start_add(project: str, cid: str, name: str, from_shot: str | None, preset: str = "", desc: str = "",
              costume: dict | None = None) -> dict:
    global _job
    with _jlock:
        if _job.get("state") == "running":
            raise RuntimeError("Đang vẽ một trang phục khác, hãy đợi xong.")
        _job = {"state": "running", "project": project, "cid": cid, "started": time.time(),
                "message": "Đang vẽ trang phục…" if preset else "AI đang thiết kế trang phục…"}
    eng = None
    if not preset and not costume:
        from . import ai_assets as A
        eng = A.engine()
        A.check_engine(eng)

    def run() -> None:
        global _job
        try:
            st = add_stage(project, cid, name, from_shot, preset, desc, eng, _clean_costume(costume))
            res = {"state": "done", "stage": st, "message": f"Đã thêm giai đoạn: {st['name']}"}
        except Exception as e:  # noqa: BLE001
            log.exception("Thêm giai đoạn trang phục lỗi")
            res = {"state": "error", "message": str(e)}
        with _jlock:
            _job = {**_job, **res, "ended": time.time()}

    threading.Thread(target=run, daemon=True).start()
    return job()
