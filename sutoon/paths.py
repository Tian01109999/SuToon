"""Đường dẫn gốc của tool (portable — mọi thứ tương đối theo thư mục chứa package)."""
from pathlib import Path
import os

ROOT = Path(os.environ.get("SUTOON_ROOT") or Path(__file__).resolve().parent.parent).resolve()
ASSETS = ROOT / "assets"
CHARACTERS = ASSETS / "characters"
ACTIONS = ASSETS / "actions"
LOCATIONS = ASSETS / "locations"
INSERTS = ASSETS / "inserts"
PROPS = ASSETS / "props"            # đạo cụ cầm tay do Claude thiết kế (ai_*.png + .json)
FONTS = ASSETS / "fonts"
SFX = ASSETS / "sfx"
MUSIC = ASSETS / "music"
LOCAL_SFX = ROOT / "local_assets" / "sfx"
PROJECTS = ROOT / "projects"
RUNTIME = ROOT / "runtime"
LOGS = ROOT / "logs"
VOICE_PREVIEWS = ROOT / "cache" / "voice-previews"
CONFIG_FILE = ROOT / "config.yaml"
