"""Video mẫu -> "hồ sơ nhịp phim" cho ChatGPT (tab 🎬 Video mẫu).

Người dùng đưa vài video của kênh mẫu; app đo cách video được dựng (không lấy nội dung):
  - cắt cảnh: số cảnh, độ dài từng cảnh, chuyển cảnh (cắt thẳng / mờ qua đen / lóe trắng);
  - máy quay từng cảnh: đẩy vào / lùi ra / lia trái-phải / lia dọc / rung / đứng yên, kèm tốc độ;
  - màu từng cảnh: độ sáng, tương phản, vùng tối, độ rực, màu chủ đạo;
  - âm thanh: độ ồn, khoảng lặng của lời đọc, nhịp BPM (nếu có nhạc rõ), các đoạn cao trào, cắt cảnh có rơi vào chỗ ngắt lời;
  - tấm ảnh tổng hợp khung hình (theo thời gian, và mỗi cảnh một ảnh) để Claude xem và nhận xét.
Kết quả gộp lại thành hồ sơ nhịp; khi bật "Dùng khi chuyển thể", gpt_script đưa hồ sơ vào đề bài để GPT chia shot đúng
nhịp kênh mẫu (độ dài shot, tỉ lệ chuyển động máy quay, chuyển cảnh, khung hình).

Ý tưởng theo video-clone/analyze.py của reelmimic (MIT, github.com/edenfunf/reelmimic); viết lại chỉ bằng numpy + ffmpeg
(không cần OpenCV / librosa / PySceneDetect) để bản phát hành không nặng thêm.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

import numpy as np

from .paths import ROOT

log = logging.getLogger(__name__)

REFS = ROOT / "style_refs"
MAX_SECONDS = 40 * 60          # chỉ đo 40 phút đầu của video rất dài
MAX_FRAMES = 9000              # khung phân tích (160 px) giữ trong RAM
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".wmv", ".ts"}
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

CAM_VI = {"static": "đứng yên", "push_in": "đẩy vào", "pull_out": "lùi ra", "pan_left": "lia trái",
          "pan_right": "lia phải", "tilt": "lia dọc", "roll": "xoay", "shake": "rung"}
PACE_VI = {"still": "đứng yên", "slow": "chậm", "medium": "vừa", "fast": "nhanh"}
TRANS_VI = {"cut": "cắt thẳng", "fade_black": "mờ qua đen", "fade_white": "lóe / mờ qua trắng"}
BUCKETS = [(0, 1.5, "< 1,5 s"), (1.5, 3, "1,5–3 s"), (3, 5, "3–5 s"), (5, 8, "5–8 s"), (8, 1e9, "> 8 s")]

_lock = threading.RLock()
_running: dict[str, threading.Thread] = {}
_one = threading.Semaphore(1)          # đo lần lượt từng video (giải mã + đo nặng CPU)


# ================================================================== lưu trữ
def _safe(s: str) -> str:
    if not re.fullmatch(r"[a-z0-9]{6,32}", s or ""):
        raise ValueError("Mã không hợp lệ.")
    return s


def pdir(pid: str) -> Path:
    return REFS / _safe(pid)


def _pfile(pid: str) -> Path:
    return pdir(pid) / "profile.json"


def load(pid: str) -> dict:
    with _lock:
        try:
            return json.loads(_pfile(pid).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ValueError("Không tìm thấy hồ sơ video mẫu.") from e


def _save(p: dict) -> None:
    with _lock:
        f = _pfile(p["id"])
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
        for k in range(20):          # Windows: tệp đang được đọc (giao diện / phần mềm diệt virus) -> thử lại
            try:
                tmp.replace(f)
                return
            except PermissionError:
                if k == 19:
                    raise
                time.sleep(0.05 * (k + 1))


def _update_video(pid: str, vid: str, **kw) -> None:
    with _lock:
        p = load(pid)
        for v in p["videos"]:
            if v["id"] == vid:
                v.update(kw)
        _save(p)


def list_profiles() -> list[dict]:
    out = []
    if REFS.is_dir():
        for f in sorted(REFS.glob("*/profile.json")):
            try:
                with _lock:
                    out.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
    out.sort(key=lambda p: p.get("name", "").lower())
    return out


def create(name: str) -> dict:
    name = (name or "").strip()[:80] or "Kênh mẫu"
    p = {"id": uuid.uuid4().hex[:12], "name": name, "created": time.time(), "notes": "", "framing": None,
         "videos": [], "claude": {"state": ""}}
    _save(p)
    return p


def update(pid: str, name: str | None = None, notes: str | None = None) -> dict:
    with _lock:
        p = load(pid)
        if name is not None and name.strip():
            p["name"] = name.strip()[:80]
        if notes is not None:
            p["notes"] = notes.strip()[:4000]
        _save(p)
        return p


def delete(pid: str) -> None:
    d = pdir(pid)
    if d.is_dir() and d.parent == REFS:
        shutil.rmtree(d, ignore_errors=True)


def delete_video(pid: str, vid: str) -> None:
    _safe(vid)
    with _lock:
        p = load(pid)
        p["videos"] = [v for v in p["videos"] if v["id"] != vid]
        _save(p)
    d = pdir(pid) / vid
    if d.is_dir():
        shutil.rmtree(d, ignore_errors=True)


def file_path(pid: str, vid: str, fname: str) -> Path:
    if fname not in ("sheet_time.jpg", "sheet_shots.jpg"):
        raise ValueError("Tệp không hợp lệ.")
    return pdir(pid) / _safe(vid) / fname


# ================================================================== nhận video + chạy nền
def new_video(pid: str, filename: str) -> tuple[str, Path]:
    """Chỗ ghi tệp tải lên (server ghi dần từng khúc), trả (vid, đường dẫn)."""
    ext = Path(filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise ValueError("Chỉ nhận tệp video (mp4, mov, mkv, webm, avi…).")
    load(pid)
    vid = uuid.uuid4().hex[:10]
    d = pdir(pid) / vid
    d.mkdir(parents=True, exist_ok=True)
    with _lock:
        p = load(pid)
        p["videos"].append({"id": vid, "name": Path(filename).name[:120], "added": time.time(),
                            "state": "uploading", "message": "Đang chép video…", "progress": 0})
        _save(p)
    return vid, d / ("source" + ext)


def start(pid: str, vid: str, src: Path) -> None:
    _update_video(pid, vid, state="running", message="Đang đọc video…", progress=0)

    def run() -> None:
        try:
            if not _one.acquire(blocking=False):
                _update_video(pid, vid, message="Đang chờ video trước đo xong…")
                _one.acquire()
            try:
                rep = analyze(src, pdir(pid) / vid,
                              lambda msg, k: _progress(pid, vid, msg, k))
            finally:
                _one.release()
            _update_video(pid, vid, state="done", message="", progress=1, summary=rep["summary"])
        except Exception as e:  # noqa: BLE001
            log.exception("Phân tích video mẫu lỗi")
            _update_video(pid, vid, state="error", message=str(e)[:300])
        finally:
            try:
                src.unlink(missing_ok=True)      # chỉ giữ số đo + ảnh tổng hợp, không giữ video gốc
            except OSError:
                pass
            _running.pop(vid, None)

    t = threading.Thread(target=run, daemon=True)
    _running[vid] = t
    t.start()


def _progress(pid: str, vid: str, msg: str, k: float) -> None:
    try:
        _update_video(pid, vid, message=msg, progress=round(k, 3))
    except OSError:
        pass                         # ghi tiến độ hụt một lần không sao, đừng làm hỏng cả lần đo


def fail_upload(pid: str, vid: str, msg: str) -> None:
    _update_video(pid, vid, state="error", message=msg)


def recover() -> None:
    """Khởi động lại app giữa lúc đang phân tích -> đánh dấu lỗi (video gốc có thể đã mất)."""
    for p in list_profiles():
        changed = False
        for v in p.get("videos", []):
            if v.get("state") in ("running", "uploading") and v["id"] not in _running:
                v.update(state="error", message="App đã tắt giữa chừng — hãy thêm lại video này.")
                changed = True
        if (p.get("claude") or {}).get("state") == "running":
            p["claude"] = {"state": "error", "message": "App đã tắt giữa chừng — bấm lại."}
            changed = True
        if changed:
            _save(p)


# ================================================================== ffmpeg
def _ff():
    from .tools_bin import ffmpeg_exe, ffprobe_exe
    return ffmpeg_exe(), ffprobe_exe()


def probe(path: Path) -> dict:
    _, ffprobe = _ff()
    r = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=FLAGS)
    try:
        info = json.loads(r.stdout or "{}")
    except ValueError:
        info = {}
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"
          and not (s.get("disposition") or {}).get("attached_pic")]
    if not vs:
        raise RuntimeError("Không đọc được hình trong tệp này (tệp hỏng hoặc không phải video).")
    v = vs[0]
    dur = float((info.get("format") or {}).get("duration") or v.get("duration") or 0)
    if dur <= 0:
        raise RuntimeError("Không đọc được thời lượng video.")
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    rot = 0
    for sd in v.get("side_data_list") or []:
        rot = int(float(sd.get("rotation") or 0))
    if abs(rot) in (90, 270):
        w, h = h, w
    try:
        a, b = (v.get("avg_frame_rate") or "0/1").split("/")
        fps = float(a) / float(b) if float(b) else 0.0
    except ValueError:
        fps = 0.0
    return {"duration": dur, "width": w, "height": h, "fps": round(fps, 3),
            "audio": any(s.get("codec_type") == "audio" for s in info.get("streams", []))}


def _small_size(w: int, h: int, long: int) -> tuple[int, int]:
    if w >= h:
        return long, max(2, round(long * h / max(w, 1) / 2) * 2)
    return max(2, round(long * w / max(h, 1) / 2) * 2), long


# ================================================================== đo hình
def _hsv(rgb: np.ndarray) -> np.ndarray:
    """RGB uint8 (..,3) -> HSV theo thang OpenCV (H 0–180, S/V 0–255), float32 — giống ContentDetector của PySceneDetect."""
    x = rgb.astype(np.float32)
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    mx, mn = x.max(-1), x.min(-1)
    d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6) * 255, 0)
    dd = np.maximum(d, 1e-6)
    h = np.where(mx == r, (g - b) / dd % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 30
    h = np.where(d > 0, h, 0)
    return np.stack([h, s, mx], -1)


def _frame_stats(rgb: np.ndarray) -> tuple[float, float, float, float, float]:
    x = rgb.astype(np.float32)
    lum = (0.299 * x[..., 0] + 0.587 * x[..., 1] + 0.114 * x[..., 2]) / 255
    rg = x[..., 0] - x[..., 1]
    yb = 0.5 * (x[..., 0] + x[..., 1]) - x[..., 2]
    colorful = (np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)) / 255
    return float(lum.mean()), float(lum.std()), float((lum < 0.08).mean()), float((lum > 0.92).mean()), float(colorful)


BLOCK = 12
SEARCH = 7


def _motion(g0: np.ndarray, g1: np.ndarray) -> tuple[float, float, float, float, int] | None:
    """Chuyển động toàn khung giữa 2 ảnh xám nhỏ: so khớp khối (±SEARCH px, nội suy dưới điểm ảnh) rồi khớp mô hình
    tịnh tiến + co giãn + xoay bằng bình phương tối thiểu, loại ngoại lai (nhân vật cử động riêng).
    Trả (tx, ty, scale-1, góc xoay, số khối dùng được) — tx > 0: nội dung trôi sang phải."""
    H, W = g0.shape
    R, B = SEARCH, BLOCK
    nby, nbx = (H - 2 * R) // B, (W - 2 * R) // B
    if nby < 2 or nbx < 3:
        return None
    y0, x0 = R + ((H - 2 * R) - nby * B) // 2, R + ((W - 2 * R) - nbx * B) // 2
    ref = g0[y0:y0 + nby * B, x0:x0 + nbx * B]
    blocks = ref.reshape(nby, B, nbx, B)
    tex = blocks.std(axis=(1, 3))
    n = 2 * R + 1
    cost = np.empty((n, n, nby, nbx), np.float32)
    for iy, dy in enumerate(range(-R, R + 1)):
        for ix, dx in enumerate(range(-R, R + 1)):
            cur = g1[y0 + dy:y0 + dy + nby * B, x0 + dx:x0 + dx + nbx * B]
            cost[iy, ix] = np.abs(ref - cur).reshape(nby, B, nbx, B).mean(axis=(1, 3))
    flat = cost.reshape(n * n, nby, nbx)
    best = flat.argmin(0)
    bmin = flat.min(0)
    bmean = flat.mean(0)
    iy, ix = np.divmod(best, n)
    # nội suy parabol quanh cực tiểu (dưới điểm ảnh) — cần cho zoom chậm
    jy, jx = np.clip(iy, 1, n - 2), np.clip(ix, 1, n - 2)
    gy, gx = np.meshgrid(np.arange(nby), np.arange(nbx), indexing="ij")
    c0 = cost[jy, jx, gy, gx]
    cym, cyp = cost[jy - 1, jx, gy, gx], cost[jy + 1, jx, gy, gx]
    cxm, cxp = cost[jy, jx - 1, gy, gx], cost[jy, jx + 1, gy, gx]
    with np.errstate(divide="ignore", invalid="ignore"):
        sy = np.clip(np.nan_to_num(0.5 * (cym - cyp) / (cym - 2 * c0 + cyp)), -0.5, 0.5)
        sx = np.clip(np.nan_to_num(0.5 * (cxm - cxp) / (cxm - 2 * c0 + cxp)), -0.5, 0.5)
    v = (jy - R) + np.where(iy == jy, sy, 0)
    u = (jx - R) + np.where(ix == jx, sx, 0)
    edge = (iy == 0) | (iy == n - 1) | (ix == 0) | (ix == n - 1)
    ok = (tex > 6) & (bmin < 0.6 * bmean) & ~edge
    if ok.sum() < 6:
        return None
    cy = (y0 + (np.arange(nby) + 0.5) * B - H / 2)[:, None] * np.ones((1, nbx))
    cx = (x0 + (np.arange(nbx) + 0.5) * B - W / 2)[None, :] * np.ones((nby, 1))
    X, Y, U, V = cx[ok], cy[ok], u[ok], v[ok]
    keep = np.ones(len(X), bool)
    p = np.zeros(4)
    for _ in range(3):
        k = keep.sum()
        if k < 6:
            return None
        A = np.zeros((2 * k, 4))
        A[:k, 0] = 1
        A[:k, 2] = X[keep]
        A[:k, 3] = -Y[keep]
        A[k:, 1] = 1
        A[k:, 2] = Y[keep]
        A[k:, 3] = X[keep]
        rhs = np.concatenate([U[keep], V[keep]])
        p = np.linalg.lstsq(A, rhs, rcond=None)[0]
        res = np.hypot(U - (p[0] + p[2] * X - p[3] * Y), V - (p[1] + p[2] * Y + p[3] * X))
        keep = res <= max(0.6, 2.5 * float(np.median(res[keep])))
    return float(p[0]), float(p[1]), float(p[2]), float(p[3]), int(keep.sum())


def _shot_motion(grays: list[np.ndarray], a: int, b: int, fps: float) -> dict:
    """Máy quay của một cảnh (khung a..b-1): cộng dồn chuyển động các cặp cách ~0,2 s; rung = dao động khung liền khung."""
    W = grays[0].shape[1]
    a2, b2 = a + 1, b - 1                      # bỏ khung sát điểm cắt (có thể lẫn cảnh bên cạnh)
    span_f = b2 - a2
    if span_f < 2:
        return {"kind": "static", "pace": "still", "speed": 0.0, "pan_x": 0.0, "tilt_y": 0.0, "zoom": 0.0, "rotate": 0.0,
                "measured": False}
    stride = max(1, min(span_f - 1, round(fps * 0.2)))
    tx = ty = sc = rot = 0.0
    used = 0.0
    for i in range(a2, b2 - stride + 1, stride):
        m = _motion(grays[i], grays[i + stride])
        if m is None:
            continue
        tx += m[0]
        ty += m[1]
        sc += m[2]
        rot += m[3]
        used += stride / fps
    # rung: các cặp liền nhau, độ lệch quanh xu hướng
    jit = []
    step = max(1, (span_f - 1) // 24)
    for i in range(a2, b2 - 1, step):
        m = _motion(grays[i], grays[i + 1])
        if m is not None:
            jit.append((m[0], m[1]))
    shake = False
    jitter = 0.0
    if len(jit) >= 5:
        j = np.array(jit)
        dev = j - np.median(j, 0)
        jitter = float(np.sqrt((dev ** 2).sum(1).mean())) / W * fps       # phần bề ngang / giây
        flips = float(np.mean(np.sign(j[1:, 0]) * np.sign(j[:-1, 0]) < 0)) if len(j) > 2 else 0.0
        shake = jitter > 0.05 and flips > 0.3
    if used <= 0:
        return {"kind": "shake" if shake else "static", "pace": "medium" if shake else "still", "speed": 0.0,
                "pan_x": 0.0, "tilt_y": 0.0, "zoom": 0.0, "rotate": 0.0, "jitter": round(jitter, 3), "measured": False}
    mv = {"pan_x": round(tx / W / used, 4), "tilt_y": round(ty / W / used, 4), "zoom": round(sc / used, 4),
          "rotate": round(rot / used, 4)}
    kinds = []
    if abs(mv["zoom"]) > 0.008:
        kinds.append(("push_in" if mv["zoom"] > 0 else "pull_out", abs(mv["zoom"]) * 1.4))
    if abs(mv["pan_x"]) > 0.01:
        kinds.append(("pan_right" if mv["pan_x"] < 0 else "pan_left", abs(mv["pan_x"])))   # nội dung trôi trái = máy lia phải
    if abs(mv["tilt_y"]) > 0.012:
        kinds.append(("tilt", abs(mv["tilt_y"])))
    if abs(mv["rotate"]) > 0.02:
        kinds.append(("roll", abs(mv["rotate"]) * 0.5))
    if shake:
        kinds.append(("shake", 1.0))
    kinds.sort(key=lambda k: -k[1])
    speed = max(abs(mv["pan_x"]), abs(mv["tilt_y"]), abs(mv["zoom"]) * 1.4, abs(mv["rotate"]) * 0.5)
    mv.update(kind=kinds[0][0] if kinds else "static", also=[k for k, _ in kinds[1:]],
              speed=round(speed, 4), jitter=round(jitter, 3), measured=True,
              pace="still" if speed < 0.008 else "slow" if speed < 0.04 else "medium" if speed < 0.12 else "fast")
    return mv


def _kmeans(px: np.ndarray, k: int, iters: int = 12) -> list[tuple[str, float]]:
    """Màu chủ đạo: k-means đơn giản trên mẫu điểm ảnh -> [(#RRGGBB, tỉ lệ)] từ nhiều tới ít."""
    if len(px) == 0:
        return []
    px = px.astype(np.float32)
    k = min(k, len(px))
    lum = px @ np.array([0.299, 0.587, 0.114], np.float32)
    cen = px[np.argsort(lum)[np.linspace(0, len(px) - 1, k).astype(int)]].copy()
    for _ in range(iters):
        lab = ((px[:, None, :] - cen[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            sel = px[lab == j]
            if len(sel):
                cen[j] = sel.mean(0)
    lab = ((px[:, None, :] - cen[None]) ** 2).sum(-1).argmin(1)
    cnt = np.bincount(lab, minlength=k) / len(px)
    order = np.argsort(-cnt)
    return [("#%02X%02X%02X" % tuple(int(round(c)) for c in cen[j]), round(float(cnt[j]), 3)) for j in order if cnt[j] > 0]


def _cuts(score: np.ndarray, lum: np.ndarray, white: np.ndarray, fps: float) -> tuple[list[int], list[str], list[float]]:
    """Điểm cắt (chỉ số khung bắt đầu cảnh mới) + loại chuyển cảnh + thời điểm lóe trắng.

    score[i] = khác biệt HSV giữa khung i-1 và i. Cắt khi vượt ngưỡng cứng (27, như PySceneDetect) hoặc vượt ngưỡng
    tương đối so với các khung xung quanh. Đoạn tối hẳn ngắn (< 3 s) giữa 2 cảnh = mờ qua đen; lóe trắng 1–2 khung không
    tính là cắt."""
    n = len(score)
    min_len = max(1, round(0.4 * fps))
    flashes: list[float] = []
    flash_idx: set[int] = set()
    for i in range(1, n - 1):            # lóe trắng / sáng vụt rồi trở lại như cũ
        for w in (1, 2):
            if i + w < n and lum[i] - lum[i - 1] > 0.25 and lum[i] - lum[i + w] > 0.25 and abs(lum[i + w] - lum[i - 1]) < 0.12:
                flashes.append(round(i / fps, 2))
                flash_idx.update(range(i, i + w + 1))
                break
    cand = []
    for i in range(1, n):
        if i in flash_idx:
            continue
        lo, hi = max(1, i - 6), min(n, i + 7)
        neigh = np.concatenate([score[lo:i], score[i + 1:hi]])
        base = float(neigh.mean()) if len(neigh) else 0.0
        if score[i] >= 27 or (score[i] >= 12 and score[i] >= 3.0 * max(base, 1.0)):
            cand.append(i)
    cuts: list[int] = []
    for i in cand:
        if cuts and i - cuts[-1] < min_len:
            if score[i] > score[cuts[-1]]:
                cuts[-1] = i
            continue
        cuts.append(i)
    kinds = ["cut"] * len(cuts)
    # mờ qua đen / qua trắng: chuỗi khung gần như đen (trắng) — điểm cắt đặt giữa chuỗi
    for arr, kind in ((lum < 0.045, "fade_black"), (white > 0.85, "fade_white")):
        i = 0
        while i < n:
            if arr[i]:
                j = i
                while j < n and arr[j]:
                    j += 1
                if 0 < i and j < n and (j - i) / fps < 3.0 and (j - i) >= 2:
                    mid = (i + j) // 2
                    near = [k for k, c in enumerate(cuts) if i - 3 <= c <= j + 3]
                    for k in reversed(near):
                        del cuts[k]
                        del kinds[k]
                    pos = int(np.searchsorted(cuts, mid))
                    cuts.insert(pos, mid)
                    kinds.insert(pos, kind)
                i = j
            else:
                i += 1
    # cảnh vụn ở hai đầu (logo nháy, đuôi mờ đen) không tính là cảnh riêng
    while cuts and cuts[0] < min_len:
        cuts.pop(0)
        kinds.pop(0)
    while cuts and n - cuts[-1] < min_len:
        cuts.pop()
        kinds.pop()
    return cuts, kinds, flashes


# ================================================================== đo tiếng
def _audio(path: Path, dur: float) -> dict | None:
    ffmpeg, _ = _ff()
    sr = 11025
    r = subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-t", str(dur), "-vn", "-ac", "1", "-ar", str(sr),
                        "-f", "s16le", "-"], capture_output=True, creationflags=FLAGS)
    y = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    if len(y) < sr * 2:
        return None
    hop = sr // 20                        # 50 ms
    nwin = len(y) // hop
    rms = np.sqrt((y[:nwin * hop].reshape(nwin, hop) ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(rms)
    peak = float(np.percentile(db, 98))
    if peak < -60:
        return {"silent": True}
    loud = db > peak - 30
    quiet = ~loud
    # khoảng lặng ≥ 0,3 s (chỗ ngắt lời / ngắt nhạc)
    pauses = []
    i = 0
    while i < nwin:
        if quiet[i]:
            j = i
            while j < nwin and quiet[j]:
                j += 1
            if (j - i) * 0.05 >= 0.3:
                pauses.append((round(i * 0.05, 2), round(j * 0.05, 2)))
            i = j
        else:
            i += 1
    # nhịp BPM: tự tương quan của đường "đột biến phổ"
    n_fft, h2 = 1024, 256
    frames = (len(y) - n_fft) // h2
    bpm, conf = None, 0.0
    onset_env = None
    if frames > 200:
        idx = np.arange(n_fft)[None, :] + h2 * np.arange(frames)[:, None]
        win = np.hanning(n_fft).astype(np.float32)
        flux = np.zeros(frames, np.float32)
        prev = None
        for s in range(0, frames, 2048):          # theo khúc cho đỡ tốn RAM
            spec = np.log1p(np.abs(np.fft.rfft(y[idx[s:s + 2048]] * win, axis=1)) * 10)
            if prev is not None:
                spec_all = np.vstack([prev[None], spec])
            else:
                spec_all = np.vstack([spec[:1], spec])
            flux[s:s + len(spec)] = np.maximum(np.diff(spec_all, axis=0), 0).sum(1)
            prev = spec[-1]
        onset_env = flux
        env = flux - np.convolve(flux, np.ones(16) / 16, "same")
        env = np.maximum(env, 0)
        fr = sr / h2
        ac = np.correlate(env[: int(fr * 120)], env[: int(fr * 120)], "full")[len(env[: int(fr * 120)]) - 1:]
        lo, hi = int(fr * 60 / 180), int(fr * 60 / 60)
        if hi < len(ac):
            seg = ac[lo:hi]
            k = int(seg.argmax())
            conf = float(seg[k] / (np.median(seg) + 1e-9))
            bpm = round(60 * fr / (lo + k), 1)
            while bpm < 75:
                bpm *= 2
    # cao trào: cửa sổ 6 s ồn hơn hẳn 10 s trước
    pk = []
    if nwin > 400:
        w = 120
        cs = np.concatenate([[0], np.cumsum(rms)])
        avg = (cs[w:] - cs[:-w]) / w
        rise = np.zeros_like(avg)
        rise[200:] = 20 * np.log10((avg[200:] + 1e-9) / (avg[:-200] + 1e-9))
        for _ in range(3):
            k = int(rise.argmax())
            if rise[k] < 4:
                break
            pk.append({"t": round((k + w / 2) * 0.05, 1), "rise_db": round(float(rise[k]), 1)})
            rise[max(0, k - 300):k + 300] = 0
    music_like = bool(conf > 2.2 and (quiet.mean() < 0.15))
    return {"silent": False, "loud_db": round(float(np.median(db[loud])), 1),
            "quiet_ratio": round(float(quiet.mean()), 3), "pauses": pauses,
            "pauses_per_min": round(len(pauses) / (len(y) / sr / 60), 1),
            "bpm": bpm if conf > 1.6 else None, "bpm_conf": round(conf, 2), "music_like": music_like,
            "peaks": pk}


# ================================================================== ảnh tổng hợp
def _font(size: int):
    from PIL import ImageFont
    for f in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/tahomabd.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _sheet(items: list[tuple[Path, str]], out: Path, cols: int, tw: int) -> None:
    from PIL import Image, ImageDraw
    if not items:
        return
    with Image.open(items[0][0]) as im0:
        th = round(tw * im0.height / im0.width)
    rows = -(-len(items) // cols)
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 4, rows * th + (rows + 1) * 4), (20, 16, 14))
    dr = ImageDraw.Draw(sheet)
    font = _font(max(12, tw // 14))
    for k, (f, label) in enumerate(items):
        r, c = divmod(k, cols)
        x, y = 4 + c * (tw + 4), 4 + r * (th + 4)
        with Image.open(f) as im:
            sheet.paste(im.convert("RGB").resize((tw, th)), (x, y))
        bb = dr.textbbox((0, 0), label, font=font)
        dr.rectangle([x, y, x + bb[2] + 8, y + bb[3] + 6], fill=(0, 0, 0))
        dr.text((x + 4, y + 2), label, fill=(255, 215, 120), font=font)
    sheet.save(out, quality=86)


def _fmt_t(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


# ================================================================== phân tích một video
def analyze(src: Path, out: Path, progress=lambda msg, k: None) -> dict:
    ffmpeg, _ = _ff()
    info = probe(src)
    dur = min(info["duration"], MAX_SECONDS)
    fps = min(10.0, MAX_FRAMES / dur)
    w, h = _small_size(info["width"], info["height"], 160)
    tw, th = _small_size(info["width"], info["height"], 320)
    fps2 = min(2.0, max(0.25, 2400 / dur))
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="sutoon-ref-"))
    try:
        progress("Đang đọc hình…", 0.02)
        # 1 lượt giải mã: khung nhỏ 160 px qua ống (đo) + khung 320 px ghi ra đĩa (ảnh tổng hợp)
        cmd = [ffmpeg, "-v", "error", "-nostdin", "-t", f"{dur:.3f}", "-i", str(src), "-filter_complex",
               f"[0:v]split=2[a][b];[a]fps={fps:.5f},scale={w}:{h}:flags=area,format=rgb24[o1];"
               f"[b]fps={fps2:.5f},scale={tw}:{th}:flags=area[o2]",
               "-map", "[o1]", "-f", "rawvideo", "-",
               "-map", "[o2]", "-q:v", "4", str(tmp / "f_%05d.jpg")]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=FLAGS)
        fsz = w * h * 3
        expected = max(1, int(dur * fps))
        grays: list[np.ndarray] = []
        hsv_prev = None
        score, lum, ctr, dark, white, col = [], [], [], [], [], []
        samples = []
        rng = np.random.default_rng(7)
        sidx = rng.choice(w * h, size=min(48, w * h), replace=False)
        while True:
            buf = proc.stdout.read(fsz)
            if len(buf) < fsz:
                break
            rgb = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            hsv = _hsv(rgb)
            score.append(0.0 if hsv_prev is None else float(np.abs(hsv - hsv_prev).mean()))
            hsv_prev = hsv
            m, s, dk, wh, cf = _frame_stats(rgb)
            lum.append(m)
            ctr.append(s)
            dark.append(dk)
            white.append(wh)
            col.append(cf)
            samples.append(rgb.reshape(-1, 3)[sidx])
            grays.append((rgb.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)))
            if len(grays) % 200 == 0:
                progress(f"Đang đọc hình… {_fmt_t(len(grays) / fps)} / {_fmt_t(dur)}", 0.02 + 0.45 * len(grays) / expected)
        err = proc.stderr.read().decode("utf-8", "replace")
        proc.wait()
        n = len(grays)
        if n < 4:
            raise RuntimeError("Không giải mã được video (" + (err.strip().splitlines() or ["?"])[-1][:160] + ").")
        score_a, lum_a, white_a = np.array(score), np.array(lum), np.array(white)
        cuts, tkinds, flashes = _cuts(score_a, lum_a, white_a, fps)
        bounds = [0, *cuts, n]
        progress("Đang đo chuyển động máy quay…", 0.5)
        shots = []
        for k in range(len(bounds) - 1):
            a, b = bounds[k], bounds[k + 1]
            if b - a < 1:
                continue
            cam = _shot_motion(grays, a, b, fps)
            sl = slice(a, b)
            pal = _kmeans(np.concatenate(samples[sl]), 4)
            shots.append({"n": len(shots) + 1, "start": round(a / fps, 2), "end": round(b / fps, 2),
                          "len": round((b - a) / fps, 2), "in": tkinds[k - 1] if k > 0 else "start", "camera": cam,
                          "look": {"brightness": round(float(lum_a[sl].mean()), 3),
                                   "contrast": round(float(np.mean(ctr[sl])), 3),
                                   "dark_ratio": round(float(np.mean(dark[sl])), 3),
                                   "colourfulness": round(float(np.mean(col[sl])), 3),
                                   "dominant": [c for c, _ in pal]}})
            if k % 10 == 0:
                progress(f"Đang đo chuyển động máy quay… cảnh {k + 1}/{len(bounds) - 1}", 0.5 + 0.3 * k / len(bounds))
        if shots and shots[-1]["end"] < dur - 0.1:
            shots[-1]["end"] = round(dur, 2)
            shots[-1]["len"] = round(shots[-1]["end"] - shots[-1]["start"], 2)
        palette = _kmeans(np.concatenate(samples)[:: max(1, n * 48 // 20000)], 6)
        del grays, samples
        progress("Đang nghe tiếng…", 0.82)
        aud = _audio(src, dur) if info["audio"] else None
        if aud and not aud.get("silent") and cuts:
            ps = aud["pauses"]
            on = 0
            for s in shots[1:]:
                t = s["start"]
                if any(a - 0.25 <= t <= b + 0.25 for a, b in ps):
                    on += 1
            aud["cuts_on_pause"] = round(on / max(1, len(shots) - 1), 3)
        progress("Đang ghép ảnh tổng hợp…", 0.92)
        frames = sorted(tmp.glob("f_*.jpg"))
        if frames:
            at = lambda t: frames[min(len(frames) - 1, max(0, int(t * fps2)))]  # noqa: E731
            k = min(48, len(frames))
            times = [dur * (i + 0.5) / k for i in range(k)]
            _sheet([(at(t), _fmt_t(t)) for t in times], out / "sheet_time.jpg", 8, 240)
            pick = shots if len(shots) <= 60 else [shots[round(i * (len(shots) - 1) / 59)] for i in range(60)]
            _sheet([(at((s["start"] + s["end"]) / 2), f"#{s['n']} {s['len']:.1f}s {CAM_VI.get(s['camera']['kind'], '')}")
                    for s in pick], out / "sheet_shots.jpg", 6, 320)
        rep = {"source": {**info, "analyzed_seconds": round(dur, 2), "analysis_fps": round(fps, 3)},
               "shots": shots, "flashes": flashes, "palette": palette, "audio": aud}
        rep["summary"] = summarize([rep])
        (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        progress("Xong", 1.0)
        return rep
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ================================================================== gộp nhiều video -> hồ sơ
def _reports(p: dict) -> list[dict]:
    out = []
    for v in p.get("videos", []):
        if v.get("state") != "done":
            continue
        try:
            out.append(json.loads((pdir(p["id"]) / v["id"] / "report.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def summarize(reps: list[dict]) -> dict | None:
    shots = [s for r in reps for s in r.get("shots", [])]
    if not shots:
        return None
    total = sum(r["source"]["analyzed_seconds"] for r in reps)
    lens = np.array([s["len"] for s in shots])
    body = lens[1:-1] if len(lens) > 4 else lens        # bỏ cảnh mở / kết (thường là logo, màn đen)
    buckets = [{"label": lab, "share": round(float(((lens >= lo) & (lens < hi)).mean()), 3)} for lo, hi, lab in BUCKETS]
    cam_n: dict[str, float] = {}
    cam_t: dict[str, float] = {}
    pace_n: dict[str, float] = {}
    for s in shots:
        k = s["camera"]["kind"]
        cam_n[k] = cam_n.get(k, 0) + 1
        cam_t[k] = cam_t.get(k, 0) + s["len"]
        pace_n[s["camera"]["pace"]] = pace_n.get(s["camera"]["pace"], 0) + 1
    moving = [s for s in shots if s["camera"]["kind"] != "static"]
    tr: dict[str, int] = {}
    for s in shots[1:] if len(shots) > 1 else []:
        tr[s["in"]] = tr.get(s["in"], 0) + 1
    look = {k: round(float(np.mean([s["look"][k] for s in shots])), 3)
            for k in ("brightness", "contrast", "dark_ratio", "colourfulness")}
    pal: dict[str, float] = {}
    for r in reps:
        for c, share in r.get("palette") or []:
            pal[c] = pal.get(c, 0) + share * r["source"]["analyzed_seconds"] / total
    auds = [r["audio"] for r in reps if r.get("audio") and not r["audio"].get("silent")]
    aud = None
    if auds:
        aud = {"quiet_ratio": round(float(np.mean([a["quiet_ratio"] for a in auds])), 3),
               "pauses_per_min": round(float(np.mean([a["pauses_per_min"] for a in auds])), 1),
               "loud_db": round(float(np.mean([a["loud_db"] for a in auds])), 1),
               "bpm": [a["bpm"] for a in auds if a.get("bpm")],
               "music_like": sum(1 for a in auds if a.get("music_like")) > len(auds) / 2}
        cop = [a["cuts_on_pause"] for a in auds if a.get("cuts_on_pause") is not None]
        if cop:
            aud["cuts_on_pause"] = round(float(np.mean(cop)), 3)
    n = len(shots)
    return {
        "videos": len(reps), "seconds": round(total, 1), "shots": n,
        "shots_per_min": round(n / (total / 60), 1),
        "avg_len": round(float(body.mean()), 2), "median_len": round(float(np.median(body)), 2),
        "p10_len": round(float(np.percentile(lens, 10)), 2), "p90_len": round(float(np.percentile(lens, 90)), 2),
        "buckets": buckets,
        "camera": sorted([{"kind": k, "share": round(v / n, 3), "time_share": round(cam_t[k] / total, 3)}
                          for k, v in cam_n.items()], key=lambda x: -x["share"]),
        "moving_share": round(len(moving) / n, 3),
        "pace": {k: round(v / n, 3) for k, v in pace_n.items()},
        "avg_speed": round(float(np.mean([s["camera"]["speed"] for s in moving])), 4) if moving else 0.0,
        "transitions": {k: v for k, v in sorted(tr.items(), key=lambda x: -x[1])},
        "flashes_per_min": round(sum(len(r.get("flashes") or []) for r in reps) / (total / 60), 2),
        "look": look,
        "palette": [c for c, _ in sorted(pal.items(), key=lambda x: -x[1])[:6]],
        "audio": aud,
    }


def profile_view(pid: str) -> dict:
    p = load(pid)
    reps = _reports(p)
    summ = summarize(reps)
    shots = {}
    for v, r in zip([v for v in p["videos"] if v.get("state") == "done"], reps):
        shots[v["id"]] = {"shots": r.get("shots", []), "audio": r.get("audio"), "source": r.get("source")}
    from . import settings
    return {**p, "summary": summ, "details": shots, "active": settings.gpt().get("pace_ref") == pid,
            "prompt": prompt_text(p, summ) if summ else "", "min_duration": min_duration(summ),
            "words": words_for(summ["avg_len"]) if summ else 0}


# ================================================================== -> ChatGPT
WORDS_PER_SEC = 1 / 0.32       # render/timing.estimate_line_duration: 0,32 s mỗi từ (+ ~1 s đầu/cuối shot)


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def words_for(seconds: float) -> int:
    return max(3, round((seconds - 1.0) * WORDS_PER_SEC))


def min_duration(summ: dict | None) -> float:
    """Độ dài shot không lời: theo cảnh ngắn của kênh mẫu (mặc định app 2,5 s)."""
    if not summ:
        return 2.5
    return round(min(4.0, max(1.2, summ["median_len"] * 0.8)), 1)


def _cam_mix(summ: dict) -> str:
    """Tỉ lệ máy quay của kênh mẫu, quy về mã camera của app."""
    mix: dict[str, float] = {}
    slow = summ.get("avg_speed", 0) < 0.03
    for c in summ["camera"]:
        k = c["kind"]
        code = {"static": "static", "push_in": "push_in_slow" if slow else "zoom_in", "pull_out": "zoom_out",
                "pan_left": "pan_left", "pan_right": "pan_right", "shake": "shake",
                "tilt": "push_in_slow", "roll": "push_in_slow"}.get(k, "static")
        mix[code] = mix.get(code, 0) + c["share"]
    return ", ".join(f'"{k}" ~{_pct(v)}' for k, v in sorted(mix.items(), key=lambda x: -x[1]) if v >= 0.02)


def prompt_text(p: dict, summ: dict | None = None) -> str:
    summ = summ if summ is not None else summarize(_reports(p))
    if not summ:
        return ""
    lo, hi = summ["p10_len"], summ["p90_len"]
    w_avg, w_hi = words_for(summ["avg_len"]), words_for(max(summ["avg_len"] + 1, hi))
    L = [f'NHỊP PHIM THEO KÊNH MẪU "{p.get("name", "")}" (đo từ {summ["videos"]} video, {round(summ["seconds"] / 60, 1)} phút'
         f' — ƯU TIÊN hơn quy tắc 4 về độ dài shot; nội dung vẫn theo kịch bản):',
         f'- Cảnh trung bình {summ["avg_len"]:.1f} giây (trung vị {summ["median_len"]:.1f} s; phần lớn từ {lo:.1f} đến '
         f'{hi:.1f} s), khoảng {summ["shots_per_min"]:.0f} cảnh mỗi phút. Phân bố: '
         + ", ".join(f'{b["label"]} {_pct(b["share"])}' for b in summ["buckets"] if b["share"] >= 0.02) + ".",
         f'- Vì vậy mỗi shot có lời chỉ nên dài khoảng {w_avg} từ (tối đa ~{w_hi} từ); câu dài hơn thì TÁCH thành nhiều shot '
         f'liên tiếp, đổi khung hình hoặc góc nhìn giữa các shot.']
    if summ["median_len"] < 2.5:
        L.append("- Nhịp nhanh: xen nhiều shot không lời ngắn (phản ứng, cận đồ vật, cảnh hành động) giữa các câu.")
    elif summ["median_len"] > 5:
        L.append("- Nhịp chậm: shot dài, ít cắt; một câu dẫn dài có thể nằm trọn một shot.")
    L.append(f'- Máy quay: {_pct(summ["moving_share"])} số cảnh có chuyển động máy. Phân bổ trường "camera" gần đúng: '
             + _cam_mix(summ) + ".")
    tr = summ.get("transitions") or {}
    tot = sum(tr.values()) or 1
    fades = tr.get("fade_black", 0) / tot
    tr_line = f'- Chuyển cảnh: cắt thẳng {_pct(tr.get("cut", 0) / tot)}'
    if fades >= 0.01:
        tr_line += f', mờ qua đen {_pct(fades)} (dùng "transition": "fade")'
    if tr.get("fade_white"):
        tr_line += f', qua trắng {_pct(tr["fade_white"] / tot)} ("white")'
    if summ.get("flashes_per_min", 0) >= 0.3:
        tr_line += f'; lóe sáng ~{summ["flashes_per_min"]:.1f} lần/phút (effects "flash" ở khoảnh khắc mạnh)'
    L.append(tr_line + ".")
    fr = p.get("framing")
    if fr:
        L.append(f'- Khung hình (Claude ước lượng từ ảnh): toàn "wide" ~{fr.get("wide", 0)}%, trung "medium" ~'
                 f'{fr.get("medium", 0)}%, cận "close" ~{fr.get("close", 0)}%.')
    a = summ.get("audio")
    if a and a.get("cuts_on_pause") is not None and a["cuts_on_pause"] >= 0.5:
        L.append(f'- {_pct(a["cuts_on_pause"])} điểm cắt rơi đúng chỗ ngắt lời: cắt shot theo câu / vế câu của lời đọc.')
    notes = (p.get("notes") or "").strip()
    if notes:
        L.append("- Ghi chú phong cách:\n" + "\n".join("  " + x for x in notes.splitlines() if x.strip()))
    return "\n".join(L)


def active() -> dict | None:
    """Hồ sơ đang bật cho chuyển thể (settings.gpt.pace_ref) -> {"text", "min_duration"} hoặc None."""
    from . import settings
    pid = settings.gpt().get("pace_ref") or ""
    if not pid:
        return None
    try:
        p = load(pid)
    except ValueError:
        return None
    summ = summarize(_reports(p))
    if not summ:
        return None
    return {"id": pid, "name": p.get("name", ""), "text": prompt_text(p, summ), "min_duration": min_duration(summ)}


# ================================================================== Claude xem ảnh tổng hợp
NOTE_SCHEMA = {"type": "object", "properties": {
    "notes": {"type": "string"},
    "framing": {"type": "object", "properties": {"wide": {"type": "integer"}, "medium": {"type": "integer"},
                                                 "close": {"type": "integer"}}}}}


def start_claude(pid: str) -> None:
    p = load(pid)
    files = []
    for v in p["videos"]:
        if v.get("state") == "done":
            for f in ("sheet_shots.jpg", "sheet_time.jpg"):
                fp = pdir(pid) / v["id"] / f
                if fp.is_file():
                    files.append((f"{v['id']}_{f}", fp))
    if not files:
        raise ValueError("Chưa có video mẫu nào phân tích xong.")
    if (p.get("claude") or {}).get("state") == "running":
        raise ValueError("Claude đang xem video mẫu.")
    summ = summarize(_reports(p))
    with _lock:
        p = load(pid)
        p["claude"] = {"state": "running", "message": "Claude đang xem ảnh tổng hợp…", "started": time.time()}
        _save(p)

    def run() -> None:
        from . import claude_code, settings
        try:
            names = "\n".join(f"- {n}" for n, _ in files[:12])
            prompt = f"""Bạn là đạo diễn hoạt hình xem video MẪU của một kênh YouTube để học CÁCH DỰNG (không chép nội dung).
Thư mục hiện tại có các ảnh tổng hợp khung hình (dùng công cụ Read để XEM từng ảnh):
{names}
- *_sheet_shots.jpg: mỗi ô là khung giữa của một cảnh, nhãn "#số độ_dài camera".
- *_sheet_time.jpg: các khung rải đều theo thời gian, nhãn phút:giây.
Số đo máy đã tính (JSON): {json.dumps(summ, ensure_ascii=False)}

App của chúng tôi làm phim hoạt hình lịch sử 2D nhân vật chibi; nó chỉ chỉnh được: độ dài shot, khung hình
wide/medium/close, chuyển động máy quay (static, push_in_slow, zoom_in, zoom_out, pan_left, pan_right, shake), chuyển cảnh
(cut, fade, blur, white), hiệu ứng (flash, glow, fog, rain, fade_black), số nhân vật mỗi shot, tỉ lệ shot có lời / không lời,
lời dẫn vs lời thoại, thẻ chương, nhạc nền theo tâm trạng.
Trả về:
- "notes": 6–10 gạch đầu dòng tiếng Việt, mỗi dòng ngắn, là chỉ dẫn LÀM ĐƯỢC cho người chia shot, rút ra từ những gì bạn
  THẤY: khung hình hay dùng, bao nhiêu nhân vật trong khung, cách minh hoạ lời kể (cảnh rộng, cận mặt, bản đồ, chữ to…),
  có chữ / phụ đề trên hình không, thẻ chương, nhịp mở đầu, cách nhấn cao trào, màu sắc - ánh sáng. Không mô tả nội dung
  hay nhân vật cụ thể của video mẫu, không nêu tên kênh.
- "framing": % ước lượng số cảnh toàn (wide) / trung (medium) / cận (close), tổng 100."""
            a = settings.ai()
            raw = claude_code.generate(prompt, NOTE_SCHEMA, a.get("claude_model", ""), timeout=900,
                                       effort=a.get("claude_effort", ""), read_files=files[:12],
                                       system="Bạn là đạo diễn phim hoạt hình 2D. Chỉ trả lời bằng JSON đúng schema.")
            data = json.loads(raw)
            notes = str(data.get("notes") or "").strip()
            fr = data.get("framing") or {}
            tot = sum(max(0, int(fr.get(k) or 0)) for k in ("wide", "medium", "close"))
            with _lock:
                p2 = load(pid)
                p2["notes"] = notes[:4000]
                if tot > 0:
                    p2["framing"] = {k: round(100 * max(0, int(fr.get(k) or 0)) / tot) for k in ("wide", "medium", "close")}
                p2["claude"] = {"state": "done", "message": "Claude đã nhận xét — sửa thêm ở ô Ghi chú nếu muốn.",
                                "ended": time.time()}
                _save(p2)
        except Exception as e:  # noqa: BLE001
            log.exception("Claude nhận xét video mẫu lỗi")
            with _lock:
                p2 = load(pid)
                p2["claude"] = {"state": "error", "message": str(e)[:300]}
                _save(p2)

    threading.Thread(target=run, daemon=True).start()
