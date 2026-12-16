"""Backend cục bộ của app desktop SửToon (FastAPI) — SuToon-Desktop-Portable.exe chạy ẩn và hiển thị trong cửa sổ.

Việc dựng chạy ở tiến trình riêng (tools/render_job.py) — mỗi dự án tối đa 1 tiến trình; UI hỏi tiến độ qua job.json.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import time
from pathlib import Path

from fastapi import Body, FastAPI, Header, HTTPException, Request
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


# ------------------------------------------------------------------ đăng nhập tài khoản 24Media (sutoon/auth.py)
@app.middleware("http")
async def _login_gate(request, call_next):
    """Chưa đăng nhập (hoặc bị thu hồi quyền) thì mọi API / tệp dự án đều bị chặn, trừ /api/auth/*."""
    from . import auth
    path = request.url.path
    if (path.startswith("/api/") or path.startswith("/files/")) and not path.startswith("/api/auth/") and not auth.ok():
        return JSONResponse({"error": "Cần đăng nhập tài khoản 24Media.", "auth": True}, status_code=401)
    return await call_next(request)


@app.get("/api/auth/status")
def auth_status():
    from . import auth
    return auth.status()


@app.post("/api/auth/login")
def auth_login(body: dict = Body(...)):
    from . import auth
    try:
        return auth.login(str(body.get("email") or ""), str(body.get("password") or ""), bool(body.get("remember", True)))
    except auth.AuthError as e:
        raise HTTPException(400, str(e))


@app.post("/api/auth/logout")
def auth_logout():
    from . import auth
    return auth.logout(forget=True)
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
    from .render import furniture, interact, mounts, prop_motion
    from .render.handheld import NAMES_VI
    from .schema import Expression
    import typing
    cat = lib.catalog()
    return {**cat,
            "actions": [{"id": k, "label": v} for k, v in hist_actions.LABELS.items()],
            "expressions": list(typing.get_args(Expression)),
            # đồ cầm tay: loại vẽ sẵn + đạo cụ do Claude thiết kế (có ảnh, mã ai_*)
            "props": [{"id": k, "label": v} for k, v in NAMES_VI.items() if k in (
                "sword", "spear", "scroll", "fan", "flag", "torch_fire", "hot", "oil_lamp", "cane", "knife")]
                     + cat.get("props", []),
            # đồ vật đặt trong bối cảnh: loại vẽ sẵn (bàn, chai, bát hương...) + đồ vật do Claude vẽ
            "scene_props": [{**p, "thumb": f"/api/scene-prop-thumb/{p['id']}.png"} for p in furniture.catalog()]
                           + [{**p, "group": "ai"} for p in cat.get("props", [])],
            "mounts": mounts.catalog(),      # thú cưỡi: voi chiến, ngựa...
            # tương tác giữa 2 nhân vật (render/interact.py): bế, cõng, ôm, đứng sát...
            "interacts": [{"id": k, "label": v} for k, v in interact.LABELS.items()],
            "prop_motions": [{"id": k, "label": v} for k, v in prop_motion.MOTIONS.items()],
            "effects": list(SHOT_EFFECTS)}


@app.get("/api/scene-prop-thumb/{kind}.png")
def scene_prop_thumb(kind: str):
    """Ảnh thu nhỏ đồ vật vẽ sẵn (tạo lần đầu, lưu ở cache/prop-thumbs)."""
    from .paths import ROOT
    from .render import furniture
    from .render.skutil import save_png
    k = furniture.resolve(kind)
    if k is None or furniture.is_ai(k):
        raise HTTPException(404, "Không có đồ vật này")
    f = ROOT / "cache" / "prop-thumbs" / f"{k}.png"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        save_png(furniture.thumb(k), f)
    return FileResponse(f)


@app.get("/api/sample")
def sample():
    from .gpt_script import SAMPLE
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
    from . import ai_assets, costumes, gpt_script
    busy = gpt_script.job(name).get("state") == "running" or (
        ai_assets.job().get("state") == "running" and ai_assets.job().get("project") == name)
    try:   # nhân vật chính: AI đọc diễn biến chia giai đoạn (khởi binh, lên ngôi…) -> tự vẽ trang phục, áp vào shot
        if not busy:   # đợi chuyển thể / tạo tài nguyên xong (shot, bộ ảnh nhân vật đã đủ)
            costumes.ensure_auto(name)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Tự lập giai đoạn trang phục lỗi")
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
    from . import costumes
    j = costumes.job()
    return {**P.summary(name), "analyze": gpt_script.job(name),
            "stages_job": j if j.get("auto") and j.get("project") == name else None}


@app.post("/api/projects/{name}/analyze")
def analyze(name: str, body: dict = Body(...)):
    """Chuyển thể kịch bản thành danh sách shot bằng ChatGPT (chạy nền; UI hỏi tiến độ qua dự án)."""
    from . import gpt_script
    text = body.get("script", "")
    if not text.strip():
        raise HTTPException(400, "Kịch bản đang trống")
    try:
        gpt_script.start(name, text)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


@app.post("/api/projects/{name}/analyze/chunk")
def analyze_chunk(name: str, body: dict = Body(...)):
    """Chuyển thể lại riêng một đoạn kịch bản (đoạn lỗi / chưa ưng); các đoạn khác giữ nguyên."""
    from . import gpt_script
    try:
        gpt_script.retry_chunk(name, int(body.get("index", -1)))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


@app.post("/api/projects/{name}/characters/{cid}")
def set_character(name: str, cid: str, body: dict = Body(...)):
    try:
        P.set_character(name, cid, body)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


# ------------------------------------------------------------------ xoá dự án (kèm tài nguyên AI chỉ dự án này dùng)
@app.get("/api/projects/{name}/delete-plan")
def project_delete_plan(name: str):
    try:
        return P.delete_plan(name)
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/projects/{name}/delete")
def project_delete(name: str, body: dict = Body(...)):
    from . import gpt_script
    try:
        if (gpt_script.job(name) or {}).get("state") == "running":
            raise RuntimeError("AI đang chuyển thể kịch bản của dự án này — đợi xong rồi mới xoá được.")
        res = P.delete_project(name, bool(body.get("assets", True)))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {"deleted": res, "projects": P.list_projects()}


# ------------------------------------------------------------------ giai đoạn trang phục (cùng mặt / tóc, thay đồ)
@app.get("/api/costumes")
def costume_presets(gender: str = ""):
    from . import costumes
    return {"presets": costumes.presets_view(gender), "job": costumes.job()}


@app.get("/api/costumes/job")
def costume_job():
    from . import costumes
    return costumes.job()


@app.post("/api/projects/{name}/characters/{cid}/stages")
def stage_add(name: str, cid: str, body: dict = Body(...)):
    """Thêm giai đoạn (chạy nền): {name, from_shot, preset | desc}."""
    from . import costumes
    try:
        return costumes.start_add(name, cid, str(body.get("name") or ""), body.get("from_shot") or None,
                                  str(body.get("preset") or ""), str(body.get("desc") or ""), body.get("costume"))
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/projects/{name}/characters/{cid}/stages/{stage_id}")
def stage_update(name: str, cid: str, stage_id: str, body: dict = Body(...)):
    from . import costumes
    try:
        if body.get("remove"):
            costumes.remove_stage(name, cid, stage_id)
        else:
            costumes.update_stage(name, cid, stage_id, body)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


@app.post("/api/projects/{name}/shots/{sid}/stage")
def shot_stage(name: str, sid: str, body: dict = Body(...)):
    """Trang phục của một nhân vật trong shot: {cid, stage: "" (tự động) | "base" | id giai đoạn}."""
    from . import costumes
    try:
        costumes.set_shot_stage(name, sid, str(body.get("cid") or ""), body.get("stage") or None)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


@app.get("/api/projects/{name}/stages/suggest")
def stage_suggest(name: str):
    from . import costumes
    try:
        return {"items": costumes.suggest(name)}
    except Exception as e:  # noqa: BLE001
        raise _err(e)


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
    if "style" in gpt and gpt["style"] not in ("film", "balanced", "faithful", "screenplay"):
        raise HTTPException(400, "Cách chuyển thể không hợp lệ")
    if "effort" in gpt and gpt["effort"] not in ("", "minimal", "low", "medium", "high", "xhigh", "max"):
        raise HTTPException(400, "Mức suy luận không hợp lệ")
    if "model" in gpt:
        gpt["model"] = str(gpt["model"] or "").strip()[:80]
    ai = body.get("ai") or {}
    if "engine" in ai and ai["engine"] not in ("claude", "chatgpt", "gemini"):
        raise HTTPException(400, "Bộ AI không hợp lệ")
    if "claude_effort" in ai and ai["claude_effort"] not in ("", "low", "medium", "high", "xhigh", "max"):
        raise HTTPException(400, "Mức suy luận không hợp lệ")
    if "gemini_effort" in ai and ai["gemini_effort"] not in ("", "low", "medium", "high", "xhigh"):
        raise HTTPException(400, "Mức suy luận không hợp lệ")
    if "engine" in gpt and gpt["engine"] not in ("chatgpt", "gemini"):
        raise HTTPException(400, "Bộ AI chuyển thể không hợp lệ")
    for k in ("claude_model", "claude_path", "gemini_model", "gemini_path"):
        if k in ai:
            ai[k] = str(ai[k] or "").strip()[:260]
    au = body.get("audio") or {}
    for k in ("sfx_vol", "amb_vol", "music_vol"):
        if k in au:
            try:
                au[k] = max(0.0, min(2.0, float(au[k])))
            except (TypeError, ValueError):
                raise HTTPException(400, "Âm lượng không hợp lệ")
    for k in ("sfx", "auto_sfx", "ambience", "music"):
        if k in au:
            au[k] = bool(au[k])
    return settings.save(body)


# ------------------------------------------------------------------ bộ AI tạo tài nguyên (Claude Code / ChatGPT)
@app.get("/api/ai")
def ai_state(refresh: bool = False):
    """Tài khoản Claude (tạo tài nguyên): cài chưa, đăng nhập chưa, đang đăng nhập / đang cài."""
    from . import claude_code
    from . import settings
    from . import chatgpt
    from . import gemini_cli
    cl = claude_code.all_states(refresh)
    gm = gemini_cli.all_states(refresh)
    first = lambda rows: next((r for r in rows if r.get("logged_in")), rows[0])   # noqa: E731
    return {"setting": settings.ai(), "chatgpt": chatgpt.connected(),
            "claude": {**first(cl), "logged_in": any(r["logged_in"] for r in cl), "accounts": cl,
                       "logging_in": any(r["logging_in"] for r in cl)},
            "install": claude_code.install_info(),
            "gemini": {**first(gm), "logged_in": any(r["logged_in"] for r in gm), "accounts": gm,
                       "logging_in": any(r["logging_in"] for r in gm), "install": gemini_cli.install_info()}}


def _prov_mod(prov: str):
    from . import chatgpt, claude_code, gemini_cli
    m = {"chatgpt": chatgpt, "claude": claude_code, "gemini": gemini_cli}.get(prov)
    if m is None:
        raise HTTPException(404, "Không có bộ AI này")
    return m


def _prov_state(prov: str):
    if prov == "chatgpt":   # giao diện tự hỏi lại /api/gpt; trả ngay để nút Đăng nhập không phải chờ kiểm tra mọi tài khoản
        return {"ok": True}
    return ai_state(True)


@app.post("/api/accounts/{prov}/add")
def account_add(prov: str):
    """Thêm một tài khoản đăng nhập cho bộ AI rồi mở trang đăng nhập ngay."""
    from . import accounts
    m = _prov_mod(prov)
    try:
        aid = accounts.add(prov)
        m.start_login(aid)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _prov_state(prov)


@app.post("/api/accounts/{prov}/{aid}/login")
def account_login(prov: str, aid: str):
    from . import accounts
    m = _prov_mod(prov)
    if aid not in accounts.ids(prov):
        raise HTTPException(404, "Không có tài khoản này")
    try:
        m.start_login(aid)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _prov_state(prov)


@app.post("/api/accounts/{prov}/{aid}/logout")
def account_logout(prov: str, aid: str):
    from . import accounts
    m = _prov_mod(prov)
    if aid not in accounts.ids(prov):
        raise HTTPException(404, "Không có tài khoản này")
    try:
        m.logout(aid)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _prov_state(prov)


@app.post("/api/accounts/{prov}/{aid}/remove")
def account_remove(prov: str, aid: str):
    m = _prov_mod(prov)
    try:
        m.remove(aid)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _prov_state(prov)


@app.post("/api/claude/login")
def claude_login():
    from . import claude_code
    try:
        claude_code.start_login()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return ai_state(True)


@app.post("/api/claude/logout")
def claude_logout():
    from . import claude_code
    try:
        claude_code.logout()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return ai_state(True)


@app.post("/api/claude/install")
def claude_install():
    from . import claude_code
    claude_code.start_install()
    return ai_state(False)


# ------------------------------------------------------------------ Gemini (Antigravity CLI)
@app.post("/api/gemini/login")
def gemini_login():
    from . import gemini_cli
    try:
        gemini_cli.start_login()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return ai_state(True)


@app.post("/api/gemini/logout")
def gemini_logout():
    from . import gemini_cli
    try:
        gemini_cli.logout()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return ai_state(True)


@app.post("/api/gemini/install")
def gemini_install():
    from . import gemini_cli
    gemini_cli.start_install()
    return ai_state(False)


@app.get("/api/gemini/models")
def gemini_models(refresh: bool = False):
    from . import gemini_cli
    try:
        return {"models": gemini_cli.models(refresh)}
    except Exception as e:  # noqa: BLE001
        return {"models": [], "error": str(e)}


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


# ------------------------------------------------------------------ tạo tài nguyên còn thiếu bằng ChatGPT
@app.get("/api/ai-assets/job")
def ai_job():
    from . import ai_assets
    return ai_assets.job()


@app.post("/api/ai-assets")
def ai_create(body: dict = Body(...)):
    """Bắt đầu tạo 1 tài nguyên: {kind, desc, era?, feedback?, replace?} — chạy nền, hỏi tiến độ ở /api/ai-assets/job."""
    from . import ai_assets
    try:
        return ai_assets.start(str(body.get("kind", "")), str(body.get("desc", ""))[:2000], str(body.get("era", "")),
                               str(body.get("feedback", ""))[:1000], [str(a) for a in body.get("avoid") or []][:20],
                               project=str(body.get("project") or ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)


def _ai_hist_file(name: str) -> Path:
    return P.pdir(name) / "ai_history.json"


def _ai_hist(name: str) -> dict:
    """Các phương án ChatGPT đã tạo cho từng shot: {"<sid>|<kind>|<nhân vật>": [mã tài nguyên, ...]}."""
    d = P._read(_ai_hist_file(name))
    return d if isinstance(d, dict) else {}


def _ai_key(sid: str, kind: str, target: str) -> str:
    if kind == "sprop":
        return f"{sid}|sprop|{target or '+'}"
    return f"{sid}|{kind}|{(target or '').split('@')[0] if kind in ('character', 'prop') else ''}"


@app.get("/api/projects/{name}/shots/{sid}/ai")
def shot_ai_history(name: str, sid: str):
    """Lịch sử tạo lại của 1 shot (để UI hiện các phương án cũ — vẫn nằm trong kho, bấm để dùng lại)."""
    cat = lib.catalog()
    thumbs = {(k, it["id"]): it for k, key in (("character", "characters"), ("location", "locations"),
                                                ("prop", "props"), ("sprop", "props"))
              for it in cat[key]}
    out = {}
    for key, ids in _ai_hist(name).items():
        if not key.startswith(sid + "|"):
            continue
        kind = key.split("|")[1]
        out[key] = [{"id": a, "label": thumbs[(kind, a)]["label"], "thumb": thumbs[(kind, a)]["thumb"]}
                    for a in ids if (kind, a) in thumbs]
    return out


@app.post("/api/projects/{name}/shots/{sid}/ai")
def shot_ai(name: str, sid: str, body: dict = Body(...)):
    """Tạo lại 1 tài nguyên của shot bằng ChatGPT: {kind: location|character|prop, target?, desc, feedback?, current?, era?}.

    Mỗi lần ra MÃ MỚI, khác các phương án trước của shot này (gửi kèm để ChatGPT tránh lặp); tạo xong tự thay vào shot
    (chỉ shot này) rồi dựng lại. Mọi phương án đều được giữ trong kho của máy."""
    from . import ai_assets
    kind, target = str(body.get("kind", "")), str(body.get("target") or "")
    add = bool(body.get("add")) and kind == "character"   # Claude vẽ nhân vật MỚI rồi thêm vào shot
    # đồ vật đặt trong bối cảnh: scene = số thứ tự món cần vẽ lại, "+" = vẽ món mới rồi đặt vào cảnh
    scene = str(body["scene"]) if kind == "prop" and body.get("scene") not in (None, "") else None
    if kind not in ai_assets.KINDS:
        raise HTTPException(400, "Loại tài nguyên không hợp lệ")
    if kind in ("character", "prop") and not target and not add and scene is None:
        raise HTTPException(400, "Chưa chọn nhân vật cần tạo lại" if kind == "character" else "Chưa chọn người cầm đạo cụ")
    key = f"{sid}|character|+" if add else _ai_key(sid, "sprop", scene) if scene is not None else _ai_key(sid, kind, target)
    desc_in = str(body.get("desc", ""))[:2000]
    desc_gen = desc_in
    if scene is not None:
        desc_gen = ai_assets.SCENE_PREFIX + desc_in
    if kind == "character" and target and not add:
        from . import distinct
        if distinct.is_main(name, target.split("@")[0]):
            desc_gen = distinct.MAIN_NOTE + desc_gen
    current = str(body.get("current") or "")
    avoid = list(dict.fromkeys(_ai_hist(name).get(key, []) + ([current] if current else [])))

    def after(res: dict) -> str:
        h = _ai_hist(name)
        h[key] = list(dict.fromkeys(h.get(key, []) + [res["id"]]))
        P._write_json(_ai_hist_file(name), h)
        if add:
            P.add_character(name, sid, asset=res["id"], label=str(res.get("label") or ""), desc=desc_in)
        elif scene is not None:
            P.replace(name, sid, "sprop", res["id"], scene, "shot")
        else:
            P.replace(name, sid, kind, res["id"], target or None, "shot")
        verb = "thêm" if add or scene == "+" else "thay"
        if not body.get("rerender", True):
            return f"đã {verb} vào shot {sid} — shot chờ dựng lại cùng các shot đã sửa"
        try:
            _start(name, [sid])
        except HTTPException as e:
            return f"đã {verb} vào shot {sid}, chưa dựng được ({e.detail})"
        return f"đã {verb} vào shot {sid}, đang dựng lại"

    try:
        return ai_assets.start(kind, desc_gen, str(body.get("era", "")),
                               str(body.get("feedback", ""))[:1000], avoid, after=after,
                               meta={"project": name, "sid": sid, "key": key, "target": target})
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/projects/{name}/shots/{sid}/ai-all")
def shot_ai_all(name: str, sid: str, body: dict = Body(...)):
    """Tạo lại cả shot bằng Claude: {items: [{kind, target, desc}], feedback?, era?} — bối cảnh, từng nhân
    vật, từng đạo cụ cầm tay, từng đồ vật trong cảnh (kind "sprop", target = số thứ tự). Mỗi mục xong được gắn ngay
    vào riêng shot này. Hết lượt (relayout, mặc định bật): bỏ mọi vị trí / lớp / khung máy quay đặt tay để hệ thống tự
    xếp lại người và đồ vật cho hợp bối cảnh mới, rồi dựng lại shot một lần."""
    from . import ai_assets
    sb = P.load_sb(name)
    sh = next((s for s in sb.shots if s.id == sid), None) if sb else None
    if sh is None:
        raise HTTPException(404, f"Không có shot {sid}")
    hist = _ai_hist(name)
    order = {"location": 0, "character": 1, "prop": 2, "sprop": 3}
    items = []
    for it in body.get("items") or []:
        kind, target = str(it.get("kind", "")), str(it.get("target") or "")
        if not str(it.get("desc") or "").strip():
            continue
        if kind == "sprop":   # đồ vật đặt trong bối cảnh: target = số thứ tự trong shot
            try:
                pi = int(target)
            except ValueError:
                continue
            if not 0 <= pi < len(sh.props):
                continue
            key = _ai_key(sid, "sprop", str(pi))
            cur = sh.props[pi].kind
            items.append({"kind": "prop", "scene": str(pi), "target": "", "name": f"đồ vật {pi + 1} trong cảnh",
                          "desc": str(it["desc"])[:2000], "key": key, "o": order["sprop"], "ui_kind": "sprop", "ui_target": str(pi),
                          "avoid": list(dict.fromkeys(hist.get(key, []) + ([cur] if cur else []))), "tod": ""})
            continue
        if kind not in ai_assets.KINDS:
            continue
        ci = next((c for c in sh.characters if c.id == target), None) or \
            next((c for c in sh.characters if target and c.id.split("@")[0] == target.split("@")[0]), None)
        target = ci.id if ci else target
        cd = sb.character(target) if ci else None
        if kind in ("character", "prop") and ci is None:
            continue
        if kind == "prop" and not ci.prop:
            continue
        if kind == "character":
            cur, nm = (cd.asset_id if cd else "") or "", f"nhân vật {cd.name if cd else target}"
        elif kind == "prop":
            cur, nm = ci.prop or "", f"đạo cụ của {cd.name if cd else target}"
        else:
            ld = sb.location(sh.location)
            cur, nm = ((ld.asset_id or "") if ld else ""), "bối cảnh"
        key = _ai_key(sid, kind, target)
        ld = sb.location(sh.location) if kind == "location" else None
        items.append({"kind": kind, "target": target, "name": nm, "desc": str(it["desc"])[:2000], "key": key,
                      "avoid": list(dict.fromkeys(hist.get(key, []) + ([cur] if cur else []))),
                      "tod": ld.time_of_day if ld else "", "o": order.get(kind, 9)})
    items.sort(key=lambda i: i["o"])

    def apply_one(it: dict, res: dict) -> str:
        h = _ai_hist(name)
        h[it["key"]] = list(dict.fromkeys(h.get(it["key"], []) + [res["id"]]))
        P._write_json(_ai_hist_file(name), h)
        aid = res["id"]
        if it["kind"] == "location":   # biến thể đúng thời điểm của cảnh (đêm, hoàng hôn…)
            variants = [l for l in lib.catalog()["locations"] if l["base"] == aid]
            aid = next((l["id"] for l in variants if l["time_of_day"] == (it.get("tod") or "day")), aid)
        if it.get("scene") is not None:
            P.replace(name, sid, "sprop", aid, it["scene"], "shot")
        else:
            P.replace(name, sid, it["kind"], aid, it["target"] or None, "shot")
        return "đã gắn vào shot"

    def relayout() -> None:
        """Tài nguyên mới -> bỏ vị trí đặt tay của tài nguyên cũ, để hệ thống tự xếp lại cho hợp (slot của bối
        cảnh mới, phối cảnh, khoảng trống quanh nhân vật, đồ vật cạnh người)."""
        sb2 = P.load_sb(name)
        s2 = next((s for s in sb2.shots if s.id == sid), None) if sb2 else None
        if s2 is None:
            return
        P.edit_shot(name, sid, {
            "characters": {c.id: {"pos": None, "crowd_pos": None, "layer": 0, "prop_size": 1.0, "prop_rot": 0.0}
                           for c in s2.characters},
            "prop_pos": {str(i): None for i in range(len(s2.props))},
            "prop_layer": {str(i): 0 for i in range(len(s2.props))},
            "frame": None})

    def on_done() -> str:
        if body.get("relayout", True):
            try:
                relayout()
            except Exception:  # noqa: BLE001
                logging.getLogger(__name__).exception("Xếp lại shot sau khi tạo lại lỗi")
        if not body.get("rerender", True):
            return "Shot chờ dựng lại cùng các shot đã sửa."
        try:
            _start(name, [sid])
        except HTTPException as e:
            return f"Chưa dựng lại được ({e.detail})."
        return "Đang dựng lại shot."

    try:
        return ai_assets.start_shot_all(name, sid, items, str(body.get("era", "")), str(body.get("feedback", ""))[:1000],
                                        apply_one, on_done)
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/projects/{name}/ai-plan")
def project_ai_plan(name: str):
    """AI đọc kịch bản + storyboard + kho, đề xuất tài nguyên nên tạo riêng cho dự án (kết quả ở /api/ai-assets/job)."""
    from . import ai_assets
    try:
        return ai_assets.start_plan(name)
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/projects/{name}/ai-batch")
def project_ai_batch(name: str, body: dict = Body(...)):
    """Tạo lần lượt các mục đã chọn {items:[{kind,target,name,era,desc,current}]}, gắn vào dự án rồi dựng shot thay đổi."""
    from . import ai_assets

    def on_done() -> str:
        try:
            _start(name, None)
        except HTTPException as e:
            return f"Chưa dựng lại được ({e.detail}) — bấm Dựng các shot chưa dựng."
        return "Đang dựng lại các shot thay đổi."

    try:
        return ai_assets.start_batch(name, list(body.get("items") or []), on_done)
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/ai-assets/delete")
def ai_delete(body: dict = Body(...)):
    from . import ai_assets
    try:
        ai_assets.delete(str(body.get("kind", "")), str(body.get("id", "")))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return library()


@app.post("/api/ai-assets/delete-all")
def ai_delete_all(body: dict = Body(default={})):
    """Xoá toàn bộ tài nguyên AI trong kho + gỡ khỏi mọi dự án: {unassign?: true}."""
    from . import ai_assets
    if ai_assets.job().get("state") == "running":
        raise HTTPException(409, "Claude đang tạo tài nguyên — chờ xong hoặc huỷ rồi hãy xoá toàn bộ.")
    try:
        n = ai_assets.delete_all(bool(body.get("unassign", True)))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**library(), "deleted": n}


@app.post("/api/projects/{name}/shots/{sid}/replace")
def replace(name: str, sid: str, body: dict = Body(...)):
    try:
        P.replace(name, sid, body["kind"], body["asset"], body.get("target"), body.get("scope", "shot"))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start(name, [sid] if body.get("scope", "shot") == "shot" else None)
    return _summary(name)


@app.post("/api/projects/{name}/shots/{sid}/add-character")
def add_character(name: str, sid: str, body: dict = Body(...)):
    """Thêm nhân vật vào shot: {character: id nhân vật trong phim} hoặc {asset: mã nhân vật trong kho}."""
    try:
        P.add_character(name, sid, cid=str(body.get("character") or "") or None, asset=str(body.get("asset") or "") or None)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start_soon(name, [sid])
    return _summary(name)


@app.post("/api/projects/{name}/shots/{sid}/duplicate-character")
def duplicate_character(name: str, sid: str, body: dict = Body(...)):
    """+1: thêm một người tương tự nhân vật {target} vào shot (cùng hình, đứng cạnh)."""
    try:
        P.duplicate_character(name, sid, str(body.get("target") or ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start_soon(name, [sid])
    return _summary(name)


@app.post("/api/projects/{name}/shots/{sid}/remove-character")
def remove_character(name: str, sid: str, body: dict = Body(...)):
    try:
        P.remove_character(name, sid, str(body.get("target") or ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start_soon(name, [sid])
    return _summary(name)


@app.get("/api/projects/{name}/shots/{sid}/layout")
def shot_layout(name: str, sid: str):
    """Khung đặt vị trí bằng chuột: ảnh tĩnh của shot + hộp bao từng nhân vật / đồ vật (render/layout.py)."""
    import hashlib
    from .render import layout
    from .render.skutil import save_png
    sb = P.load_sb(name)
    sh = next((s for s in sb.shots if s.id == sid), None) if sb else None
    if sh is None:
        raise HTTPException(404, "Không có shot này")
    try:
        img, info = layout.build(sh, sb, P.pdir(name))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    key = hashlib.sha1(f"{name}|{sid}".encode("utf-8")).hexdigest()[:16]
    f = ROOT / "cache" / "layout" / f"{key}.png"
    f.parent.mkdir(parents=True, exist_ok=True)
    save_png(img, f)
    return {**info, "img": f"/api/layout-img/{key}.png?v={int(time.time() * 1000)}"}


# ------------------------------------------------------------------ tab Thumbnail (sutoon/thumbnail.py)
def _thumb_sb(name: str):
    sb = P.load_sb(name)
    if sb is None:
        raise HTTPException(404, "Dự án chưa có storyboard — hãy chuyển thể kịch bản trước")
    return sb


@app.get("/api/projects/{name}/thumb")
def thumb_info(name: str):
    """Gợi ý bối cảnh / nhân vật, danh sách font, trạng thái đã lưu (để mở lại chỉnh tiếp)."""
    from . import thumbnail as T
    sb = _thumb_sb(name)
    out = T.output_file(P.pdir(name))
    return {"suggest": T.suggest(sb), "fonts": T.fonts(), "state": T.load_state(P.pdir(name)),
            "saved": f"/api/projects/{name}/thumb.jpg?v={out.stat().st_mtime_ns}" if out.exists() else None,
            "size": [T.W, T.H]}


@app.post("/api/projects/{name}/thumb/bg")
def thumb_bg(name: str, body: dict = Body(...)):
    from . import thumbnail as T
    try:
        r = T.background(_thumb_sb(name), P.pdir(name), str(body.get("location") or "") or None,
                         str(body.get("asset") or "") or None)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**r, "url": f"/api/projects/{name}/thumb/file/{r['file']}"}


@app.post("/api/projects/{name}/thumb/char")
def thumb_char(name: str, body: dict = Body(...)):
    from . import thumbnail as T
    try:
        r = T.character(_thumb_sb(name), P.pdir(name), body)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if r.get("prop_layer"):
        r["prop_layer"]["url"] = f"/api/projects/{name}/thumb/file/{r['prop_layer']['file']}"
    return {**r, "url": f"/api/projects/{name}/thumb/file/{r['file']}"}


@app.post("/api/projects/{name}/thumb/prop")
def thumb_prop(name: str, body: dict = Body(...)):
    from . import thumbnail as T
    try:
        r = T.prop(_thumb_sb(name), P.pdir(name), str(body.get("prop") or ""))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**r, "url": f"/api/projects/{name}/thumb/file/{r['file']}"}


@app.post("/api/projects/{name}/thumb/upload")
def thumb_upload(name: str, body: dict = Body(...)):
    from . import thumbnail as T
    try:
        r = T.upload(P.pdir(name), str(body.get("image") or ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**r, "url": f"/api/projects/{name}/thumb/file/{r['file']}"}


@app.get("/api/projects/{name}/thumb/file/{fname}")
def thumb_file(name: str, fname: str):
    from . import thumbnail as T
    f = T.layer_file(P.pdir(name), fname)
    if f is None:
        raise HTTPException(404, "Không có ảnh")
    return FileResponse(f, headers={"Cache-Control": "max-age=86400"})


@app.post("/api/projects/{name}/thumb/save")
def thumb_save(name: str, body: dict = Body(...)):
    """{image: data URL 1280×720, state}: lưu thumbnail.jpg; {state} riêng: chỉ lưu trạng thái (tự lưu)."""
    from . import thumbnail as T
    pd = P.pdir(name)
    if not pd.exists():
        raise HTTPException(404, "Không có dự án")
    try:
        if body.get("image"):
            out = T.save(pd, str(body["image"]), body.get("state"))
            return {"saved": f"/api/projects/{name}/thumb.jpg?v={out.stat().st_mtime_ns}",
                    "path": str(out), "bytes": out.stat().st_size}
        if isinstance(body.get("state"), dict):
            T.save_state(pd, body["state"])
        return {"ok": True}
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.get("/api/projects/{name}/thumb.jpg")
def thumb_jpg(name: str):
    from . import thumbnail as T
    f = T.output_file(P.pdir(name))
    if not f.exists():
        raise HTTPException(404, "Chưa lưu thumbnail")
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.get("/api/layout-img/{key}.png")
def layout_img(key: str):
    f = ROOT / "cache" / "layout" / f"{key}.png"
    if not key.isalnum() or not f.exists():
        raise HTTPException(404, "Không có ảnh")
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.post("/api/projects/{name}/shots/{sid}/edit")
def edit(name: str, sid: str, body: dict = Body(...)):
    """Lưu chỉnh sửa shot. {revoice: true}: đọc lại giọng mọi câu của shot (bỏ cache) dù lời có sửa hay không."""
    try:
        P.edit_shot(name, sid, body)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("revoice"):
        _start_soon(name, [sid], force=True, revoice=True)
    elif body.get("rerender", True):
        _start_soon(name, [sid])
    return _summary(name)


# ------------------------------------------------------------------ bộ phim nhiều tập
@app.post("/api/projects/{name}/episode")
def new_episode(name: str):
    """Tạo tập tiếp theo (dùng chung nhân vật + tài nguyên). Dự án chưa thuộc bộ nào -> thành Tập 1 của bộ mới."""
    from . import series
    try:
        new = series.new_episode(name)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {"name": new}


@app.get("/api/projects/{name}/series")
def series_overview(name: str):
    from . import series
    return series.overview(name) or {"name": None, "all_series": series.list_all()}


@app.post("/api/projects/{name}/series")
def series_action(name: str, body: dict = Body(...)):
    """{action: sync | join (series) | leave | forget (kind, item)}"""
    from . import series
    act = body.get("action")
    try:
        if act == "sync":
            n = series.publish(name)
        elif act == "join":
            series.join(name, str(body.get("series") or ""))
            n = series.publish(name)
        elif act == "leave":
            series.leave(name)
            n = 0
        elif act == "forget":
            series.forget(name, str(body.get("kind") or ""), str(body.get("item") or ""))
            n = 0
        else:
            raise ValueError("Thao tác không hợp lệ")
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return {**_summary(name), "synced": n, "overview": series.overview(name)}


# ------------------------------------------------------------------ video mẫu -> hồ sơ nhịp phim (sutoon/pace_ref.py)
@app.get("/api/pace")
def pace_list():
    from . import pace_ref as R
    from . import settings
    act = settings.gpt().get("pace_ref") or ""
    return {"active": act, "profiles": [{"id": p["id"], "name": p["name"], "videos": len(p.get("videos", [])),
                                         "busy": any(v.get("state") in ("running", "uploading") for v in p.get("videos", []))
                                         or (p.get("claude") or {}).get("state") == "running"}
                                        for p in R.list_profiles()]}


@app.post("/api/pace")
def pace_create(body: dict = Body(...)):
    from . import pace_ref as R
    return R.create(str(body.get("name") or ""))


@app.get("/api/pace/{pid}")
def pace_get(pid: str):
    from . import pace_ref as R
    try:
        return R.profile_view(pid)
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/api/pace/{pid}")
def pace_update(pid: str, body: dict = Body(...)):
    from . import pace_ref as R
    try:
        R.update(pid, name=body.get("name"), notes=body.get("notes"))
        return R.profile_view(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/pace/{pid}/delete")
def pace_delete(pid: str):
    from . import pace_ref as R
    from . import settings
    try:
        R.delete(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if settings.gpt().get("pace_ref") == pid:
        settings.save({"gpt": {"pace_ref": ""}})
    return pace_list()


@app.post("/api/pace/{pid}/activate")
def pace_activate(pid: str, body: dict = Body(...)):
    from . import pace_ref as R
    from . import settings
    try:
        R.load(pid)
    except ValueError as e:
        raise HTTPException(404, str(e))
    on = bool(body.get("on"))
    cur = settings.gpt().get("pace_ref") or ""
    settings.save({"gpt": {"pace_ref": pid if on else ("" if cur == pid else cur)}})
    return R.profile_view(pid)


@app.post("/api/pace/{pid}/upload")
async def pace_upload(pid: str, request: Request, name: str = ""):
    """Thân yêu cầu = nội dung tệp video (ghi dần từng khúc, không giữ trong RAM); xong thì phân tích ở luồng nền."""
    from . import pace_ref as R
    try:
        vid, dst = R.new_video(pid, name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    size = 0
    try:
        with open(dst, "wb") as f:
            async for chunk in request.stream():
                f.write(chunk)
                size += len(chunk)
    except Exception as e:  # noqa: BLE001
        dst.unlink(missing_ok=True)
        R.fail_upload(pid, vid, "Chép video bị gián đoạn — hãy thêm lại.")
        raise HTTPException(400, f"Chép video bị gián đoạn: {e}")
    if size < 1024:
        dst.unlink(missing_ok=True)
        R.fail_upload(pid, vid, "Tệp rỗng.")
        raise HTTPException(400, "Tệp rỗng.")
    R.start(pid, vid, dst)
    return {"id": vid}


@app.post("/api/pace/{pid}/videos/{vid}/delete")
def pace_video_delete(pid: str, vid: str):
    from . import pace_ref as R
    try:
        R.delete_video(pid, vid)
        return R.profile_view(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/pace/{pid}/file/{vid}/{fname}")
def pace_file(pid: str, vid: str, fname: str):
    from . import pace_ref as R
    try:
        f = R.file_path(pid, vid, fname)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not f.is_file():
        raise HTTPException(404, "Chưa có ảnh.")
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


@app.post("/api/pace/{pid}/claude")
def pace_claude(pid: str):
    from . import pace_ref as R
    try:
        R.start_claude(pid)
        return R.profile_view(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/sound")
def sound_library():
    from .audio import sound
    return sound.library()


@app.post("/api/ai-sound")
def ai_sound_create(body: dict = Body(...)):
    """AI tạo âm thanh cho kho: {kind: sfx|ambience|music, desc, theme?, mood?, feedback?, base?} — chạy nền,
    tiến độ ở /api/ai-assets/job (chung hàng việc AI)."""
    from . import ai_sound
    try:
        return ai_sound.start(str(body.get("kind", "")), str(body.get("desc", ""))[:2000], str(body.get("theme", "")),
                              str(body.get("mood", ""))[:40], str(body.get("feedback", ""))[:1000],
                              str(body.get("base", ""))[:80], str(body.get("project") or ""), str(body.get("sid") or ""))
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/ai-sound/delete")
def ai_sound_delete(body: dict = Body(...)):
    from . import ai_sound
    from .audio import sound
    try:
        ai_sound.delete(str(body.get("kind", "")), str(body.get("id", "")))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return sound.library()


@app.post("/api/projects/{name}/audio")
def project_audio(name: str, body: dict = Body(...)):
    """Nhạc nền theo tâm trạng + tiếng nền theo bối cảnh cho cả dự án (hoặc chép từ dự án / tập khác)."""
    try:
        P.set_audio(name, body)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    if body.get("rerender", True):
        _start(name, None)   # tiếng nền đổi -> các shot liên quan tự thành "cần dựng lại" qua shot_hash
    return _summary(name)


@app.post("/api/projects/{name}/motion")
def project_motion(name: str, body: dict = Body(...)):
    """Chuyển động mượt cho cả dự án: {"level": 1 | 0}. Không tự dựng lại — người dùng bấm Dựng."""
    try:
        P.set_motion(name, int(body.get("level") or 0))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    return _summary(name)


@app.post("/api/projects/{name}/subs")
def project_subs(name: str, body: dict = Body(...)):
    """Ẩn toàn bộ phụ đề trên hình: {"hide": true | false}. Không tự dựng lại — người dùng bấm Dựng."""
    try:
        P.set_hide_subs(name, bool(body.get("hide")))
    except Exception as e:  # noqa: BLE001
        raise _err(e)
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


def _start(name: str, shots: list[str] | None, force: bool = False, export: bool = False, revoice: bool = False) -> None:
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
    if revoice:
        cmd.append("--revoice")
    LOGS.mkdir(parents=True, exist_ok=True)
    P._write_json(P.pdir(name) / "job.json", {"state": "running", "done": 0, "total": 0, "message": "Đang khởi động…",
                                              "started": time.time()})
    _procs[name] = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _start_soon(name: str, shots: list[str], **kw) -> None:
    """Dựng lại shot; nếu dự án đang dựng dở thì chờ xong rồi dựng (thay đổi đã lưu, không báo lỗi)."""
    try:
        _start(name, shots, **kw)
    except HTTPException as e:
        if e.status_code != 409:
            raise
        pr = _procs.get(name)

        def later() -> None:
            if pr:
                pr.wait()
            try:
                _start(name, shots, **kw)
            except HTTPException:
                pass
        import threading
        threading.Thread(target=later, daemon=True).start()


@app.exception_handler(HTTPException)
def http_err(_req, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


def main() -> None:
    """Chạy backend cho cửa sổ desktop (SuToon-Desktop-Portable.exe gọi, kèm --port và SUTOON_DESKTOP_TOKEN)."""
    import argparse
    import os

    import uvicorn

    from .config import get
    from . import updater
    updater.cleanup_previous()
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(get("server.port", 8765)))
    a = ap.parse_args()
    ff = ROOT / "runtime" / "ffmpeg"
    if not os.environ.get("SUTOON_FFMPEG") and (ff / "ffmpeg.exe").exists():
        os.environ["SUTOON_FFMPEG"] = str(ff)   # tiến trình dựng con kế thừa biến này
    from .gen import build
    build.build_actions()             # chỉ ghi khi đổi
    from . import pace_ref
    pace_ref.recover()                # video mẫu đang phân tích dở khi app tắt -> báo lỗi để thêm lại
    if not (ASSETS / "characters" / "lu_bo" / "character.json").exists():
        print("Chưa có nhân vật chibi — đang sinh (chạy 1 lần)…", flush=True)
        build.build_characters()
    print(f"SuToon backend: http://127.0.0.1:{a.port}/", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
