"""Build step 1: stage engine python, vendor-core assets (+ constants) and the hidden-import list for PyInstaller. Source files are copied unchanged."""
import ast, json, pathlib, re, shutil, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent; PC = HERE.parent; REPO = PC.parent; MAIN = REPO / "ARTITRADE_ANDROID/app/src/main"
def main():
    eng = PC / "engine"; assets = PC / "assets"
    for d in (eng, assets): shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(MAIN / "python", eng, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for d in ("strategy_v070", "live_bridge_v071"): shutil.copytree(MAIN / "assets" / d, assets / d)
    src = (MAIN / "java/com/artitrade/mobile/StrategyRuntimeBridge.java").read_text(encoding="utf-8")
    g = lambda n: re.search(r"\b" + n + r'\s*=\s*"?(\w+)"?', src).group(1)
    (assets / "core_constants.json").write_text(json.dumps({"PARTS": int(g("PARTS")), "LIVE_BRIDGE_PARTS": int(g("LIVE_BRIDGE_PARTS")), "CORE_SHA256": g("CORE_SHA256"), "LIVE_BRIDGE_SHA256": g("LIVE_BRIDGE_SHA256")}), encoding="utf-8")
    tmp = pathlib.Path(tempfile.mkdtemp()); sys.path.insert(0, str(PC)); import os; os.environ["ARTITRADE_PC_HOME"] = str(tmp)
    from artitrade_pc import core; core_dir = core.prepare_core()
    local = {f.stem for d in (eng, core_dir) for f in d.glob("*.py")} | {"java", "com"}; std = set(sys.stdlib_module_names); found = set()
    for d in (eng, core_dir, PC / "artitrade_pc"):
        for f in d.rglob("*.py"):
            try: t = ast.parse(f.read_text(encoding="utf-8"))
            except Exception: continue
            for n in ast.walk(t):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else ([n.module] if isinstance(n, ast.ImportFrom) and n.module and n.level == 0 else [])
                for m in names:
                    if m.split(".")[0] in std and m.split(".")[0] not in ("this", "antigravity", "idlelib", "turtle", "tkinter", "turtledemo", "lib2to3"): found.add(m)
                    elif m.split(".")[0] in ("requests", "websockets", "holidays", "certifi", "urllib3", "idna", "charset_normalizer"): found.add(m.split(".")[0])
    hidden = sorted(found | {"sqlite3", "decimal", "asyncio", "zoneinfo", "ssl", "hashlib", "json", "csv", "zipfile", "gzip"})
    (HERE / "hidden_imports.txt").write_text("\n".join(hidden), encoding="utf-8")
    print(f"staged engine {len(list(eng.glob('*.py')))} modules, core {len(list(core_dir.rglob('*.py')))} py, hidden imports {len(hidden)}")
if __name__ == "__main__": main()
