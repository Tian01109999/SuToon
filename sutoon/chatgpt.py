"""Đăng nhập ChatGPT (OAuth trên trình duyệt) và gọi GPT qua Codex CLI chính thức của OpenAI (runtime/codex).

Codex tự giữ trạng thái OAuth/PKCE, lưu và làm mới phiên trong CODEX_HOME riêng của app — mỗi tài khoản một thư mục
(tài khoản đầu: %LOCALAPPDATA%/SuToon/chatgpt-account; tài khoản thêm: …/SuToon/chatgpt-accounts/<mã>). App KHÔNG đọc
hay chép tệp thông tin đăng nhập; chỉ hỏi Codex email/gói tài khoản để hiển thị. Nhiều tài khoản: accounts.py tự xoay
sang tài khoản khác khi một tài khoản hết lượt / hết phiên.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from . import accounts
from .accounts import MAIN, AccountError
from .paths import RUNTIME

log = logging.getLogger("sutoon.chatgpt")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PLAN_NAMES = {"free": "Free", "go": "Go", "plus": "Plus", "pro": "Pro", "team": "Team", "business": "Business",
              "enterprise": "Enterprise", "edu": "Edu"}

_login: subprocess.Popen | None = None
_login_acct = ""
_login_url = ""
_lock = threading.Lock()
_account: dict[str, dict] = {}
_account_lock = threading.Lock()


def executable() -> Path:
    exe = RUNTIME / "codex" / "codex.exe"
    if not exe.is_file():
        raise RuntimeError("Thiếu bộ kết nối ChatGPT (runtime/codex/codex.exe).")
    return exe


def home(acct: str = MAIN) -> Path:
    if acct and acct != MAIN:
        return accounts.dir_for("chatgpt", acct)
    base = accounts.base() / "chatgpt-account"
    base.mkdir(parents=True, exist_ok=True)
    return base


def environment(acct: str = MAIN) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL"):
        env.pop(key, None)
    env["CODEX_HOME"] = str(home(acct))
    return env


def command(*args: str) -> list[str]:
    return [str(executable()), "-c", 'forced_login_method="chatgpt"', "-c", 'cli_auth_credentials_store="auto"', *args]


def _connected_one(acct: str) -> bool:
    for timeout in (15, 40):
        try:
            r = subprocess.run(command("login", "status"), env=environment(acct), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout, creationflags=FLAGS)
            return r.returncode == 0 and "chatgpt" in (r.stdout + r.stderr).lower()
        except subprocess.TimeoutExpired:
            continue
        except (OSError, RuntimeError):
            return False
    return False


def connected(acct: str | None = None) -> bool:
    """acct = None: có ít nhất một tài khoản đã đăng nhập."""
    if acct is not None:
        return _connected_one(acct)
    return any(_connected_one(a) for a in accounts.order("chatgpt"))


def _read_account(acct: str, timeout: float = 25.0) -> dict | None:
    """Hỏi Codex app-server (`account/read`) tài khoản đang đăng nhập — chỉ lấy email/gói/workspace."""
    errs: list[str] = []
    res = _app_server("account/read", {"refreshToken": False}, acct, timeout, errs)
    if errs:
        return {"error": errs[0]}
    acc = (res or {}).get("account") or {}
    if acc.get("type") != "chatgpt":
        return None
    return {"email": str(acc.get("email") or ""), "plan": str(acc.get("planType") or ""),
            "workspace": str(acc.get("workspaceName") or "")}


def account(acct: str = MAIN) -> dict | None:
    with _account_lock:
        if acct not in _account:
            try:
                info = _read_account(acct) or {}
            except (OSError, RuntimeError):
                return None
            if not info.get("email"):
                return info or None   # lỗi / chưa đọc được: không giữ lại, lần sau hỏi lại
            _account[acct] = info
        return _account[acct]


def _one_state(acct: str) -> dict:
    ok = _connected_one(acct)
    if not ok:
        with _account_lock:
            _account.pop(acct, None)
    info = account(acct) if ok else None
    err = (info or {}).get("error", "")
    if err and re.search(r"revoked|sign in again|log ?in again|401|expired", err, re.I):
        # Codex vẫn còn tệp đăng nhập (login status = có) nhưng OpenAI đã thu hồi phiên -> thực chất là chưa đăng nhập
        ok = False
        if not accounts.status("chatgpt", acct)["error"]:
            accounts.fail("chatgpt", acct, "Phiên đăng nhập ChatGPT đã hết hạn hoặc bị thu hồi — bấm Đăng nhập lại.")
    plan = (info or {}).get("plan", "")
    return {"id": acct, "n": accounts.number("chatgpt", acct), "connected": ok, "email": (info or {}).get("email", ""),
            "plan": PLAN_NAMES.get(plan.lower(), plan.title()) if plan else "",
            "logging_in": _login is not None and _login.poll() is None and _login_acct == acct,
            "login_url": _login_url if _login_acct == acct else "", **accounts.status("chatgpt", acct)}


def state() -> dict:
    """Cho trang Tài khoản: {connected, email, plan, logging_in, login_url, accounts: [...]}.
    Các trường ngoài cùng = tài khoản đang dùng (hoặc tài khoản đầu tiên đã đăng nhập)."""
    rows = [_one_state(a) for a in accounts.ids("chatgpt")]
    cur = next((r for r in rows if r["active"] and r["connected"]), None) or next((r for r in rows if r["connected"]), None) \
        or rows[0]
    return {**{k: cur[k] for k in ("connected", "email", "plan")},
            "logging_in": any(r["logging_in"] for r in rows), "login_url": _login_url, "accounts": rows}


def start_login(acct: str = MAIN) -> None:
    """Chạy `codex login` cho một tài khoản: Codex mở trang đăng nhập ChatGPT trên trình duyệt và tự nhận phiên."""
    global _login, _login_url, _login_acct
    with _lock:
        if _login is not None and _login.poll() is None:
            _login.terminate()
            try:
                _login.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        _login_url, _login_acct = "", acct
        with _account_lock:
            _account.pop(acct, None)
        accounts.clear("chatgpt", acct)
        _login = subprocess.Popen(command("login"), env=environment(acct), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                  creationflags=FLAGS)
        threading.Thread(target=_read_login_link, args=(_login,), daemon=True).start()


def _read_login_link(proc: subprocess.Popen) -> None:
    global _login_url
    if proc.stdout is None:
        return
    for line in proc.stdout:   # chỉ giữ link đăng nhập công khai, không giữ log khác
        for url in re.findall(r"https://[^\s<>]+", line):
            if urlsplit(url).hostname in ("auth.openai.com", "chatgpt.com") and proc is _login:
                _login_url = url
    with _account_lock:
        _account.pop(_login_acct, None)


def logout(acct: str = MAIN) -> None:
    global _login, _login_url
    with _lock:
        if _login is not None and _login.poll() is None and _login_acct == acct:
            _login.terminate()
            _login, _login_url = None, ""
        r = subprocess.run(command("logout"), env=environment(acct), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30, creationflags=FLAGS)
        if r.returncode != 0:
            raise RuntimeError("Chưa đăng xuất được ChatGPT. Hãy thử lại.")
    with _account_lock:
        _account.pop(acct, None)


def remove(acct: str) -> None:
    try:
        if _connected_one(acct):
            logout(acct)
    finally:
        with _account_lock:
            _account.pop(acct, None)
        accounts.remove("chatgpt", acct)


def strict_schema(schema: dict) -> dict:
    out = copy.deepcopy(schema)

    def visit(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            for v in node.values():
                visit(v)
        elif isinstance(node, list):
            for v in node:
                visit(v)
    visit(out)
    return out


_models: tuple[float, list[dict]] | None = None
_models_lock = threading.Lock()
EFFORT_VI = {"minimal": "Tối thiểu", "low": "Nhanh", "medium": "Vừa", "high": "Kỹ", "xhigh": "Rất kỹ", "max": "Tối đa"}


def _app_server(method: str, params: dict, acct: str = MAIN, timeout: float = 40.0,
                errors: list | None = None) -> dict | None:
    """Gọi một phương thức của Codex app-server (JSON-RPC qua stdin/stdout). Lỗi máy chủ trả -> thêm vào `errors`."""
    proc = subprocess.Popen(command("app-server"), env=environment(acct), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", creationflags=FLAGS)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        def send(msg: dict) -> None:
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "sutoon", "version": "1"}}})
        send({"method": "initialized"})
        send({"id": 2, "method": method, "params": params})
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == 2:
                if errors is not None and msg.get("error"):
                    errors.append(str(msg["error"].get("message") or msg["error"]))
                return msg.get("result")
        return None
    except OSError:
        return None
    finally:
        timer.cancel()
        try:
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass


def models(refresh: bool = False) -> list[dict]:
    """Mô hình tài khoản ChatGPT đang dùng được (Codex `model/list`), cache 10 phút.

    [{id, name, description, default, efforts: [{id, label, description}], default_effort}]
    """
    global _models
    import time
    with _models_lock:
        if not refresh and _models and time.time() - _models[0] < 600:
            return _models[1]
    acct = next((a for a in accounts.order("chatgpt") if _connected_one(a)), MAIN)
    res = _app_server("model/list", {}, acct) or {}
    out = []
    for m in res.get("data") or []:
        if m.get("hidden"):
            continue
        efforts = [{"id": e.get("reasoningEffort"), "label": EFFORT_VI.get(e.get("reasoningEffort"), e.get("reasoningEffort")),
                    "description": e.get("description", "")}
                   for e in m.get("supportedReasoningEfforts") or [] if e.get("reasoningEffort") in EFFORT_VI]
        out.append({"id": m.get("model") or m.get("id"), "name": m.get("displayName") or m.get("id"),
                    "description": m.get("description", ""), "default": bool(m.get("isDefault")),
                    "efforts": efforts, "default_effort": m.get("defaultReasoningEffort") or ""})
    if out:
        with _models_lock:
            _models = (time.time(), out)
    return out


def generate(prompt: str, schema: dict, model: str = "", timeout: int = 900, effort: str = "") -> str:
    """Gửi prompt, nhận JSON đúng schema (chuỗi). Lần lượt các tài khoản đã thêm: tài khoản lỗi thì xoay sang khác."""
    return accounts.call("chatgpt", lambda a: _generate_one(prompt, schema, model, timeout, effort, a))


def _generate_one(prompt: str, schema: dict, model: str, timeout: int, effort: str, acct: str) -> str:
    """Codex chạy read-only, tắt công cụ/duyệt web."""
    if not _connected_one(acct):
        raise AccountError("Chưa đăng nhập ChatGPT — vào Tài khoản & Cài đặt → thẻ ChatGPT để đăng nhập.", cool=600)
    with tempfile.TemporaryDirectory(prefix="sutoon-gpt-") as tmp:
        root = Path(tmp)
        sch, out = root / "schema.json", root / "out.json"
        sch.write_text(json.dumps(strict_schema(schema), ensure_ascii=False), encoding="utf-8")
        args = command("exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                       "--disable", "shell_tool", "--disable", "apps", "--disable", "plugins",
                       "--disable", "multi_agent", "--disable", "multi_agent_v2", "-c", 'web_search="disabled"',
                       "--output-schema", str(sch), "--output-last-message", str(out), "--color", "never")
        if model.strip():
            args += ["--model", model.strip()]
        if effort in EFFORT_VI:
            args += ["-c", f'model_reasoning_effort="{effort}"']
        args.append("-")
        try:
            r = subprocess.run(args, cwd=root, env=environment(acct), input=prompt, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout, creationflags=FLAGS)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("ChatGPT quá thời gian trả lời. Kịch bản vẫn được giữ; hãy thử lại.") from e
        if r.returncode != 0:
            text = (r.stderr + r.stdout).lower()
            log.warning("codex exec lỗi %s: %s", r.returncode, (r.stderr or r.stdout)[-1500:])
            if any(w in text for w in ("usage limit", "rate limit", "quota", "too many requests")):
                raise AccountError("Tài khoản ChatGPT đã hết lượt dùng tạm thời.")
            if any(w in text for w in ("unauthorized", "401", "login required", "not logged")):
                with _account_lock:
                    _account.pop(acct, None)
                raise AccountError("Phiên ChatGPT đã hết hạn — hãy đăng nhập lại.", cool=86400)
            raise RuntimeError(f"ChatGPT không hoàn tất (mã {r.returncode}). Kiểm tra mạng rồi thử lại.")
        if not out.is_file():
            raise RuntimeError("ChatGPT chưa trả về kết quả. Hãy thử lại.")
        return out.read_text(encoding="utf-8")
