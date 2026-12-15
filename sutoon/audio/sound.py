"""Hiệu ứng âm thanh, tiếng nền, nhạc nền: đọc kho assets/sfx + assets/music (tools/build_audio.py dựng),
chọn theo shot / dự án và trộn thành dải float32 mono 48 kHz.

- Mỗi shot (render_job.render_shots): lời thoại + hiệu ứng (shot.sfx + tự thêm theo động tác) + tiếng nền.
- Nhạc nền chỉ trộn lúc xuất phim (render_job.export): gom các shot liền nhau cùng tâm trạng thành một đoạn,
  nối mềm giữa các đoạn và tự hạ nhỏ khi có lời (ducking).
- Đồng bộ cả dự án: Storyboard.audio = {"music": {mood: track}, "ambience": {location: amb}} — chọn một lần
  (ensure_project_audio) rồi giữ nguyên; mọi shot / đoạn cùng tâm trạng, cùng bối cảnh dùng chung.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..paths import ACTIONS, MUSIC, SFX
from . import audio_io

log = logging.getLogger("sutoon.sound")
SR = audio_io.SR
NONE = "none"


# ------------------------------------------------------------------ kho
def _catalog(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ai_items(d: Path) -> dict:
    """Âm do AI tạo (ai_<mã>.json + .ogg cạnh catalog) — không nằm trong catalog.json để bản cập nhật không ghi đè."""
    try:
        m = d.stat().st_mtime
    except OSError:
        return {}
    key = f"ai:{d}"
    hit = _CACHE.get(key)
    if hit and hit[0] == m:
        return hit[1]
    out = {}
    for f in sorted(d.glob("ai_*.json")):
        v = _catalog(f)
        if v:
            v["ai"] = True
            out[f.stem] = v
    _CACHE[key] = (m, out)
    return out


def sfx_catalog() -> dict:
    return {**_cached(SFX / "catalog.json"), **_ai_items(SFX)}


def music_catalog() -> dict:
    c = _cached(MUSIC / "catalog.json")
    moods, tracks, mt = dict(c.get("moods") or {}), dict(c.get("tracks") or {}), dict(c.get("mood_theme") or {})
    for k, v in _ai_items(MUSIC).items():
        mood = v.get("mood") or ""
        if mood and mood not in moods:
            moods[mood] = v.get("mood_label") or mood
            mt.setdefault(mood, v.get("theme") or "hien_dai")
        tracks[k] = v
    return {"moods": moods, "tracks": tracks, "mood_theme": mt}


_CACHE: dict[str, tuple[float, dict]] = {}


def _cached(p: Path) -> dict:
    try:
        m = p.stat().st_mtime
    except OSError:
        return {}
    hit = _CACHE.get(str(p))
    if hit and hit[0] == m:
        return hit[1]
    data = _catalog(p)
    _CACHE[str(p)] = (m, data)
    return data


def sfx_ids(kind: str = "sfx") -> list[str]:
    return [k for k, v in sfx_catalog().items() if v.get("kind") == kind]


def moods() -> dict[str, str]:
    return music_catalog()["moods"]


def library() -> dict:
    """Cho giao diện: danh sách hiệu ứng, tiếng nền, tâm trạng, bản nhạc."""
    from ..gen.sound_themes import THEMES
    sc, mc = sfx_catalog(), music_catalog()
    item = lambda k, v: {"id": k, "label": v.get("label", k), "tags": v.get("tags", []), "dur": v.get("dur"),  # noqa: E731
                         "file": (v.get("files") or [v.get("file")])[0], "files": v.get("files") or [],
                         "theme": v.get("theme") or "lich_su", "ai": bool(v.get("ai")),
                         "request": v.get("request", "") if v.get("ai") else ""}
    return {"sfx": [item(k, v) for k, v in sc.items() if v.get("kind") == "sfx"],
            "ambience": [item(k, v) for k, v in sc.items() if v.get("kind") == "ambience"],
            "moods": mc["moods"], "mood_theme": mc["mood_theme"], "themes": THEMES,
            "tracks": [{"id": k, "label": v.get("label", k), "mood": v.get("mood"), "dur": v.get("dur"),
                        "file": v.get("file"), "source": v.get("source"), "ai": bool(v.get("ai")),
                        "request": v.get("request", "") if v.get("ai") else ""}
                       for k, v in mc["tracks"].items()]}


@lru_cache(maxsize=96)
def _load(path: str, mtime: float) -> np.ndarray:  # noqa: ARG001 — mtime làm khoá cache
    return audio_io.decode(Path(path), sr=SR, channels=1)[:, 0].astype(np.float32)


def load(path: Path) -> np.ndarray:
    return _load(str(path), path.stat().st_mtime)


def _seed(*parts) -> int:
    return int(hashlib.sha1("|".join(map(str, parts)).encode("utf-8")).hexdigest()[:8], 16)


def sfx_file(sid: str, seed: int) -> Path | None:
    v = sfx_catalog().get(sid)
    if not v or not v.get("files"):
        return None
    f = SFX / v["files"][seed % len(v["files"])]
    return f if f.is_file() else None


def asset_mtimes(ids: list[str]) -> dict:
    """Cho shot_hash: đổi kho âm thanh thì shot cần dựng lại."""
    c = sfx_catalog()
    out = {}
    for i in ids:
        for f in (c.get(i) or {}).get("files") or []:
            p = SFX / f
            out[f] = p.stat().st_mtime if p.is_file() else 0
    return out


# ------------------------------------------------------------------ tiếng nền tự chọn theo bối cảnh
AMB_RULES: list[tuple[str, str]] = [   # (regex trên tên + mô tả bối cảnh, tiếng nền) — xét theo thứ tự
    (r"chiến trường|trận|giao chiến|xung trận|công thành|giáp chiến|battle", "chien_truong"),
    (r"sông|biển|bến|thuyền|cửa (sông|biển)|đầm|hồ|thủy|thuỷ|cọc|river|sea", "song_nuoc"),
    (r"suối|thác", "suoi_chay"),
    (r"doanh trại|trại|lều|lửa|bếp|camp", "lua_trai"),
    (r"điện|cung|triều|phủ|chùa|đền|miếu|nhà|phòng|lầu|thư phòng|ngục|hang|palace|hall|temple", "phong_kin"),
    (r"làng|vườn|rừng|ruộng|đồng|quê|chợ|village|forest", "chim_lang"),
    (r"núi|đèo|thành|lũy|luỹ|cổng|đường|mountain|gate", "gio_dong"),
]


def auto_ambience(loc_name: str, desc: str, tod: str) -> str:
    from ..gen.sound_themes import AMB_RULES as MODERN
    text = f"{loc_name} {desc}".lower()
    have = set(sfx_ids("ambience"))
    for pat, amb in [AMB_RULES[0], *MODERN, *AMB_RULES[1:]]:
        if re.search(pat, text) and amb in have:
            if amb == "chim_lang" and tod in ("night", "dusk"):
                return "gio_dong" if "gio_dong" in have else amb
            return amb
    if tod == "indoor" and "phong_kin" in have:
        return "phong_kin"
    return "gio_dong" if "gio_dong" in have else ""


def ensure_project_audio(sb) -> bool:
    """Điền sb.audio cho bối cảnh / tâm trạng chưa có (giữ nguyên lựa chọn cũ). Trả về True nếu có thay đổi."""
    a = sb.audio or {}
    amb, mus = dict(a.get("ambience") or {}), dict(a.get("music") or {})
    changed = False
    for ld in sb.locations:
        if ld.id not in amb:
            amb[ld.id] = auto_ambience(ld.name, ld.description, ld.time_of_day) or NONE
            changed = True
    tracks = music_catalog()["tracks"]
    used = [s.music_mood for s in sb.shots if s.music_mood and s.music_mood != NONE]
    for mood in dict.fromkeys(used):
        if mus.get(mood) in tracks:
            continue
        cands = sorted(k for k, v in tracks.items() if v.get("mood") == mood)
        if cands:
            mus[mood] = cands[_seed(sb.title, mood) % len(cands)]
            changed = True
    if changed:
        sb.audio = {**a, "ambience": amb, "music": mus}
    return changed


def shot_ambience(sb, sh) -> str:
    """Tiếng nền thực dùng cho shot ('' = không có)."""
    if sh.ambience is not None:
        v = sh.ambience
    elif "rain" in (sh.effects or []):
        v = "mua_dem"
    elif sh.location.startswith("insert:"):
        v = ""
    else:
        v = ((sb.audio or {}).get("ambience") or {}).get(sh.location)
        if v is None:
            ld = sb.location(sh.location)
            v = auto_ambience(ld.name, ld.description, ld.time_of_day) if ld else ""
    v = "" if v in (None, NONE) else v
    return v if (sfx_catalog().get(v) or {}).get("kind") == "ambience" else ""


# ------------------------------------------------------------------ hiệu ứng theo động tác
def _action_dur(name: str) -> float:
    try:
        return float(json.loads((ACTIONS / f"{name}.json").read_text(encoding="utf-8")).get("duration") or 1.0)
    except (OSError, ValueError):
        return 1.0


def auto_events(sh, length: float) -> list[tuple[str, float, float]]:
    """(id, giây, âm lượng) cho các động tác có tiếng rõ: vung kiếm, đi, chạy, vái, quỳ."""
    ev: list[tuple[str, float, float]] = []
    swords = [c for c in sh.characters if c.action == "sword_strike"]
    for i, c in enumerate(swords):
        per = _action_dur("sword_strike")
        t = 0.35 * per + i * per * 0.5
        k = 0
        while t < length - 0.15:
            ev.append(("kiem_vung", t, 0.7))
            if len(swords) > 1 and i == 0:
                ev.append(("kiem_cham", t + 0.12, 0.8))
            elif len(swords) == 1 and k % 2 == 1:
                ev.append(("chem_trung", t + 0.1, 0.45))
            t += per
            k += 1
    if any(c.action in ("walk", "run") for c in sh.characters):
        run = any(c.action == "run" for c in sh.characters)
        t = 0.0
        while t < length:
            ev.append(("buoc_chan", t, 0.55 if run else 0.4))
            t += 3.6
    if any(c.action in ("bow", "salute", "kneel_report", "kowtow", "kneel") for c in sh.characters):
        ev.append(("ao_soat", 0.15, 0.6))
    if any(c.action == "hold_weapon" for c in sh.characters) and len(sh.characters) >= 3:
        ev.append(("giap_sat", 0.4, 0.4))
    return ev


def shot_events(sh, length: float, auto: bool = True) -> list[tuple[str, float, float]]:
    """Hiệu ứng của shot: shot.sfx ("id" hoặc "id@giây"; không ghi giờ thì rải dần từ 0.2s) + tự thêm."""
    ev: list[tuple[str, float, float]] = []
    t_next = 0.2
    cat = sfx_catalog()
    for s in sh.sfx or []:
        sid, _, at = str(s).partition("@")
        sid = sid.strip()
        if (cat.get(sid) or {}).get("kind") != "sfx":
            continue
        try:
            t = float(at) if at else t_next
        except ValueError:
            t = t_next
        ev.append((sid, max(0.0, t), 1.0))
        t_next = t + min(1.2, float(cat[sid].get("dur") or 1.0) * 0.6)
    if auto:
        have = {e[0] for e in ev}
        ev += [e for e in auto_events(sh, length) if e[0] not in have and e[0] in cat]
    return [e for e in ev if e[1] < length]


def _put(out: np.ndarray, x: np.ndarray, at: float, gain: float) -> None:
    a = int(at * SR)
    if a >= len(out):
        return
    n = min(len(x), len(out) - a)
    out[a:a + n] += x[:n] * gain


def _loop(x: np.ndarray, n: int, offset: int = 0) -> np.ndarray:
    if not len(x):
        return np.zeros(n, dtype=np.float32)
    idx = (np.arange(n) + offset) % len(x)
    return x[idx]


def _edge(x: np.ndarray, fin: float, fout: float) -> np.ndarray:
    a, b = min(len(x), int(fin * SR)), min(len(x), int(fout * SR))
    if a:
        x[:a] *= np.linspace(0, 1, a, dtype=np.float32)
    if b:
        x[-b:] *= np.linspace(1, 0, b, dtype=np.float32)
    return x


def shot_bed(sb, sh, length: float, st: dict | None = None) -> np.ndarray:
    """Dải hiệu ứng + tiếng nền của một shot (chưa có lời, chưa có nhạc)."""
    from .. import settings
    st = st or settings.audio()
    n = max(1, int(round(length * SR)))
    out = np.zeros(n, dtype=np.float32)
    if st.get("ambience", True):
        amb = shot_ambience(sb, sh)
        f = sfx_file(amb, 0) if amb else None
        if f:
            x = load(f)
            out += _edge(_loop(x, n, _seed(sb.title, sh.id) % max(1, len(x))), 0.12, 0.12) \
                * 0.6 * float(st.get("amb_vol", 1.0)) * float(getattr(sh, "amb_vol", 1.0))
    if st.get("sfx", True):
        for i, (sid, t, g) in enumerate(shot_events(sh, length, bool(st.get("auto_sfx", True)))):
            f = sfx_file(sid, _seed(sh.id, sid, i))
            if f:
                _put(out, load(f), t, g * 0.6 * float(st.get("sfx_vol", 1.0)) * float(getattr(sh, "sfx_vol", 1.0)))
    return out


def bed_ids(sb, sh) -> list[str]:
    """Các âm có thể dùng trong shot (cho shot_hash)."""
    return [sh_amb for sh_amb in [shot_ambience(sb, sh)] if sh_amb] + \
        [str(s).partition("@")[0] for s in sh.sfx or []] + [e[0] for e in auto_events(sh, 60.0)]


# ------------------------------------------------------------------ nhạc nền
def _track_for(sb, mood: str) -> Path | None:
    tracks = music_catalog()["tracks"]
    tid = ((sb.audio or {}).get("music") or {}).get(mood)
    if tid not in tracks:
        cands = sorted(k for k, v in tracks.items() if v.get("mood") == mood)
        if not cands:
            return None
        tid = cands[_seed(sb.title, mood) % len(cands)]
    f = MUSIC / tracks[tid]["file"]
    return f if f.is_file() else None


def _looped(x: np.ndarray, n: int, xf: float = 2.0) -> np.ndarray:
    """Kéo bản nhạc đủ n mẫu: lặp lại, nối mềm xf giây giữa các vòng."""
    if len(x) >= n:
        return x[:n].copy()
    k = min(int(xf * SR), len(x) // 3)
    out = np.zeros(n, dtype=np.float32)
    pos, w_in = 0, np.linspace(0, 1, k, dtype=np.float32)
    while pos < n:
        seg = x.copy()
        if pos:
            seg[:k] *= w_in
        if pos + len(seg) < n + k:
            seg[-k:] *= w_in[::-1]
        m = min(len(seg), n - pos)
        out[pos:pos + m] += seg[:m]
        pos += len(seg) - k
    return out


def music_bed(sb, durations: list[float], voice: list[tuple[float, float]], st: dict | None = None) -> np.ndarray | None:
    """Dải nhạc cho cả phim. durations: thời lượng từng shot (cùng thứ tự sb.shots); voice: các khoảng có lời
    (giây, tính trên cả phim) để hạ nhỏ nhạc."""
    from .. import settings
    st = st or settings.audio()
    if not st.get("music", True):
        return None
    total = int(round(sum(durations) * SR))
    # gom đoạn: None = giữ tâm trạng trước
    segs: list[list] = []   # [mood, start_s, end_s]
    cur, t = NONE, 0.0
    for sh, d in zip(sb.shots, durations):
        if sh.music_mood is not None:
            cur = sh.music_mood or NONE
        if segs and segs[-1][0] == cur:
            segs[-1][2] = t + d
        else:
            segs.append([cur, t, t + d])
        t += d
    if all(s[0] == NONE for s in segs):
        return None
    out = np.zeros(total, dtype=np.float32)
    xf = 1.2
    for mood, a, b in segs:
        if mood == NONE:
            continue
        f = _track_for(sb, mood)
        if not f:
            continue
        a2, b2 = max(0.0, a - xf / 2), min(sum(durations), b + xf / 2)
        n = int(round((b2 - a2) * SR))
        x = _edge(_looped(load(f), n), xf if a > 0 else 0.4, xf if b < sum(durations) else 2.5)
        _put(out, x, a2, 1.0)
    # ducking: có lời thì nhạc còn ~30% (bắt đầu hạ trước câu 0.3s, lên lại sau câu ~0.5s, chuyển mềm 0.4s)
    if voice and total:
        g = np.ones(total, dtype=np.float32)
        for s, e in voice:
            g[int(max(0.0, s - 0.1) * SR):int(max(0.0, e + 0.3) * SR)] = 0.3
        k = int(0.4 * SR)
        c = np.cumsum(np.concatenate([np.full(k // 2, g[0]), g, np.full(k - k // 2, g[-1])]), dtype=np.float64)
        out *= ((c[k:] - c[:-k]) / k)[:total].astype(np.float32)
    return out * 0.55 * float(st.get("music_vol", 1.0))
