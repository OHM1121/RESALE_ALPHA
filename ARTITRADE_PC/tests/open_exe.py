"""Open the finished 실전 exe the way the owner does - no arguments, a PC without a ledger - twice in a row: each time the engine must run and its records must reach the screen.
python tests/open_exe.py <exe> <empty folder>. No keys in that folder, so no order is possible. Only the process started here is ended."""
import json, os, pathlib, sqlite3, subprocess, sys, time

def fills(f):
    """A new ledger without orders has no fill at all. The ended program can hold its files a moment longer: asked again for 30 seconds, then the error counts."""
    for left in range(30, -1, -1):
        try:
            c = sqlite3.connect(f, timeout=5)
            try: return [f"{f.name} {t}" for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() if t in ("executions", "fills", "paper_fills", "paper_executions") and c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]]
            finally: c.close()
        except sqlite3.OperationalError:
            if not left: raise
            time.sleep(1)

def once(exe, home, seconds=0):
    live = home / "live_share" / "실매매_ledger_live.json"; live.unlink(missing_ok=True)
    env = dict(os.environ, ARTITRADE_PC_HOME=str(home), ARTITRADE_SECRETS_DIR=str(home / "no_keys"), APPDATA=str(home / "roaming"), QT_QPA_PLATFORM="offscreen"); env.pop("PYTHONPATH", None)
    if os.environ.get("CI"): from test_new_install import old_program; env["LOCALAPPDATA"] = old_program(home.parent / (home.name + "_old_pc"))
    p = subprocess.Popen([str(exe)], env=env, cwd=str(home)); end = time.monotonic() + 150
    try:
        while time.monotonic() < end and not live.is_file():
            if p.poll() is not None: break
            time.sleep(1)
        time.sleep(max(15, seconds))      # what the strategies write after the start belongs to the check
    finally: subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    wrong = [x for f in (home / "files" / "ARTITRADE_PHONE_MAIN_V070").rglob("*.sqlite3") for x in fills(f)]
    guard = home / "pc_state" / "prefs" / "artitrade_ledger_guard_v002.json"; blocked = json.loads(guard.read_text("utf-8")).get("blocked_reason", "") if guard.is_file() else "no guard file"
    files = home / "files"; mark = files / "ARTITRADE_PHONE_MAIN_V070" / "ARTITRADE_FRESH_EPOCH_V106.json"; log = home / "pc_state" / "engine_worker.log"
    r = {"screen has the records": live.is_file(), "ledger": mark.is_file() and json.loads(mark.read_text("utf-8")).get("state"), "epoch": mark.is_file() and json.loads(mark.read_text("utf-8")).get("epoch_id"), "real orders": (home / "live_orders.sqlite3").is_file(), "fills": wrong, "blocked": blocked, "old resets": [f.name for f in files.glob("*DONE*")]}
    if not r["screen has the records"] and log.is_file(): print(log.read_text("utf-8", "replace")[-3000:])
    print(json.dumps(r, ensure_ascii=False), flush=True); return r

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); exe, home = (pathlib.Path(x).resolve() for x in sys.argv[1:3]); home.mkdir(parents=True, exist_ok=True); assert not any(home.iterdir()), "the folder must be empty"
    a = once(exe, home); time.sleep(3); b = once(exe, home, float(sys.argv[3]) if len(sys.argv) > 3 else 0)
    sys.exit(0 if all(r["screen has the records"] and r["ledger"] == "COMMITTED" and r["real orders"] and not r["old resets"] and not r["fills"] and not r["blocked"] for r in (a, b)) and a["epoch"] == b["epoch"] else 1)
