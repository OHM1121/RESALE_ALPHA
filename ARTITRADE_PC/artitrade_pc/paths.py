"""One place for every PC path (plan 3-3). Data root: %APPDATA%\\ARTITRADE (Windows), $XDG_DATA_HOME/ARTITRADE or ~/.local/share/ARTITRADE (else).
ARTITRADE_PC_HOME overrides (tests). The ledger folder keeps the phone's name so ledger_import_v183 backups restore unchanged."""
import os, pathlib, sys
from . import edition

LEDGER_DIR_NAME = "ARTITRADE_PHONE_MAIN_V070"      # same as StrategyRuntimeBridge.start
CORE_DIR_NAME = "strategy_v070_core"               # same as StrategyRuntimeBridge.prepareCore

def default_data_root() -> pathlib.Path:
    if sys.platform == "win32": return pathlib.Path(os.environ.get("APPDATA") or pathlib.Path.home() / "AppData/Roaming") / edition.FOLDER
    return pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local/share") / edition.FOLDER

def _custom_root_file() -> pathlib.Path: return default_data_root() / "data_root.txt"

def _read_custom_root():
    try:
        txt = _custom_root_file().read_text(encoding="utf-8").strip()
        return pathlib.Path(txt) if txt else None
    except OSError:
        return None

def has_custom_data_root() -> bool:
    return not os.environ.get("ARTITRADE_PC_HOME") and _read_custom_root() is not None

def set_custom_data_root(folder) -> pathlib.Path:
    p = pathlib.Path(str(folder)).expanduser()
    p.mkdir(parents=True, exist_ok=True)
    f = _custom_root_file(); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp"); tmp.write_text(str(p), encoding="utf-8"); os.replace(tmp, f)
    return p

def data_root() -> pathlib.Path:
    env = os.environ.get("ARTITRADE_PC_HOME")
    if env: return pathlib.Path(env)
    custom = _read_custom_root()
    if custom is not None: return custom
    return default_data_root()

def lock_file() -> pathlib.Path:
    """Keep the 0-byte OS lock on local NTFS when custom data_root is used (e.g. Google Drive G:), where msvcrt.locking can fail."""
    if os.environ.get("ARTITRADE_PC_HOME"): return data_root() / "host.lock"
    return default_data_root() / "host.lock"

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

def use_engine_modules():
    """The screen process does not run the engine but some of its buttons use the engine's modules (new ledger, import, backup, error ZIP): without this they end in ModuleNotFoundError."""
    p = str(engine_python_dir())
    if p not in sys.path: sys.path.append(p)

def assets_dir() -> pathlib.Path:
    here = pathlib.Path(__file__).resolve().parent
    for c in (here.parent / "assets", here.parents[1] / "ARTITRADE_ANDROID/app/src/main/assets"):
        if c.is_dir(): return c
    raise FileNotFoundError("assets dir not found")
