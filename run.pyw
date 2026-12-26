import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lumadesk.paths import LOGS as folder
if sys.stdout is None or getattr(sys, "frozen", False):  # no console; keep a small log instead
    folder.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(folder / "log.txt", "w", encoding="utf-8", buffering=1)
try:
    from lumadesk.app import main
    main()
except Exception:
    traceback.print_exc()
    raise
