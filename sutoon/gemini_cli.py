"""Gọi Gemini qua Antigravity CLI (`agy`, CLI chính thức của Google — thay Gemini CLI cho tài khoản Google cá nhân,
gói Google AI Pro / Ultra từ 18/6/2026). Người dùng tự cài và đăng nhập bằng tài khoản Google.

Cùng giao diện với claude_code / chatgpt: `generate(prompt, schema, model, effort)` -> chuỗi JSON đúng schema
(`agy -p --output-format json --json-schema`). App không đọc thông tin đăng nhập (agy giữ trong Windows Credential
Manager); chỉ hỏi `agy login --status` (mã thoát) để biết đã đăng nhập chưa.

Đề bài của SửToon dài (20k–75k ký tự) vượt giới hạn dòng lệnh Windows, nên được ghi thành vài tệp trong một thư mục
tạm trống; Gemini chỉ được ĐỌC tệp trong thư mục đó. Mọi công cụ khác bị chặn bằng luật deny theo phiên (`--settings`):
ghi tệp, chạy lệnh, đọc / tải web, MCP.

Một tài khoản Google: agy giữ phiên trong Windows Credential Manager, dùng chung cho cả máy (đã thử: đổi thư mục hồ sơ
vẫn thấy cùng phiên) nên không thêm được tài khoản Google thứ hai — đổi tài khoản bằng Đăng nhập lại. Không dùng API key.
Lỗi tài khoản (hết lượt, hết phiên, chưa đủ điều kiện) vẫn đi qua accounts.py để hiện trên trang Tài khoản.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import accounts
from .accounts import MAIN, AccountError

log = logging.getLogger("sutoon.gemini_cli")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EFFORTS = ("low", "medium", "high", "xhigh")
PART = 18000            # ký tự mỗi tệp đề bài (công cụ đọc tệp có thể cắt tệp quá dài)
SYSTEM = ("Bạn là trợ lý cho app làm phim hoạt hình rối giấy 2D về lịch sử phong kiến Việt Nam và Trung Quốc. "
          "Chỉ trả lời bằng JSON đúng schema được yêu cầu, không giải thích.")
DENY = ["write_file(*)", "command(*)", "read_url(*)", "execute_url(*)", "download_url(*)", "mcp(*)"]

_state: dict[str, tuple[float, dict]] = {}
_models: tuple[float, list[dict]] | None = None
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_lock = threading.Lock()


def candidates() -> list[Path]:
    """Nơi agy thường nằm: đường dẫn tự chọn, PATH, chỗ trình cài chính thức đặt (%LOCALAPPDATA%\\agy\\bin)."""
    from . import settings
    out: list[Path] = []
    custom = str(settings.load().get("ai", {}).get("gemini_path") or "").strip().strip('"')
    if custom:
        out.append(Path(custom))
    for name in ("agy", "agy.exe"):
        w = shutil.which(name)
        if w:
            out.append(Path(w))
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    out.append(local / "agy" / "bin" / "agy.exe")
    return out


def executable() -> Path | None:
    for p in candidates():
        if p.is_file():
            return p
    return None


def _run(args: list[str], timeout: int = 30, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=FLAGS, stdin=kw.pop("stdin", subprocess.DEVNULL), **kw)


def _env(acct: str = MAIN) -> dict[str, str]:
    """Không dùng API key. Tài khoản thêm: thư mục hồ sơ riêng cho agy (~/.gemini/... nằm trong đó)."""
    env = os.environ.copy()
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "AGY_ADC_AUTH"):
        env.pop(k, None)
    if acct and acct != MAIN:
        d = str(accounts.dir_for("gemini", acct))
        env["USERPROFILE"] = env["HOME"] = d
    return env


def state(refresh: bool = False, acct: str = MAIN) -> dict:
    """{installed, path, version, logged_in, email} của một tài khoản — cache 60 giây.
    Email lấy từ chữ `agy login --status` in ra (nếu có) để phân biệt các tài khoản."""
    with _lock:
        c = _state.get(acct)
        if not refresh and c and time.time() - c[0] < 60:
            return dict(c[1])
    exe = executable()
    info = {"installed": exe is not None, "path": str(exe or ""), "version": "", "logged_in": False, "email": ""}
    if exe:
        try:
            r = _run([str(exe), "--version"], env=_env(acct))
            m = re.search(r"\d+\.\d+(?:\.\d+)?", r.stdout + r.stderr)
            info["version"] = m.group(0) if m else ""
            r = _run([str(exe), "login", "--status"], env=_env(acct))
            info["logged_in"] = r.returncode == 0
            m = _EMAIL.search(r.stdout + "\n" + r.stderr) if info["logged_in"] else None
            info["email"] = m.group(0) if m else ""
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning("agy state: %s", e)
    with _lock:
        _state[acct] = (time.time(), info)
    return dict(info)


def all_states(refresh: bool = False) -> list[dict]:
    """Mọi tài khoản Google đã thêm. shared_login = hai dòng cùng email (bản agy dùng chung một phiên)."""
    out = []
    for a in accounts.ids("gemini"):
        st = state(refresh, a)
        out.append({**st, "id": a, "n": accounts.number("gemini", a),
                    "logging_in": _login is not None and _login.poll() is None and _login_acct == a,
                    "login_url": _login_url if _login_acct == a else "", **accounts.status("gemini", a)})
    emails = [r["email"] for r in out if r["email"]]
    for r in out:
        r["shared_login"] = bool(r["email"]) and emails.count(r["email"]) > 1
    return out


def any_ready() -> bool:
    return any(state(False, a)["logged_in"] for a in accounts.ids("gemini"))


def ready() -> bool:
    return executable() is not None and any_ready()


def remove(acct: str) -> None:
    try:
        if state(True, acct)["logged_in"]:
            logout(acct)
    finally:
        with _lock:
            _state.pop(acct, None)
        accounts.remove("gemini", acct)


# ------------------------------------------------------------------ danh sách mô hình (agy models)
_MODEL_LINE = re.compile(r"^\s*([a-z0-9][a-z0-9.\-]*[a-z0-9])\s{2,}(\S.*?)\s*$")


def models(refresh: bool = False) -> list[dict]:
    """[{id, label}] từ `agy models` (cột 1 = mã, phần còn lại = tên hiển thị) — cache 10 phút.
    Chỉ những mô hình gói tài khoản được dùng mới chạy được; chọn sai thì agy báo lỗi chứ không tự đổi mô hình."""
    global _models
    with _lock:
        if not refresh and _models and time.time() - _models[0] < 600:
            return list(_models[1])
    exe = executable()
    acct = next((a for a in accounts.order("gemini") if state(False, a)["logged_in"]), None)
    if exe is None or acct is None:
        return []
    out: list[dict] = []
    try:
        r = _run([str(exe), "models"], timeout=60, env=_env(acct))
        for line in r.stdout.splitlines():
            m = _MODEL_LINE.match(line)
            if m and not m.group(1).startswith(("slug", "model", "id")):
                out.append({"id": m.group(1), "label": m.group(2)})
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("agy models: %s", e)
    if out:
        with _lock:
            _models = (time.time(), out)
    return out


# ------------------------------------------------------------------ đăng nhập / đăng xuất / cài đặt ngay trong app
_login: subprocess.Popen | None = None
_login_acct = ""
_login_url = ""
_install: dict = {}


def start_login(acct: str = MAIN) -> None:
    """Chạy `agy login`: agy tự mở trang đăng nhập Google chính thức trên trình duyệt. App chỉ giữ link đăng nhập
    công khai để người dùng mở lại nếu trình duyệt không tự mở."""
    global _login, _login_url, _login_acct
    exe = executable()
    if exe is None:
        raise RuntimeError("Chưa có Antigravity CLI trên máy — bấm Cài Antigravity CLI trước.")
    accounts.clear("gemini", acct)
    with _lock:
        if _login is not None and _login.poll() is None:
            _login.terminate()
        _login_url, _login_acct = "", acct
        _state.pop(acct, None)
        _login = subprocess.Popen([str(exe), "login"], env=_env(acct), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                  creationflags=FLAGS)
        threading.Thread(target=_read_login_link, args=(_login,), daemon=True).start()


def _read_login_link(proc: subprocess.Popen) -> None:
    global _login_url, _models
    if proc.stdout is None:
        return
    for line in proc.stdout:   # chỉ giữ link đăng nhập công khai của Google, không giữ log khác
        for url in re.findall(r"https://[^\s<>\"']+", line):
            if url.startswith(("https://accounts.google.com/", "https://antigravity.google/")) and proc is _login:
                _login_url = url
    with _lock:
        _state.clear()   # đăng nhập xong / huỷ -> đọc lại trạng thái (mọi dòng: phát hiện phiên dùng chung)
        _models = None


def login_info() -> dict:
    return {"logging_in": _login is not None and _login.poll() is None, "login_url": _login_url}


def logout(acct: str = MAIN) -> None:
    global _login, _login_url, _models
    exe = executable()
    if exe is None:
        return
    if _login is not None and _login.poll() is None and _login_acct == acct:
        _login.terminate()
        _login, _login_url = None, ""
    r = _run([str(exe), "logout"], timeout=60, env=_env(acct))
    with _lock:
        _state.clear()
        _models = None
    if r.returncode != 0:
        raise RuntimeError("Chưa đăng xuất được Gemini. Hãy thử lại.")


INSTALL_CMD = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "irm https://antigravity.google/cli/install.ps1 | iex"]


def start_install() -> None:
    """Cài Antigravity CLI bằng trình cài đặt chính thức của Google (vào %LOCALAPPDATA%\\agy\\bin)."""
    global _install
    if _install.get("state") == "running":
        return
    _install = {"state": "running", "message": "Đang tải và cài Antigravity CLI (trình cài đặt chính thức của Google)…"}

    def run() -> None:
        global _install
        try:
            r = subprocess.run(INSTALL_CMD, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=900, creationflags=FLAGS)
            with _lock:
                _state.clear()
            if executable() is not None:
                _install = {"state": "done", "message": "Đã cài Antigravity CLI. Bấm Đăng nhập Gemini để tiếp tục."}
            else:
                log.warning("cài agy lỗi %s: %s", r.returncode, (r.stderr or r.stdout)[-1500:])
                _install = {"state": "error", "message": "Chưa cài được Antigravity CLI. Kiểm tra mạng rồi thử lại."}
        except (OSError, subprocess.TimeoutExpired) as e:
            _install = {"state": "error", "message": f"Chưa cài được Antigravity CLI: {e}"}

    threading.Thread(target=run, daemon=True).start()


def install_info() -> dict:
    return dict(_install)


# ------------------------------------------------------------------ gọi Gemini
def _parts(text: str) -> list[str]:
    """Cắt đề bài thành các phần ≤ PART ký tự, ưu tiên cắt ở dòng trống / xuống dòng."""
    out, rest = [], text
    while len(rest) > PART:
        cut = rest.rfind("\n\n", 0, PART)
        if cut < PART // 2:
            cut = rest.rfind("\n", 0, PART)
        if cut < PART // 2:
            cut = PART
        out.append(rest[:cut])
        rest = rest[cut:].lstrip("\n")
    out.append(rest)
    return out


def generate(prompt: str, schema: dict, model: str = "", timeout: int = 900, effort: str = "",
             system: str = "") -> str:
    """Gửi prompt, nhận JSON đúng schema (chuỗi) — cùng giao diện với chatgpt.generate / claude_code.generate.
    Lần lượt các tài khoản đã thêm: tài khoản hết lượt / hết phiên / không dùng được mô hình thì xoay sang khác."""
    if executable() is None:
        raise RuntimeError("Chưa có Antigravity CLI — vào Tài khoản & Cài đặt → Gemini → Cài Antigravity CLI.")
    return accounts.call("gemini", lambda a: _generate_one(prompt, schema, model, timeout, effort, system, a))


def _generate_one(prompt: str, schema: dict, model: str, timeout: int, effort: str, system: str, acct: str) -> str:
    from .chatgpt import strict_schema
    exe = executable()
    if not state(False, acct)["logged_in"]:
        raise AccountError("Chưa đăng nhập Gemini — vào Tài khoản & Cài đặt → thẻ Gemini để đăng nhập.", cool=600)
    with tempfile.TemporaryDirectory(prefix="sutoon-gemini-") as tmp:   # thư mục trống: không có GEMINI.md/AGENTS.md
        root = Path(tmp)
        (root / "schema.json").write_text(json.dumps(strict_schema(schema), ensure_ascii=False), encoding="utf-8")
        parts = _parts((system or SYSTEM) + "\n\n" + prompt)
        names = []
        for i, txt in enumerate(parts, 1):
            name = f"de_bai_{i}_tren_{len(parts)}.md"
            (root / name).write_text(txt, encoding="utf-8")
            names.append(name)
        ask = (f"Đề bài nằm trong {len(names)} tệp ở thư mục làm việc, đọc lần lượt và đọc HẾT từng tệp: "
               + ", ".join(names) + ". Không đọc tệp nào khác, không làm gì khác. "
               "Sau đó trả lời đúng yêu cầu của đề bài bằng JSON theo schema.")
        conf = {"permissions": {"deny": DENY}, "trustedWorkspaces": [str(root)], "allowNonWorkspaceAccess": False,
                "disableSlashCommands": True}
        args = [str(exe), "-p", ask, "--output-format", "json", "--json-schema", str(root / "schema.json"),
                "--settings", json.dumps(conf, ensure_ascii=False), "--print-timeout", f"{int(timeout)}s"]
        if model.strip():
            args += ["--model", model.strip()]
        if effort in EFFORTS:
            args += ["--effort", effort]
        try:
            r = _run(args, timeout=timeout + 60, cwd=tmp, env=_env(acct))
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("Gemini quá thời gian trả lời. Hãy thử lại.") from e
    out: dict = {}
    for line in reversed((r.stdout or "").strip().splitlines()):   # phong bì JSON một dòng
        try:
            out = json.loads(line)
            break
        except ValueError:
            continue
    if r.returncode != 0 or out.get("status") != "SUCCESS" or out.get("structured_output") is None:
        err = out.get("error")
        err = json.dumps(err, ensure_ascii=False) if isinstance(err, (dict, list)) else str(err or "")
        text = (err + " " + (r.stderr or "")[-2000:]).lower()
        log.warning("agy -p lỗi %s (%s): %s", r.returncode, out.get("status"), (err + " " + (r.stderr or ""))[-1500:])
        if "eligib" in text:   # tài khoản Google chưa được dùng Antigravity: Google yêu cầu xác minh trên trình duyệt
            m = re.search(r"https://accounts\.google\.com/\S+", err + " " + (r.stderr or ""))
            raise AccountError("Tài khoản Google này chưa đủ điều kiện dùng Antigravity — cần xác minh tài khoản"
                               + (f": {m.group(0)}" if m else " (mở Antigravity CLI để xác minh)."), cool=86400)
        if any(w in text for w in ("quota", "rate limit", "resource exhausted", "resource_exhausted", "429",
                                   "usage limit", "limit reached")):
            raise AccountError("Tài khoản Gemini đã hết lượt dùng của mô hình này.")
        if any(w in text for w in ("authentication required", "not logged in", "unauthenticated", "401", "sign in",
                                   "keyring")):
            with _lock:
                _state.pop(acct, None)
            raise AccountError("Phiên Gemini đã hết hạn — hãy đăng nhập lại.", cool=86400)
        if "model" in text and any(w in text for w in ("unknown", "not available", "not found", "unsupported",
                                                        "permission")):
            raise AccountError(f"Gói của tài khoản này không dùng được mô hình “{model or 'mặc định'}”.")
        why = (err or (r.stderr or "")).strip().splitlines()
        why = why[0][:160] if why else ""
        raise RuntimeError(f"Gemini không hoàn tất (mã {r.returncode})" + (f": {why}" if why else
                           ". Kiểm tra mạng rồi thử lại."))
    return json.dumps(out["structured_output"], ensure_ascii=False)
