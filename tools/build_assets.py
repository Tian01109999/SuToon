"""Sinh toàn bộ kho assets lịch sử vào assets/ (nhân vật, bối cảnh, ảnh chèn, động tác) + ảnh xem trước.

    python -X utf8 tools/build_assets.py                 # tất cả
    python -X utf8 tools/build_assets.py --chars vua_viet --locs dien_rong_viet
    python -X utf8 tools/build_assets.py --only chars|locs|inserts|actions
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["chars", "locs", "inserts", "actions"], action="append")
    ap.add_argument("--chars", nargs="*")
    ap.add_argument("--locs", nargs="*")
    ap.add_argument("--inserts", nargs="*")
    ap.add_argument("--sheet", action="store_true", help="ghép ảnh xem trước nhân vật thành 1 tấm (logs/)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from sutoon.gen import build
    kinds = set(a.only or ["chars", "locs", "inserts", "actions"])
    if a.chars is not None:
        kinds.add("chars")
    if "actions" in kinds:
        build.build_actions()
    if "chars" in kinds:
        build.build_characters(a.chars or None)
    if "locs" in kinds:
        build.build_locations(a.locs or None)
    if "inserts" in kinds:
        build.build_inserts(a.inserts or None)
    if a.sheet:
        print(build.contact_sheet())


if __name__ == "__main__":
    main()
