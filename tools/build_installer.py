r"""Tạo tệp cài đặt một-tệp để chia sẻ: dist\SuToon-Setup-<version>.exe (+ .sha256).

    runtime\python\python.exe -X utf8 tools\build_installer.py

1. Đóng gói app bằng tools/build_portable.py (cùng quy tắc: KHÔNG kèm dự án, cài đặt, đăng nhập, tài nguyên AI
   tự tạo của máy này).
2. Biên dịch trình cài đặt desktop/Setup.cs bằng csc.exe có sẵn trong Windows.
3. Nối: [trình cài đặt][gói zip][8 byte vị trí zip][b"SUTOONPK"].

Người nhận: nháy đúp tệp Setup -> chọn thư mục (mặc định %LOCALAPPDATA%\Programs\SuToon, không cần quyền quản trị)
-> Cài đặt. Có lối tắt màn hình nền + menu Start và mục gỡ cài đặt trong Windows. Chỉ giữ bản mới nhất trong dist\.
"""
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from sutoon import __version__  # noqa: E402

CSC = Path("C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe")
MAGIC = b"SUTOONPK"


def main() -> int:
    import build_portable
    if build_portable.main():
        return 1
    dist = ROOT / "dist"
    zp = dist / f"SuToon-Portable-{__version__}.zip"
    src = (ROOT / "desktop" / "Setup.cs").read_text(encoding="utf-8").replace("__VERSION__", __version__)
    tmp_cs = dist / "Setup.build.cs"
    tmp_cs.write_text(src, encoding="utf-8")
    stub = dist / "Setup.stub.exe"
    subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+", "/utf8output",
                    "/codepage:65001", "/out:" + str(stub), "/win32icon:" + str(ROOT / "desktop" / "app.ico"),
                    "/win32manifest:" + str(ROOT / "desktop" / "setup.manifest"),
                    "/reference:System.dll", "/reference:System.Drawing.dll", "/reference:System.Windows.Forms.dll",
                    "/reference:System.IO.Compression.dll", str(tmp_cs)], check=True)
    tmp_cs.unlink()
    name = f"SuToon-Setup-{__version__}.exe"
    for f in dist.glob("SuToon-Setup-*"):
        if f.name not in (name, name + ".sha256"):
            f.unlink()
            print(f"Đã xoá bản build cũ: {f.name}")
    out = dist / name
    part = out.with_suffix(".part")
    h = hashlib.sha256()
    with part.open("wb") as o:
        def put(b: bytes) -> None:
            o.write(b)
            h.update(b)
        put(stub.read_bytes())
        start = o.tell()
        with zp.open("rb") as z:
            for chunk in iter(lambda: z.read(1 << 22), b""):
                put(chunk)
        put(struct.pack("<q", start) + MAGIC)
    part.replace(out)
    stub.unlink()
    for f in (zp, zp.with_name(zp.name + ".sha256")):   # gói zip chỉ là bước trung gian
        f.unlink(missing_ok=True)
    (dist / (name + ".sha256")).write_text(f"{h.hexdigest()}  {name}\n", encoding="ascii")
    print(f"Đã tạo: {out} ({out.stat().st_size / 2**20:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
