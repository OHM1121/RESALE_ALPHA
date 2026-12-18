"""Regression: settings card crashed with `TypeError: sequence item 0: expected str instance, tuple found` (error history 2026-12-16 23:37, feature_system.refresh).

probe_message() returns a (title, text) tuple for the dialog; SystemCard.refresh joined those tuples with " · ". probe_line() is the one-line text for the card."""
import os, pathlib, sys, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from artitrade_pc import system_probe as PR


class ProbeLine(unittest.TestCase):
    def test_probe_message_is_a_tuple_so_joining_it_directly_fails(self):
        self.assertIsInstance(PR.probe_message("kiwoom", {"ok": True}), tuple)
        with self.assertRaises(TypeError):
            " · ".join(PR.probe_message(k, {"ok": True}) for k in ("kiwoom", "upbit"))

    def test_ok_result_is_one_plain_line(self):
        line = PR.probe_line("kiwoom", {"ok": True})
        self.assertIsInstance(line, str); self.assertNotIn("\n", line); self.assertEqual(line, "키움 · 인증 정상")

    def test_failure_with_hints_stays_on_one_line_and_keeps_every_detail(self):
        line = PR.probe_line("upbit", {"ok": False, "message": "인증 실패", "ip_hint": True, "error_name": "no_authorization_ip"})
        self.assertNotIn("\n", line)
        for part in ("업비트", "인증 실패", "허용 IP 불일치 응답", "no_authorization_ip"): self.assertIn(part, line)

    def test_both_brokers_join_into_a_string(self):
        stored = {"kiwoom": {"ok": True}, "upbit": {"ok": False, "message": "x"}}
        text = "  |  ".join(PR.probe_line(k, stored.get(k) or {}) for k in ("kiwoom", "upbit") if stored.get(k))
        self.assertEqual(text, "키움 · 인증 정상  |  업비트 · x")

    def test_missing_message_does_not_raise(self):
        self.assertIsInstance(PR.probe_line("kiwoom", {}), str)


if __name__ == "__main__":
    unittest.main()
