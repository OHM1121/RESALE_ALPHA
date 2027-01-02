"""Open the finished 실전 exe the way the owner does - no arguments, a PC without a ledger - twice in a row: each time the engine must run and its records must reach the screen.
python tests/open_exe.py <exe> <empty folder>. No keys in that folder, so no order is possible. Only the process started here is ended."""
import json, os, pathlib, subprocess, sys, time

def once(exe, home):
    live = home / "live_share" / "실매매_ledger_live.json"; live.unlink(missing_ok=True)
    env = dict(os.environ, ARTITRADE_PC_HOME=str(home), ARTITRADE_SECRETS_DIR=str(home / "no_keys"), APPDATA=str(home / "roaming"), QT_QPA_PLATFORM="offscreen"); env.pop("PYTHONPATH", None)
    p = subprocess.Popen([str(exe)], env=env, cwd=str(home)); end = time.monotonic() + 150
    try:
        while time.monotonic() < end and not live.is_file():
            if p.poll() is not None: break
            time.sleep(1)
    finally: subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    files = home / "files"; mark = files / "ARTITRADE_PHONE_MAIN_V070" / "ARTITRADE_FRESH_EPOCH_V106.json"; log = home / "pc_state" / "engine_worker.log"
    r = {"screen has the records": live.is_file(), "ledger": mark.is_file() and json.loads(mark.read_text("utf-8")).get("state"), "epoch": mark.is_file() and json.loads(mark.read_text("utf-8")).get("epoch_id"), "real orders": (home / "live_orders.sqlite3").is_file(), "old resets": [f.name for f in files.glob("*DONE*")]}
    if not r["screen has the records"] and log.is_file(): print(log.read_text("utf-8", "replace")[-3000:])
    print(json.dumps(r, ensure_ascii=False), flush=True); return r

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); exe, home = (pathlib.Path(x).resolve() for x in sys.argv[1:3]); home.mkdir(parents=True, exist_ok=True); assert not any(home.iterdir()), "the folder must be empty"
    a = once(exe, home); time.sleep(3); b = once(exe, home)
    sys.exit(0 if all(r["screen has the records"] and r["ledger"] == "COMMITTED" and r["real orders"] and not r["old resets"] for r in (a, b)) and a["epoch"] == b["epoch"] else 1)
