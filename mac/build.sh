#!/bin/bash
# Builds LumaDesk.app in the project folder. Needs Python 3.12 or newer and an internet connection.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-}
for p in python3.13 python3.12 python3.14 python3; do [ -n "$PY" ] || PY=$(command -v $p || true); done
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Python 3.12 or newer is needed: https://www.python.org/downloads/"; exit 1; }
WORK=build/mac
[ -x $WORK/venv/bin/python ] || "$PY" -m venv $WORK/venv
$WORK/venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt "pyinstaller>=6.11"
$WORK/venv/bin/python -c "from lumadesk.icon import draw; draw(1024).save('$WORK/icon.icns')"
$WORK/venv/bin/pyinstaller --noconfirm --clean --log-level WARN --distpath $WORK/dist --workpath $WORK/work mac/LumaDesk.spec
rm -rf LumaDesk.app
ditto $WORK/dist/LumaDesk.app LumaDesk.app
codesign --verify --deep --strict LumaDesk.app
echo "Built $(pwd)/LumaDesk.app. Drag it to Applications, then open it."
