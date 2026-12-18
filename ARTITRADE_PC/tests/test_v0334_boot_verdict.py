"""0.3.34: a missing engine answer is never shown as a ledger guard refusal (12-18 22:01 'TimeoutError: timed out' banner)."""
import os, socket, sys, tempfile, threading, time, unittest, pathlib

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from artitrade_pc import boot_verdict as BV
from artitrade_pc.guard import GuardBlocked


class Kind(unittest.TestCase):
    def test_transport_errors(self):
        for e in (TimeoutError("timed out"), socket.timeout("timed out"), ConnectionRefusedError(10061, "refused"),
                  ConnectionResetError(10054, "reset"), OSError("net down")):
            self.assertEqual(BV.kind(e), BV.TRANSPORT, repr(e))

    def test_guard_answers(self):
        self.assertEqual(BV.kind(GuardBlocked("LEDGER_ROLLBACK_PREVIOUSLY_BLOCKED")), BV.GUARD)
        self.assertEqual(BV.kind(RuntimeError("GuardBlocked: LEDGER_EPOCH_REPLACED_BLOCK_TRADING")), BV.GUARD)

    def test_other_failure(self):
        self.assertEqual(BV.kind(RuntimeError("engine worker exited early (code=1)")), BV.FAILURE)

    def test_text(self):
        self.assertEqual(BV.kind_of_text("TimeoutError: timed out"), BV.TRANSPORT)
        self.assertEqual(BV.kind_of_text("ConnectionRefusedError: [WinError 10061]"), BV.TRANSPORT)
        self.assertEqual(BV.kind_of_text("RuntimeError: GuardBlocked: X"), BV.GUARD)
        self.assertEqual(BV.kind_of_text("RuntimeError: boom"), BV.FAILURE)


class _Sig:
    def __init__(self): self.calls = []
    def emit(self, *a): self.calls.append(a)


class GuardLoop(unittest.TestCase):
    """Runs Hub._guard_loop with a host whose recheck times out, then answers, then refuses."""
    def _hub(self, outcomes):
        from artitrade_pc.hub import Hub
        h = Hub.__new__(Hub)
        h.bridge = None; h.boot = _Sig(); h._stop = threading.Event()
        seq = list(outcomes)
        class H:
            def recheck(_s):
                o = seq.pop(0) if seq else None
                if o is None: h._stop.set(); return
                if isinstance(o, BaseException): raise o
        h.host = H()
        waits = {"n": 0}
        def fake_wait(_t):
            waits["n"] += 1
            return h._stop.is_set() or waits["n"] > len(outcomes) + 1
        h._stop.wait = fake_wait
        return h

    def setUp(self):
        self.tmp = tempfile.mkdtemp(); os.environ["ARTITRADE_PC_HOME"] = self.tmp

    def test_timeout_is_not_a_block_and_the_loop_keeps_running(self):
        h = self._hub([TimeoutError("timed out"), TimeoutError("timed out"), "ok", None])
        h._guard_loop()
        states = [c[0] for c in h.boot.calls]
        self.assertNotIn("blocked", states)
        self.assertEqual(states, ["stalled", "ready"])          # shown only after 2 misses, cleared on the next answer

    def test_single_timeout_shows_nothing(self):
        h = self._hub([TimeoutError("timed out"), "ok", None])
        h._guard_loop()
        self.assertEqual(h.boot.calls, [("ready", "")])

    def test_real_refusal_still_blocks(self):
        h = self._hub([TimeoutError("timed out"), RuntimeError("GuardBlocked: LEDGER_ROLLBACK_PREVIOUSLY_BLOCKED")])
        h._guard_loop()
        self.assertEqual(h.boot.calls[-1][0], "blocked")
        self.assertIn("GuardBlocked", h.boot.calls[-1][1])


class Banner(unittest.TestCase):
    def test_transport_text_never_shows_guard_wording(self):
        from PySide6 import QtWidgets
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from artitrade_pc.ui import main_window as MW
        class W:
            banner = QtWidgets.QLabel()
        w = W()
        MW.MainWindow.on_boot(w, "blocked", "TimeoutError: timed out")
        self.assertNotIn("원장 보호장치가 거절", w.banner.text()); self.assertIn("원장 보호장치 거절이 아닙니다", w.banner.text())
        MW.MainWindow.on_boot(w, "blocked", "RuntimeError: GuardBlocked: LEDGER_ROLLBACK_PREVIOUSLY_BLOCKED")
        self.assertIn("원장 보호장치가 거절", w.banner.text())
        MW.MainWindow.on_boot(w, "failed", "RuntimeError: engine worker exited early")
        self.assertIn("엔진 시작 실패", w.banner.text())


if __name__ == "__main__":
    unittest.main()
