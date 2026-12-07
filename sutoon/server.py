"""Backend cục bộ của app desktop SửToon (FastAPI) — SuToon-Desktop-Portable.exe chạy ẩn và hiển thị trong cửa sổ.

Việc dựng chạy ở tiến trình riêng (tools/render_job.py) — mỗi dự án tối đa 1 tiến trình; UI hỏi tiến độ qua job.json.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from fastapi import Body, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import asset_library as lib
from . import project as P
from .gen import hist_actions
from .paths import ASSETS, LOGS, PROJECTS, ROOT
from .schema import SHOT_EFFECTS

WEB = Path(__file__).with_name("web")
app = FastAPI(title="SửToon")
_procs: dict[str, subprocess.Popen] = {}

ASSETS.mkdir(parents=True, exist_ok=True)
PROJECTS.mkdir(parents=True, exist_ok=True)
app.mount("/assets", StaticFiles(directory=str(ASSETS)), name="assets")
app.mount("/static", StaticFiles(directory=str(WEB)), name="static")


@app.get("/__desktop__/status")
def desktop_status(x_sutoon_desktop: str = Header(default="")):
    """Cửa sổ desktop hỏi: backend sẵn sàng chưa / còn đang dựng không (để hỏi trước khi đóng)."""
    import os
    if x_sutoon_desktop != os.environ.get("SUTOON_DESKTOP_TOKEN", ""):
        raise HTTPException(403)
    from . import gpt_script
    busy = any(p.poll() is None for p in _procs.values()) or any(
        gpt_script.job(n).get("state") == "running" for n in list(gpt_script._jobs))
    return {"ready": True, "busy": busy, "app": "SuToon"}


def _desktop_only(token: str) -> None:
    import os
    import secrets
    if not secrets.compare_digest(token, os.environ.get("SUTOON_DESKTOP_TOKEN", "")) or not token:
        raise HTTPException(403)


# ------------------------------------------------------------------ cập nhật (sutoon/updater.py, giống StoryToon)
@app.get("/__desktop__/updates")
def desktop_updates(x_sutoon_desktop: str = Header(default="")):
    _desktop_only(x_sutoon_desktop)
    from . import updater
    return updater.check_release()


@app.get("/__desktop__/update-state")
def desktop_update_state(x_sutoon_desktop: str = Header(default="")):
    _desktop_only(x_sutoon_desktop)
    from . import updater
    return updater.job_status()


@app.get("/api/update")
def update_check():
    from . import updater
    return {**updater.check_release(), "job": updater.job_status()}


@app.get("/api/update/status")
def update_status():
    from . import __version__, updater
    return {**updater.job_status(), "current": __version__}


@app.post("/api/update/install")
def update_install(body: dict = Body(...)):
    from . import updater
    job = updater.job_status()
    if job["state"] in ("running", "done"):
        return job
    result = updater.check_release()
    if result["error"]:
        raise HTTPException(400, result["error"])
    if not result["available"] or result["version"] != str(body.get("version") or ""):
        raise HTTPException(400, "Không còn bản cập nhật này. Hãy kiểm tra lại.")
    updater.start_install(result["version"])
    return updater.job_status()


def _err(e: Exception) -> HTTPException:
    return HTTPException(400, str(e))


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (WEB / "index.html").read_text(encoding="utf-8")


@app.get("/files/{name}/{path:path}")
def files(name: str, path: str):
    base = P.pdir(name).resolve()
    f = (base / path).resolve()
    if base not in f.parents or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.get("/api/library")
def library():
    from .render.handheld import NAMES_VI
    from .schema import Expression
    import typing
    return {**lib.catalog(),
            "actions": [{"id": k, "label": v} for k, v in hist_actions.LABELS.items()],
            "expressions": list(typing.get_args(Expression)),
            "props": [{"id": k, "label": v} for k, v in NAMES_VI.items() if k in (
                "sword", "spear", "scroll", "fan", "flag", "torch_fire", "hot", "oil_lamp", "cane", "knife")],
            "effects": list(SHOT_EFFECTS)}


@app.get("/api/sample")
def sample():
    from .script import SAMPLE
    return {"script": SAMPLE}


@app.get("/api/projects")
def projects():
    return P.list_projects()


@app.post("/api/projects")
def new_project(body: dict = Body(...)):
    try:
        P.create(body.get("name", ""), body.get("script", ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return P.summary(body["name"])


@app.get("/api/projects/{name}")
def get_project(name: str):
    if not P.pdir(name).exists():
        raise HTTPException(404, "Không có dự án")
    _refresh_job(name)
    _migrate_nametags(name)
    return _summary(name)


def _migrate_nametags(name: str) -> None:
    """Thẻ tên tự động theo luật hiện tại (chỉ vai chính / quan trọng): dự án cũ được tính lại khi mở
    (shot có thẻ thay đổi chuyển sang "cần dựng lại")."""
    sb = P.load_sb(name)
    if not sb or not sb.characters or P._job_state(name) == "running":
        return
    from . import nametags
    before = [[o.model_dump() for o in s.overlays] for s in sb.shots]
    nametags.refresh(sb)
    if [[o.model_dump() for o in s.overlays] for s in sb.shots] != before:
        P.save_sb(name, sb)


def _summary(name: str) -> dict:
    from . import gpt_script
    return {**P.summary(name), "analyze": gpt_script.job(name)}


@app.post("/api/projects/{name}/script")
def put_script(name: str, body: dict = Body(...)):
    try:
        _, warns = P.save_script(name, body.get("script", ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**_summary(name), "warnings": warns}


@app.post("/api/projects/{name}/analyze")
def analyze(name: str, body: dict = Body(...)):
    """Tách kịch bản: mode=gpt (ChatGPT, chạy nền) hoặc offline (theo cú pháp, tức thì)."""
    from . import gpt_script
    text = body.get("script", "")
    if not text.strip():
        raise HTTPException(400, "Kịch bản đang trống")
    if body.get("mode") == "gpt":
        try:
            gpt_script.start(name, text)
        except Exception as e:  # noqa: BLE001
            raise _err(e)
        return _summary(name)
    try:
        _, warns = P.save_script(name, text)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**_summary(name), "warnings": warns}


@app.post("/api/projects/{name}/characters/{cid}")
def set_character(name: str, cid: str, body: dict = Body(...)):
    try:
        P.set_character(name, cid, body)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


@app.post("/api/import")
def import_script(body: dict = Body(...)):
    import base64
    from .importer import read
    try:
        return {"script": read(body.get("filename", ""), base64.b64decode(body.get("data", "")))}
    except Exception as e:  # noqa: BLE001
        raise _err(e)


# ------------------------------------------------------------------ giọng đọc & cài đặt
@app.get("/api/voices")
def voices_list():
    from .audio import voices
    return {"voices": voices.catalog(), "sample": voices.SAMPLE}


@app.get("/api/voices/preview")
def voice_preview(voice: str, rate: str = "+0%"):
    from .audio import tts
    try:
        return FileResponse(tts.preview(voice, rate), media_type="audio/mpeg")
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.get("/api/settings")
def get_settings():
    from . import settings
    return settings.load()


@app.post("/api/settings")
def put_settings(body: dict = Body(...)):
    from . import settings
    from .audio import voices
    tts = body.get("tts") or {}
    for k in ("narrator", "male", "female"):
        if k in tts and voices.get(tts[k]) is None:
            raise HTTPException(400, "Giọng không hợp lệ")
    if "rate" in tts:
        import re
        m = re.fullmatch(r"\s*([+-]?\d+)\s*%?\s*", str(tts["rate"]))
        if not m or not -50 <= int(m.group(1)) <= 100:
            raise HTTPException(400, "Tốc độ đọc phải từ -50% đến +100%")
        tts["rate"] = f"{int(m.group(1)):+d}%"
    gpt = body.get("gpt") or {}
    if "style" in gpt and gpt["style"] not in ("film", "balanced", "faithful"):
        raise HTTPException(400, "Cách chuyển thể không hợp lệ")
    if "effort" in gpt and gpt["effort"] not in ("", "minimal", "low", "medium", "high", "xhigh", "max"):
        raise HTTPException(400, "Mức suy luận không hợp lệ")
    if "model" in gpt:
        gpt["model"] = str(gpt["model"] or "").strip()[:80]
    return settings.save(body)


# ------------------------------------------------------------------ ChatGPT
@app.get("/api/gpt")
def gpt_state():
    from . import chatgpt
    try:
        return chatgpt.state()
    except Exception as e:  # noqa: BLE001
        return {"connected": False, "error": str(e)}


@app.get("/api/gpt/models")
def gpt_models(refresh: bool = False):
    from . import chatgpt
    try:
        return {"models": chatgpt.models(refresh)}
    except Exception as e:  # noqa: BLE001
        return {"models": [], "error": str(e)}


@app.post("/api/gpt/login")
def gpt_login():
    from . import chatgpt
    try:
        chatgpt.start_login()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {"ok": True}


@app.post("/api/gpt/logout")
def gpt_logout():
    from . import chatgpt
    try:
        chatgpt.logout()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return chatgpt.state()


@app.post("/api/projects/{name}/shots/{sid}/replace")
def replace(name: str, sid: str, body: dict = Body(...)):
    try:
        P.replace(name, sid, body["kind"], body["asset"], body.get("target"), body.get("scope", "shot"))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start(name, [sid] if body.get("scope", "shot") == "shot" else None)
    return _summary(name)


@app.post("/api/projects/{name}/shots/{sid}/edit")
def edit(name: str, sid: str, body: dict = Body(...)):
    try:
        P.edit_shot(name, sid, body)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start(name, [sid])
    return _summary(name)


@app.post("/api/projects/{name}/render")
def render(name: str, body: dict = Body(default={})):
    _start(name, body.get("shots") or None, force=bool(body.get("force")), export=bool(body.get("export")))
    return _summary(name)


@app.post("/api/projects/{name}/cancel")
def cancel(name: str):
    pr = _procs.get(name)
    if pr and pr.poll() is None:
        pr.terminate()
        P._write_json(P.pdir(name) / "job.json", {"state": "error", "message": "Đã huỷ", "ended": time.time()})
    return _summary(name)


def _refresh_job(name: str) -> None:
    """Tiến trình đã chết mà job.json vẫn 'running' -> báo lỗi (tránh UI chờ mãi)."""
    pr = _procs.get(name)
    f = P.pdir(name) / "job.json"
    job = P._read(f)
    if job.get("state") == "running" and (pr is None or pr.poll() is not None):
        if pr is None and time.time() - float(job.get("started", 0)) < 5:
            return
        job.update(state="error", message=job.get("message") or "Tiến trình dựng đã dừng — xem logs/render.log")
        P._write_json(f, job)


def _start(name: str, shots: list[str] | None, force: bool = False, export: bool = False) -> None:
    pr = _procs.get(name)
    if pr and pr.poll() is None:
        raise HTTPException(409, "Dự án đang dựng — chờ xong rồi thử lại")
    if P.load_sb(name) is None:
        raise HTTPException(400, "Chưa tách kịch bản")
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "tools" / "render_job.py"), name]
    if shots:
        cmd += ["--shots", *shots]
    if force:
        cmd.append("--force")
    if export:
        cmd.append("--export")
    LOGS.mkdir(parents=True, exist_ok=True)
    P._write_json(P.pdir(name) / "job.json", {"state": "running", "done": 0, "total": 0, "message": "Đang khởi động…",
                                              "started": time.time()})
    _procs[name] = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


@app.exception_handler(HTTPException)
def http_err(_req, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


def main() -> None:
    """Chạy backend cho cửa sổ desktop (SuToon-Desktop-Portable.exe gọi, kèm --port và SUTOON_DESKTOP_TOKEN)."""
    import argparse
    import os

    import uvicorn

    from .config import get
    from .gen import hist_chars
    hist_chars.register()
    from . import updater
    updater.cleanup_previous()
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(get("server.port", 8765)))
    a = ap.parse_args()
    ff = ROOT / "runtime" / "ffmpeg"
    if not os.environ.get("SUTOON_FFMPEG") and (ff / "ffmpeg.exe").exists():
        os.environ["SUTOON_FFMPEG"] = str(ff)   # tiến trình dựng con kế thừa biến này
    if not (ASSETS / "characters").exists():
        print("Chưa có kho assets — đang sinh (chạy 1 lần)…", flush=True)
        from .gen import build
        build.build_actions()
        build.build_characters()
        build.build_locations()
        build.build_inserts()
    print(f"SuToon backend: http://127.0.0.1:{a.port}/", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
