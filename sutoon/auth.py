"""Đăng nhập SửToon bằng tài khoản 24Media (cùng hệ tài khoản với 24Media SRT Translator).

Tài khoản do chủ dự án tạo và cấp quyền trong "24Media Account Manager": Firebase Authentication (email/mật khẩu)
của dự án `media-srt-translator` + Firestore `app_access/<uid>.enabled == true`. Mỗi tài khoản gắn với 1 PC qua
`app_devices/<uid>` (mã băm MachineGuid — cùng công thức với SRT Translator, nên một PC đã liên kết dùng được cả hai app).

- Không lưu mật khẩu. "Ghi nhớ" chỉ lưu refresh token, mã hoá bằng Windows DPAPI theo tài khoản Windows hiện tại
  (%LOCALAPPDATA%/SuToon/login.dat).
- App đang mở kiểm tra lại quyền khoảng 5 phút một lần; bị thu hồi thì khoá ngay, mất mạng liên tục ~15 phút thì khoá.
- Cấu hình Firebase (project_id + Web API key — cấu hình công khai của app, không phải khoá quản trị) ở auth_config.json.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

log = logging.getLogger("sutoon.auth")
CONFIG = Path(__file__).with_name("auth_config.json")
RECHECK = 300          # giây giữa hai lần kiểm tra quyền khi app đang mở
OFFLINE_GRACE = 900    # mất mạng liên tục quá lâu thì khoá


class AuthError(Exception):
    """Lỗi đăng nhập hiển thị được cho người dùng."""


class AccessDenied(AuthError):
    pass


class NetworkUnavailable(AuthError):
    pass


class _Missing(Exception):
    pass


class _Race(Exception):
    pass


@dataclass(frozen=True)
class Session:
    uid: str
    email: str
    id_token: str
    refresh_token: str


def _config() -> tuple[str, str]:
    try:
        d = json.loads(CONFIG.read_text(encoding="utf-8"))
        pid, key = str(d["project_id"]).strip(), str(d["api_key"]).strip()
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise AuthError("App chưa được cấu hình đăng nhập. Hãy liên hệ quản trị viên.") from e
    if not pid or not key:
        raise AuthError("Cấu hình đăng nhập chưa đầy đủ. Hãy liên hệ quản trị viên.")
    return pid, key


# ------------------------------------------------------------------ gọi Firebase (REST)
def _req(url: str, *, body: dict | None = None, form: dict | None = None, token: str | None = None) -> dict[str, Any]:
    headers, data = {"Accept": "application/json"}, None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
    elif form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urlencode(form).encode("ascii")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urlopen(Request(url, data=data, headers=headers), timeout=20) as r:
            out = json.load(r)
    except HTTPError as e:
        try:
            code = json.loads(e.read(65536).decode("utf-8")).get("error", {}).get("message", "")
        except (UnicodeDecodeError, ValueError, AttributeError):
            code = ""
        fs = "firestore.googleapis.com" in url
        if fs and "/documents/app_devices" in url:
            if e.code == 404:
                raise _Missing from e
            if e.code == 409:
                raise _Race from e
        if fs and e.code in (403, 404):
            raise AccessDenied("Tài khoản chưa được cấp quyền dùng app hoặc đã bị khoá.") from e
        if code in {"EMAIL_NOT_FOUND", "INVALID_PASSWORD", "INVALID_LOGIN_CREDENTIALS", "MISSING_PASSWORD", "INVALID_EMAIL"}:
            raise AuthError("Email hoặc mật khẩu không đúng.") from e
        if code in {"USER_DISABLED", "USER_NOT_FOUND", "TOKEN_EXPIRED", "INVALID_REFRESH_TOKEN"}:
            raise AccessDenied("Tài khoản đã bị khoá hoặc thu hồi. Hãy liên hệ quản trị viên.") from e
        if code.startswith("TOO_MANY_ATTEMPTS"):
            raise AuthError("Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau.") from e
        if e.code >= 500:
            raise NetworkUnavailable("Dịch vụ đăng nhập đang gián đoạn. Vui lòng thử lại sau.") from e
        raise AuthError("Không xác minh được tài khoản. Vui lòng thử lại sau.") from e
    except (URLError, TimeoutError, OSError) as e:
        raise NetworkUnavailable("Không kết nối được dịch vụ đăng nhập. Hãy kiểm tra Internet.") from e
    if not isinstance(out, dict):
        raise AuthError("Dịch vụ đăng nhập trả về dữ liệu không hợp lệ.")
    return out


def _device_hash() -> str:
    """Mã băm MachineGuid của Windows (không gửi mã gốc). Cùng công thức với 24Media SRT Translator."""
    if os.name != "nt":
        raise AuthError("Đăng nhập này chỉ hỗ trợ Windows.")
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            guid, _ = winreg.QueryValueEx(k, "MachineGuid")
    except OSError as e:
        raise AuthError("Không xác định được PC này. Hãy liên hệ quản trị viên.") from e
    if not isinstance(guid, str) or not guid.strip():
        raise AuthError("Không xác định được PC này. Hãy liên hệ quản trị viên.")
    return hashlib.sha256(("24media-srt-device-v1:" + guid.strip().casefold()).encode("utf-8")).hexdigest()


def _docs(pid: str) -> str:
    return f"https://firestore.googleapis.com/v1/projects/{quote(pid, safe='')}/databases/(default)/documents"


def _check_device(pid: str, uid: str, token: str) -> None:
    url = _docs(pid) + "/app_devices/" + quote(uid, safe="")
    mine = _device_hash()

    def read() -> str:
        v = _req(url, token=token).get("fields", {}).get("device_hash", {}).get("stringValue")
        if not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}", v):
            raise AccessDenied("Bản ghi PC của tài khoản không hợp lệ. Hãy liên hệ quản trị viên.")
        return v

    try:
        have = read()
    except _Missing:
        try:
            _req(_docs(pid) + "/app_devices?" + urlencode({"documentId": uid}),
                 body={"fields": {"device_hash": {"stringValue": mine}}}, token=token)
            return
        except _Race:
            have = read()
    if have != mine:
        raise AccessDenied("Tài khoản này đã được liên kết với một PC khác. Hãy liên hệ quản trị viên để chuyển PC.")


def _check_access(pid: str, uid: str, token: str) -> None:
    doc = _req(_docs(pid) + "/app_access/" + quote(uid, safe=""), token=token)
    if doc.get("fields", {}).get("enabled", {}).get("booleanValue") is not True:
        raise AccessDenied("Tài khoản chưa được cấp quyền dùng app hoặc đã bị khoá.")
    _check_device(pid, uid, token)


def sign_in(email: str, password: str) -> Session:
    pid, key = _config()
    r = _req("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=" + quote(key),
             body={"email": email, "password": password, "returnSecureToken": True})
    uid, tok, ref = r.get("localId"), r.get("idToken"), r.get("refreshToken")
    if not all(isinstance(v, str) and v for v in (uid, tok, ref)):
        raise AuthError("Dịch vụ đăng nhập trả về dữ liệu không hợp lệ.")
    _check_access(pid, uid, tok)
    return Session(uid, str(r.get("email") or email), tok, ref)


def refresh(s: Session) -> Session:
    pid, key = _config()
    r = _req("https://securetoken.googleapis.com/v1/token?key=" + quote(key),
             form={"grant_type": "refresh_token", "refresh_token": s.refresh_token})
    uid, tok, ref = r.get("user_id"), r.get("id_token"), r.get("refresh_token")
    if uid != s.uid or not isinstance(tok, str) or not tok or not isinstance(ref, str) or not ref:
        raise AccessDenied("Phiên đăng nhập không còn hợp lệ. Hãy đăng nhập lại.")
    _check_access(pid, uid, tok)
    return Session(uid, s.email, tok, ref)


# ------------------------------------------------------------------ ghi nhớ đăng nhập (Windows DPAPI)
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi(value: bytes, decrypt: bool = False) -> bytes:
    crypt32, kernel32 = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(value, len(value))
    src, out = _Blob(len(value), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), _Blob()
    if decrypt:
        ok = crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out))
    else:
        ok = crypt32.CryptProtectData(ctypes.byref(src), ctypes.c_wchar_p("SuToon login"), None, None, None, 0,
                                      ctypes.byref(out))
    if not ok:
        raise OSError("DPAPI lỗi")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _saved_file() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return base / "SuToon" / "login.dat"


def _saved() -> list[dict]:
    f = _saved_file()
    try:
        d = json.loads(_dpapi(f.read_bytes(), decrypt=True)) if f.is_file() else []
    except (OSError, ValueError):
        return []
    pid = _config()[0] if CONFIG.is_file() else ""
    return [x for x in d if isinstance(x, dict) and x.get("project_id") == pid
            and all(isinstance(x.get(k), str) and x[k] for k in ("uid", "email", "refresh_token"))] \
        if isinstance(d, list) else []


def _write_saved(items: list[dict]) -> None:
    f = _saved_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(_dpapi(json.dumps(items, ensure_ascii=False).encode("utf-8")))
    os.replace(tmp, f)


def _remember(s: Session) -> None:
    pid = _config()[0]
    items = [x for x in _saved() if x["uid"] != s.uid]
    items.append({"project_id": pid, "uid": s.uid, "email": s.email, "refresh_token": s.refresh_token,
                  "last_used": time.time()})
    try:
        _write_saved(items)
    except OSError:
        log.warning("Không lưu được đăng nhập", exc_info=True)


def _forget(uid: str) -> None:
    items = _saved()
    keep = [x for x in items if x["uid"] != uid]
    if len(keep) != len(items):
        try:
            _write_saved(keep)
        except OSError:
            log.warning("Không xoá được đăng nhập đã lưu", exc_info=True)


# ------------------------------------------------------------------ trạng thái trong tiến trình server
_lock = threading.RLock()
_st: dict[str, Any] = {"session": None, "remember": False, "message": "", "tried": set(), "offline_since": None,
                       "monitor": False}


def ok() -> bool:
    return _st["session"] is not None


def _set(s: Session | None, remember: bool = False, message: str = "") -> None:
    _st.update(session=s, remember=remember, message=message, offline_since=None)
    if s is not None and remember:
        _remember(s)
    _start_monitor()


def status() -> dict:
    """Trạng thái cho UI. Lần đầu (chưa đăng nhập) tự thử mở phiên đã ghi nhớ gần nhất."""
    with _lock:
        if _st["session"] is None:
            for rec in sorted(_saved(), key=lambda x: x.get("last_used", 0), reverse=True)[:1]:
                if rec["uid"] in _st["tried"]:
                    continue
                _st["tried"].add(rec["uid"])
                try:
                    _set(refresh(Session(rec["uid"], rec["email"], "", rec["refresh_token"])), remember=True)
                except AccessDenied as e:
                    _forget(rec["uid"])
                    _st["message"] = str(e)
                except AuthError as e:
                    _st["message"] = str(e)
        s = _st["session"]
        return {"logged_in": s is not None, "email": s.email if s else "", "remember": bool(_st["remember"]),
                "message": _st["message"], "saved": [x["email"] for x in _saved()]}


def login(email: str, password: str, remember: bool) -> dict:
    email = (email or "").strip()
    if not email or not password:
        raise AuthError("Hãy nhập email và mật khẩu.")
    with _lock:
        _set(sign_in(email, password), remember=remember)
        if not remember:
            _forget(_st["session"].uid)
    return status()


def logout(forget: bool = True) -> dict:
    with _lock:
        s = _st["session"]
        if s and forget:
            _forget(s.uid)
        if s:
            _st["tried"].add(s.uid)
        _st.update(session=None, message="")
    return status()


def _start_monitor() -> None:
    if _st["monitor"]:
        return
    _st["monitor"] = True
    threading.Thread(target=_monitor, name="sutoon-auth", daemon=True).start()


def _monitor() -> None:
    while True:
        time.sleep(RECHECK)
        with _lock:
            s = _st["session"]
            if s is None:
                continue
            try:
                ns = refresh(s)
                _st.update(session=ns, offline_since=None)
                if _st["remember"]:
                    _remember(ns)
            except NetworkUnavailable as e:
                _st["offline_since"] = _st["offline_since"] or time.time()
                if time.time() - _st["offline_since"] > OFFLINE_GRACE:
                    _st.update(session=None, message=str(e))
            except AuthError as e:
                if isinstance(e, AccessDenied):
                    _forget(s.uid)
                _st.update(session=None, message=str(e))
