"""0.3.39: a long coin wallet lock wait in the held-exit pass records thread stacks and still runs the pass."""
import json, os, sys, tempfile, threading, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app/src/main/python"))
import ma_v067_coin_runtime as m


class ExitLockWait(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.owner = type("W", (), {})()
        self.owner.lock = threading.RLock()
        self.owner.path = os.path.join(self.dir, "upbit_paper.sqlite3")
        self.out = os.path.join(self.dir, "coin_exit_lock_wait_v0339.jsonl")
        m._EXIT_LOCK_NOTE.update(last=-1e9, count=0)
        self.keep = m.EXIT_LOCK_NOTE_SECONDS
        m.EXIT_LOCK_NOTE_SECONDS = 0.1

    def tearDown(self):
        m.EXIT_LOCK_NOTE_SECONDS = self.keep

    def test_free_lock_writes_nothing(self):
        with m._exit_wallet_lock(self.owner, "KRW-X"):
            pass
        self.assertFalse(os.path.exists(self.out))

    def test_long_wait_is_recorded_and_the_pass_still_runs(self):
        held, free = threading.Event(), threading.Event()

        def slow_holder_for_test():
            with self.owner.lock:
                held.set()
                free.wait(5)

        t = threading.Thread(target=slow_holder_for_test, name="SLOW_HOLDER")
        t.start()
        held.wait(5)
        threading.Timer(0.4, free.set).start()
        ran = []
        with m._exit_wallet_lock(self.owner, "KRW-X"):
            ran.append(1)
        t.join(5)
        self.assertEqual(ran, [1])
        row = json.loads(Path(self.out).read_text(encoding="utf-8"))
        self.assertIn("slow_holder_for_test", row["threads"])
        self.assertTrue(self.owner.lock.acquire(blocking=False))
        self.owner.lock.release()


if __name__ == "__main__":
    unittest.main()
