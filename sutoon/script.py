"""Tách kịch bản lịch sử -> Storyboard (offline, không cần AI) và tự gán assets từ kho theo vai / triều đại.

Cú pháp (mỗi dòng một ý, dòng trống bỏ qua):

    # Trận Bạch Đằng năm 938                     -> tên phim
    ## Hồi 1: Giặc Nam Hán kéo sang                -> thẻ chương
    NHÂN VẬT: Ngô Quyền = tướng Việt, cương nghị    -> khai báo nhân vật (mô tả để chọn tạo hình)
    NHÂN VẬT: Hoằng Tháo = tướng giặc Nam Hán
    NHÂN VẬT: Kiều Công Tiễn = quan Việt @quan_van_viet   (ép asset bằng @id)
    [CẢNH: Doanh trại bên sông | đêm]               -> bối cảnh mới (tự tìm trong kho), thời gian: ngày/đêm/hoàng hôn/sương
    Người kể: Năm 938, quân Nam Hán kéo sang...    -> lời dẫn (toàn cảnh)
    Ngô Quyền (giận dữ, chỉ tay): Ta sẽ cắm cọc!   -> thoại; ghi chú trong ngoặc = biểu cảm / động tác / đồ cầm
    (Quân lính hô vang, giơ giáo)                   -> chỉ dẫn hành động (shot không thoại)
    [CHÈN: bản đồ]                                  -> ảnh chèn cận cảnh (tên hoặc id trong kho)

Dòng không khớp mẫu nào được coi là lời dẫn.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from . import asset_library as lib
from .schema import CharacterDef, CharacterInShot, Line, LocationDef, Overlay, Shot, Storyboard

NARRATOR_NAMES = {"người kể", "lời dẫn", "dẫn", "dẫn truyện", "narrator", "kể", "thuyết minh", "lời bình"}
# (không dùng tên triều đại trùng họ người Việt như Ngô, Triệu, Minh... để tránh nhầm với tên nhân vật)
CN_HINTS = ("trung hoa", "trung quốc", "nam hán", "đông hán", "tây hán", "nhà hán", "quân hán", "hán", "tống", "nhà nguyên",
            "quân nguyên", "mông cổ", "nguyên mông", "nhà minh", "quân minh", "mãn thanh", "nhà thanh", "quân thanh", "tần",
            "tùy", "nhà đường", "giặc", "phương bắc", "bắc quốc", "tàu", "thục", "ngụy", "tam quốc",
            "trường an", "lạc dương", "biện kinh", "khiết đan")
VN_HINTS = ("việt", "đại việt", "đại cồ việt", "đại nam", "văn lang", "âu lạc", "vạn xuân", "nam", "ta", "thăng long",
            "hoa lư", "phú xuân", "lê", "lý", "trần", "nguyễn", "hồ", "đinh", "tây sơn", "hùng")
FEMALE_HINTS = ("nữ", "bà", "cô", "nàng", "mẹ", "chị", "hoàng hậu", "công chúa", "thái hậu", "phi", "tiểu thư", "thị",
                "cung nữ", "vợ", "con gái", "thôn nữ", "thiếu nữ", "nương")

# (từ khoá, biểu cảm, động tác, đồ cầm) — tìm trong ghi chú + câu thoại
CUES: list[tuple[tuple[str, ...], str | None, str | None, str | None]] = [
    (("tử trận", "ngã xuống", "chết", "tắt thở", "hy sinh"), "sad", "dead", None),
    (("rập đầu", "dập đầu", "lạy"), "sad", "kowtow", None),
    (("quỳ tâu", "quỳ xuống tâu", "tâu"), None, "kneel_report", None),
    (("quỳ",), None, "kneel", None),
    (("vái", "cúi chào", "bái kiến", "cúi đầu", "khấu đầu", "tạ ơn"), None, "bow", None),
    (("ôm quyền", "chắp tay"), None, "salute", None),
    (("vung kiếm", "chém", "tuốt gươm", "rút kiếm", "múa kiếm"), "angry", "sword_strike", "sword"),
    (("hô", "xung phong", "tiến lên", "xông lên", "giết", "phá tan"), "angry", "raise_arm", None),
    (("chỉ tay", "chỉ về", "chỉ vào", "trỏ"), None, "point", None),
    (("gật đầu", "đồng ý", "tuân lệnh", "tuân chỉ"), None, "nod", None),
    (("lắc đầu", "không được", "không thể"), None, "shake_head", None),
    (("trầm ngâm", "suy nghĩ", "suy tính", "nghĩ ngợi", "ngẫm"), None, "think", None),
    (("khóc", "nức nở", "rơi lệ"), "crying", "cry", None),
    (("chạy", "tháo chạy", "bỏ chạy"), "scared", "run", None),
    (("bước", "đi tới", "tiến vào", "đi vào", "đi ra"), None, "walk", None),
    (("ngồi",), None, "sit", None),
    (("giận", "quát", "phẫn nộ", "tức", "nổi giận", "thét"), "angry", "angry", None),
    (("sợ", "run rẩy", "hoảng", "kinh hãi", "khiếp"), "scared", "scared", None),
    (("ngạc nhiên", "sửng sốt", "kinh ngạc", "bất ngờ"), "surprised", None, None),
    (("cười", "vui", "mừng", "hoan hỉ", "đắc ý"), "happy", None, None),
    (("buồn", "rầu", "thở dài", "đau lòng", "xót"), "sad", None, None),
    (("lo lắng", "bồn chồn", "lo âu"), "nervous", None, None),
    (("nham hiểm", "gian xảo", "mưu mô", "cười nhạt"), "evil", None, None),
    (("cương nghị", "quyết", "kiên định"), "smirk", None, None),
    (("cầm kiếm", "tay kiếm", "đeo kiếm"), None, "hold_weapon", "sword"),
    (("cầm giáo", "giơ giáo", "giáo"), None, "hold_weapon", "spear"),
    (("cờ", "phất cờ"), None, "hold_weapon", "flag"),
    (("quạt",), None, None, "fan"),
    (("chiếu chỉ", "sắc phong", "đọc chiếu", "thánh chỉ"), None, None, "scroll"),
    (("đuốc",), None, "hold_weapon", "torch_fire"),
]
ASSET_PROPS = {"linh_viet": "spear", "linh_trung": "spear", "quan_su_trung": "fan", "quan_van_viet": "hot", "quan_trung": "hot"}
STILL_ACTIONS = {"idle", "talk", "hold_weapon"}
TOD_WORDS = (("đêm", "night"), ("khuya", "night"), ("tối", "night"), ("hoàng hôn", "dusk"), ("chiều tà", "dusk"),
             ("chạng vạng", "dusk"), ("sương", "fog"), ("bình minh", "dusk"), ("ngày", "day"), ("sáng", "day"), ("trưa", "day"))

RE_TITLE = re.compile(r"^#\s+(?P<t>[^#].*)$")
RE_CHAPTER = re.compile(r"^(##\s*(?P<a>.+)|(?P<b>(hồi|chương|phần)\s+[\w\d]+.*))$", re.I)
RE_CHAR = re.compile(r"^(nhân vật|nv)\s*[:：]\s*(?P<name>[^=:（(]+?)\s*(?:[=:（(]\s*(?P<desc>.*?)\)?)?\s*$", re.I)
RE_SCENE = re.compile(r"^\[?\s*(cảnh|bối cảnh|địa điểm|scene)\s*\d*\s*[:：\-–]\s*(?P<body>.+?)\s*\]?$", re.I)
RE_INSERT = re.compile(r"^\[?\s*(chèn|cận cảnh|insert)\s*[:：\-–]\s*(?P<body>.+?)\s*\]?$", re.I)
RE_ACTION = re.compile(r"^[\(（\[](?P<body>.+)[\)）\]]$")
RE_DIALOG = re.compile(r"^(?P<name>[^:：()（）\[\]]{1,40}?)\s*(?:[\(（](?P<note>[^)）]*)[\)）])?\s*[:：]\s*(?P<text>.+)$")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").strip()


def low(s: str) -> str:
    return nfc(s).lower()


def slug(s: str) -> str:
    s = unicodedata.normalize("NFD", low(s)).replace("đ", "d")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "x"


def has_word(text: str, kw: str) -> bool:
    return re.search(r"(?<![\wÀ-ỹ])" + re.escape(kw) + r"(?![\wÀ-ỹ])", text) is not None


# =================================================================== gán asset
def guess_era(text: str) -> str | None:
    t = low(text)
    cn = sum(1 for k in CN_HINTS if has_word(t, k))
    vn = sum(1 for k in VN_HINTS if has_word(t, k))
    if cn > vn:
        return "trung"
    if vn > cn:
        return "viet"
    return None


def guess_gender(text: str) -> str:
    t = low(text)
    return "female" if any(has_word(t, k) for k in FEMALE_HINTS) else "male"


def score_character(asset: dict, text: str, era: str | None, gender: str) -> float:
    t = low(text)
    sc = 0.0
    for r in asset.get("roles", []):
        if has_word(t, r):
            sc += 3.0 + 0.5 * len(r.split())
    if era and asset.get("era") == era:
        sc += 2.0
    elif era and asset.get("era") and asset.get("era") != era:
        sc -= 2.5
    sc += 1.5 if asset.get("gender") == gender else -6.0
    if "già" in t or "lão" in t or "cụ" in t:
        sc += 1.0 if asset.get("age") == "old" else 0
    return sc


def pick_character(text: str, used: set[str], default_era: str | None = None) -> str | None:
    cat = lib.catalog()["characters"]
    if not cat:
        return None
    era = guess_era(text) or default_era
    gender = guess_gender(text)
    ranked = sorted(cat, key=lambda a: -score_character(a, text, era, gender))
    best = score_character(ranked[0], text, era, gender)
    for a in ranked:   # ưu tiên asset chưa dùng nếu điểm không kém quá
        if a["id"] not in used and score_character(a, text, era, gender) >= best - 1.0:
            return a["id"]
    return ranked[0]["id"]


def pick_location(text: str, tod: str | None, default_era: str | None = None) -> str | None:
    cat = lib.catalog()["locations"]
    if not cat:
        return None
    t = low(text)
    era = guess_era(t) or default_era
    bases: dict[str, list[dict]] = {}
    for l in cat:
        bases.setdefault(l["base"], []).append(l)

    def score(group: list[dict]) -> float:
        a = group[0]
        s = sum(2.0 + len(tag.split()) for tag in a["tags"] if len(tag) > 2 and has_word(t, tag))
        if era and a["era"] == era:
            s += 1.5
        elif era and a["era"] not in ("chung", "", era):
            s -= 1.5
        return s

    base = max(bases, key=lambda b: score(bases[b]))
    group = bases[base]
    if tod:
        for l in group:
            if l["variant"] == tod or (tod == "day" and l["variant"] == "indoor"):
                return l["id"]
        if tod == "night":
            for l in group:
                if l["time_of_day"] == "night":
                    return l["id"]
    return group[0]["id"]


def pick_insert(text: str) -> str | None:
    t = low(text)
    for i in lib.catalog()["inserts"]:
        if t == i["id"] or any(has_word(t, tag) for tag in i["tags"]):
            return i["id"]
    return None


def auto_insert(text: str) -> str | None:
    """Lời dẫn nhắc rõ đạo cụ đặc trưng (cụm >= 2 từ) -> ảnh chèn."""
    t = low(text)
    for i in lib.catalog()["inserts"]:
        if any(len(tag.split()) >= 2 and has_word(t, tag) for tag in i["tags"]):
            return i["id"]
    return None


def cues(text: str) -> tuple[str | None, str | None, str | None]:
    t = low(text)
    expr = act = prop = None
    for kws, e, a, p in CUES:
        if any(has_word(t, k) for k in kws):
            expr = expr or e
            act = act or a
            prop = prop or p
    return expr, act, prop


# =================================================================== tách kịch bản
@dataclass
class _Scene:
    loc_id: str
    name: str
    present: list[str] = field(default_factory=list)   # id nhân vật đã xuất hiện trong cảnh (theo thứ tự)


class Parser:
    def __init__(self, keep_assets: dict[str, str] | None = None) -> None:
        self.sb = Storyboard(title="Phim lịch sử")
        self.keep = keep_assets or {}        # tên nhân vật -> asset người dùng đã chọn (giữ khi tách lại)
        self.used: set[str] = set()
        self.by_name: dict[str, str] = {}    # tên thường -> id
        self.scene: _Scene | None = None
        self.n = 0
        self.era: str | None = None
        self.pending_chapter: Overlay | None = None
        self.last_speaker: str | None = None
        self.warnings: list[str] = []

    # ---------------------------------------------------- nhân vật
    def char(self, name: str, desc: str = "", force: str | None = None) -> str:
        name = nfc(name)
        key = low(name)
        if key in self.by_name:
            cid = self.by_name[key]
            cd = self.sb.character(cid)
            if desc and cd and not cd.asset_manual and not cd.description:
                cd.description = desc
                aid = force or pick_character(f"{name} {desc}", self.used - {cd.asset_id or ""}, self.era)
                if aid:
                    cd.asset_id = aid
            return cid
        cid = slug(name)
        base, k = cid, 2
        while self.sb.character(cid):
            cid, k = f"{base}_{k}", k + 1
        text = f"{name} {desc}"
        manual = False
        aid = None
        if force and force in lib.character_ids():
            aid, manual = force, True
        elif self.keep.get(key) in lib.character_ids():
            aid, manual = self.keep[key], True
        else:
            aid = pick_character(text, self.used, guess_era(desc) or self.era)
        if aid:
            self.used.add(aid)
        asset = next((a for a in lib.catalog()["characters"] if a["id"] == aid), {})
        self.sb.characters.append(CharacterDef(id=cid, name=name, role=desc, description=desc, asset_id=aid,
                                               asset_manual=manual, gender=asset.get("gender", guess_gender(text)),
                                               age={"old": "old", "young": "young"}.get(asset.get("age"), "adult")))
        self.by_name[key] = cid
        return cid

    def find_names(self, text: str) -> list[str]:
        t = low(text)
        out = []
        for key, cid in self.by_name.items():
            if has_word(t, key):
                out.append(cid)
        return out

    # ---------------------------------------------------- bối cảnh
    def set_scene(self, body: str) -> None:
        parts = [p.strip() for p in re.split(r"[|,–\-]\s*", body) if p.strip()]
        name = parts[0] if parts else body
        force = None
        m = re.search(r"@([\w_]+)", body)
        if m:
            force = m.group(1)
            name = name.replace(m.group(0), "").strip() or force
        tod = None
        tl = low(body)
        for w, v in TOD_WORDS:
            if has_word(tl, w):
                tod = v
                break
        if guess_era(body):
            self.era = guess_era(body)
        aid = force if force in lib.location_ids() else pick_location(body, tod, self.era)
        if aid is None:
            self.warnings.append(f"Kho chưa có bối cảnh cho: {body}")
            return
        lid = f"loc{len(self.sb.locations) + 1}"
        meta = next((l for l in lib.catalog()["locations"] if l["id"] == aid), {})
        self.sb.locations.append(LocationDef(id=lid, name=name, description=body, asset_id=aid,
                                             time_of_day=meta.get("time_of_day", "day")))
        self.scene = _Scene(lid, name)
        self.pending_card = Overlay(kind="location_card", title=name,
                                    subtitle={"night": "Đêm", "dusk": "Hoàng hôn", "fog": "Sương sớm"}.get(tod or ""))

    def ensure_scene(self) -> _Scene:
        if self.scene is None:
            self.set_scene("Kinh thành, cổng thành, ngày")
            self.pending_card = None
        return self.scene

    def is_throne_hall(self) -> bool:
        ld = self.sb.location(self.scene.loc_id) if self.scene else None
        return bool(ld and ld.asset_id and ld.asset_id.startswith("dien_rong"))

    # ---------------------------------------------------- shot
    def add(self, **kw) -> Shot:
        self.n += 1
        ov = list(kw.pop("overlays", []))
        if self.pending_chapter is not None:
            ov.append(self.pending_chapter)
            self.pending_chapter = None
        if getattr(self, "pending_card", None) is not None:
            ov.append(self.pending_card)
            self.pending_card = None
        sh = Shot(id=f"s{self.n:03d}", overlays=ov, **kw)
        self.sb.shots.append(sh)
        return sh

    def cast(self, cids: list[str], focus: str | None, acts: dict[str, tuple] | None = None,
             wide: bool = False) -> list[CharacterInShot]:
        acts = acts or {}
        cids = list(dict.fromkeys(cids))[:4]
        n = len(cids)
        layout = {1: ["center"], 2: ["left", "right"], 3: ["left", "center", "right"],
                  4: ["far_left", "left", "right", "far_right"]}.get(n, [])
        out = []
        for i, cid in enumerate(cids):
            cd = self.sb.character(cid)
            aid = cd.asset_id if cd else None
            expr, act, prop = acts.get(cid, (None, None, None))
            slot = layout[i]
            if wide and self.is_throne_hall() and any(r in low((cd.description or "") + " " + cd.name)
                                                     for r in ("vua", "hoàng đế", "thiên tử", "bệ hạ")) \
                    and (aid or "").startswith(("vua", "hoang_de")) and act in (None, "idle", "talk"):
                slot, act = "throne_seat", "sit"
            if act is None:
                act = "talk" if cid == focus else "idle"
            if prop is None and act in STILL_ACTIONS:
                prop = ASSET_PROPS.get(aid or "")
                if prop and act == "idle" and prop in ("spear", "flag"):
                    act = "hold_weapon"
            facing = "right" if slot in ("left", "far_left", "center") else "left"
            if n == 1:
                facing = "right"
            out.append(CharacterInShot(id=cid, slot=slot, action=act, expression=expr or "neutral", facing=facing,
                                       prop=prop))
        return out

    # ---------------------------------------------------- dòng
    def feed(self, raw: str) -> None:
        line = nfc(raw)
        if not line or line.startswith("//"):
            return
        m = RE_TITLE.match(line)
        if m and self.n == 0 and self.sb.title == "Phim lịch sử":
            self.sb.title = m.group("t").strip()
            if guess_era(self.sb.title):
                self.era = guess_era(self.sb.title)
            return
        m = RE_CHAPTER.match(line)
        if m:
            title = (m.group("a") or m.group("b") or "").strip()
            self.pending_chapter = Overlay(kind="chapter_card", title=title)
            return
        m = RE_CHAR.match(line)
        if m:
            desc = (m.group("desc") or "").strip()
            force = None
            fm = re.search(r"@([\w_]+)", desc)
            if fm:
                force, desc = fm.group(1), desc.replace(fm.group(0), "").strip(" ,")
            self.char(m.group("name"), desc, force)
            return
        m = RE_SCENE.match(line)
        if m:
            self.set_scene(m.group("body"))
            return
        m = RE_INSERT.match(line)
        if m:
            iid = pick_insert(m.group("body"))
            if iid:
                self.add(location=f"insert:{iid}", framing="wide", camera="push_in_slow", min_duration=2.5)
            else:
                self.warnings.append(f"Kho chưa có ảnh chèn cho: {m.group('body')}")
            return
        m = RE_ACTION.match(line)
        if m:
            self.stage(m.group("body"))
            return
        m = RE_DIALOG.match(line)
        if m and len(m.group("name").split()) <= 6:
            name = m.group("name").strip()
            if low(name) in NARRATOR_NAMES:
                self.narrate(m.group("text"))
            else:
                self.dialog(name, m.group("note") or "", m.group("text"))
            return
        self.narrate(line)

    def narrate(self, text: str) -> None:
        sc = self.ensure_scene()
        iid = auto_insert(text)
        if iid and not self.find_names(text):
            self.add(location=f"insert:{iid}", framing="wide", camera="push_in_slow", lines=[Line(text=text)])
            return
        names = self.find_names(text)
        for cid in names:
            if cid not in sc.present:
                sc.present.append(cid)
        who = (names or sc.present[-3:])[:3]
        acts = {}
        for cid in names:
            acts[cid] = cues(text)
        cam = "pan_right" if self.n % 3 == 1 else "push_in_slow"
        self.add(location=sc.loc_id, framing="wide", camera=cam, characters=self.cast(who, None, acts, wide=True),
                 lines=[Line(text=text)])

    def stage(self, text: str) -> None:
        sc = self.ensure_scene()
        names = self.find_names(text)
        expr, act, prop = cues(text)
        if not names:   # "(Quân lính hô vang)" -> nhân vật theo vai
            m = re.match(r"^\s*([^,.;]+?)\s+(hô|đứng|quỳ|vái|chạy|xông|tiến|giơ|cúi|reo)", low(text))
            if m:
                names = [self.char(m.group(1).strip().capitalize(), m.group(1))]
        for cid in names:
            if cid not in sc.present:
                sc.present.append(cid)
        who = names or sc.present[-2:]
        acts = {cid: (expr, act or "idle", prop) for cid in names}
        self.add(location=sc.loc_id, framing="medium" if len(who) <= 2 else "wide", camera="static",
                 characters=self.cast(who, None, acts), min_duration=2.2, subtitle=None)

    def dialog(self, name: str, note: str, text: str) -> None:
        sc = self.ensure_scene()
        cid = self.char(name)
        if cid not in sc.present:
            sc.present.append(cid)
        expr, act, prop = cues(note + " " + text)
        if act in ("walk", "run"):
            act = None if not note else act   # câu thoại nhắc "đi/chạy" không có nghĩa người nói đang đi
        partner = self.last_speaker if self.last_speaker in sc.present and self.last_speaker != cid else None
        if partner is None:
            others = [c for c in sc.present if c != cid]
            partner = others[-1] if others else None
        who = [partner, cid] if partner else [cid]
        acts = {cid: (expr, act, prop)}
        repeat = cid == self.last_speaker
        long_line = len(text.split()) > 22
        framing = "close" if (repeat or expr in ("angry", "crying", "shocked", "scared")) and not long_line else "medium"
        self.add(location=sc.loc_id, framing=framing, camera="push_in_slow" if framing == "close" else "static",
                 focus=cid, characters=self.cast(who, cid, acts),
                 lines=[Line(speaker=cid, text=text)])
        self.last_speaker = cid


def parse(text: str, keep_assets: dict[str, str] | None = None) -> tuple[Storyboard, list[str]]:
    p = Parser(keep_assets)
    for raw in (text or "").splitlines():
        p.feed(raw)
    if not p.sb.shots:
        p.warnings.append("Kịch bản chưa có dòng nào tạo được shot.")
    return p.sb, p.warnings


SAMPLE = """# Trận Bạch Đằng năm 938
NHÂN VẬT: Ngô Quyền = tướng Việt, cương nghị
NHÂN VẬT: Dương thị = phu nhân của Ngô Quyền, thiếu nữ Việt
NHÂN VẬT: Lưu Hoằng Tháo = tướng giặc Nam Hán
NHÂN VẬT: Vua Nam Hán = hoàng đế Nam Hán
NHÂN VẬT: Quân sư = quân sư Nam Hán

