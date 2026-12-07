r"""Biên dịch app desktop SuToon-Desktop-Portable.exe (WinForms + WebView2) cạnh thư mục sutoon/, assets/, runtime/.

    runtime\python\python.exe -X utf8 tools\build_desktop.py

Dùng csc.exe của .NET Framework 4.x có sẵn trong Windows — không cần cài Visual Studio.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CSC = Path("C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe")
EXE = ROOT / "SuToon-Desktop-Portable.exe"
NEED = ("runtime/python/python.exe", "runtime/ffmpeg/ffmpeg.exe", "Microsoft.Web.WebView2.Core.dll",
        "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll", "sutoon/server.py", "desktop/SuToon.cs")


def main() -> int:
    missing = [n for n in NEED if not (ROOT / n).is_file()]
    if missing:
        print("Thiếu: " + ", ".join(missing))
        return 1
    if not (ROOT / "desktop" / "app.ico").is_file():
        subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools" / "make_icon.py")], check=True)
    tmp = EXE.with_suffix(".new.exe")
    args = [str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/utf8output", "/codepage:65001",
            "/out:" + str(tmp), "/win32icon:" + str(ROOT / "desktop" / "app.ico"),
            "/reference:System.dll", "/reference:System.Core.dll", "/reference:System.Drawing.dll",
            "/reference:System.Windows.Forms.dll", "/reference:System.Web.Extensions.dll",
            "/reference:" + str(ROOT / "Microsoft.Web.WebView2.Core.dll"),
            "/reference:" + str(ROOT / "Microsoft.Web.WebView2.WinForms.dll"),
            str(ROOT / "desktop" / "SuToon.cs")]
    subprocess.run(args, check=True)
    try:
        tmp.replace(EXE)
    except PermissionError:      # app đang mở: EXE đang chạy đổi tên được (xoá ở lần mở sau), không ghi đè được
        old = EXE.with_name(EXE.name + ".old")
        old.unlink(missing_ok=True)
        EXE.replace(old)
        tmp.replace(EXE)
    EXE.with_suffix(".exe.config").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<configuration><startup><supportedRuntime version="v4.0" sku=".NETFramework,Version=v4.7.2"/>'
        '</startup><appSettings><add key="EnableWindowsFormsHighDpiAutoResizing" value="true"/>'
        '</appSettings></configuration>\n', encoding="utf-8")
    print("Đã build: " + str(EXE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
