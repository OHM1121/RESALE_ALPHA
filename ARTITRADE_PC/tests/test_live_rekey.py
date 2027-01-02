"""실전 0.0.4 (owner 2027-01-02 20:22): "I press save for the API key and the program closes and restarts". Saved keys are used at once; the program stays open."""
import os, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from unittest import mock
from artitrade_pc import edition, live
from artitrade_pc.live import brokers as B
from tests.test_live_edition import Base, Fake, D


def broker(key, who="A", table=B.COIN, least=5000, cash=1e8):
    f = Fake(table, least, cash); f.key, f.secret, f.keys, f.who = key, key and "s", bool(key), lambda: who; return f


class Rekey(Base):
    def setUp(self):
        super().setUp(); self.no = broker(""); self.x.brokers["coin"] = self.u = self.no; self.x.brokers["perp"] = self.p = broker("", table=[(D(0), D("0.0001"))], least=5); self.p.FEE, self.p.TAX = .00055, 0; self.go()
    def test_a_first_key_is_used_without_a_restart(self):
        self.assertFalse(self.x.view["keys"]["coin"]); new = broker("k1", cash=4e6); self.assertEqual(self.x.rekey({"coin": new, "perp": self.p}), {"coin": ""})
        self.assertEqual((self.x.view["keys"]["coin"], self.x.view["cash"]["coin"], self.x.held_back("coin")), (True, 4e6, "")); self.assertEqual(new.sent, [])
    def test_an_unchanged_key_keeps_its_connection(self):
        a = broker("k1"); self.x.rekey({"coin": a}); self.x.rekey({"coin": broker("k1")}); self.assertIs(self.x.brokers["coin"], a)
    def test_a_wrong_key_says_why(self):
        bad = broker("k1"); bad.mode = "DOWN"; self.assertEqual(self.x.rekey({"coin": bad}), {"coin": "down"}); self.assertNotIn("coin", self.x.accounts)
    def test_a_key_of_another_account_sells_nothing_and_keeps_the_record(self):
        a = broker("k1"); self.x.rekey({"coin": a}); self.x.q("INSERT INTO positions(id,strat,market,symbol,name,qty,opened) VALUES('unified:9','unified','coin','KRW-XRP','XRP',10,1)"); a.held["KRW-XRP"] = 10; self.go()
        b = broker("k2", who="B"); self.assertIn("다른 계좌", self.x.rekey({"coin": b})["coin"]); self.go(70, 8); self.assertEqual(b.sent, []); self.assertEqual(self.held(), {"unified:9": 10.0}); self.assertIn("다른 계좌", self.x.held_back("coin"))
        self.assertEqual(self.x.rekey({"coin": broker("k1")}), {"coin": ""}); self.assertEqual(self.x.held_back("coin"), "")


class Window(unittest.TestCase):
    def press(self, new, result, live_on=True, started=True):
        from PySide6 import QtWidgets
        from artitrade_pc.hub import Hub
        from artitrade_pc.ui import dialogs
        from artitrade_pc.ui.main_window import MainWindow
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); did = []
        class Host:
            class _client:
                call = staticmethod(lambda m, timeout=0: did.append(m) or result)
        Host.started = started
        with mock.patch.object(edition, "LIVE", live_on), mock.patch.object(dialogs, "run_bg", lambda f, g: g(f())), mock.patch.object(QtWidgets.QMessageBox, "warning", lambda *a: did.append(a[2])):
            w = MainWindow(Hub(host=None, bridge=None, demo_file=None), actions={"restart": lambda: did.append("restart")}); w.hub.host = Host(); w._keys_saved(new); w.hub.host = None; w.close()
        return did
    def test_the_program_stays_open(self): self.assertEqual(self.press({"bybit_key": "a"}, {"ok": True, "links": {"perp": ""}}), ["live_keys"])
    def test_a_key_that_cannot_read_the_account_is_told(self): d = self.press({"bybit_key": "a"}, {"ok": True, "links": {"perp": "API key is invalid"}}); self.assertEqual(d[0], "live_keys"); self.assertIn("바이비트: API key is invalid", d[1])
    def test_before_the_engine_runs_nothing_is_needed(self): self.assertEqual(self.press({"bybit_key": "a"}, {}, started=False), [])
    def test_the_paper_program_still_restarts(self): self.assertEqual(self.press({"upbit_access": "a"}, {}, live_on=False), ["restart"])
    def test_without_an_order_part_it_says_so(self): self.assertIsNone(live.new_keys({}))


if __name__ == "__main__": unittest.main()
