"""Gọi Claude Code (CLI chính thức của Anthropic, người dùng tự cài và đăng nhập) để thiết kế tài nguyên.

Claude Code chạy ở chế độ không công cụ (`--tools ""`): không đọc/ghi tệp, không chạy lệnh, không MCP, không lưu phiên.
Nó chỉ trả về JSON đúng schema (`--json-schema`) — công thức để app tự vẽ, giống luồng ChatGPT/Codex.
App không đọc thông tin đăng nhập; chỉ hỏi `claude auth status` để biết đã đăng nhập và gói tài khoản.
Nhiều tài khoản: tài khoản thêm có thư mục cấu hình riêng (CLAUDE_CONFIG_DIR = %LOCALAPPDATA%/SuToon/claude-accounts/<mã>);
accounts.py tự xoay sang tài khoản khác khi một tài khoản hết lượt / hết phiên.
"""
from __future__ import annotations

import glob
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

log = logging.getLogger("sutoon.claude_code")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EFFORTS = ("low", "medium", "high", "xhigh", "max")
SYSTEM = ("Bạn là hoạ sĩ thiết kế tài nguyên cho phim hoạt hình rối giấy 2D về lịch sử phong kiến Việt Nam và "
          "Trung Quốc. Chỉ trả lời bằng JSON đúng schema được yêu cầu, không giải thích.")

_state: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()


def _version_key(p: str) -> tuple:
    m = re.search(r"claude-code-(\d+)\.(\d+)\.(\d+)", p.replace("\\", "/"))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def candidates() -> list[Path]:
    """Nơi Claude Code thường nằm: đường dẫn tự chọn, PATH, bản cài native, npm, extension VS Code/Cursor/Windsurf."""
    from . import settings
    out: list[Path] = []
    custom = str(settings.load().get("ai", {}).get("claude_path") or "").strip().strip('"')
    if custom:
        out.append(Path(custom))
    for name in ("claude", "claude.exe", "claude.cmd"):
        w = shutil.which(name)
        if w:
            out.append(Path(w))
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    appdata = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    out += [home / ".local" / "bin" / "claude.exe", home / ".claude" / "local" / "claude.exe",
            appdata / "npm" / "claude.cmd"]
    ext = []
    for editor in (".vscode", ".vscode-insiders", ".cursor", ".windsurf"):
        ext += glob.glob(str(home / editor / "extensions" / "anthropic.claude-code-*" / "resources" / "native-binary" / "claude.exe"))
    out += [Path(p) for p in sorted(ext, key=_version_key, reverse=True)]
    return out


def executable() -> Path | None:
    for p in candidates():
        if p.is_file():
            return p
    return None


def _env(acct: str = MAIN) -> dict[str, str]:
    env = os.environ.copy()
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT"):   # không coi là phiên lồng nhau
        env.pop(k, None)
    if acct and acct != MAIN:        # tài khoản thêm: thư mục cấu hình + phiên đăng nhập riêng
        env["CLAUDE_CONFIG_DIR"] = str(accounts.dir_for("claude", acct))
    return env


