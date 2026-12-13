# PyInstaller spec: one-folder build, UTF-8 mode on (plan 3-1), windowed
import pathlib
from PyInstaller.utils.hooks import collect_all, collect_submodules
HERE = pathlib.Path(SPECPATH); hidden = [l for l in (HERE / "pcbuild/hidden_imports.txt").read_text(encoding="utf-8").split() if l]
datas = [(str(HERE / "engine"), "engine"), (str(HERE / "assets"), "assets")]; binaries = []
for pkg in ("holidays", "certifi", "websockets", "requests"):
    d, b, h = collect_all(pkg); datas += d; binaries += b; hidden += h
excludes = ["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization"]
a = Analysis([str(HERE / "run_artitrade.py")], pathex=[str(HERE)], binaries=binaries, datas=datas, hiddenimports=hidden, excludes=excludes)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8", None, "OPTION")], exclude_binaries=True, name="ARTITRADE", console=False, icon=None, version=str(HERE / "pcbuild/version_info.txt") if (HERE / "pcbuild/version_info.txt").exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="ARTITRADE")
