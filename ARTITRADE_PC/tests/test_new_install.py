"""The first start on a PC without a ledger, the way the real program does it: the screen in one process, the engine in another (a self-test in one process hid a missing path)."""
import os, pathlib, sqlite3, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]

START = """
import json, sys, time
from artitrade_pc.engine_rpc import RemoteHost
from artitrade_pc.host import FreshStartRequired
from artitrade_pc import guard, paths
class NoKeys:
    def get(self): return {}
if __name__ == '__main__':
    h, asked = RemoteHost(NoKeys()), False
    try: h.start()
    except FreshStartRequired: asked = True; guard.fresh_start(); h.start()
    time.sleep(12); h.recheck(); assert not list((paths.data_root() / 'files').glob('*DONE*')), 'an old reset ran on a new ledger'; print(json.dumps([asked, guard.read_marker()['state'], h.started, (paths.data_root() / 'live_orders.sqlite3').is_file()])); h.stop()
"""
SCREEN = "from artitrade_pc import paths; paths.use_engine_modules(); import importlib; [importlib.import_module(m) for m in ('fresh_epoch_reset_v106','android_ledger_backup','android_research_bundle','trade_history_evidence_v057','ledger_import_v183','ledger_unblock_v0850')]; print('ok')"



def old_program(folder):
    """What an older program left on the owner's PC: the closing-bet strategy copied it into the new ledger, and ten minutes later the guard blocked that ledger."""
    d = pathlib.Path(folder, "CW_STOCK_V1_0"); d.mkdir(parents=True, exist_ok=True); c = sqlite3.connect(d / "cw_stock_v1_0.sqlite3")
    c.executescript("CREATE TABLE IF NOT EXISTS executions(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, strategy TEXT NOT NULL, position_id INTEGER, code TEXT NOT NULL, name TEXT NOT NULL, side TEXT NOT NULL, qty INTEGER NOT NULL, price INTEGER NOT NULL, fee INTEGER NOT NULL, tax INTEGER NOT NULL, cash_after INTEGER NOT NULL, reason TEXT NOT NULL, pnl INTEGER NOT NULL DEFAULT 0);"
                    "INSERT INTO executions(ts,strategy,position_id,code,name,side,qty,price,fee,tax,cash_after,reason) VALUES('2026-11-04T15:13:28+09:00','CLOSE',8,'086520','x','BUY',6,76300,69,0,1542131,'T')"); c.commit(); c.close(); return str(folder)


class NewInstall(unittest.TestCase):
    def run_it(self, code, live, home):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "ARTITRADE_EDITION", "ARTITRADE_PC_IN_PROCESS")}; env.update(ARTITRADE_PC_HOME=home, APPDATA=home, LOCALAPPDATA=old_program(os.path.join(home, "pc_local")), ARTITRADE_SECRETS_DIR=os.path.join(home, "no_keys"), PYTHONUTF8="1", ARTITRADE_DISABLE_BREADCRUMB="1", PYTHONPATH=str(ROOT), **({"ARTITRADE_EDITION": "LIVE"} if live else {}))
        f = pathlib.Path(home, "start_it.py"); f.write_text(code, encoding="utf-8")
        r = subprocess.run([sys.executable, str(f)], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240); self.assertEqual(r.returncode, 0, r.stderr[-1500:]); return r.stdout.strip().splitlines()[-1]
    def test_the_real_program_begins_with_a_new_book_without_asking(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            self.assertEqual(self.run_it(START, True, d), '[false, "COMMITTED", true, true]'); self.assertEqual(self.run_it(START, True, d), '[false, "COMMITTED", true, true]')
    def test_the_paper_program_asks_and_its_button_works(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d: self.assertEqual(self.run_it(START, False, d), '[true, "COMMITTED", true, false]'); self.assertEqual(self.run_it(START, False, d), '[false, "COMMITTED", true, false]')
    def test_a_lost_book_still_blocks_the_real_program(self):
        code = START.replace("    h, asked", "    guard.Prefs(guard.GUARD_PREF).put(epoch_id='old'); h, asked").replace("    try: h.start()", "    try: h.start()\n    except RuntimeError as e: print('BLOCKED' if 'MARKER_MISSING' in str(e) else e); h.stop(); sys.exit()")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d: self.assertEqual(self.run_it(code, True, d), "BLOCKED")
    def test_the_buttons_of_the_screen_find_the_engines_modules(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d: self.assertEqual(self.run_it(SCREEN, False, d), "ok")


if __name__ == "__main__": unittest.main()
