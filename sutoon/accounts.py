"""Nhiều tài khoản cho mỗi bộ AI (ChatGPT, Claude, Gemini) và tự xoay khi một tài khoản lỗi.

Mỗi tài khoản đăng nhập có thư mục phiên riêng (CODEX_HOME / CLAUDE_CONFIG_DIR) do CLI chính thức tự quản; app không
đọc thông tin đăng nhập trong đó. Tài khoản "main" là tài khoản có từ trước (giữ nguyên chỗ lưu cũ).
Gemini: "main" = tài khoản Google đăng nhập trong Antigravity CLI; tài khoản thêm = API key (Google AI Studio).

Danh sách lưu ở %LOCALAPPDATA%/SuToon/ai-accounts.json (ngoài thư mục dự án). Lỗi gần nhất của từng tài khoản
chỉ giữ trong bộ nhớ để hiện trên trang Tài khoản.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Callable, TypeVar

log = logging.getLogger("sutoon.accounts")
PROVIDERS = {"chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini"}
MAIN = "main"
MAX = 10
T = TypeVar("T")

_lock = threading.RLock()
_status: dict[tuple[str, str], dict] = {}     # (bộ AI, mã tài khoản) -> {error, at, until}
_last_ok: dict[str, str] = {}                 # bộ AI -> tài khoản chạy được gần nhất (dùng trước)


class AccountError(RuntimeError):
    """Lỗi của riêng một tài khoản (hết lượt, hết phiên, chưa đăng nhập, gói không dùng được mô hình):
    thử tài khoản khác. `cool` = số giây xếp tài khoản này xuống cuối hàng."""

    def __init__(self, msg: str, cool: float = 1800.0) -> None:
        super().__init__(msg)
        self.cool = cool


def base() -> Path:
    from .paths import RUNTIME
    p = Path(os.environ.get("LOCALAPPDATA") or str(RUNTIME)) / "SuToon"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _file() -> Path:
    return base() / "ai-accounts.json"


def _load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    out = {}
    for prov in PROVIDERS:
        rows = [r for r in d.get(prov) or [] if isinstance(r, dict) and r.get("id") and r["id"] != MAIN]
        out[prov] = [{"id": MAIN}] + rows
    return out


def _save(d: dict) -> None:
    f = _file()
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: [r for r in v if r["id"] != MAIN] for k, v in d.items()}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(f)


def rows(prov: str) -> list[dict]:
    with _lock:
        return [dict(r) for r in _load()[prov]]


def ids(prov: str) -> list[str]:
    return [r["id"] for r in rows(prov)]


def get(prov: str, aid: str) -> dict | None:
    return next((r for r in rows(prov) if r["id"] == aid), None)


def dir_for(prov: str, aid: str) -> Path:
    p = base() / f"{prov}-accounts" / aid
    p.mkdir(parents=True, exist_ok=True)
    return p


def add(prov: str, **fields) -> str:
    """Thêm tài khoản (chưa đăng nhập) -> mã mới."""
    with _lock:
        d = _load()
        if len(d[prov]) >= MAX:
            raise RuntimeError(f"Mỗi bộ AI tối đa {MAX} tài khoản.")
        n = 2
        used = {r["id"] for r in d[prov]}
        while f"a{n}" in used:
            n += 1
        aid = f"a{n}"
        d[prov].append({"id": aid, **{k: v for k, v in fields.items() if v not in (None, "")}})
        _save(d)
        return aid


def remove(prov: str, aid: str) -> None:
    """Bỏ một tài khoản thêm (tài khoản chính chỉ đăng xuất được). Xoá luôn thư mục phiên của nó."""
    if aid == MAIN:
        raise RuntimeError("Tài khoản đầu tiên không xoá được — bấm Đăng xuất nếu không dùng nữa.")
    with _lock:
        d = _load()
        d[prov] = [r for r in d[prov] if r["id"] != aid]
        _save(d)
        _status.pop((prov, aid), None)
        if _last_ok.get(prov) == aid:
            _last_ok.pop(prov, None)
    shutil.rmtree(base() / f"{prov}-accounts" / aid, ignore_errors=True)


def number(prov: str, aid: str) -> int:
    i = ids(prov)
    return i.index(aid) + 1 if aid in i else 0


# ------------------------------------------------------------------ lỗi + xoay tài khoản
def status(prov: str, aid: str) -> dict:
    """{error, at, cooling, active} cho giao diện."""
    with _lock:
        s = dict(_status.get((prov, aid)) or {})
        active = _last_ok.get(prov) == aid
    return {"error": s.get("error", ""), "error_at": s.get("at", 0), "cooling": s.get("until", 0) > time.time(),
            "active": active}


def fail(prov: str, aid: str, msg: str) -> None:
    """Ghi lỗi cho một tài khoản (không làm nó tạm nghỉ) — vd đăng nhập xong nhưng tài khoản không đủ điều kiện."""
    with _lock:
        _status[(prov, aid)] = {"error": msg, "at": time.time(), "until": 0}


def clear(prov: str, aid: str) -> None:
    """Đăng nhập lại / sửa key xong: xoá lỗi cũ."""
    with _lock:
        _status.pop((prov, aid), None)


def order(prov: str) -> list[str]:
    """Thứ tự thử: tài khoản chạy được gần nhất trước, rồi theo danh sách; tài khoản vừa lỗi xuống cuối."""
    now = time.time()
    with _lock:
        lst = ids(prov)
        last = _last_ok.get(prov)
        if last in lst:
            lst.remove(last)
            lst.insert(0, last)
        cool = [a for a in lst if (_status.get((prov, a)) or {}).get("until", 0) > now]
    return [a for a in lst if a not in cool] + cool


def call(prov: str, fn: Callable[[str], T]) -> T:
    """Chạy fn(mã tài khoản) lần lượt trên các tài khoản cho tới khi một tài khoản chạy được.
    Lỗi chung (mạng, quá giờ, kết quả hỏng) không xoay — báo ngay như trước."""
    name = PROVIDERS[prov]
    errs: list[str] = []
    for aid in order(prov):
        try:
            out = fn(aid)
        except AccountError as e:
            with _lock:
                _status[(prov, aid)] = {"error": str(e), "at": time.time(), "until": time.time() + e.cool}
                if _last_ok.get(prov) == aid:
                    _last_ok.pop(prov, None)
            log.warning("%s tài khoản #%d lỗi, thử tài khoản khác: %s", name, number(prov, aid), e)
            errs.append(f"tài khoản #{number(prov, aid)}: {e}")
            continue
        with _lock:
            _status.pop((prov, aid), None)
            _last_ok[prov] = aid
        return out
    if len(errs) == 1:
        raise AccountError(errs[0].split(": ", 1)[1])
    raise AccountError(f"Mọi tài khoản {name} đều đang lỗi — " + " · ".join(errs))