## Hồi 1: Giặc phương Bắc
[CẢNH: Điện rồng Nam Hán | ngày]
Người kể: Năm 938, vua Nam Hán sai con là Lưu Hoằng Tháo đem quân sang xâm lược.
Vua Nam Hán (đắc ý): Con hãy dẫn thủy quân vượt biển, chiếm lấy đất Giao Châu!
Lưu Hoằng Tháo (ôm quyền): Nhi thần tuân chỉ!
Quân sư (trầm ngâm): Sông nước phương Nam hiểm trở, xin bệ hạ cân nhắc.

## Hồi 2: Kế cắm cọc
[CẢNH: Doanh trại bên sông | đêm]
Người kể: Ở phương Nam, Ngô Quyền họp các tướng bàn kế đánh giặc.
[CHÈN: bản đồ]
Ngô Quyền (chỉ tay): Ta sẽ cho cắm cọc nhọn bịt sắt xuống lòng sông Bạch Đằng.
Dương thị (lo lắng): Giặc đông lắm, chàng phải hết sức cẩn thận.
Ngô Quyền (cười): Nước triều lên, cọc ẩn dưới nước. Nước triều rút, thuyền giặc sẽ mắc cạn!

[CẢNH: Sông Bạch Đằng | sương]
Người kể: Sáng hôm ấy, thủy quân Nam Hán ồ ạt tiến vào cửa sông.
Lưu Hoằng Tháo (giận dữ, vung kiếm): Tiến lên! Bắt sống Ngô Quyền!
(Lính Việt hô vang, giơ giáo)
Người kể: Nước triều rút, thuyền giặc va vào bãi cọc, vỡ tan.
Ngô Quyền (hô): Xông lên!
"""
