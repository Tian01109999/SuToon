"""Sinh kho assets lịch sử vào assets/ (nhân vật chibi, động tác) + ảnh xem trước.

    python -X utf8 tools/build_assets.py                 # tất cả
    python -X utf8 tools/build_assets.py --chars vua_viet lu_bo
    python -X utf8 tools/build_assets.py --only chars|actions [--sheet]
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["chars", "actions"], action="append")
    ap.add_argument("--chars", nargs="*")
    ap.add_argument("--sheet", action="store_true", help="ghép ảnh xem trước nhân vật thành 1 tấm (logs/)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from sutoon.gen import build
    kinds = set(a.only or ["chars", "actions"])
    if a.chars is not None:
        kinds.add("chars")
    if "actions" in kinds:
        build.build_actions()
    if "chars" in kinds:
        build.build_characters(a.chars or None)
    if a.sheet:
        print(build.contact_sheet())


if __name__ == "__main__":
    main()
