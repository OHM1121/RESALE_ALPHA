"""0.3.32: a refused / reset RPC connection (busy engine) is retried and never shown as a ledger-guard block."""
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artitrade_pc import engine_rpc  # noqa: E402


class RpcRetryTest(unittest.TestCase):
    def setUp(self):
        self.cli = engine_rpc._RpcClient(1, "t")
        self.cli.CONNECT_PAUSE = 0.0

    def test_refused_then_ok_returns_the_answer(self):
        calls = []

        def once(method, args, timeout):
            calls.append(method)
            if len(calls) < 3:
                raise ConnectionRefusedError(10061, "refused")
            return {"ok": True}
        with mock.patch.object(self.cli, "_call_once", side_effect=once), mock.patch.object(engine_rpc.time, "sleep"):
            self.assertEqual(self.cli.call("boot_status"), {"ok": True})
        self.assertEqual(len(calls), 3)

    def test_reset_is_retried_too(self):
        seq = [ConnectionResetError(10054, "reset"), {"x": 1}]

        def once(method, args, timeout):
            v = seq.pop(0)
            if isinstance(v, Exception):
                raise v
            return v
        with mock.patch.object(self.cli, "_call_once", side_effect=once), mock.patch.object(engine_rpc.time, "sleep"):
            self.assertEqual(self.cli.call("snapshot"), {"x": 1})

    def test_gives_up_after_the_retries_with_the_original_error(self):
        with mock.patch.object(self.cli, "_call_once", side_effect=ConnectionRefusedError(10061, "refused")) as m, mock.patch.object(engine_rpc.time, "sleep"):
            with self.assertRaises(ConnectionRefusedError):
                self.cli.call("snapshot")
        self.assertEqual(m.call_count, self.cli.CONNECT_RETRIES)

    def test_engine_answers_are_not_retried(self):
        with mock.patch.object(self.cli, "_call_once", side_effect=RuntimeError("RPC_ERROR")) as m, mock.patch.object(engine_rpc.time, "sleep"):
            with self.assertRaises(RuntimeError):
                self.cli.call("stop")
        self.assertEqual(m.call_count, 1)

    def test_server_backlog_is_large(self):
        src = Path(engine_rpc.__file__).read_text(encoding="utf-8")
        self.assertIn("request_queue_size = 128", src)


if __name__ == "__main__":
    unittest.main()
