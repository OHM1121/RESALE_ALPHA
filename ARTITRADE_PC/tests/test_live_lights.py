"""실전 0.0.4 (owner 2027-01-02 20:16): "no key is registered, why is the connection shown as normal?" Public quotes come without a key; the lights follow the accounts."""
import os, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from unittest import mock
from artitrade_pc import edition, system_probe as PR

NO = {"key": False, "at": 0, "ok": False, "why": ""}; OK = {"key": True, "at": 9, "ok": True, "why": ""}
def rec(up, by): return {"live_links": {"키움": dict(NO), "업비트": dict(up), "바이비트": dict(by)}, "market_feed_health_v004": {"coin": {"ws_connected": True, "last_ws_quote_age_sec": 1}}}


class Lights(unittest.TestCase):
    def test_each_state(self):
        r = rec(OK, NO); self.assertEqual([PR.account_state(r, k, "ok") for k in ("internet", "upbit", "kiwoom", "bybit")], ["ok", "ok", "off", "nokey"])
        self.assertEqual(PR.account_state(r, "upbit", "wait"), "wait"); self.assertEqual(PR.account_state(rec(dict(OK, at=0), NO), "upbit", "ok"), "check"); self.assertEqual(PR.account_state(rec(dict(OK, ok=False), NO), "upbit", "ok"), "denied"); self.assertEqual(PR.account_state({}, "bybit", "ok"), "unk")
        with mock.patch.object(edition, "LIVE_STOCK", True): self.assertEqual(PR.account_state(r, "kiwoom", "ok"), "nokey")
    def screen(self, live):
        from PySide6 import QtWidgets
        from artitrade_pc.hub import Hub
        from artitrade_pc.ui.main_window import MainWindow
        from artitrade_pc.ui.pages import LinkPage
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with mock.patch.object(edition, "LIVE", live):
            w = MainWindow(Hub(host=None, bridge=None, demo_file=None)); out = []
            for r in (rec(NO, NO), rec(OK, OK), rec(dict(OK, ok=False), OK)):
                w._chips({"started": True}, r); out.append([w._link_pills[k][0].text()[2:] for k in ("upbit", "kiwoom", "bybit")])
            p = LinkPage(); p.update_data({"snapshot": {"started": True}, "records": rec(NO, NO)}); texts = [x.text() for x in p.findChildren(QtWidgets.QLabel)]; w.close(); return out, texts
    def test_the_real_program_says_what_is_missing(self):
        out, texts = self.screen(True); self.assertEqual(out, [["업비트 키 없음", "키움 꺼 둠", "바이비트 키 없음"], ["업비트", "키움 꺼 둠", "바이비트"], ["업비트 계좌 실패", "키움 꺼 둠", "바이비트"]]); self.assertEqual(texts.count("API 키 없음"), 2); self.assertIn("꺼 둠", texts)
    def test_the_paper_program_is_unchanged(self):
        out, texts = self.screen(False); self.assertEqual(out, [["업비트", "키움", "바이비트"]] * 3); self.assertNotIn("API 키 없음", texts)


if __name__ == "__main__": unittest.main()
