"""Tiến trình dựng (chạy riêng, server gọi bằng subprocess): dựng các shot cần dựng / chỉ định, xuất phim.

    python -X utf8 -m sutoon.render_job <dự án> [--shots s001 s002] [--force] [--export]

Ghi tiến độ vào projects/<p>/job.json: {state: running|done|error, done, total, current, message, started, ended}.
Mỗi shot: shots/<id>.mp4 + <id>.png (khung giữa) + <id>.json {hash, duration, audio:[{file,start}]}.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import project as P
from .config import get
from .schema import Shot, Storyboard

log = logging.getLogger("sutoon.job")


class Job:
    def __init__(self, name: str) -> None:
        self.f = P.pdir(name) / "job.json"
        self.data = {"state": "running", "done": 0, "total": 0, "current": "", "message": "", "started": time.time(),
                     "pid": None}
        import os
        self.data["pid"] = os.getpid()
        self.save()

    def save(self) -> None:
        P._write_json(self.f, self.data)

    def set(self, **kw) -> None:
        self.data.update(kw)
        self.save()


# ------------------------------------------------------------------ lồng tiếng
def voice_shot(name: str, sb: Storyboard, sh: Shot, job: "Job | None" = None,
               fresh: bool = False) -> tuple[Shot, list[tuple[Path, float]]]:
    """Tạo giọng từng câu (cache), gắn start/duration (+ viseme nhép miệng) -> shot dài đúng theo tiếng."""
    from . import settings
    st = settings.tts()
    if not st.get("enabled") or not sh.lines:
        return sh, []
    from .audio import audio_io, cast, lipsync, tts
    sh = sh.model_copy(deep=True)
    cur, clips = 0.35, []
    for i, ln in enumerate(sh.lines):
        if job:
            job.set(message=f"Lồng tiếng {sh.id} ({i + 1}/{len(sh.lines)})")
        voice, gender = cast.voice_for(sb, ln.speaker, st)
        wav = tts.synth(ln.text, voice, str(st.get("rate", "+0%")), gender, fresh=fresh)
        dur = max(0.4, audio_io.wav_duration(wav))
        ln.start, ln.duration = cur, dur
        if st.get("lipsync", True) and ln.speaker != "narrator":
            try:
                ln.visemes = lipsync.visemes_for(wav, ln.text)
            except Exception:  # noqa: BLE001 — nhép miệng lỗi thì dùng khẩu hình giả
                log.warning("Không tạo được nhép miệng cho %s", sh.id, exc_info=True)
        clips.append((wav, cur))
        cur += dur + 0.25
    return sh, clips


def _mix(clips: list[tuple[Path, float]], length: float):
    """Đặt các câu vào đúng thời điểm trên một dải âm thanh dài `length` giây (float32 mono 48 kHz)."""
    import numpy as np
    from .audio import audio_io
    sr = audio_io.SR
    out = np.zeros(max(1, int(round(length * sr))), dtype=np.float32)
    for wav, start in clips:
        data, _ = audio_io.read_wav(wav)
        data = data[:, 0]
        a = int(round(start * sr))
        if a >= len(out):
            continue
        n = min(len(data), len(out) - a)
        out[a:a + n] += data[:n] * 0.95
    return out


def _limit(x, ceiling: float = 0.97):
    """Giới hạn đỉnh mềm (lời + hiệu ứng cộng lại có thể vượt 1.0)."""
    import numpy as np
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    if m <= ceiling:
        return x
    return (np.tanh(x / ceiling) * ceiling).astype(np.float32)


def _mux(video: Path, wav: Path) -> None:
    from .audio import audio_io
    tmp = video.with_suffix(".mux.mp4")
    audio_io.run_ffmpeg(["-i", str(video), "-i", str(wav), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                         "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(tmp)])
    tmp.replace(video)


# ------------------------------------------------------------------ dựng
def render_shots(name: str, ids: list[str] | None, force: bool, job: Job, revoice: bool = False) -> None:
    from .render import render_shot
    from .render.timing import shot_duration
    sb = P.load_sb(name)
    if sb is None:
        raise ValueError("Chưa tách kịch bản")
    pr = P._render_params()
    todo = [s for s in sb.shots if (ids and s.id in ids) or (not ids and (force or P.shot_state(name, sb, s.id) != "ok"))]
    job.set(total=len(todo), done=0)
    sd = P.pdir(name) / "shots"
    sd.mkdir(exist_ok=True)
    for k, sh in enumerate(todo):
        job.set(current=sh.id, message=f"Đang dựng {sh.id} ({k + 1}/{len(todo)})")
        voiced, clips = voice_shot(name, sb, sh, job, fresh=revoice)
        job.set(message=f"Đang dựng {sh.id} ({k + 1}/{len(todo)})")
        dur = shot_duration(voiced)
        n = max(1, round(dur * pr["fps"]))
        out = sd / f"{sh.id}.mp4"
        render_shot(voiced, sb, P.pdir(name), out, width=pr["w"], height=pr["h"], fps=pr["fps"], n_frames=n,
                    stills={n // 2: sd / f"{sh.id}.png"}, watermark=pr["wm"] or None)
        audio = None
        wav = sd / f"{sh.id}.wav"
        length = n / pr["fps"]
        track = _mix(clips, length) if clips else None
        try:   # hiệu ứng + tiếng nền (lỗi âm thanh không làm hỏng cả shot)
            from .audio import sound
            bed = sound.shot_bed(sb, voiced, length)
            if bed.any():
                track = bed[:len(track)] + track[:len(bed)] if track is not None else bed
        except Exception:  # noqa: BLE001
            log.warning("Không trộn được hiệu ứng âm thanh cho %s", sh.id, exc_info=True)
        if track is not None and track.any():
            from .audio import audio_io
            audio_io.write_wav(wav, _limit(track))
            _mux(out, wav)
            audio = wav.name
        else:
            wav.unlink(missing_ok=True)
        voice = [[ln.start, ln.start + ln.duration] for ln in voiced.lines if ln.start is not None and ln.duration]
        P._write_json(sd / f"{sh.id}.json", {"hash": P.shot_hash(sb, sh.id), "duration": length, "audio": audio,
                                             "voice": voice, "rendered": time.strftime("%H:%M:%S")})
        job.set(done=k + 1)


def export(name: str, job: Job) -> Path:
    import numpy as np
    from .audio import audio_io
    from .render.encode import concat_videos
    sb = P.load_sb(name)
    d = P.pdir(name)
    parts, pieces, durs, voice, total = [], [], [], [], 0.0
    for sh in sb.shots:
        meta = P._read(d / "shots" / f"{sh.id}.json")
        parts.append(d / "shots" / f"{sh.id}.mp4")
        dur = float(meta.get("duration") or 0)
        n = int(round(dur * audio_io.SR))
        a = meta.get("audio")
        if isinstance(a, str) and (d / "shots" / a).is_file():
            data = audio_io.read_wav(d / "shots" / a)[0][:, 0][:n]
            data = np.pad(data, (0, n - len(data)))
        else:
            data = np.zeros(n, dtype=np.float32)
        pieces.append(data)
        durs.append(dur)
        voice += [(total + float(a), total + float(b)) for a, b in meta.get("voice") or []]
        total += dur
    job.set(message="Đang ghép phim…", current="final")
    soundtrack = None
    mix = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    try:   # nhạc nền theo tâm trạng (chung cả dự án), tự hạ nhỏ khi có lời
        from .audio import sound
        music = sound.music_bed(sb, [len(p) / audio_io.SR for p in pieces], voice)
        if music is not None:
            mix = mix + np.pad(music, (0, max(0, len(mix) - len(music))))[:len(mix)]
    except Exception:  # noqa: BLE001
        log.warning("Không trộn được nhạc nền", exc_info=True)
    if mix.any():
        soundtrack = audio_io.write_wav(d / "soundtrack.wav", _limit(mix))
    out = concat_videos(parts, d / "final.mp4", soundtrack)
    if soundtrack:
        soundtrack.unlink(missing_ok=True)
    out_dir = str(get("output.video_dir", "") or "")
    if out_dir:
        import shutil
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy2(out, Path(out_dir) / f"{name}.mp4")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--shots", nargs="*")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--revoice", action="store_true")   # đọc lại giọng các shot chỉ định (bỏ cache)
    a = ap.parse_args()
    from .paths import LOGS
    LOGS.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "render.log", encoding="utf-8"), logging.StreamHandler()])
    from .gen import hist_chars
    hist_chars.register()
    job = Job(a.project)
    try:
        render_shots(a.project, a.shots, a.force, job, revoice=a.revoice)
        if a.export:
            export(a.project, job)
        job.set(state="done", message="Xong" if not a.export else "Đã xuất phim", current="", ended=time.time())
    except Exception as e:  # noqa: BLE001
        log.error("Lỗi dựng: %s", traceback.format_exc())
        job.set(state="error", message=str(e), ended=time.time())
        sys.exit(1)


if __name__ == "__main__":
    main()
