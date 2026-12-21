"""0.3.34: screen data is encoded once and the bytes are reused - the screen must receive exactly the same JSON."""
import json
import socket
import struct
import unittest

from artitrade_pc import engine_rpc as R


def _roundtrip(obj):
    a, b = socket.socketpair()
    try:
        R._send_frame(a, obj)
        return R._recv_frame(b)
    finally:
        a.close(); b.close()


class PreEncodedFrame(unittest.TestCase):
    def test_spliced_frame_equals_plain_frame(self):
        tree = {"stock": {"ma": {"positions": [{"code": "005930", "name": "삼성전자", "qty": 3, "px": 61900.5}]}}, "n": None, "ok": True}
        plain = _roundtrip({"ok": True, "result": tree})
        spliced = _roundtrip({"ok": True, "result": R._PreEncoded(R._encode(tree))})
        self.assertEqual(plain, spliced)
        self.assertEqual(spliced["result"]["stock"]["ma"]["positions"][0]["name"], "삼성전자")

    def test_records_answer_shape(self):
        raw = R._encode({"stock": {}})
        body = R._PreEncoded(b'{"unchanged":false,"etag":' + R._encode("abc") + b',"records":' + raw + b'}')
        got = _roundtrip({"ok": True, "result": body})["result"]
        self.assertEqual(got, {"unchanged": False, "etag": "abc", "records": {"stock": {}}})

    def test_plain_results_unchanged(self):
        self.assertEqual(_roundtrip({"ok": False, "error": "X"}), {"ok": False, "error": "X"})


if __name__ == "__main__":
    unittest.main()
