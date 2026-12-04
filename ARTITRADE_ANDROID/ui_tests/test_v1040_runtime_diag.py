#!/usr/bin/env python3
"""1.0.4: runtime diagnostics - who holds the ledger gate, who burns CPU, what fills the heap."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

import runtime_diag_v104 as D


class FakeLock:
    def __init__(self):
        self._owner = None
        self._started = 0.0
        self._holder_name = ""


def reset():
    D._STATE.update(thread=None, lines=0, heap_done=False, last_cpu=None, gate_logged={}, errors=0)


class Gate(unittest.TestCase):
    def setUp(self):
        reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def rows(self):
        path = self.root / "stock" / D.FILE
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_a_long_hold_logs_the_holders_stack_once_per_threshold(self):
        release = threading.Event()
        ready = threading.Event()

        def holder_function_for_the_test():
            ready.set()
            release.wait(5)

        th = threading.Thread(target=holder_function_for_the_test, name="asyncio_7")
        th.start()
        self.addCleanup(lambda: (release.set(), th.join()))
        ready.wait(2)
        lock = FakeLock()
        lock._owner = th.ident
        lock._holder_name = "asyncio_7"
        lock._started = time.perf_counter() - 3.0                  # held for 3 s
        row = D.check_gate(self.root, lock)
        self.assertEqual((row["kind"], row["holder"]), ("gate_hold", "asyncio_7"))
        self.assertTrue(any("holder_function_for_the_test" in line for line in row["stack"]), row["stack"])
        self.assertIsNone(D.check_gate(self.root, lock))           # same hold, same level: not again
        lock._started = time.perf_counter() - 11.0                 # a new marker = another hold of the same thread, past 10 s
        self.assertGreaterEqual(D.check_gate(self.root, lock)["held_s"], 11.0)
        lock._owner = None
        self.assertIsNone(D.check_gate(self.root, lock))
        self.assertEqual(len(self.rows()), 2)

    def test_a_short_hold_or_a_free_gate_writes_nothing(self):
        lock = FakeLock()
        self.assertIsNone(D.check_gate(self.root, lock))
        lock._owner = threading.get_ident()
        lock._started = time.perf_counter() - 0.5
        self.assertIsNone(D.check_gate(self.root, lock))
        self.assertEqual(self.rows(), [])

    def test_a_broken_lock_object_never_raises(self):
        self.assertIsNone(D.check_gate(self.root, object()))


class Cpu(unittest.TestCase):
    def test_cpu_rows_name_the_busiest_thread(self):
        hz = D._ticks_per_second()
        prev = {1: ("a", 0), 2: ("b", 0), 3: ("c", 0)}
        cur = {1: ("a", 5 * hz), 2: ("b", 1 * hz), 3: ("c", 0)}
        row = D.cpu_row(prev, cur, 60.0)
        self.assertEqual(row["top"][0], {"thread": "a", "cpu_s": 5.0})
        self.assertEqual(len(row["top"]), 2)                       # idle threads are not listed
        self.assertAlmostEqual(row["process_cpu_pct_of_one_core"], 10.0, places=1)

    def test_proc_reading_does_not_raise_anywhere(self):
        self.assertIsInstance(D.read_threads_cpu(), dict)
        self.assertIsInstance(D.memory_split(), dict)

    def test_the_heap_census_lists_types(self):
        row = D.heap_row()
        self.assertEqual(row["kind"], "heap")
        self.assertGreater(row["objects"], 0)
        self.assertLessEqual(len(row["top_types"]), 15)

    def test_the_file_is_trimmed_and_travels_with_stock_exports(self):
        reset()
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(D.MAX_LINES + 250):
                D.write(tmp, {"kind": "x", "i": i})
            lines = (Path(tmp) / "stock" / D.FILE).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(len(lines), D.MAX_LINES + 200)
            import android_ledger_backup as B
            self.assertTrue(B._candidate(Path(tmp), Path(tmp) / "stock" / D.FILE))

    def test_start_runs_one_thread(self):
        reset()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(D.start(tmp))
            self.assertFalse(D.start(tmp))


if __name__ == "__main__":
    unittest.main()
