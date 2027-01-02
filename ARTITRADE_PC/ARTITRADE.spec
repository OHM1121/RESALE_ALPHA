# PyInstaller spec: ONE single exe (owner: exe only, no zip), UTF-8 mode on (plan 3-1), windowed
import os, pathlib
from PyInstaller.utils.hooks import collect_all, collect_submodules
HERE = pathlib.Path(SPECPATH); hidden = [l for l in (HERE / "pcbuild/hidden_imports.txt").read_text(encoding="utf-8").split() if l]
datas = [(str(HERE / "engine"), "engine"), (str(HERE / "assets"), "assets")]; binaries = []
LIVE = os.environ.get("ARTITRADE_EDITION") == "LIVE"           # 실전: same source, one marker file (artitrade_pc/edition.py)
if LIVE: (HERE / "edition_live").write_text("LIVE"); datas.append((str(HERE / "edition_live"), "."))
for pkg in ("holidays", "certifi", "websockets", "requests"):
    d, b, h = collect_all(pkg); datas += d; binaries += b; hidden += h
excludes = ["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization"]
a = Analysis([str(HERE / "run_artitrade.py")], pathex=[str(HERE)], binaries=binaries, datas=datas, hiddenimports=hidden, excludes=excludes)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [("X utf8", None, "OPTION")], name="ARTITRADE_LIVE" if LIVE else "ARTITRADE", console=False, upx=False, icon=None, runtime_tmpdir=None)
