"""Dựng kho âm thanh: assets/sfx (hiệu ứng + không khí) và assets/music (nhạc nền theo tâm trạng).

    runtime/python/python.exe -X utf8 tools/build_audio.py [--src <thư mục gói CC0 đã tải>] [--real <thư mục>]
    runtime/python/python.exe -X utf8 tools/build_audio.py --real <thư mục>   (chỉ gộp kho âm thật)

- Nguồn ngoài: chỉ các gói CC0 trên OpenGameArt (xem SOURCES, ghi lại vào assets/sfx/CREDITS.md).
- Kho âm thật (--real): ghi âm đời thực PDsounds/Commons + gói CC0 OpenGameArt/Kenney, khai báo ở
  tools/audio_real.py, tải bằng tools/fetch_audio.py. Id trùng âm tự tổng hợp thì thay bằng âm thật.
  Không có --src thì bỏ qua phần ngoài, chỉ dựng phần tự tổng hợp (sutoon/gen/hist_audio.py).
- Mọi tệp: mono 48 kHz, chuẩn hoá (sfx theo đỉnh, không khí/nhạc theo RMS), mã hoá .ogg (vorbis).
- Ghi catalog.json cho từng thư mục: app đọc catalog để biết nhãn, loại, tâm trạng, biến thể.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from sutoon.audio import audio_io  # noqa: E402
from sutoon.gen import hist_audio as H  # noqa: E402
from sutoon.gen import sound_synth as S  # noqa: E402
from sutoon.gen import sound_themes as T  # noqa: E402
from sutoon.paths import MUSIC, SFX  # noqa: E402

SR = H.SR
OGA = "https://opengameart.org/"
SOURCES = {
    "rpg": ("RPG Sound Pack — artisticdude", OGA + "content/rpg-sound-pack"),
    "kenney": ("50 RPG sound effects — Kenney", OGA + "content/50-rpg-sound-effects"),
    "sword": ("20 Sword Sound Effects (Attacks and Clashes) — StarNinjas", OGA + "node/122900"),
    "combat": ("150 Combat Sound Effects — untamedpixels", OGA + "node/195932"),
    "park": ("Park ambiences", OGA + "content/park-ambiences"),
    "crowd": ("Crowd Shouting/Speaking Ambience", OGA + "content/crowd-shoutingspeaking-ambience"),
    "fire": ("Fire Crackling", OGA + "content/fire-crackling"),
    "rain": ("rain and thunders", OGA + "content/rain-and-thunders"),
    "waves": ("Sea and river wave sounds", OGA + "node/92680"),
    "horde": ("Horde War Drums loop — William Hector", OGA + "node/176112"),
    "massive": ("Massive Battle", OGA + "node/158915"),
    "asian1": ("Asianoriental1", OGA + "content/asianoriental1"),
    "asian2": ("Asianoriental2", OGA + "content/asianoriental2"),
    "oriental": ("Oriental — Shadowfire452", OGA + "node/15485"),
    "manganda": ("March of Manganda", OGA + "content/march-of-manganda"),
    "horns": ("War Horns", OGA + "node/153572"),
    "battlefield": ("The Battlefield", OGA + "node/150479"),
    "synth": ("SửToon — tự tổng hợp (sutoon/gen/hist_audio.py)", ""),
    # kho âm thật (tools/audio_real.py, tải bằng tools/fetch_audio.py)
    "pdsounds": ("PDsounds.org — ghi âm đời thực (lưu trên Wikimedia Commons)",
                 "https://commons.wikimedia.org/wiki/Category:PDsounds.org"),
    "commons": ("Wikimedia Commons — các tệp CC0 (xem danh sách bên dưới)", "https://commons.wikimedia.org/"),
    "oga_cc0": ("OpenGameArt — các gói CC0 (xem danh sách bên dưới)", OGA),
    "kenney_nl": ("Kenney.nl — Interface/UI/Impact/Digital/RPG audio", "https://kenney.nl/assets/category:Audio"),
}
LICENSE = {"synth": "Mã nguồn SửToon", "pdsounds": "Public domain"}

RPG = "ex/rpg_sound_pack/RPG Sound Pack/"
KEN = "ex/RPGsounds_Kenney/OGG/"
SW = "ex/sword_-_starninjas_1/sword - StarNinjas/sword.{}.ogg"
CL = "ex/sword_clash_-_starninjas_0/sword_clash.{}.ogg"
CMB = "ex/150gameeffectsounds/"


class Src:
    def __init__(self, root: Path | None) -> None:
        self.root = root
        self.used: set[str] = set()

    def ok(self) -> bool:
        return bool(self.root and self.root.is_dir())

    def load(self, rel: str, key: str, start: float = 0.0, dur: float | None = None) -> np.ndarray:
        assert self.root
        x = audio_io.decode(self.root / rel, sr=SR, channels=1)[:, 0].astype(np.float64)
        a = int(start * SR)
        x = x[a: a + int(dur * SR)] if dur else x[a:]
        self.used.add(key)
        return x


def trim(x: np.ndarray, thr: float = 0.004, pad: float = 0.01) -> np.ndarray:
    """Cắt khoảng lặng đầu/cuối."""
    idx = np.nonzero(np.abs(x) > thr * max(np.max(np.abs(x)), 1e-9) * 10)[0]
    if not len(idx):
        return x
    a, b = max(0, idx[0] - int(pad * SR)), min(len(x), idx[-1] + int(pad * 4 * SR))
    return x[a:b]


def rms_db(x: np.ndarray) -> float:
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


def to_rms(x: np.ndarray, db: float, peak: float = 0.95) -> np.ndarray:
    y = x * 10 ** ((db - rms_db(x)) / 20)
    m = np.max(np.abs(y))
    if m > peak:   # giới hạn mềm: nén đỉnh thay vì hạ cả bài
        y = np.tanh(y / peak * 1.2) * peak / np.tanh(1.2)
    return y


def _band(x: np.ndarray, lo: float, hi: float | None = None, edge: float = 0.5) -> np.ndarray:
    """Lọc dải bằng FFT, sườn mềm (lo*(1-edge) .. lo) để không vang."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.clip((f - lo * (1 - edge)) / max(1e-9, lo * edge), 0, 1)
    if hi:
        g *= np.clip((hi * (1 + edge) - f) / (hi * edge), 0, 1)
    return np.fft.irfft(X * g, len(x))


