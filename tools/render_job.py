"""Điểm vào tiến trình dựng (python nhúng không nhận thư mục hiện tại vào sys.path)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sutoon.render_job import main  # noqa: E402

if __name__ == "__main__":
    main()
