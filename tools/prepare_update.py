r"""Đóng gói bản cập nhật trong app: dist\SuToon-Update-<version>.zip (+ .sha256), giống StoryToon.

Gói chứa EXE desktop, README, mã sutoon/, tools/ và cả kho assets/, kèm update.json gồm nội dung thay đổi và danh
sách tệp đã bỏ so với các bản trước (lấy từ lịch sử git). Không bao giờ chứa runtime/, projects/, cache/, logs/,
settings.json, config.yaml hay dữ liệu tài khoản.

    runtime\python\python.exe -X utf8 tools\prepare_update.py --notes docs\release_notes\1.0.0.md
    runtime\python\python.exe -X utf8 tools\prepare_update.py --notes ... --publish   (tạo GitHub Release vX.Y.Z)

Phiên bản lấy từ sutoon/__init__.py (__version__). App kiểm tra bản mới qua GitHub Releases của REPOSITORY.

Mỗi lần build chỉ giữ bản mới nhất: gói cũ trong dist\ bị xoá; khi --publish, các GitHub Release cũ hơn cũng bị xoá
(giữ lại tag git). App chỉ cần bản mới nhất để cập nhật; danh sách tệp cần xoá lấy từ lịch sử git nên không phụ thuộc
gói cũ.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sutoon import __version__  # noqa: E402
from sutoon.updater import ALLOWED_TREES, EXE_NAME, REPOSITORY, package_name  # noqa: E402

TREES = ("sutoon", "assets", "tools")
SECRETS = {"auth.json", "credentials.json", ".env", "settings.json", "config.yaml"}


def git(*args: str) -> str:
    exe = shutil.which("git")
    if not exe or not (ROOT / ".git").exists():
        return ""
    return subprocess.run([exe, "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def deleted_paths(current: set[str]) -> list[str]:
    """Tệp từng có trong git (sutoon/, assets/, tools/) nhưng nay đã bỏ -> máy người dùng xoá khi cập nhật."""
    out = git("log", "--no-renames", "--diff-filter=D", "--name-only", "--format=", "--", *TREES)
    return sorted({p for p in out.splitlines() if p.startswith(ALLOWED_TREES) and p not in current})


def collect(exe: Path) -> list[tuple[Path, str]]:
    files = [(exe, EXE_NAME), (ROOT / "README.md", "README.md")]
    config = ROOT / (EXE_NAME + ".config")
    if config.exists():
        files.append((config, EXE_NAME + ".config"))
    for tree in TREES:
        for path in sorted((ROOT / tree).rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(ROOT).as_posix()
            if "__pycache__" in rel or path.suffix in (".pyc", ".pyo", ".updating", ".old"):
                continue
            if tree == "assets" and any(part.startswith("ai_") for part in path.relative_to(ROOT / tree).parts):
                continue   # tài nguyên ChatGPT tạo trên máy người dùng: không đóng gói

            if path.name.lower() in SECRETS:
                raise RuntimeError(f"Dữ liệu riêng tư trong gói: {rel}")
            files.append((path, rel))
    return files


def remove_old_local(keep: str) -> None:
    """Xoá các gói build cũ trong thư mục dist (chỉ giữ gói `keep` và .sha256 của nó)."""
    dist = ROOT / "dist"
    if not dist.is_dir():
        return
    for f in dist.iterdir():
        if f.is_file() and f.name.startswith("SuToon-Update-") and f.name not in (keep, keep + ".sha256"):
            f.unlink()
            print(f"Đã xoá bản build cũ: {f.name}")


def remove_old_releases(gh: str) -> None:
    """Xoá các GitHub Release cũ hơn bản vừa phát hành (giữ tag git)."""
    out = subprocess.run([gh, "release", "list", "--repo", REPOSITORY, "--limit", "200", "--json", "tagName"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    current = f"v{__version__}"
    for tag in (r["tagName"] for r in json.loads(out or "[]")):
        if tag != current:
            subprocess.run([gh, "release", "delete", tag, "--repo", REPOSITORY, "--yes"], check=True)
            print(f"Đã xoá GitHub Release cũ: {tag}")


def build(notes: str, exe: Path) -> Path:
    version = __version__
    files = collect(exe)
    current = {rel for _, rel in files}
    deleted = deleted_paths(current)
    manifest = {"version": version, "notes": notes, "delete": deleted}
    output = ROOT / "dist" / package_name(version)
    output.parent.mkdir(exist_ok=True)
    remove_old_local(output.name)
    partial = output.with_suffix(".partial")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path, rel in files:
            archive.write(path, rel)
        archive.writestr("update.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    with zipfile.ZipFile(partial) as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError(f"Gói hỏng ở tệp: {bad}")
    partial.replace(output)
    with output.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    output.with_name(output.name + ".sha256").write_text(f"{digest}  {output.name}\n", encoding="ascii")
    print(f"{output.name}: {len(files)} tệp, {len(deleted)} tệp xoá, {output.stat().st_size:,} byte")
    print(f"SHA256 {digest}")
    return output


def publish(package: Path, notes: str) -> None:
    gh = shutil.which("gh")
    if not gh:
        raise RuntimeError("Cần GitHub CLI (gh) đã đăng nhập để phát hành.")
    tag = f"v{__version__}"
    subprocess.run([gh, "release", "create", tag, str(package), str(package.with_name(package.name + ".sha256")),
                    "--repo", REPOSITORY, "--title", f"SửToon {__version__}", "--notes", notes], check=True)
    print(f"Đã phát hành {tag} trên {REPOSITORY}")
    remove_old_releases(gh)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--notes", required=True, help="Tệp nội dung thay đổi (văn bản / markdown)")
    ap.add_argument("--exe", help="EXE desktop đưa vào gói (mặc định: EXE ở thư mục gốc)")
    ap.add_argument("--publish", action="store_true", help="Tạo GitHub Release v<version> kèm gói + .sha256")
    a = ap.parse_args()
    notes = Path(a.notes).read_text(encoding="utf-8").strip()
    exe = Path(a.exe) if a.exe else ROOT / EXE_NAME
    if not exe.is_file():
        raise SystemExit(f"Không thấy EXE: {exe} — chạy tools\\build_desktop.py trước.")
    package = build(notes, exe)
    if a.publish:
        publish(package, notes)


if __name__ == "__main__":
    main()
