"""Tải các nguồn âm thanh thật (CC0 / public domain) dùng cho tools/build_audio.py --real.

    runtime/python/python.exe -X utf8 tools/fetch_audio.py <thư mục đích>

Bố cục thư mục đích (build_audio --real đọc đúng bố cục này):
    commons/<Tên_tệp>          Wikimedia Commons (chủ yếu kho PDsounds.org — public domain)
    oga/<slug>/...             OpenGameArt, chỉ trang ghi CC0 (zip được giải nén cạnh tệp zip)
    kenney/<gói>/...           Kenney.nl (CC0), giải nén
Tải chậm, tôn trọng Retry-After: Commons giới hạn tần suất rất chặt. Tệp đã có thì bỏ qua (chạy lại để tải tiếp).
"""
from __future__ import annotations

import http.cookiejar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from audio_real import COMMONS, KENNEY, OGA  # noqa: E402

UA = "SuToonAudioBuilder/1.0 (sound library build script)"
API = "https://commons.wikimedia.org/w/api.php"
FREE = ("cc0", "public domain", "pd-")


def _get(url: str, opener=None, headers: dict | None = None, tries: int = 5) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    for _ in range(tries):
        try:
            return (opener or urllib.request.build_opener()).open(req, timeout=120).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            wait = int(e.headers.get("Retry-After") or 60)
            print(f"   chờ {wait}s ({e.code})")
            time.sleep(wait + 10)
        except OSError as e:
            print("   lỗi mạng, thử lại:", e)
            time.sleep(60)
    raise RuntimeError(url)


def _unzip(z: Path) -> None:
    d = z.with_suffix("")
    if d.exists():
        return
    with zipfile.ZipFile(z) as f:
        base = d.resolve()
        for m in f.infolist():
            p = (d / m.filename).resolve()
            if not str(p).startswith(str(base)) or m.is_dir():
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(f.read(m))


def fetch_commons(out: Path) -> None:
    d = out / "commons"
    d.mkdir(parents=True, exist_ok=True)
    for name in COMMONS:
        if (d / name).exists():
            continue
        q = urllib.parse.urlencode({"action": "query", "titles": "File:" + name, "prop": "imageinfo",
                                    "iiprop": "url|extmetadata", "iiextmetadatafilter": "LicenseShortName",
                                    "format": "json"})
        page = next(iter(json.loads(_get(f"{API}?{q}"))["query"]["pages"].values()))
        if "imageinfo" not in page:
            print("  không có trên Commons:", name)
            continue
        ii = page["imageinfo"][0]
        lic = ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "").lower()
        if not any(f in lic for f in FREE):
            print("  bỏ qua (giấy phép):", name, lic)
            continue
        (d / name).write_bytes(_get(ii["url"]))
        print("  commons", name)
        time.sleep(15)


def fetch_oga(out: Path) -> None:
    for slug in OGA:
        d = out / "oga" / slug
        if d.exists() and any(d.iterdir()):
            continue
        html = _get(f"https://opengameart.org/content/{slug}").decode("utf-8", "replace")
        lic = re.findall(r"license-name'>([^<]+)", html)
        if "CC0" not in lic:
            print("  bỏ qua (không CC0):", slug, lic)
            continue
        d.mkdir(parents=True, exist_ok=True)
        urls = sorted(set(re.findall(r"https://opengameart\.org/sites/default/files/[^\"'/]+\.(?:ogg|wav|mp3|flac|zip)",
                                     html)))
        for u in urls:
            f = d / urllib.parse.unquote(u.rsplit("/", 1)[1])
            if not f.exists():
                f.write_bytes(_get(u))
                time.sleep(1)
            if f.suffix == ".zip":
                _unzip(f)
        print("  oga", slug, len(urls), "tệp")


def fetch_kenney(out: Path) -> None:
    for pack in KENNEY:
        d = out / "kenney" / pack
        if d.exists():
            continue
        jar = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        page = f"https://kenney.nl/assets/{pack}"
        _get(page, jar)
        link = json.loads(_get(f"https://kenney.nl/download-link/{('assets/' + pack).encode().hex()}", jar,
                               {"Referer": page}))["url"]
        z = out / "kenney" / f"{pack}.zip"
        z.parent.mkdir(parents=True, exist_ok=True)
        z.write_bytes(_get(link, jar))
        _unzip(z)
        print("  kenney", pack)
        time.sleep(3)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = Path(sys.argv[1])
    print("Kenney:"); fetch_kenney(out)
    print("OpenGameArt:"); fetch_oga(out)
    print("Wikimedia Commons:"); fetch_commons(out)
    print("Xong:", out)


if __name__ == "__main__":
    main()
