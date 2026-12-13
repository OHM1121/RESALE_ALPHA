"""One place for every PC path (plan 3-3). Data root: %APPDATA%\\ARTITRADE (Windows), $XDG_DATA_HOME/ARTITRADE or ~/.local/share/ARTITRADE (else).
ARTITRADE_PC_HOME overrides (tests). The ledger folder keeps the phone's name so ledger_import_v183 backups restore unchanged."""
import os, pathlib, sys

LEDGER_DIR_NAME = "ARTITRADE_PHONE_MAIN_V070"      # same as StrategyRuntimeBridge.start
CORE_DIR_NAME = "strategy_v070_core"               # same as StrategyRuntimeBridge.prepareCore

def data_root() -> pathlib.Path:
    env = os.environ.get("ARTITRADE_PC_HOME")
    if env: return pathlib.Path(env)
    if sys.platform == "win32": return pathlib.Path(os.environ.get("APPDATA") or pathlib.Path.home() / "AppData/Roaming") / "ARTITRADE"
    return pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local/share") / "ARTITRADE"

def ledger_dir() -> pathlib.Path: return data_root() / "files" / LEDGER_DIR_NAME
def core_dir() -> pathlib.Path: return data_root() / "files" / CORE_DIR_NAME
def state_dir() -> pathlib.Path: return data_root() / "pc_state"   # shims write what SharedPreferences held (link status, MA wait, ...)
def logs_dir() -> pathlib.Path: return data_root() / "logs"

def engine_python_dir() -> pathlib.Path:
    """Directory with the engine's 198 versioned modules: next to the package in a source checkout, bundled as `engine/` in the exe."""
    here = pathlib.Path(__file__).resolve().parent
    for c in (here.parent / "engine", here.parents[1] / "ARTITRADE_ANDROID/app/src/main/python"):
        if c.is_dir(): return c
    raise FileNotFoundError("engine python dir not found")

def assets_dir() -> pathlib.Path:
    here = pathlib.Path(__file__).resolve().parent
    for c in (here.parent / "assets", here.parents[1] / "ARTITRADE_ANDROID/app/src/main/assets"):
        if c.is_dir(): return c
    raise FileNotFoundError("assets dir not found")
