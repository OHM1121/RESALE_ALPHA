"""Ledger import at start-up (plan 3-2): Windows cannot rename a folder whose SQLite files this process still holds open (the engine keeps connections after stop()),
so the GUI only records the request and relaunches; the import itself runs here, BEFORE the engine is ever started in the new process. ledger_import_v183 is the phone's module, unchanged."""
import json, os, pathlib, re, shutil, time, zipfile
from . import paths, guard

def _req(): return paths.state_dir() / "pending_import.json"
def _res(): return paths.state_dir() / "import_result.json"
def _write(p, d):
    p.parent.mkdir(parents=True, exist_ok=True); t = p.with_suffix(".tmp"); t.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); os.replace(t, p)

_PART_RE = re.compile(r"^(.+)_PART_\d+_OF_(\d+)\.zip$", re.IGNORECASE)

def _resolve_split_from_file(p: pathlib.Path):
    m = _PART_RE.match(p.name)
    if not m: return None
    prefix, total_s = m.group(1), m.group(2)
    first = p.with_name(f"{prefix}_PART_{1:0{len(total_s)}d}_OF_{total_s}.zip")
    if not first.is_file():
        cands = sorted(p.parent.glob(f"{prefix}_PART_001_OF_*.zip"))
        if cands: first = cands[-1]
    if not first.is_file(): return None
    parts = list(p.parent.glob(f"{prefix}_PART_*_OF_*.zip"))
    return {"ok": True, "kind": "split", "first": str(first), "folder": str(first.parent), "parts": len(parts), "expected_parts": int(total_s), "is_ledger_backup": "_LEDGER_BACKUP_" in first.name, "name": first.name}

def _zip_has_ledger(p: pathlib.Path) -> bool:
    try:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
        return any(n.endswith("ARTITRADE_FRESH_EPOCH_V106.json") for n in names) and any(n.endswith(".sqlite3") for n in names)
    except Exception:
        return False

def inspect_source(target) -> dict:
    """Inspect user-selected ZIP file(s) or a folder. Supports multi-file Ctrl+A selection, any single split part, non-standard split bundles, and single-file ledger ZIPs."""
    if isinstance(target, (list, tuple)):
        zips = [pathlib.Path(str(x)).expanduser() for x in target if str(x).lower().endswith(".zip") and pathlib.Path(str(x)).expanduser().is_file()]
        if not zips:
            return {"ok": False, "reason": "NO_ZIP_FILES_SELECTED"}
        for zp in sorted(zips, key=lambda x: x.name):
            sp = _resolve_split_from_file(zp)
            if sp: return sp
        for zp in sorted(zips, key=lambda x: (x.stat().st_mtime, x.name), reverse=True):
            if _zip_has_ledger(zp):
                return {"ok": True, "kind": "single_zip", "zip": str(zp), "folder": str(zp.parent), "parts": 1, "expected_parts": 1, "is_ledger_backup": False, "name": zp.name}
        return {"ok": False, "reason": "ZIP_HAS_NO_LEDGER_OR_PARTS", "detail": zips[0].name}
    p = pathlib.Path(str(target or "")).expanduser()
    if p.is_file():
        if p.suffix.lower() != ".zip":
            return {"ok": False, "reason": "NOT_A_ZIP_FILE", "detail": p.name}
        sp = _resolve_split_from_file(p)
        if sp: return sp
        if _zip_has_ledger(p):
            return {"ok": True, "kind": "single_zip", "zip": str(p), "folder": str(p.parent), "parts": 1, "expected_parts": 1, "is_ledger_backup": False, "name": p.name}
        return {"ok": False, "reason": "ZIP_HAS_NO_LEDGER_OR_PARTS", "detail": p.name}
    if p.is_dir():
        for pat in ("*_LEDGER_BACKUP_*_PART_001_OF_*.zip", "*_PART_001_OF_*.zip", "*/*_LEDGER_BACKUP_*_PART_001_OF_*.zip", "*/*_PART_001_OF_*.zip"):
            cands = sorted(p.glob(pat), key=lambda x: (x.stat().st_mtime, x.name))
            if cands:
                sp = _resolve_split_from_file(cands[-1])
                if sp: return sp
        zips = sorted(p.glob("*.zip"), key=lambda x: (x.stat().st_mtime, x.name), reverse=True)
        for zp in zips:
            if _zip_has_ledger(zp):
                return {"ok": True, "kind": "single_zip", "zip": str(zp), "folder": str(zp.parent), "parts": 1, "expected_parts": 1, "is_ledger_backup": False, "name": zp.name}
    return {"ok": False, "reason": "NO_LEDGER_BACKUP_PARTS_IN_FOLDER"}

