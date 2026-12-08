r"""Đóng gói bản SửToon đầy đủ để chia sẻ: dist\SuToon-Portable-<version>.zip (+ .sha256).

    runtime\python\python.exe -X utf8 tools\build_portable.py

Người nhận giải nén rồi nháy đúp SuToon-Desktop-Portable.exe, đăng nhập tài khoản 24Media là dùng được (không cần cài
Python, ffmpeg...). Gói gồm exe + dll, README, config.yaml, sutoon/, assets/, tools/ và runtime/.

KHÔNG bao giờ đóng gói dữ liệu riêng của máy này: projects/, cache/, logs/, settings.json, hồ sơ WebView
(runtime/desktop-webview: cookie, bộ nhớ trang), tài nguyên Claude/ChatGPT tạo trên máy (assets/**/ai_*), đăng nhập
ChatGPT / 24Media (nằm trong %LOCALAPPDATA%, ngoài thư mục app). Gặp tệp bí mật thì dừng.

Chỉ giữ bản mới nhất: các gói SuToon-Portable-* cũ trong dist\ bị xoá.
"""
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sutoon import __version__  # noqa: E402

TOP_FILES = ("SuToon-Desktop-Portable.exe", "SuToon-Desktop-Portable.exe.config", "Microsoft.Web.WebView2.Core.dll",
             "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll", "WebView2-LICENSE.txt", "README.md",
             "config.yaml")
TREES = ("sutoon", "assets", "tools", "runtime")
SKIP_DIRS = {"__pycache__", "desktop-webview"}
SKIP_SUFFIX = {".pyc", ".pyo", ".updating", ".old", ".log", ".tmp"}
SECRETS = {"auth.json", "credentials.json", ".env", "settings.json", "login.dat", "google_session.dat",
           "saved_logins.dat"}
STORED = {".png", ".jpg", ".jpeg", ".ogg", ".mp3", ".mp4", ".zip", ".7z", ".whl", ".gz"}
NEED = ("SuToon-Desktop-Portable.exe", "runtime/python/python.exe", "runtime/ffmpeg/ffmpeg.exe",
        "sutoon/server.py", "sutoon/auth_config.json", "assets/characters")


def files() -> list[tuple[Path, str]]:
    out = [(ROOT / n, n) for n in TOP_FILES if (ROOT / n).is_file()]
    for tree in TREES:
        for p in sorted((ROOT / tree).rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            rel = p.relative_to(ROOT)
            parts = rel.parts
            if SKIP_DIRS & set(parts) or p.suffix.lower() in SKIP_SUFFIX:
                continue
            if tree == "assets" and any(x.startswith("ai_") for x in parts[1:]):
                continue   # tài nguyên AI tạo trên máy này: riêng từng máy
            if p.name.lower() in SECRETS:
                raise RuntimeError(f"Tệp riêng tư trong gói: {rel.as_posix()}")
            out.append((p, rel.as_posix()))
    return out


def main() -> int:
    missing = [n for n in NEED if not (ROOT / n).exists()]
    if missing:
        print("Thiếu: " + ", ".join(missing))
        return 1
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    name = f"SuToon-Portable-{__version__}.zip"
    for f in dist.glob("SuToon-Portable-*"):
        if f.name not in (name, name + ".sha256"):
            f.unlink()
            print(f"Đã xoá bản build cũ: {f.name}")
    items = files()
    total = sum(p.stat().st_size for p, _ in items)
    print(f"Đóng gói {len(items)} tệp ({total / 2**20:.0f} MB)…", flush=True)
    out = dist / name
    tmp = out.with_suffix(".part")
    done = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for i, (p, rel) in enumerate(items):
            z.write(p, "SuToon/" + rel,
                    compress_type=zipfile.ZIP_STORED if p.suffix.lower() in STORED else zipfile.ZIP_DEFLATED)
            done += p.stat().st_size
            if i % 2000 == 0:
                print(f"  {done * 100 // max(1, total)}%", flush=True)
        z.writestr("SuToon/projects/README.txt", "Dự án của bạn sẽ nằm trong thư mục này.\n")
    tmp.replace(out)
    h = hashlib.sha256()
    with out.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    (dist / (name + ".sha256")).write_text(f"{h.hexdigest()}  {name}\n", encoding="ascii")
    print(f"Đã tạo: {out} ({out.stat().st_size / 2**20:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