def hi_share(x: np.ndarray) -> float:
    """Phần năng lượng trên 250 Hz — loa laptop / điện thoại / tai nghe nhỏ gần như không phát được phần dưới."""
    X = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return float(X[f > 250].sum() / (X.sum() + 1e-12))


def audible(x: np.ndarray, real: bool) -> np.ndarray:
    """Cho hiệu ứng nghe rõ trên loa nhỏ: bản ghi thật bỏ tiếng ù dưới ~90 Hz (ù micro lấn át làm chuẩn hoá theo
    đỉnh / RMS nén nhỏ phần nghe được); âm gần như chỉ có dải trầm (trống, tim đập, ngã) thêm hoạ âm sinh từ chính nó
    (bão hoà mềm) để tai nghe thấy — loa lớn vẫn giữ nguyên độ trầm."""
    x = np.asarray(x, dtype=np.float64)
    if len(x) < 64:
        return x
    if real:
        x = _band(x, 90.0)
    if hi_share(x) < 0.15:
        m = np.max(np.abs(x)) + 1e-12
        h = _band(np.tanh(4.0 * x / m) * m, 250.0)   # hoạ âm bậc lẻ của phần trầm, chỉ giữ phần > 250 Hz
        eh, el = float(np.sum(h ** 2)), float(np.sum(x ** 2))
        if eh > 1e-12:   # đưa phần nghe được lên ~20% năng lượng
            x = x + h * np.sqrt(0.25 * el / eh)
    return x