def _extract_single_zip(zip_path: pathlib.Path, out: pathlib.Path):
    out.mkdir(parents=True, exist_ok=True)
    root_s = str(out.resolve())
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad is not None: raise ValueError("ZIP CRC error: " + bad)
        for info in z.infolist():
            if info.is_dir(): continue
            rel = info.filename.replace("\\", "/").lstrip("/")
            parts = pathlib.PurePosixPath(rel).parts
            if not parts or ".." in parts: raise ValueError("Unsafe ZIP entry: " + rel)
            if parts[0] == "ARTITRADE_PHONE_MAIN_V070" and len(parts) > 1: parts = parts[1:]
            dst = out.joinpath(*parts)
            if os.path.commonpath([root_s, str(dst.resolve())]) != root_s: raise ValueError("ZIP entry escapes destination")
            dst.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, dst.open("wb") as f: shutil.copyfileobj(src, f)

def _restore_recovered_tree(li, tmp: pathlib.Path, files_dir: pathlib.Path, gmo_only: bool, replace_existing: bool, source_name: str):
    now = int(time.time())
    shutil.rmtree(tmp / "analysis", ignore_errors=True)
    if not (tmp / li.MARKER).is_file() and (tmp / li.ROOT_NAME / li.MARKER).is_file():
        inner = tmp / li.ROOT_NAME
        for child in list(inner.iterdir()): shutil.move(str(child), str(tmp / child.name))
        shutil.rmtree(inner, ignore_errors=True)
    try: m = json.loads((tmp / li.MARKER).read_text("utf-8"))
    except (OSError, ValueError): m = {}
    if m.get("state") != "COMMITTED" or not m.get("epoch_id"):
        shutil.rmtree(tmp, ignore_errors=True); return {"ok": False, "reason": "BACKUP_HAS_NO_COMMITTED_EPOCH_MARKER"}
    live = files_dir / li.ROOT_NAME
    if gmo_only:
        if not live.is_dir():
            shutil.rmtree(tmp, ignore_errors=True); return {"ok": False, "reason": "NO_LIVE_LEDGER_FOR_GMO_ONLY"}
        copied = []
        for rel in li.GMO_RESTORE_FILES:
            src = tmp / rel
            if src.is_file():
                dst = live / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst); copied.append(rel)
        shutil.rmtree(tmp, ignore_errors=True)
        if not copied: return {"ok": False, "reason": "BACKUP_HAS_NO_GMO_STATE"}
        return {"ok": True, "gmo_only": True, "copied": copied, "source": source_name}
    executions = li.executions_in(tmp); dbs = sum(1 for _ in tmp.rglob("*.sqlite3"))
    if dbs == 0:
        shutil.rmtree(tmp, ignore_errors=True); return {"ok": False, "reason": "BACKUP_HAS_NO_LEDGER_DATABASE"}
    if live.is_dir() and li.executions_in(live) > 0 and not replace_existing:
        shutil.rmtree(tmp, ignore_errors=True); return {"ok": False, "reason": "LIVE_LEDGER_HAS_TRADES_NOT_OVERWRITTEN"}
    def _swap(src, dst):
        for i in range(6):
            try: os.replace(src, dst); return
            except OSError:
                if i == 5: raise
                time.sleep(0.4)
    archived = ""
    if live.exists():
        arch = files_dir / f"{li.ROOT_NAME}.before_import_{now}"; _swap(live, arch); archived = arch.name
    _swap(tmp, live)
    try: (live / li.DISK_WITNESS).unlink()
    except OSError: pass
    li._write_done_markers(files_dir, now)
    return {"ok": True, "epoch_id": m.get("epoch_id"), "executions": executions, "databases": dbs, "archived": archived, "source": source_name}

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
    gmo_only = bool(r.get("gmo_only")); files_dir = paths.data_root() / "files"
    info = inspect_source(r.get("folder", ""))
    if (not info.get("ok")) or (info["kind"] == "split" and info.get("is_ledger_backup")):
        src_folder = info["folder"] if info.get("ok") else r["folder"]
        raw = li.restore_gmo_json(src_folder, str(files_dir)) if gmo_only else li.restore_json(src_folder, str(files_dir), "1" if r.get("replace_existing") else "")
        res = json.loads(raw)
    else:
        tmp = files_dir / "ARTITRADE_IMPORT_TMP"
        if tmp.exists(): shutil.rmtree(tmp, ignore_errors=True)
        try:
            if info["kind"] == "split": li._recover(pathlib.Path(info["first"]), tmp)
            else: _extract_single_zip(pathlib.Path(info["zip"]), tmp)
            res = _restore_recovered_tree(li, tmp, files_dir, gmo_only, bool(r.get("replace_existing")), info.get("name", ""))
        except Exception as exc:
            shutil.rmtree(tmp, ignore_errors=True)
            res = {"ok": False, "reason": "BACKUP_PARTS_INVALID", "detail": f"{type(exc).__name__}: {exc}"[:160]}
    if res.get("ok") and not gmo_only: guard.clear_witnesses()       # full restore resets baseline; gmo-only keeps existing epoch witnesses (1.8.9)
    res["finished_at"] = int(time.time() * 1000); _write(_res(), res); return res

def last_result():
    try: return json.loads(_res().read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
