"""Ledger import at start-up (plan 3-2): Windows cannot rename a folder whose SQLite files this process still holds open (the engine keeps connections after stop()),
so the GUI only records the request and relaunches; the import itself runs here, BEFORE the engine is ever started in the new process. ledger_import_v183 is the phone's module, unchanged."""
import json, os, pathlib, time
from . import paths, guard

def _req(): return paths.state_dir() / "pending_import.json"
def _res(): return paths.state_dir() / "import_result.json"
def _write(p, d):
    p.parent.mkdir(parents=True, exist_ok=True); t = p.with_suffix(".tmp"); t.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); os.replace(t, p)

def request(folder, replace_existing=True, gmo_only=False):
    """Record the wish; the caller relaunches the program."""
    _write(_req(), {"folder": str(folder), "replace_existing": bool(replace_existing), "gmo_only": bool(gmo_only), "at": int(time.time() * 1000)})

def apply_pending():
    """Run a recorded import (once). Returns the result dict or None. A refusal changes nothing (the module's own rule) and is reported."""
    f = _req()
    if not f.is_file(): return None
    try: r = json.loads(f.read_text(encoding="utf-8"))
    finally:
        try: f.unlink()
        except OSError: pass
    import importlib; li = importlib.import_module("ledger_import_v183")
    gmo_only = bool(r.get("gmo_only"))
    raw = li.restore_gmo_json(r["folder"], str(paths.data_root() / "files")) if gmo_only else li.restore_json(r["folder"], str(paths.data_root() / "files"), "1" if r.get("replace_existing") else "")
    res = json.loads(raw)
    if res.get("ok") and not gmo_only: guard.clear_witnesses()       # full restore resets baseline; gmo-only keeps existing epoch witnesses (1.8.9)
    res["finished_at"] = int(time.time() * 1000); _write(_res(), res); return res

def last_result():
    try: return json.loads(_res().read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
