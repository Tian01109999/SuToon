"""Gọi Claude Code (CLI chính thức của Anthropic, người dùng tự cài và đăng nhập) để thiết kế tài nguyên.

Claude Code chạy ở chế độ không công cụ (`--tools ""`): không đọc/ghi tệp, không chạy lệnh, không MCP, không lưu phiên.
Nó chỉ trả về JSON đúng schema (`--json-schema`) — công thức để app tự vẽ, giống luồng ChatGPT/Codex.
App không đọc thông tin đăng nhập; chỉ hỏi `claude auth status` để biết đã đăng nhập và gói tài khoản.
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

log = logging.getLogger("sutoon.claude_code")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EFFORTS = ("low", "medium", "high", "xhigh", "max")
SYSTEM = ("Bạn là hoạ sĩ thiết kế tài nguyên cho phim hoạt hình rối giấy 2D về lịch sử phong kiến Việt Nam và "
          "Trung Quốc. Chỉ trả lời bằng JSON đúng schema được yêu cầu, không giải thích.")

_state: tuple[float, dict] | None = None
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


def _env() -> dict[str, str]:
    env = os.environ.copy()
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT"):   # không coi là phiên lồng nhau
        env.pop(k, None)
    return env


def state(refresh: bool = False) -> dict:
    """{installed, path, version, logged_in, plan, method} — cache 60 giây. Không trả email."""
    global _state
    with _lock:
        if not refresh and _state and time.time() - _state[0] < 60:
            return dict(_state[1])
    exe = executable()
    info = {"installed": exe is not None, "path": str(exe or ""), "version": "", "logged_in": False, "plan": "", "method": ""}
    if exe:
        try:
            r = subprocess.run([str(exe), "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=30, creationflags=FLAGS, env=_env())
            info["version"] = (r.stdout.strip().split() or [""])[0]
            r = subprocess.run([str(exe), "auth", "status", "--json"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=30, creationflags=FLAGS, env=_env())
            st = json.loads(r.stdout or "{}")
            info["logged_in"] = bool(st.get("loggedIn"))
            info["plan"] = str(st.get("planTier") or st.get("subscriptionType") or "")
            info["method"] = str(st.get("authMethod") or "")
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            log.warning("claude state: %s", e)
    with _lock:
        _state = (time.time(), info)
    return dict(info)


# ------------------------------------------------------------------ đăng nhập / đăng xuất / cài đặt ngay trong app
_login: subprocess.Popen | None = None
_login_url = ""
_install: dict = {}


def start_login() -> None:
    """Chạy `claude auth login`: Claude Code tự mở trang đăng nhập chính thức (claude.ai) trên trình duyệt và nhận phiên
    qua localhost. App chỉ giữ link đăng nhập công khai để người dùng mở lại nếu trình duyệt không tự mở."""
    global _login, _login_url, _state
    exe = executable()
    if exe is None:
        raise RuntimeError("Chưa có Claude Code trên máy — bấm Cài Claude Code trước.")
    with _lock:
        if _login is not None and _login.poll() is None:
            _login.terminate()
        _login_url, _state = "", None
        _login = subprocess.Popen([str(exe), "auth", "login", "--claudeai"], env=_env(), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace", creationflags=FLAGS)
        threading.Thread(target=_read_login_link, args=(_login,), daemon=True).start()


def _read_login_link(proc: subprocess.Popen) -> None:
    global _login_url, _state
    if proc.stdout is None:
        return
    for line in proc.stdout:   # chỉ giữ link đăng nhập công khai, không giữ log khác
        for url in re.findall(r"https://[^\s<>]+", line):
            if url.startswith(("https://claude.ai/", "https://console.anthropic.com/")) and proc is _login:
                _login_url = url
    with _lock:
        _state = None   # đăng nhập xong / huỷ -> đọc lại trạng thái


def login_info() -> dict:
    return {"logging_in": _login is not None and _login.poll() is None, "login_url": _login_url}


def logout() -> None:
    global _login, _login_url, _state
    exe = executable()
    if exe is None:
        return
    if _login is not None and _login.poll() is None:
        _login.terminate()
    _login, _login_url = None, ""
    r = subprocess.run([str(exe), "auth", "logout"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, creationflags=FLAGS, env=_env())
    with _lock:
        _state = None
    if r.returncode != 0:
        raise RuntimeError("Chưa đăng xuất được Claude. Hãy thử lại.")


INSTALL_CMD = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "irm https://claude.ai/install.ps1 | iex"]


def start_install() -> None:
    """Cài Claude Code bằng trình cài đặt chính thức của Anthropic (vào %USERPROFILE%\\.local\\bin)."""
    global _install, _state
    if _install.get("state") == "running":
        return
    _install = {"state": "running", "message": "Đang tải và cài Claude Code (trình cài đặt chính thức của Anthropic)…"}

    def run() -> None:
        global _install, _state
        try:
            r = subprocess.run(INSTALL_CMD, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=900, creationflags=FLAGS)
            with _lock:
                _state = None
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
    s = state()
    return s["installed"] and s["logged_in"]


def generate(prompt: str, schema: dict, model: str = "", timeout: int = 600, effort: str = "",
             read_files: list[tuple[str, Path]] | None = None, system: str = "") -> str:
    """Gửi prompt, nhận JSON đúng schema (chuỗi) — cùng giao diện với chatgpt.generate.

    read_files: [(tên, đường dẫn)] — chép vào thư mục làm việc tạm và chỉ cho Claude dùng công cụ Read (xem ảnh)."""
    from .chatgpt import strict_schema
    exe = executable()
    if exe is None:
        raise RuntimeError("Chưa có Claude Code — vào Tài khoản & Cài đặt → Claude → Cài Claude Code.")
    st = state()
    if not st["logged_in"]:
        raise RuntimeError("Chưa đăng nhập Claude — vào Tài khoản & Cài đặt → Đăng nhập Claude.")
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
            r = subprocess.run(args, cwd=tmp, env=_env(), input=prompt, capture_output=True, text=True, encoding="utf-8",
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
            raise RuntimeError("Tài khoản Claude đã hết lượt dùng tạm thời hoặc đang quá tải. Thử lại sau.")
        if any(w in text for w in ("not logged in", "login", "unauthorized", "401", "invalid api key")):
            with _lock:
                globals()["_state"] = None
            raise RuntimeError("Phiên Claude đã hết hạn — vào Tài khoản & Cài đặt → Đăng nhập Claude.")
        raise RuntimeError(f"Claude không hoàn tất (mã {r.returncode}). Kiểm tra mạng rồi thử lại.")
    return json.dumps(out["structured_output"], ensure_ascii=False)
