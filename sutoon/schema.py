"""Pydantic models — nguồn sự thật duy nhất cho dữ liệu storyboard. Xem docs/SPEC.md."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Framing = Literal["wide", "medium", "close", "extreme_close"]
CameraMove = Literal["static", "zoom_in", "zoom_out", "pan_left", "pan_right", "push_in_slow", "shake"]
OverlayKind = Literal[
    "nametag", "location_card", "chapter_card", "rule_card", "time_card",
    # thêm (xem docs/STYLE_GUIDE.md §Overlay, assets/catalog/overlays.json):
    "cctv", "phone_chat", "phone_bank", "missing_poster", "map_card", "timeline",
    "info_card", "job_ad", "rule_list", "badge",
]
Expression = Literal[
    "neutral", "happy", "sad", "angry", "scared", "evil", "surprised",
    # thêm (công thức vẽ: docs/STYLE_GUIDE.md §Biểu cảm):
    "nervous", "shocked", "crying", "tired", "smirk",
]
# Hiệu ứng theo shot (tham số: assets/catalog/effects.json). Để str tự do cho tương thích tiến;
# renderer bỏ qua tên không biết.
SHOT_EFFECTS: tuple[str, ...] = ("rain", "fog", "cctv", "flash", "fade_white", "fade_black", "blur_in", "glow",
                                 "shake_light")
Transition = Literal["cut", "fade", "blur", "white"]
View = Literal["front", "back", "side"]


class Overlay(BaseModel):
    kind: OverlayKind
    title: str
    subtitle: str | None = None
    character_id: str | None = None
    # Tham số có cấu trúc theo kind (tin nhắn chat, nhãn CAM/timestamp/số người/lưới CCTV, nhãn bản đồ...).
    # Hình dạng từng kind: assets/catalog/overlays.json > <kind>.data.
    data: dict[str, Any] = Field(default_factory=dict)


class CharacterInShot(BaseModel):
    id: str
    slot: str = "center"
    action: str = "idle"
    expression: Expression = "neutral"
    facing: Literal["left", "right"] = "right"
    prop: str | None = None
    prop_size: float = 1.0            # cỡ đồ cầm tay (0.4–3, 1 = cỡ chuẩn)
    prop_rot: float = 0.0             # xoay đồ cầm tay quanh bàn tay (độ, dương = nghiêng về phía trước)
    pose: str | None = None           # tư thế tĩnh tuỳ chọn (vd "hands_on_glass", "peek_over_counter")
    view: View = "front"              # back = sau gáy / qua vai (over-shoulder), side = nghiêng
    seat: str | None = None           # ghế dưới nhân vật đang ngồi (render/seats.py); "none" = không vẽ ghế
    mount: str | None = None          # thú cưỡi (render/mounts.py): "elephant", "horse"...; None = đi bộ
    pos: list[float] | None = None    # đặt bằng chuột: [x, y, cỡ, tỉ lệ gốc] — x, y = điểm chân theo tỉ lệ ảnh nền
                                      # (0–1), cỡ = hệ số phóng to; tỉ lệ gốc = cỡ cố định không theo phối cảnh
                                      # (thiếu = bản cũ: theo độ sâu y). None = theo slot
    layer: int = 0                    # lớp vẽ (cao = vẽ đè lên trên); cùng lớp: xa trước gần sau, đồ vật sau người
    crowd_n: int | None = None        # vai đám đông: số người trong đội hình (None = tự động theo cỡ cảnh, 0 = không)
    crowd_pos: dict[str, list[float]] | None = None   # vai đám đông: người thứ k kéo tay -> [x, y] theo tỉ lệ ảnh nền
    # tương tác với 1 nhân vật khác trong shot (render/interact.py): bế, bế ngang, cõng, ôm, đứng sát, dìu, đối mặt.
    # Người kia (partner) dính theo người này: đặt vị trí / đi cùng nhau; cỡ người kia vẫn chỉnh riêng (pos[2] của họ)
    interact: str | None = None
    partner: str | None = None
    # trang phục (giai đoạn) của nhân vật trong shot này: None = tự theo giai đoạn (CharacterDef.stages, theo shot
    # bắt đầu), "base" = trang phục gốc, hoặc id một giai đoạn
    stage: str | None = None


class Line(BaseModel):
    speaker: str = "narrator"
    text: str
    audio: str | None = None
    start: float | None = None
    duration: float | None = None
    visemes: list[tuple[float, str]] | None = None
    hide_sub: bool = False            # ẩn phụ đề câu này trên hình (vẫn đọc tiếng)


class ShotProp(BaseModel):
    """Đạo cụ trong cảnh (render/furniture.py): bàn (+ chai/cốc trên mặt bàn) hoặc 1 chai/cốc đứng riêng."""
    kind: str
    items: list[str] = Field(default_factory=list)   # chỉ với bàn: vật đặt trên mặt bàn, trái -> phải
    slot: str | None = None                           # null = tự đặt (giữa hai người / trước mặt người ngồi)
    pos: list[float] | None = None                    # đặt bằng chuột: [x, y, 1, tỉ lệ gốc] theo tỉ lệ ảnh nền
    layer: int = 0                                    # lớp vẽ như CharacterInShot.layer
    size: float = 1.0                                 # cỡ đồ vật (0.4–3, 1 = theo phối cảnh)
    rot: float = 0.0                                  # xoay quanh tâm (độ, dương = theo chiều kim đồng hồ), tự chạm đất
    motion: str | None = None                         # chuyển động (render/prop_motion.py): sway, spin, fall...
    link: str | None = None                           # gắn với nhân vật (id trong shot): đi theo người đó, cỡ theo người
    off: list[float] | None = None                    # vị trí so với chân người được gắn [dx, dy] (đơn vị = chiều cao
                                                      # chuẩn của người đó); None = đặt cạnh, phía trước mặt


class Shot(BaseModel):
    id: str
    location: str
    framing: Framing = "medium"
    camera: CameraMove = "static"
    focus: str | None = None
    center: str | None = None          # "Tâm khung": nhân vật người dùng chọn làm trung tâm khung hình (None = tự động)
    characters: list[CharacterInShot] = Field(default_factory=list)
    lines: list[Line] = Field(default_factory=list)
    subtitle: str | None = None
    overlays: list[Overlay] = Field(default_factory=list)
    sfx: list[str] = Field(default_factory=list)      # id trong assets/sfx/catalog.json (kind sfx), có thể "id@giây"
    music_mood: str | None = None                       # tâm trạng nhạc (assets/music/catalog.json > moods);
                                                        # None = giữ nhạc shot trước, "none" = tắt nhạc
    ambience: str | None = None                         # tiếng nền (kind ambience); None = tự chọn theo bối cảnh,
                                                        # "none" = không có
    amb_vol: float = 1.0                                # âm lượng tiếng nền riêng shot này (0–2, nhân với mức chung)
    sfx_vol: float = 1.0                                # âm lượng hiệu ứng riêng shot này (0–2, nhân với mức chung)
    min_duration: float = 2.5
    duration: float | None = None                       # độ dài tự đặt (giây); None = theo lời đọc
    fit_voice: bool = True                              # dài vừa khít lời đọc (bỏ mức tối thiểu min_duration) —
                                                        # mặc định cho shot mới; False = "tự động" (ít nhất min_duration)
    effects: list[str] = Field(default_factory=list)   # tên trong SHOT_EFFECTS
    transition: Transition = "cut"                     # chuyển cảnh VÀO shot này
    props: list[ShotProp] = Field(default_factory=list)   # bàn / chai / cốc vẽ trong cảnh
    frame: list[float] | None = None                   # khung máy quay khoá khi đặt vị trí bằng chuột: [x, y, rộng]
                                                       # theo tỉ lệ ảnh nền; None = máy tự bám theo nhân vật


class CharacterStage(BaseModel):
    """Một giai đoạn của nhân vật (khởi binh, lên ngôi...): cùng mặt / tóc, chỉ thay trang phục."""
    id: str
    name: str                                          # "Lên ngôi"
    asset_id: str                                      # bộ ảnh trang phục giai đoạn này (costumes.make_variant)
    from_shot: str | None = None                       # áp dụng từ shot này trở đi (tới giai đoạn kế); None = chỉ
                                                       # dùng ở shot chọn riêng (CharacterInShot.stage)
    costume: str = ""                                  # mẫu trang phục (costumes.PRESETS) hoặc mô tả cho AI


def _alive(stages: list[CharacterStage]) -> list[CharacterStage]:
    """Giai đoạn còn bộ ảnh trong kho (xoá bộ ảnh ở tab Kho -> nhân vật về trang phục gốc thay vì lỗi khi dựng)."""
    from .paths import CHARACTERS
    return [x for x in stages if (CHARACTERS / x.asset_id / "character.json").is_file()]


class CharacterDef(BaseModel):
    id: str
    name: str
    role: str = ""
    description: str = ""
    gender: Literal["male", "female"] = "male"
    age: Literal["child", "young", "adult", "old"] = "adult"
    voice: str | None = None
    asset_id: str | None = None
    asset_manual: bool = False                         # người dùng tự chọn asset ở tab Kho assets: giữ nguyên
    tags: list[str] = Field(default_factory=list)      # đặc điểm: glasses, cap, uniform, ghost, pale, long_hair...
    archetype: str | None = None                       # id trong assets/catalog/archetypes.json
    stages: list[CharacterStage] = Field(default_factory=list)   # các giai đoạn trang phục (theo thứ tự shot)


class LocationDef(BaseModel):
    id: str
    name: str
    description: str = ""
    time_of_day: Literal["day", "night", "dusk", "indoor"] = "day"
    signs: list[str] = Field(default_factory=list)
    asset_id: str | None = None


class Storyboard(BaseModel):
    title: str
    style: str = "realLens"
    characters: list[CharacterDef] = Field(default_factory=list)
    locations: list[LocationDef] = Field(default_factory=list)
    shots: list[Shot] = Field(default_factory=list)
    # âm thanh chung cả dự án (mọi tập/đoạn dùng chung): {"music": {mood: track_id}, "ambience": {location_id: amb_id}}
    # — chọn một lần rồi giữ nguyên để cùng tâm trạng / cùng bối cảnh luôn cùng nhạc, cùng tiếng nền.
    audio: dict[str, dict[str, str]] = Field(default_factory=dict)
    # ngôn ngữ của project (projects/<p>/project.json), gán khi nạp — None = tiếng Việt. Không gửi cho AI.
    language: str | None = None
    # mức chuyển động (render/motion.py): 1 (mặc định, mọi dự án) = nội suy mượt + trễ/vung theo tay, nối động tác
    # giữa shot; 0 = cách cũ (người dùng tắt ở tab Shot). Tay liền uốn ở khuỷu (render/rig.py) luôn bật.
    motion: int = 1
    # ẩn toàn bộ phụ đề trên hình cho cả dự án (vẫn đọc tiếng) — công tắc ở tab Shot
    hide_subs: bool = False
    # phiên bản quy ước độ dài shot: 1 = shot "tự động" của dự án cũ đã chuyển sang "vừa khít lời đọc" (1.0.26)
    len_v: int = 1
    # 1 = cỡ đặt bằng chuột của người cưỡi voi (có người khác cùng shot) đã quy đổi khi bỏ tự thu nhỏ thú cưỡi (1.0.31)
    mount_v: int = 1

    def character(self, cid: str) -> CharacterDef | None:
        return next((c for c in self.characters if c.id == cid), None)

    def location(self, lid: str) -> LocationDef | None:
        return next((l for l in self.locations if l.id == lid), None)

    def stage_of(self, cid: str, shot: "Shot | None") -> CharacterStage | None:
        """Giai đoạn trang phục của nhân vật `cid` trong shot: shot chọn riêng (CharacterInShot.stage) hoặc giai đoạn
        có shot bắt đầu gần nhất (không sau shot này). None = trang phục gốc. Bản sao theo shot (`cid@shot`) đã có
        tài nguyên riêng -> không theo giai đoạn."""
        cd = self.character(cid)
        if cd is None or not cd.stages or shot is None or "@" in cid:
            return None
        ci = next((c for c in shot.characters if c.id == cid), None)
        want = ci.stage if ci else None
        if want == "base":
            return None
        if want:
            st = next((x for x in _alive(cd.stages) if x.id == want), None)
            if st is not None:
                return st
        order = {s.id: i for i, s in enumerate(self.shots)}
        here = order.get(shot.id, -1)
        best: tuple[int, CharacterStage] | None = None
        for st in _alive(cd.stages):
            k = order.get(st.from_shot or "")
            if k is not None and k <= here and (best is None or k >= best[0]):
                best = (k, st)
        return best[1] if best else None

    def asset_of(self, cid: str, shot: "Shot | None" = None) -> str:
        """Bộ ảnh nhân vật dùng trong shot (theo giai đoạn trang phục)."""
        st = self.stage_of(cid, shot)
        if st is not None:
            return st.asset_id
        cd = self.character(cid)
        return (cd.asset_id or cid) if cd else cid
