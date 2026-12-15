"""AI tạo âm thanh cho kho: hiệu ứng (sfx), tiếng nền (ambience), nhạc nền (music).

Giống ai_assets: AI (Claude / ChatGPT / Gemini, cùng bộ AI chọn trong Cài đặt) KHÔNG tạo âm thanh trực tiếp mà chỉ
trả về CÔNG THỨC JSON (nhịp, giọng, hợp âm, nhạc cụ, điệu trống / các lớp âm cơ bản). App tự tổng hợp bằng
gen/sound_synth rồi lưu thành tài nguyên `ai_<mã>` trong assets/sfx hoặc assets/music (kèm công thức để dựng lại).
Tệp ai_* không nằm trong catalog.json nên bản cập nhật không ghi đè; xoá được bất cứ lúc nào.
"""
from __future__ import annotations

import json
import logging
import random
import re
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from . import ai_assets as AA
from .asset_match import slug
from .audio import audio_io
from .gen import hist_audio as H
from .gen import sound_synth as S
from .gen import sound_themes as T
from .paths import MUSIC, SFX

log = logging.getLogger("sutoon.ai_sound")
KINDS = {"sfx": "hiệu ứng âm thanh", "ambience": "tiếng nền", "music": "nhạc nền"}
SR = S.SR


