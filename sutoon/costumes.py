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
    ("vo_tuong", "Cầm quân", r"phong (?:làm )?tướng|bái tướng|làm tướng|cầm quân|thống lĩnh|xuất quân|ra trận|dẫn quân"),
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
              eng: str | None = None) -> dict:
    """Thêm giai đoạn: vẽ trang phục (mẫu có sẵn hoặc AI theo mô tả) rồi gắn vào nhân vật. Trả về giai đoạn mới."""
    from .schema import CharacterStage
    P, sb = _sb(project)
    cd = _base(sb, cid)
    name = (name or "").strip()[:40] or (PRESETS[preset][0].split(" (")[0] if preset in PRESETS else
                                          "Trang phục gốc" if preset == BASE else "Giai đoạn mới")
    if from_shot and not any(s.id == from_shot for s in sb.shots):
        raise ValueError("Không có shot này")
    if preset == BASE:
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


def suggest(project: str) -> list[dict]:
    """Đọc lời kể / thoại theo thứ tự shot, từng câu: câu có "lên ngôi", "khởi binh", "cầm quân"... -> tìm NGƯỜI ĐƯỢC KỂ:
    tên gần nhất phía trước từ khoá trong cùng mệnh đề, hoặc tên đứng đầu một mệnh đề trước đó (chủ ngữ: "Nguyễn Huệ tế
    cáo trời đất, lên ngôi hoàng đế"), hoặc "ông / ngài..." khi shot chỉ có một nhân vật chính -> gợi ý giai đoạn bắt
    đầu từ shot đó. Bỏ vai đám đông, giai đoạn đã có, gợi ý trùng."""
    _P, sb = _sb(project)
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
                if who is None or key in {x.costume for x in who.stages} or (who.id, key) in seen:
                    continue
                if key in ("hoang_hau", "vua", "hoang_de") and (key == "hoang_hau") != (who.gender == "female"):
                    continue
                seen.add((who.id, key))
                item = {"cid": who.id, "name": who.name, "preset": key, "preset_label": PRESETS[key][0],
                        "stage": label, "from_shot": sh.id, "shot_no": i + 1, "quote": sent.strip()[:160]}
                if _outfit(who.asset_id) in SAME_OUTFIT.get(key, ()):
                    first = next((k for k, x in enumerate(sb.shots) if k < i and any(
                        c.id.split("@")[0] == who.id for c in x.characters)), None)
                    if first is not None:   # gốc đã là đồ của giai đoạn này: trước đó mặc đồ khác, từ sự kiện về gốc
                        pre = BEFORE.get(key, "thuong_phuc")
                        if who.gender == "female" and pre == "vuong_hau":
                            pre = "thon_nu"
                        out.append({**item, "preset": pre, "preset_label": PRESETS[pre][0], "stage": f"Trước khi {label.lower()}",
                                    "from_shot": sb.shots[first].id, "shot_no": first + 1, "quote": "(lần đầu xuất hiện)"})
                    item.update(preset=BASE, preset_label="trang phục gốc, không vẽ mới")
                out.append(item)
                break   # một câu một gợi ý ("lên ngôi hoàng đế" khớp cả Xưng đế lẫn Lên ngôi)
    return out


# ------------------------------------------------------------------ chạy nền (AI thiết kế lâu)
_job: dict = {}
_jlock = threading.Lock()


def job() -> dict:
    with _jlock:
        return dict(_job)


def start_add(project: str, cid: str, name: str, from_shot: str | None, preset: str = "", desc: str = "") -> dict:
    global _job
    with _jlock:
        if _job.get("state") == "running":
            raise RuntimeError("Đang vẽ một trang phục khác, hãy đợi xong.")
        _job = {"state": "running", "project": project, "cid": cid, "started": time.time(),
                "message": "Đang vẽ trang phục…" if preset else "AI đang thiết kế trang phục…"}
    eng = None
    if not preset:
        from . import ai_assets as A
        eng = A.engine()
        A.check_engine(eng)

    def run() -> None:
        global _job
        try:
            st = add_stage(project, cid, name, from_shot, preset, desc, eng)
            res = {"state": "done", "stage": st, "message": f"Đã thêm giai đoạn: {st['name']}"}
        except Exception as e:  # noqa: BLE001
            log.exception("Thêm giai đoạn trang phục lỗi")
            res = {"state": "error", "message": str(e)}
        with _jlock:
            _job = {**_job, **res, "ended": time.time()}

    threading.Thread(target=run, daemon=True).start()
    return job()
