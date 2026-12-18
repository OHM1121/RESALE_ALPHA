"""0.3.32 (CC-1): one line per Kiwoom disconnect with the cause. Run: python test_v0332_kiwoom_disconnect_log.py"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import stock_feed_resilience_v0450 as fr  # noqa: E402


class DisconnectLog(unittest.TestCase):
    def setUp(self):
        fr._STATE["disconnect_lines"] = 0
        fr._FAST["ok_at"] = None

    def test_causes(self):
        cases = {
            "sent 1011 (internal error) keepalive ping timeout; no close frame received": "KEEPALIVE_PING_TIMEOUT_1011",
            "ConnectionClosedError: no close frame received or sent": "NO_CLOSE_FRAME",
            "received 1000 (OK) Bye": "CLOSED_1000",
            "등록 거부": "REGISTER_REJECTED",
            "HTTPSConnectionPool(host='api.kiwoom.com')": "DNS_OR_REST_ERROR",
            "TimeoutError: timed out": "TIMEOUT",
            "something else": "OTHER",
        }
        for text, want in cases.items():
            self.assertEqual(fr.disconnect_cause(text), want, text)

    def test_line_is_written_with_lifetime_and_never_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            fr._FAST["ok_at"] = time.monotonic() - 42.0
            self.assertTrue(fr.record_disconnect("sent 1011 keepalive ping timeout", root=tmp))
            self.assertTrue(fr.record_disconnect("no close frame", root=tmp))
            lines = (Path(tmp) / "stock" / fr.DISCONNECT_FILE).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            row = json.loads(lines[0])
            self.assertEqual(row["cause"], "KEEPALIVE_PING_TIMEOUT_1011")
            self.assertGreaterEqual(row["lived_seconds"], 42.0)
            self.assertIn("lag_ms_last10", row)
            self.assertIn("threads", row)
        self.assertFalse(fr.record_disconnect("x", root=Path("Z:/no/such/drive/for/test")))

    def test_the_file_is_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            fr._STATE["disconnect_lines"] = fr.DISCONNECT_MAX_LINES
            self.assertFalse(fr.record_disconnect("x", root=tmp))


if __name__ == "__main__":
    unittest.main(verbosity=1)
