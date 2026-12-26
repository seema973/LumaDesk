# PyInstaller recipe. Use mac/build.sh rather than running this directly.
import os
import sys

root = os.path.dirname(SPECPATH)
sys.path.insert(0, root)
from lumadesk import __version__

a = Analysis([os.path.join(root, "run.pyw")], pathex=[root], datas=[(os.path.join(root, "lumadesk/web"), "lumadesk/web")],
             excludes=["tkinter"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="LumaDesk", console=False)
app = BUNDLE(COLLECT(exe, a.binaries, a.datas, name="LumaDesk"), name="LumaDesk.app",
             icon=os.path.join(root, "build/mac/icon.icns"), bundle_identifier="app.lumadesk.LumaDesk", version=__version__,
             info_plist={"LSUIElement": True, "LSMinimumSystemVersion": "14.0", "NSHighResolutionCapable": True,
                         "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}})