# ------------------------------------------------------------------ schema
def schema(kind: str) -> dict:
    s, num, i = {"type": "string"}, {"type": "number"}, {"type": "integer"}

    def en(vals):
        return {"type": "string", "enum": list(vals)}
    theme = en(T.THEMES)
    if kind == "music":
        ints = {"type": "array", "items": i}
        return {"type": "object", "properties": {
            "id": s, "label": s, "theme": theme, "mood": s, "mood_label": s,
            "bpm": i, "key": en(["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]),
            "scale": en(S.MODES), "meter": {"type": "integer", "enum": [3, 4]}, "swing": num,
            "drums": en(S.PATTERNS), "reverb": num,
            "melody": en(["", *S.INSTRUMENTS]), "chords": en(["", *S.INSTRUMENTS]), "chord_style": en(S.STYLES),
            "bass": en(["", *S.BASSES]), "pad": en(["", *S.INSTRUMENTS]), "counter": en(["", *S.INSTRUMENTS]),
            "melody_density": num, "melody_octave": i, "progression": ints,
            "sections": {"type": "array", "items": {"type": "object", "properties": {
                "bars": i, "energy": num, "melody": {"type": "boolean"}, "progression": ints}}},
            "motif": ints}}
    layer = {"type": "object", "properties": {
        "type": en(S.LAYERS), "at": num, "dur": num, "freq": num, "freq2": num, "wave": en(["", *S.WAVES]),
        "lo": num, "hi": num, "attack": num, "decay": num, "gain": num, "repeat": i, "every": num, "jitter": num,
        "density": num, "tremolo": num, "instrument": en(["", *S.INSTRUMENTS, *S.DRUM_NAMES])}}
    return {"type": "object", "properties": {
        "id": s, "label": s, "theme": theme, "tags": {"type": "array", "items": s}, "dur": num, "reverb": num,
        "layers": {"type": "array", "items": layer}}}


def _bullets(d: dict) -> str:
    return "\n".join(f"  - {k}: {v[1] if isinstance(v, tuple) else v}" for k, v in d.items())


def _library(kind: str) -> str:
    from .audio import sound
    lib = sound.library()
    if kind == "music":
        return "\n".join(f"- {k}: {v}" for k, v in lib["moods"].items())
    return ", ".join(f"{x['id']} ({x['label']})" for x in lib[kind])


def _example(kind: str) -> str:
    if kind == "music":
        tid, mood, label, _, rec = T.TRACKS[4]
        ex = {"id": tid, "label": label, "theme": T.MOOD_THEME[mood], "mood": mood, "mood_label": T.MOODS[mood],
              **S.clean_music(rec)}
        return json.dumps(ex, ensure_ascii=False)
    picks = ("tin_nhan", "xe_chay_qua") if kind == "sfx" else ("quan_ca_phe",)
    out = []
    for sid, label, k, theme, tags, recs in T.SFX:
        if sid in picks:
            out.append(json.dumps({"id": sid, "label": label, "theme": theme, "tags": tags, **recs[0]},
                                  ensure_ascii=False))
    return "\n".join(out)


def build_prompt(kind: str, desc: str, theme: str = "", mood: str = "", feedback: str = "",
                 base: dict | None = None) -> str:
    b = [f"Bạn là nhà thiết kế âm thanh cho SửToon — app làm phim hoạt hình (lịch sử, đời thường hiện đại, học đường,",
         f"tình yêu, hài hước...). Hãy soạn CÔNG THỨC cho một {KINDS[kind]} MỚI. App sẽ tự tổng hợp âm thanh từ",
         "công thức bằng bộ tổng hợp có sẵn (không dùng mẫu thu âm). Chỉ trả về JSON đúng schema, không viết code.",
         "Mọi trường đều phải có; trường không dùng: 0, \"\" hoặc [].", "",
         f"YÊU CẦU: {desc.strip()}"]
    if theme in T.THEMES:
        b.append(f"Chủ đề: {T.THEMES[theme]}.")
    if feedback.strip():
        b.append(f"Góp ý của người dùng (ưu tiên làm theo): {feedback.strip()}")
    if base:
        b += ["Bản cũ người dùng muốn sửa theo góp ý (giữ tinh thần, thay đổi đúng chỗ được góp ý):",
              json.dumps(base, ensure_ascii=False)]
    b += ["", f"Kho đang có (đừng làm trùng): {_library(kind) if kind != 'music' else ''}"]
    if kind == "music":
        b += [_library(kind), ""]
        if mood:
            b.append(f"- mood: BẮT BUỘC dùng \"{mood}\".")
        else:
            b.append("- mood: chọn một tâm trạng có sẵn ở trên nếu hợp; nếu không có, đặt mã mới snake_case không dấu"
                     " và mood_label = tên tâm trạng tiếng Việt (vd \"phieu_luu\" / \"Phiêu lưu / khám phá\").")
        b += [
            "BẢN NHẠC NỀN lặp được, khoảng 45–70 giây, đặt dưới lời thoại (không quá dày, không quá to).",
            f"- bpm: 50–170. key: giọng chủ. meter: 4 (4/4) hoặc 3 (valse 3/4). swing: 0 (thẳng) – 0.4 (lắc, lofi/jazz).",
            "- scale (điệu thức):", _bullets(S.MODES),
            "- progression: vòng hợp âm theo BẬC 1–7 của điệu thức, mỗi số = 1 ô nhịp (vd pop [1,5,6,4],",
            "  buồn [6,4,1,5], jazz/lofi [2,5,1,6], cổ điển [1,4,5,1]). 4 hoặc 8 ô.",
            "- sections: 1–4 đoạn {bars 4–16, energy 0–1 (độ dày/mạnh), melody có giai điệu không,",
            "  progression riêng hoặc [] = dùng vòng chung}. Vd đoạn nhẹ energy 0.4 rồi đoạn lên 0.8.",
            "- Nhạc cụ (melody = giai điệu, chords = bè hợp âm, pad = nền ngân, counter = bè đối điểm xuyết):",
            _bullets(S.INSTRUMENTS), "- bass:", _bullets(S.BASSES),
            "- chord_style (cách chơi bè hợp âm):", _bullets(S.STYLES),
            "- drums (điệu trống):", _bullets(S.PATTERNS),
            "- melody_density 0.1–1 (thưa → dày). melody_octave 4–6. reverb 0–1 (độ vang).",
            "- motif: 0–8 bậc âm (0 = chủ âm, số âm = thấp hơn) làm câu nhạc chủ đề lặp lại; [] = tự sinh.",
            "- label: tên ngắn tiếng Việt kiểu \"Tâm trạng — nhạc cụ chính\". id: snake_case không dấu.",
            "Chọn nhạc cụ, điệu trống, nhịp và điệu thức thật hợp với yêu cầu (tình yêu: piano/dây/guitar rải, chậm;",
            "học đường vui: ukulele/chuông/huýt sáo, pop; hài hước: marimba/pizzicato, nhảy nhót; hồi hộp: dây,",
            "nhịp tim, điệu thứ; cổ trang Việt: đàn tranh/sáo, điệu bac/oan/nam).",
            "Ví dụ:", _example(kind)]
    else:
        amb = kind == "ambience"
        b += ["",
              ("TIẾNG NỀN lặp liền mạch 20–40 giây (dur), nhỏ và đều, không có tiếng nổi bật quá; các lớp kéo dài"
               " suốt (dur ≥ dur tổng) cộng vài tiếng điểm xuyết lặp ngẫu nhiên (repeat + every + jitter).")
              if amb else
              "HIỆU ỨNG ngắn 0.2–6 giây (dur), rõ ràng, dễ nhận ra ngay; ghép 1–10 lớp âm theo thời gian.",
              "Mỗi lớp (layers): type =", _bullets(S.LAYERS),
              "- at: giây bắt đầu; dur: độ dài lớp (0 = tới hết); freq / freq2: Hz (tone/sweep: freq2 = cao độ đích;",
              "  noise: freq2 = tốc độ dao động ×100, vd 10 → gió nhấp nhô); wave: sine/square/saw/triangle;",
              "- lo / hi: lọc dải Hz (0 = không lọc); attack / decay: giây (decay 0 = ngân giữ nguyên);",
              "- gain 0–1; repeat: số lần lặp lại lớp, every: giây giữa hai lần, jitter 0–1: lệch ngẫu nhiên;",
              "- density: số tiếng/giây cho chirp/crackle/drops; tremolo: Hz rung biên độ (chuông điện, ve, dế);",
              "- instrument: nhạc cụ cho note/chord (" + ", ".join(S.INSTRUMENTS) + ") hoặc tiếng trống cho drum ("
              + ", ".join(S.DRUM_NAMES) + ").",
              "- reverb 0–1: độ vang (phòng nhỏ 0.1–0.2, hội trường 0.4–0.6).",
              "- tags: 3–8 từ khoá tiếng Việt chữ thường (kịch bản hay dùng để chỉ âm này). label: tên ngắn tiếng Việt.",
              "Ví dụ:", _example(kind)]
    b.append(f"Mã ngẫu nhiên: {random.randrange(10**6)}.")
    return "\n".join(b)


# ------------------------------------------------------------------ dựng + lưu
def _trim(x: np.ndarray) -> np.ndarray:
    idx = np.nonzero(np.abs(x) > 0.002 * max(float(np.max(np.abs(x))), 1e-9))[0]
    return x if not len(idx) else x[max(0, idx[0] - 240): min(len(x), idx[-1] + 2400)]


def _rms_db(x: np.ndarray) -> float:
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


def _level(x: np.ndarray, db: float, peak: float = 0.95) -> np.ndarray:
    y = x * 10 ** ((db - _rms_db(x)) / 20)
    if np.max(np.abs(y)) > peak:
        y = np.tanh(y / peak * 1.2) * peak / np.tanh(1.2)
    return y


def _save_ogg(dst: Path, x: np.ndarray) -> float:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        w = audio_io.write_wav(Path(td) / "a.wav", np.asarray(x, dtype=np.float32))
        tmp = dst.with_name(dst.stem + ".part.ogg")
        audio_io.run_ffmpeg(["-i", str(w), "-c:a", "libvorbis", "-q:a", "4", str(tmp)])
        tmp.replace(dst)
    return round(len(x) / SR, 2)


def render(kind: str, rec: dict, seed: int) -> np.ndarray:
    if kind == "music":
        return H.fades(_level(S.render_music(rec, seed), -21.0), 0.01, 0.05)
    x = S.render_sfx(rec, kind, seed)
    if not np.any(np.abs(x) > 1e-6):
        raise RuntimeError("Công thức cho ra âm thanh rỗng. Hãy thử lại hoặc mô tả rõ hơn.")
    if kind == "ambience":
        return _level(x, -29.0)
    x = H.norm(H.fades(_trim(x), 0.002, 0.04), 0.89).astype(np.float64)
    if _rms_db(x) > -21.0:
        x = x * 10 ** ((-21.0 - _rms_db(x)) / 20)
    return x


def _dir(kind: str) -> Path:
    return MUSIC if kind == "music" else SFX


def _exists(kind: str, aid: str) -> bool:
    return (_dir(kind) / f"{aid}.json").exists()


def _aid(raw: str, label: str) -> str:
    base = slug(raw or label or "am_thanh").replace("-", "_")[:40].strip("_") or "am_thanh"
    return base if base.startswith("ai_") else "ai_" + base


def _words(v, n: int = 10) -> list[str]:
    return [str(x).strip().lower() for x in (v or []) if str(x).strip()][:n]


def create(kind: str, desc: str, theme: str = "", mood: str = "", feedback: str = "", base_id: str = "",
           eng: str | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError("Loại âm thanh không hợp lệ.")
    if not desc.strip():
        raise ValueError("Hãy mô tả âm thanh cần tạo.")
    eng = eng or AA.engine()
    base = None
    if base_id and re.fullmatch(r"ai_[a-z0-9_]+", base_id) and _exists(kind, base_id):
        base = (json.loads((_dir(kind) / f"{base_id}.json").read_text(encoding="utf-8")) or {}).get("recipe")
    r = AA._generate(build_prompt(kind, desc, theme, mood, feedback, base), schema(kind), eng)
    label = str(r.get("label") or desc).strip()[:80]
    th = r.get("theme") if r.get("theme") in T.THEMES else (theme if theme in T.THEMES else "hien_dai")
    aid = AA._unique(_aid(str(r.get("id") or ""), label), lambda a: _exists(kind, a))
    seed = random.randrange(1, 10**6)
    if kind == "music":
        rec = S.clean_music(r)
        m = mood or slug(str(r.get("mood") or "")).replace("-", "_")[:30] or "tu_tao"
        meta = {"label": label, "mood": m, "mood_label": str(r.get("mood_label") or "").strip()[:60] or label,
                "theme": th, "file": f"{aid}.ogg"}
    else:
        rec = S.clean_sfx(r, kind)
        if not rec["layers"]:
            raise RuntimeError(f"{AA.ENGINE_NAMES[eng]} trả về công thức trống. Hãy thử lại hoặc mô tả rõ hơn.")
        meta = {"label": label, "kind": kind, "theme": th, "tags": _words(r.get("tags")), "files": [f"{aid}.ogg"]}
    x = render(kind, rec, seed)
    dur = _save_ogg(_dir(kind) / f"{aid}.ogg", x)
    meta.update({"dur": dur, "source": "ai", "license": "Tự tạo", "engine": eng, "request": desc.strip()[:600],
                 "feedback": feedback.strip()[:400], "recipe": rec, "seed": seed, "created": int(time.time())})
    (_dir(kind) / f"{aid}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("%s tạo %s: %s", AA.ENGINE_NAMES[eng], kind, aid)
    return {"kind": kind, "id": aid, "label": label, "file": f"{aid}.ogg", "dur": dur,
            "url": f"/assets/{'music' if kind == 'music' else 'sfx'}/{aid}.ogg?v={int(time.time())}"}


def delete(kind: str, aid: str) -> None:
    if kind not in KINDS or not re.fullmatch(r"ai_[a-z0-9_]+", aid or ""):
        raise ValueError("Chỉ xoá được âm thanh do AI tạo (mã bắt đầu bằng ai_).")
    for ext in (".json", ".ogg"):
        (_dir(kind) / f"{aid}{ext}").unlink(missing_ok=True)


def apply_to_shot(project: str, sid: str, res: dict) -> str:
    """Gắn âm vừa tạo vào shot: hiệu ứng -> thêm vào shot.sfx; tiếng nền -> tiếng nền của shot;
    nhạc -> tâm trạng nhạc của shot từ shot này + bản nhạc cho tâm trạng đó trong cả dự án."""
    from . import project as P
    sb = P.load_sb(project)
    sh = next((s for s in sb.shots if s.id == sid), None) if sb else None
    if sh is None:
        return ""
    kind, aid = res["kind"], res["id"]
    if kind == "sfx":
        P.edit_shot(project, sid, {"sfx": [*(sh.sfx or []), aid][-8:]})
        return f"đã thêm vào shot {sid}"
    if kind == "ambience":
        P.edit_shot(project, sid, {"ambience": aid})
        return f"đã đặt làm tiếng nền shot {sid}"
    mood = json.loads((MUSIC / f"{aid}.json").read_text(encoding="utf-8")).get("mood")
    P.set_audio(project, {"music": {mood: aid}})
    P.edit_shot(project, sid, {"music_mood": mood})
    return f"đã đặt làm nhạc nền từ shot {sid}"


def start(kind: str, desc: str, theme: str = "", mood: str = "", feedback: str = "", base_id: str = "",
          project: str = "", sid: str = "") -> dict:
    """Tạo nền (dùng chung hàng việc với ai_assets: một việc AI một lúc; UI theo dõi /api/ai-assets/job).
    `project` + `sid`: tạo xong tự gắn vào shot đó."""
    if kind not in KINDS:
        raise ValueError("Loại âm thanh không hợp lệ.")
    if not desc.strip():
        raise ValueError("Hãy mô tả âm thanh cần tạo.")
    eng = AA.engine()
    AA.check_engine(eng)
    AA._begin({"type": "sound", "kind": kind, "desc": desc, "engine": eng, "project": project, "sid": sid,
               "message": f"{AA.ENGINE_NAMES[eng]} đang soạn công thức {KINDS[kind]}…"})

    def run() -> None:
        try:
            res = create(kind, desc, theme, mood, feedback, base_id, eng=eng)
            msg = f"Đã tạo {KINDS[kind]}: {res['label']}"
            if project and sid:
                extra = apply_to_shot(project, sid, res)
                if extra:
                    msg += " — " + extra
            AA._set(state="done", result=res, ended=time.time(), message=msg)
        except Exception as e:  # noqa: BLE001
            log.exception("AI tạo âm thanh lỗi")
            AA._set(state="error", message=str(e), ended=time.time())

    threading.Thread(target=run, daemon=True).start()
    return AA.job()