def state(refresh: bool = False, acct: str = MAIN) -> dict:
    """{installed, path, version, logged_in, plan, method, email} của một tài khoản — cache 60 giây."""
    with _lock:
        c = _state.get(acct)
        if not refresh and c and time.time() - c[0] < 60:
            return dict(c[1])
    exe = executable()
    info = {"installed": exe is not None, "path": str(exe or ""), "version": "", "logged_in": False, "plan": "",
            "method": "", "email": ""}
    if exe:
        try:
            r = subprocess.run([str(exe), "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=30, creationflags=FLAGS, env=_env(acct))
            info["version"] = (r.stdout.strip().split() or [""])[0]
            r = subprocess.run([str(exe), "auth", "status", "--json"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=30, creationflags=FLAGS, env=_env(acct))
            st = json.loads(r.stdout or "{}")
            info["logged_in"] = bool(st.get("loggedIn"))
            info["plan"] = str(st.get("planTier") or st.get("subscriptionType") or "")
            info["method"] = str(st.get("authMethod") or "")
            info["email"] = str(st.get("email") or st.get("emailAddress") or "")   # để phân biệt các tài khoản
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            log.warning("claude state: %s", e)
    with _lock:
        _state[acct] = (time.time(), info)
    return dict(info)


def all_states(refresh: bool = False) -> list[dict]:
    """Mọi tài khoản Claude đã thêm (cho trang Tài khoản)."""
    out = []
    for a in accounts.ids("claude"):
        st = state(refresh, a)
        out.append({**st, "id": a, "n": accounts.number("claude", a),
                    "logging_in": _login is not None and _login.poll() is None and _login_acct == a,
                    "login_url": _login_url if _login_acct == a else "", **accounts.status("claude", a)})
    return out


def any_ready() -> bool:
    return any(state(False, a)["logged_in"] for a in accounts.ids("claude"))


# ------------------------------------------------------------------ đăng nhập / đăng xuất / cài đặt ngay trong app
_login: subprocess.Popen | None = None
_login_acct = ""
_login_url = ""
_install: dict = {}


def start_login(acct: str = MAIN) -> None:
    """Chạy `claude auth login`: Claude Code tự mở trang đăng nhập chính thức (claude.ai) trên trình duyệt và nhận phiên
    qua localhost. App chỉ giữ link đăng nhập công khai để người dùng mở lại nếu trình duyệt không tự mở."""
    global _login, _login_url, _login_acct
    exe = executable()
    if exe is None:
        raise RuntimeError("Chưa có Claude Code trên máy — bấm Cài Claude Code trước.")
    accounts.clear("claude", acct)
    with _lock:
        if _login is not None and _login.poll() is None:
            _login.terminate()
        _login_url, _login_acct = "", acct
        _state.pop(acct, None)
        _login = subprocess.Popen([str(exe), "auth", "login", "--claudeai"], env=_env(acct), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace", creationflags=FLAGS)
        threading.Thread(target=_read_login_link, args=(_login,), daemon=True).start()


def _read_login_link(proc: subprocess.Popen) -> None:
    global _login_url
    if proc.stdout is None:
        return
    for line in proc.stdout:   # chỉ giữ link đăng nhập công khai, không giữ log khác
        for url in re.findall(r"https://[^\s<>]+", line):
            if url.startswith(("https://claude.ai/", "https://console.anthropic.com/")) and proc is _login:
                _login_url = url
    with _lock:
        _state.pop(_login_acct, None)   # đăng nhập xong / huỷ -> đọc lại trạng thái


def login_info() -> dict:
    return {"logging_in": _login is not None and _login.poll() is None, "login_url": _login_url}


def logout(acct: str = MAIN) -> None:
    global _login, _login_url
    exe = executable()
    if exe is None:
        return
    if _login is not None and _login.poll() is None and _login_acct == acct:
        _login.terminate()
        _login, _login_url = None, ""
    r = subprocess.run([str(exe), "auth", "logout"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, creationflags=FLAGS, env=_env(acct))
    with _lock:
        _state.pop(acct, None)
    if r.returncode != 0:
        raise RuntimeError("Chưa đăng xuất được Claude. Hãy thử lại.")


def remove(acct: str) -> None:
    try:
        if state(True, acct)["logged_in"]:
            logout(acct)
    finally:
        with _lock:
            _state.pop(acct, None)
        accounts.remove("claude", acct)


INSTALL_CMD = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "irm https://claude.ai/install.ps1 | iex"]


def start_install() -> None:
    """Cài Claude Code bằng trình cài đặt chính thức của Anthropic (vào %USERPROFILE%\\.local\\bin)."""
    global _install
    if _install.get("state") == "running":
        return
    _install = {"state": "running", "message": "Đang tải và cài Claude Code (trình cài đặt chính thức của Anthropic)…"}

    def run() -> None:
        global _install
        try:
            r = subprocess.run(INSTALL_CMD, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=900, creationflags=FLAGS)
            with _lock:
                _state.clear()
            if executable() is not None:
                _install = {"state": "done", "message": "Đã cài Claude Code. Bấm Đăng nhập Claude để tiếp tục."}
            else:
                log.warning("cài claude lỗi %s: %s", r.returncode, (r.stderr or r.stdout)[-1500:])
                _install = {"state": "error", "message": "Chưa cài được Claude Code. Kiểm tra mạng rồi thử lại."}
        except (OSError, subprocess.TimeoutExpired) as e:
            _install = {"state": "error", "message": f"Chưa cài được Claude Code: {e}"}

    threading.Thread(target=run, daemon=True).start()


def install_info() -> dict:
    return dict(_install)


def ready() -> bool:
    return executable() is not None and any_ready()


def generate(prompt: str, schema: dict, model: str = "", timeout: int = 600, effort: str = "",
             read_files: list[tuple[str, Path]] | None = None, system: str = "") -> str:
    """Gửi prompt, nhận JSON đúng schema (chuỗi) — cùng giao diện với chatgpt.generate.
    Lần lượt các tài khoản đã thêm: tài khoản hết lượt / hết phiên thì xoay sang tài khoản khác.

    read_files: [(tên, đường dẫn)] — chép vào thư mục làm việc tạm và chỉ cho Claude dùng công cụ Read (xem ảnh)."""
    if executable() is None:
        raise RuntimeError("Chưa có Claude Code — vào Tài khoản & Cài đặt → Claude → Cài Claude Code.")
    return accounts.call("claude", lambda a: _generate_one(prompt, schema, model, timeout, effort, read_files, system, a))


def _generate_one(prompt: str, schema: dict, model: str, timeout: int, effort: str,
                  read_files: list[tuple[str, Path]] | None, system: str, acct: str) -> str:
    from .chatgpt import strict_schema
    exe = executable()
    if not state(False, acct)["logged_in"]:
        raise AccountError("Chưa đăng nhập Claude — vào Tài khoản & Cài đặt → thẻ Claude để đăng nhập.", cool=600)
    args = [str(exe), "-p", "--output-format", "json", "--json-schema", json.dumps(strict_schema(schema), ensure_ascii=False),
            "--tools", "Read" if read_files else "", "--strict-mcp-config", "--no-session-persistence",
            "--system-prompt", system or SYSTEM]
    if read_files:
        args += ["--allowedTools", "Read"]
    if model.strip():
        args += ["--model", model.strip()]
    if effort in EFFORTS:
        args += ["--effort", effort]
    with tempfile.TemporaryDirectory(prefix="sutoon-claude-") as tmp:   # thư mục trống: không có CLAUDE.md/dự án nào
        for name, src in read_files or []:
            shutil.copyfile(src, Path(tmp) / name)
        try:
            r = subprocess.run(args, cwd=tmp, env=_env(acct), input=prompt, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=timeout, creationflags=FLAGS)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("Claude quá thời gian trả lời. Hãy thử lại.") from e
    try:
        out = json.loads(r.stdout or "{}")
    except ValueError:
        out = {}
    if r.returncode != 0 or out.get("is_error") or out.get("structured_output") is None:
        text = (str(out.get("result") or "") + r.stderr + r.stdout[-500:]).lower()
        log.warning("claude -p lỗi %s: %s", r.returncode, (str(out.get("result") or "") + r.stderr)[-1500:])
        if any(w in text for w in ("usage limit", "rate limit", "limit reached", "quota", "overloaded")):
            raise AccountError("Tài khoản Claude đã hết lượt dùng tạm thời hoặc đang quá tải.")
        if any(w in text for w in ("not logged in", "login", "unauthorized", "401", "invalid api key")):
            with _lock:
                _state.pop(acct, None)
            raise AccountError("Phiên Claude đã hết hạn — hãy đăng nhập lại.", cool=86400)
        raise RuntimeError(f"Claude không hoàn tất (mã {r.returncode}). Kiểm tra mạng rồi thử lại.")
    return json.dumps(out["structured_output"], ensure_ascii=False)
