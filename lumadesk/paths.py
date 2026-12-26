"""Where settings and logs live on each system."""
import os
import sys
from pathlib import Path

if sys.platform == "darwin":
    DATA = Path.home() / "Library/Application Support/LumaDesk"
    LOGS = Path.home() / "Library/Logs/LumaDesk"
else:
    DATA = Path(os.environ.get("APPDATA", Path.home())) / "LumaDesk"
    LOGS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LumaDesk"