def active_db(x: np.ndarray) -> float:
    """RMS (dB) của phần CÓ TIẾNG (khung 20 ms to hơn đỉnh -40 dB) — âm ngắn / thưa (click, bấm bút) đo đúng hơn RMS cả tệp."""
    w = max(1, SR // 50)
    n = len(x) // w * w
    if n == 0:
        return rms_db(x)
    fr = np.sqrt(np.mean(np.asarray(x[:n], dtype=np.float64).reshape(-1, w) ** 2, axis=1))
    on = fr[fr > np.max(np.abs(x)) * 0.01]
    return float(20 * np.log10(np.sqrt(np.mean(on ** 2)) + 1e-12)) if len(on) else rms_db(x)


def level_sfx(v: np.ndarray) -> np.ndarray:
    """Chuẩn hoá hiệu ứng: theo đỉnh 0.89; âm dày không to hơn -21 dB RMS; âm ngắn / thưa có phần có tiếng nhỏ hơn
    -24 dB thì nén mềm đỉnh để nâng lên (tối đa +9 dB) — không thì nghe như im trên loa nhỏ."""
    v = H.norm(v, 0.89)
    if rms_db(v) > -21.0:
        return v * 10 ** ((-21.0 - rms_db(v)) / 20)
    a = active_db(v)
    if a < -24.0:
        g = 10 ** (min(9.0, -24.0 - a) / 20)
        v = np.tanh(v * g / 0.89 * 1.2) * 0.89 / np.tanh(1.2)
    return v


def save(dst: Path, x: np.ndarray) -> float:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        w = audio_io.write_wav(Path(td) / "a.wav", np.asarray(x, dtype=np.float32))
        tmp = dst.with_name(dst.stem + ".part.ogg")
        audio_io.run_ffmpeg(["-i", str(w), "-c:a", "libvorbis", "-q:a", "4", str(tmp)])
        tmp.replace(dst)
    return round(len(x) / SR, 2)


# ------------------------------------------------------------------ hiệu ứng (sfx) + không khí (ambience)
def _collect(cat: dict) -> None:
    add_drums(_adder(cat))


def _adder(cat: dict):
    def add(sid: str, label: str, kind: str, tags: list[str], variants: list[np.ndarray], source: str,
            level: float | None = None) -> None:
        files, dur = [], 0.0
        for i, v in enumerate(variants):
            v = v if kind == "ambience" else H.fades(trim(audible(v, source != "synth")), 0.002, 0.04)
            if level is not None:
                v = to_rms(v, level)
            else:
                v = level_sfx(v)
            name = f"{sid}.ogg" if len(variants) == 1 else f"{sid}_{i + 1}.ogg"
            dur = max(dur, save(SFX / name, v))
            files.append(name)
        cat[sid] = {"label": label, "kind": kind, "tags": tags, "files": files, "dur": dur,
                    "source": source, "license": "CC0"}
        print(f"  {sid:16} {kind:8} {len(files)} tệp  {dur:5.1f}s  {label}")
    return add


def build_sfx(src: Src, rng: np.random.Generator) -> dict:
    cat: dict[str, dict] = {}
    add = _adder(cat)

    # --- tự tổng hợp
    add("trong_tran", "Trống trận (một hồi)", "sfx", ["chiến trận", "trống"], [H.war_drums(rng, 6.0)], "synth")
    add("trong_doi", "Trống dồn (hồi trống thúc)", "sfx", ["chiến trận", "trống", "lệnh"], [H.drum_roll(rng)], "synth")
    add("trong_danh", "Một tiếng trống lớn", "sfx", ["trống", "nhấn"], [H.drum_hit(rng, 60, 1.3) for _ in range(2)],
        "synth")
    add("cong_chieng", "Cồng chiêng", "sfx", ["triều đình", "lễ", "báo hiệu"], [H.gong(rng, 170), H.gong(rng, 150)],
        "synth")
    add("chuong_chua", "Chuông chùa", "sfx", ["chùa", "tâm linh", "đêm"], [H.temple_bell(rng, 110)], "synth")
    add("mo_go", "Mõ gỗ", "sfx", ["chùa", "tụng kinh", "báo canh"], [H.wood_block_seq(rng)], "synth")
    add("ngua_phi", "Vó ngựa phi", "sfx", ["ngựa", "kỵ binh", "đường"], [H.hoofbeats(rng, 4.0), H.hoofbeats(rng, 4.5)],
        "synth")
    add("ngua_di", "Ngựa đi nước kiệu", "sfx", ["ngựa"], [H.hoofbeats(rng, 4.0, gallop=False)], "synth")
    add("ten_bay", "Tên bay cắm phập", "sfx", ["cung tên", "chiến trận"], [H.arrow(rng) for _ in range(3)], "synth")
    add("mua_ten", "Mưa tên", "sfx", ["cung tên", "chiến trận"], [H.arrow_volley(rng)], "synth")
    add("sam_set", "Sấm sét", "sfx", ["mưa", "bão", "điềm"], [H.thunder(rng), H.thunder(rng)], "synth")
    add("tu_va", "Tù và", "sfx", ["chiến trận", "hiệu lệnh"], [H.horn(rng, 98, 3.6), H.horn(rng, 87, 4.2)], "synth")
    add_drums(add)

    if src.ok():
        L = src.load
        add("kiem_rut", "Rút kiếm", "sfx", ["kiếm", "vũ khí"],
            [L(RPG + f"battle/sword-unsheathe{s}.wav", "rpg") for s in ("", "2", "3", "4", "5")], "rpg")
        add("kiem_vung", "Vung kiếm (vút gió)", "sfx", ["kiếm", "đánh nhau"],
            [L(SW.format(i), "sword") for i in (1, 2, 3, 4, 5)] + [L(RPG + f"battle/{f}.wav", "rpg")
                                                                     for f in ("swing", "swing2", "swing3")], "sword")
        add("kiem_cham", "Kiếm chạm kiếm", "sfx", ["kiếm", "đánh nhau", "chiến trận"],
            [L(CL.format(i), "sword") for i in range(1, 11)], "sword")
        add("chem_trung", "Chém trúng", "sfx", ["kiếm", "đánh nhau"],
            [L(KEN + "knifeSlice.ogg", "kenney"), L(KEN + "knifeSlice2.ogg", "kenney"), L(KEN + "chop.ogg", "kenney")],
            "kenney")
        hv = sorted((src.root / CMB / "01_combat_melee").glob("impact_punch_heavy_*.wav"))
        add("danh_trung", "Đấm / đánh trúng", "sfx", ["đánh nhau"],
            [L(str(p.relative_to(src.root)), "combat") for p in hv[:4]], "combat")
        add("ao_soat", "Sột soạt áo vải", "sfx", ["chuyển động", "áo"],
            [L(KEN + f"cloth{i}.ogg", "kenney") for i in (1, 2, 3, 4)] + [L(RPG + "inventory/cloth.wav", "rpg")],
            "kenney")
        add("giap_sat", "Giáp trụ va lách cách", "sfx", ["quân lính", "giáp"],
            [L(RPG + f"inventory/{f}.wav", "rpg") for f in ("chainmail1", "chainmail2", "armor-light")], "rpg")
        add("kim_loai", "Kim khí ngân", "sfx", ["kim loại", "vũ khí"],
            [L(RPG + "inventory/metal-ringing.wav", "rpg")], "rpg")
        steps = np.zeros(int(4.2 * SR))
        for k in range(8):
            H.place(steps, trim(L(KEN + f"footstep0{k}.ogg", "kenney")), 0.05 + k * 0.5, 0.8 + 0.2 * (k % 2))
        add("buoc_chan", "Bước chân", "sfx", ["đi bộ"], [steps], "kenney")
        add("cua_mo", "Cửa gỗ mở", "sfx", ["nhà", "cửa"],
            [L(KEN + "doorOpen_1.ogg", "kenney"), L(KEN + "doorOpen_2.ogg", "kenney"), L(RPG + "world/door.wav", "rpg")],
            "kenney")
        add("cua_dong", "Cửa gỗ đóng", "sfx", ["nhà", "cửa"],
            [L(KEN + f"doorClose_{i}.ogg", "kenney") for i in (1, 2, 3)], "kenney")
        add("go_cot_ket", "Gỗ cót két", "sfx", ["nhà", "thuyền"],
            [L(KEN + f"creak{i}.ogg", "kenney") for i in (1, 2, 3)], "kenney")
        bl = sorted((src.root / CMB / "03_explosions_destruction").glob("BlastImpact_*.wav"))
        add("no_lon", "Tiếng nổ (hoả pháo)", "sfx", ["chiến trận", "nổ"],
            [L(str(p.relative_to(src.root)), "combat") for p in bl[:3]], "combat")
        add("quan_ho", "Quân sĩ hô vang", "sfx", ["chiến trận", "đám đông"],
            [H.fades(L("raw/crowd_shouting.ogg", "crowd", s, 4.5), 0.25, 1.0) for s in (2.0, 12.0, 20.0)], "crowd")

    # --- không khí (lặp liền mạch, nhỏ hơn sfx)
    amb_db = -27.0
    add("phong_kin", "Trong điện / trong nhà (yên tĩnh)", "ambience", ["trong nhà", "cung điện"],
        [H.room_tone(rng, 40)], "synth", -38.0)
    if src.ok():
        L = src.load
        add("song_nuoc", "Sông nước, sóng vỗ", "ambience", ["sông", "biển", "bến", "thuyền"],
            [H.loop_seamless(L("raw/VistulaShort.mp3", "waves", 40, 48), 45)], "waves", amb_db)
        add("suoi_chay", "Dòng nước chảy", "ambience", ["suối", "sông nhỏ"],
            [H.loop_seamless(L("raw/park_ambience_river.wav", "park", 60, 50), 45)], "park", amb_db)
        add("gio_dong", "Gió đồng", "ambience", ["ngoài trời", "núi", "đồng", "đêm"],
            [H.loop_seamless(L("raw/park_ambience_wind.wav", "park", 30, 50), 45)], "park", amb_db - 2)
        add("chim_lang", "Làng quê, chim hót", "ambience", ["làng", "rừng", "vườn", "ban ngày"],
            [H.loop_seamless(L("raw/park_ambience_birds.wav", "park", 60, 50), 45)], "park", amb_db - 1)
        add("mua_dem", "Mưa đêm", "ambience", ["mưa", "đêm", "bão"],
            [H.loop_seamless(L("raw/Dark_Rainy_Night(ambience).ogg", "rain", 30, 50), 45)], "rain", amb_db + 1)
        fire = L("raw/fire-1.wav", "fire")
        fire = np.concatenate([fire[::1], fire[::-1], fire, fire[::-1]] * 3)   # ghép xuôi/ngược cho đỡ lặp
        add("lua_trai", "Lửa trại lách tách", "ambience", ["lửa", "doanh trại", "đêm"],
            [H.loop_seamless(fire, 20, 1.0)], "fire", amb_db)
        crowd = H.loop_seamless(L("raw/crowd_shouting.ogg", "crowd"), 24, 2.5)
        bed = np.tile(crowd, 2)
        for t in np.arange(0.5, 47, 2.7):   # tiếng binh khí xa xa + trống
            H.place(bed, H.drum_hit(rng, 58, 0.8), t, 0.25 * crowd.std() / 0.1)
        add("chien_truong", "Chiến trường (quân reo, trống)", "ambience", ["chiến trận", "đám đông"],
            [H.loop_seamless(bed, 45, 2.0)], "crowd", amb_db + 3)
    return cat


# ------------------------------------------------------------------ nhạc nền
MOODS = {
    "hung_trang": "Hùng tráng / xung trận",
    "cang_thang": "Căng thẳng / hồi hộp",
    "thanh_binh": "Thanh bình / đồng quê",
    "bi_thuong": "Bi thương / tiếc thương",
    "trang_nghiem": "Trang nghiêm / triều đình",
    "huyen_bi": "Huyền bí / u hoài",
}


def build_music(src: Src) -> dict:
    tracks: dict[str, dict] = {}
    lv = -21.0

    def add(tid: str, mood: str, label: str, x: np.ndarray, source: str) -> None:
        x = H.fades(to_rms(x, lv), 0.01, 0.05)
        dur = save(MUSIC / f"{tid}.ogg", x)
        tracks[tid] = {"label": label, "mood": mood, "file": f"{tid}.ogg", "dur": dur, "source": source,
                       "license": "CC0"}
        print(f"  {tid:22} {mood:12} {dur:6.1f}s  {label}")

    for mood, seeds in (("thanh_binh", (11, 12)), ("bi_thuong", (21, 22)), ("trang_nghiem", (31,)),
                        ("cang_thang", (41,)), ("hung_trang", (51,))):
        for i, s in enumerate(seeds):
            add(f"st_{mood}_{i + 1}", mood, f"{MOODS[mood].split(' /')[0]} — ngũ cung {i + 1}", H.piece(mood, s),
                "synth")
    if src.ok():
        L = src.load
        add("march_of_manganda", "hung_trang", "March of Manganda", L("raw/march_of_manganda.mp3", "manganda"),
            "manganda")
        add("massive_battle", "hung_trang", "Massive Battle", L("raw/massive_hunt.mp3", "massive"), "massive")
        add("the_battlefield", "hung_trang", "The Battlefield", L("raw/the_battlefield.wav", "battlefield"),
            "battlefield")
        add("war_horns", "cang_thang", "War Horns", L("raw/war_horns.wav", "horns"), "horns")
        add("horde_war_drums", "cang_thang", "Horde War Drums",
            np.tile(L("raw/horde_war_drums_by_william_hector.wav", "horde"), 3), "horde")
        add("asianoriental1", "thanh_binh", "Asianoriental 1", L("raw/asianoriental1.ogg", "asian1"), "asian1")
        add("oriental", "thanh_binh", "Oriental", L("raw/Oriental.mp3", "oriental"), "oriental")
        add("asianoriental2", "huyen_bi", "Asianoriental 2", L("raw/asianoriental2.ogg", "asian2"), "asian2")
    return {"moods": MOODS, "tracks": tracks}


def credits(used: set[str]) -> str:
    rows = ["# Nguồn âm thanh", "",
            "Mọi tệp trong `assets/sfx` và `assets/music` là **CC0 / public domain** hoặc do SửToon tự tổng hợp",
            "bằng mã (`sutoon/gen/`). Không cần ghi công, nhưng chúng tôi vẫn ghi lại để cảm ơn tác giả.", "",
            "| Gói | Trang gốc | Giấy phép |", "|---|---|---|"]
    for k in sorted((used | {"synth"}) & SOURCES.keys()):
        name, url = SOURCES[k]
        rows.append(f"| {name} | {url or '—'} | {LICENSE.get(k, 'CC0')} |")
    if used & {"pdsounds", "commons", "oga_cc0", "kenney_nl"}:
        import audio_real as R
        rows += ["", "## Kho âm thật — chi tiết", "",
                 "Gói OpenGameArt (CC0): " + ", ".join(f"[{s}]({OGA}content/{s})" for s in R.OGA), "",
                 "Gói Kenney (CC0): " + ", ".join(f"[{p}](https://kenney.nl/assets/{p})" for p in R.KENNEY), "",
                 "Tệp Wikimedia Commons CC0: " + ", ".join(sorted(R.COMMONS_CC0 & set(R.COMMONS))), "",
                 "Các tệp Commons còn lại thuộc kho PDsounds.org (public domain)."]
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------ kho âm thật (tools/audio_real.py)
_SPEC = __import__("re").compile(r"^([cok]):(.+?)(?:@([\d.]+))?(?:\+([\d.]+))?(?:\*(\d+))?$")
_DIR = {"c": "commons", "o": "oga", "k": "kenney"}


def _real_src(spec: str) -> str:
    import audio_real as R
    kind, rel = spec[0], _SPEC.match(spec).group(2)
    if kind == "c":
        return "commons" if rel in R.COMMONS_CC0 else "pdsounds"
    return "oga_cc0" if kind == "o" else "kenney_nl"


def _real_load(root: Path, spec: str, kind: str) -> np.ndarray:
    m = _SPEC.match(spec)
    if not m:
        raise ValueError(f"sai cú pháp: {spec}")
    k, rel, start, dur, rep = m.groups()
    x = audio_io.decode(root / _DIR[k] / rel, sr=SR, channels=1)[:, 0].astype(np.float64)
    x = x - np.mean(x)
    a = int(float(start or 0) * SR)
    cut = dur is not None and a + int(float(dur) * SR) < len(x)
    x = x[a: a + int(float(dur) * SR)] if dur else x[a:]
    if kind == "ambience":
        return _loop(x)
    if cut:   # đoạn cắt giữa chừng: tắt dần cho êm
        x = H.fades(x, 0.01, min(0.35, len(x) / SR / 4))
    if rep and int(rep) > 1:
        gap = np.zeros(int(0.12 * SR))
        x = np.concatenate([np.concatenate([trim(x), gap]) for _ in range(int(rep))])
    return x


def _loop(x: np.ndarray, xf: float = 1.5) -> np.ndarray:
    """Nối đuôi vào đầu (đan chéo đẳng công suất) để không khí lặp không bị khựng."""
    n = int(xf * SR)
    if len(x) < 4 * n:
        return x
    t = np.linspace(0, np.pi / 2, n)
    y = x[:-n].copy()
    y[:n] = x[-n:] * np.cos(t) + x[:n] * np.sin(t)
    return y


def fix_audible() -> None:
    """Xử lý lại các tệp hiệu ứng đang có trong assets/sfx (không đổi danh mục): bước audible() + chuẩn hoá như _adder."""
    cat = json.loads((SFX / "catalog.json").read_text(encoding="utf-8"))
    n = 0
    for sid, v in cat.items():
        if v.get("kind") != "sfx" or v.get("source") == "ai":
            continue
        for f in v.get("files", []):
            x = audio_io.decode(SFX / f, sr=SR, channels=1)[:, 0].astype(np.float64)
            before, a0 = hi_share(x), active_db(H.norm(x, 0.89))
            real = v.get("source") != "synth"
            if before >= 0.15 and a0 >= -24.0:
                continue   # đã nghe rõ: giữ tệp (không nén lại lần nữa)
            y = level_sfx(audible(x, real))
            save(SFX / f, y)
            n += 1
            print(f"  {f:32} trên 250 Hz: {before:4.2f} -> {hi_share(y):4.2f}   có tiếng: {a0:6.1f} -> {active_db(y):6.1f} dB")
    print(f"Xong: xử lý {n} tệp")


def build_real(root: Path) -> None:
    """Gộp kho âm thật vào catalog có sẵn: id trùng thay âm cũ (xóa tệp cũ), id mới thêm vào."""
    import audio_real as R
    cat = json.loads((SFX / "catalog.json").read_text(encoding="utf-8"))
    new: dict = {}
    add = _adder(new)
    missing = []
    for sid, label, kind, theme, tags, specs, level in R.SFX:
        vs, srcs = [], []
        for sp in specs:
            try:
                vs.append(_real_load(root, sp, kind))
                srcs.append(_real_src(sp))
            except (FileNotFoundError, RuntimeError) as e:
                missing.append(f"{sid}: {sp} ({str(e)[:80]})")
        if not vs:
            continue
        for f in cat.get(sid, {}).get("files", []):
            (SFX / f).unlink(missing_ok=True)
        add(sid, label, kind, tags, vs, srcs[0], level)
        new[sid]["theme"] = theme
        new[sid]["license"] = LICENSE.get(srcs[0], "CC0")
        if len(set(srcs)) > 1:
            new[sid]["sources"] = sorted(set(srcs))
    cat.update(new)
    (SFX / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    mc = json.loads((MUSIC / "catalog.json").read_text(encoding="utf-8"))
    for tid, mood, label, spec in R.MUSIC:
        try:
            x = _real_load(root, spec, "music")
        except (FileNotFoundError, RuntimeError) as e:
            missing.append(f"{tid}: {spec} ({str(e)[:80]})")
            continue
        x = H.fades(to_rms(x, -21.0), 0.02, 2.5)
        dur = save(MUSIC / f"{tid}.ogg", x)
        mc["tracks"][tid] = {"label": label, "mood": mood, "file": f"{tid}.ogg", "dur": dur,
                             "source": _real_src(spec), "license": LICENSE.get(_real_src(spec), "CC0")}
        print(f"  {tid:22} {mood:12} {dur:6.1f}s  {label}")
    (MUSIC / "catalog.json").write_text(json.dumps(mc, ensure_ascii=False, indent=1), encoding="utf-8")
    used = {s for v in cat.values() for s in [v.get("source"), *v.get("sources", [])] if s}
    used |= {v.get("source") for v in mc["tracks"].values() if v.get("source")}
    cr = credits(used)
    (SFX / "CREDITS.md").write_text(cr, encoding="utf-8")
    (MUSIC / "CREDITS.md").write_text(cr, encoding="utf-8")
    for m in missing:
        print("  THIẾU", m)
    print(f"Xong: {len(new)} âm thật, {len(R.MUSIC)} bản nhạc; thiếu {len(missing)} nguồn")


def add_drums(add) -> None:
    """Các tiếng trống thêm ở 1.0.26 — rng riêng để không đổi các âm tự tổng hợp có sẵn."""
    rng = np.random.default_rng(2026)
    add("trong_hoi", "Trống hội làng (tùng tùng cắc)", "sfx", ["trống", "lễ hội", "làng", "vui"],
        [H.festival_drums(rng, 7.0), H.festival_drums(rng, 6.0, bpm=116)], "synth")
    add("trong_chau", "Trống chầu (tùng… cắc)", "sfx", ["trống", "đình", "hát chầu", "lễ"], [H.chau_drum(rng)], "synth")
    add("trong_canh", "Trống điểm canh (đêm)", "sfx", ["trống", "đêm", "thành", "báo canh"],
        [H.watch_drum(rng, 3), H.watch_drum(rng, 5)], "synth")
    add("trong_dong", "Trống đồng (nghi lễ cổ)", "sfx", ["trống", "trống đồng", "nghi lễ", "Văn Lang", "cổ đại"],
        [H.bronze_drum_seq(rng)], "synth")
    add("trong_dong_don", "Một tiếng trống đồng", "sfx", ["trống", "trống đồng", "nhấn"],
        [H.bronze_drum(rng, 128), H.bronze_drum(rng, 118)], "synth")
    add("trong_lenh", "Ba hồi trống lệnh (thăng đường, điểm binh)", "sfx", ["trống", "lệnh", "triều đình", "quân"],
        [H.command_drums(rng)], "synth")
    add("trong_tran_xa", "Trống trận vọng từ xa", "ambience", ["chiến trận", "doanh trại", "trống", "trước trận"],
        [H.distant_war_drums(rng, 30.0)], "synth", -30.0)


AMB_LEVEL = {"quat_may": -31.0, "dem_de_keu": -33.0, "van_phong": -32.0, "lop_hoc": -31.0}


def build_themes() -> None:
    """Kho chủ đề hiện đại (sound_themes): gộp vào catalog có sẵn, gắn "theme" cho mọi mục."""
    cat = json.loads((SFX / "catalog.json").read_text(encoding="utf-8"))
    for k, v in cat.items():      # mục cũ: lịch sử (vài âm thiên nhiên)
        v.setdefault("theme", "thien_nhien" if k in T.NATURE else "lich_su")
    new: dict = {}
    add = _adder(new)
    for i, (sid, label, kind, theme, tags, recs) in enumerate(T.SFX):
        vs = [S.render_sfx(r, kind, 500 + 7 * i + j) for j, r in enumerate(recs)]
        add(sid, label, kind, tags, vs, "synth", AMB_LEVEL.get(sid, -29.0) if kind == "ambience" else None)
        new[sid]["theme"] = theme
    cat.update(new)
    (SFX / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    mc = json.loads((MUSIC / "catalog.json").read_text(encoding="utf-8"))
    mc["moods"].update(T.MOODS)
    mc.setdefault("mood_theme", {}).update({m: "lich_su" for m in MOODS})
    mc["mood_theme"].update(T.MOOD_THEME)
    for tid, mood, label, seed, rec in T.TRACKS:
        x = H.fades(to_rms(S.render_music(rec, seed), -21.0), 0.01, 0.05)
        dur = save(MUSIC / f"th_{tid}.ogg", x)
        mc["tracks"][f"th_{tid}"] = {"label": label, "mood": mood, "file": f"th_{tid}.ogg", "dur": dur,
                                    "source": "synth", "license": "CC0", "recipe": rec}
        print(f"  th_{tid:20} {mood:12} {dur:6.1f}s  {label}")
    (MUSIC / "catalog.json").write_text(json.dumps(mc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Xong: thêm {len(new)} âm, {len(T.TRACKS)} bản nhạc")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=None, help="thư mục chứa raw/ và ex/ (gói CC0 đã tải và giải nén)")
    ap.add_argument("--drums", action="store_true",
                    help="chỉ dựng các tiếng trống mới (add_drums) và gộp vào assets/sfx/catalog.json")
    ap.add_argument("--themes", action="store_true",
                    help="chỉ dựng kho chủ đề hiện đại (sutoon/gen/sound_themes.py) và gộp vào hai catalog")
    ap.add_argument("--real", type=Path, default=None,
                    help="thư mục nguồn âm thật (tools/fetch_audio.py); một mình thì chỉ gộp kho âm thật vào catalog")
    ap.add_argument("--audible", action="store_true",
                    help="chỉ xử lý lại các tệp hiệu ứng đang có cho nghe rõ trên loa nhỏ (audible)")
    a = ap.parse_args()
    if a.audible:
        fix_audible()
        return
    if a.real and not (a.themes or a.drums or a.src):
        build_real(a.real)
        return
    if a.themes:
        build_themes()
        return
    if a.drums:
        cat = json.loads((SFX / "catalog.json").read_text(encoding="utf-8"))
        new: dict = {}
        _collect(new)
        cat.update(new)
        (SFX / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Xong: thêm {len(new)} âm trống")
        return
    src = Src(a.src)
    if not src.ok():
        print("Không có --src: chỉ dựng phần tự tổng hợp.")
    for d in (SFX, MUSIC):
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*.ogg"):
            f.unlink()
    rng = np.random.default_rng(2024)
    print("Hiệu ứng + không khí:")
    sfx = build_sfx(src, rng)
    print("Nhạc nền:")
    music = build_music(src)
    used = src.used | {v["source"] for v in sfx.values()} | {v["source"] for v in music["tracks"].values()}
    (SFX / "catalog.json").write_text(json.dumps(sfx, ensure_ascii=False, indent=1), encoding="utf-8")
    (MUSIC / "catalog.json").write_text(json.dumps(music, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Chủ đề hiện đại:")
    build_themes()
    cr = credits(used)
    (SFX / "CREDITS.md").write_text(cr, encoding="utf-8")
    (MUSIC / "CREDITS.md").write_text(cr, encoding="utf-8")
    if a.real:
        print("Kho âm thật:")
        build_real(a.real)
    size = sum(f.stat().st_size for d in (SFX, MUSIC) for f in d.glob("*.ogg"))
    print(f"Xong: {len(sfx)} âm, {len(music['tracks'])} bản nhạc, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
