"""1.1.6 (#240, owner 2026-12-04 "주식 기준봉 원장분리"): the stock reference-bar ledger gate is split into TWO gates, so research / screen / bookkeeping work can no longer hold the gate the paper trades wait on.

Why not a second ledger FILE: the freezes were never SQLite file contention - every writer takes the ONE Python gate (`TradePriorityRLock`, `DStore.lock`) first, so two files behind one gate would
freeze exactly the same. The 12-04 export (stock/db_gate_long_hold_v0400.jsonl, 1,003 holds of >= 5 s, 5,494 s in total) shows who held it:
  artitrade-fix14-higher-frame-rest  2,371 s   (signal enqueue of the higher frames: it edits pending orders = trading state -> stays on the trading gate)
  ARTITRADE_D_CANDIDATE_RESEARCH_ONLY 2,213 s   (candidate research writes: independent tables -> data gate)
  ARTITRADE_D_REALTIME_READONLY         345 s   (start-up preload / reads -> data gate)
  ARTITRADE_D_HISTORY_INDICATORS        169 s   (enqueues signals -> trading gate)
  hub_records screen snapshots (Dummy-N) ~250 s (display reads -> data gate), rank snapshots (asyncio-N) ~85 s (bookkeeping -> data gate)
Moved in total: 2,832 s (52 %); kept on the trading gate: 2,540 s (46 %). This module puts the independent half (research, preload, screen reads, rank bookkeeping, after-hours bar copy, KRX probe) on its own gate. Everything that can change a position, an order, cash or a
signal decision stays on the original trading gate, so the check-then-act sequences of the engine keep their mutual exclusion. SQLite (WAL) still serialises the actual writes of the two gates; the
Python-level wait - the one that froze the app - is gone for the moved half.

`SplitGate` is installed as `DStore.lock`; it has the interface of `TradePriorityRLock` (acquire / release / with / urgent / snapshot_metrics, the diagnostic attributes read from the trading gate). Off switch:
file `stock/gate_split_v116_off` or `ARTITRADE_GATE_SPLIT=0` (checked when the store is created). Nothing here edits a vendor file; a failure to install leaves the single gate.
"""
from __future__ import annotations

import contextlib
import os
import threading
from pathlib import Path

VERSION = "STOCK_GATE_SPLIT_V116"
OFF_FILE = "gate_split_v116_off"
# thread-name parts (upper case) of workers that only read, or only write independent research / bookkeeping tables
DATA_THREAD_MARKS = ("CANDIDATE_RESEARCH", "REALTIME_READONLY", "KRX_AFTERMARKET_POLICY_PROBE", "V0530_OFFHOURS")
_TLS = threading.local()
_INSTALLED = [False]


def _overrides():
    stack = getattr(_TLS, "override", None)
    if stack is None:
        stack = _TLS.override = []
    return stack


@contextlib.contextmanager
def data_domain():
    """Run the enclosed calls of THIS thread on the data gate (screen snapshot, rank bookkeeping)."""
    stack = _overrides()
    stack.append("data")
    try:
        yield
    finally:
        stack.pop()


def _held():
    stack = getattr(_TLS, "held", None)
    if stack is None:
        stack = _TLS.held = []
    return stack


class SplitGate:
    """The ledger gate seen by the engine: one object, two real gates."""

    def __init__(self, trade, data):
        self.trade = trade
        self.data = data

    # ---------------------------------------------------------------- choosing
    def _pick(self):
        stack = _overrides()
        if stack:
            return self.data
        name = threading.current_thread().name.upper()
        return self.data if any(mark in name for mark in DATA_THREAD_MARKS) else self.trade

    # -------------------------------------------------------------- lock API
    def acquire(self, blocking=True, timeout=-1, *, priority=False):
        gate = self._pick()
        got = gate.acquire(blocking, timeout, priority=priority)
        if got:
            _held().append(gate)
        return got

    def release(self):
        stack = _held()
        if not stack:
            raise RuntimeError("SQLite ledger gate released by nonowner")
        stack.pop().release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()

    def urgent(self):
        import d_storage
        return d_storage._UrgentLedgerContext(self)

    def snapshot_metrics(self, reset=False):
        out = self.trade.snapshot_metrics(reset=reset)
        try:
            out["data_gate"] = self.data.snapshot_metrics(reset=reset)
        except Exception:
            pass
        return out

    def __getattr__(self, name):
        # diagnostic attributes (_owner, _started, _holder_name, _metrics, ...) describe the TRADING gate: the one the paper ticks wait on
        if name in ("trade", "data"):
            raise AttributeError(name)
        return getattr(self.trade, name)


def _enabled(store_root):
    if os.environ.get("ARTITRADE_GATE_SPLIT") == "0":
        return False
    try:
        return not (Path(store_root) / OFF_FILE).exists()
    except Exception:
        return True


def install(d_storage=None, d_live=None):
    """Patch DStore.__init__ once (every store made afterwards gets the split gate) and move the bookkeeping writers to the data gate. Idempotent."""
    if _INSTALLED[0]:
        return False
    if d_storage is None:
        import d_storage
    store_type = d_storage.DStore
    native_init = store_type.__init__

    def init(self, *a, **kw):
        native_init(self, *a, **kw)
        try:
            if _enabled(self.root) and not isinstance(self.lock, SplitGate):
                self.lock = SplitGate(self.lock, d_storage.TradePriorityRLock())
        except Exception:
            pass                                                         # the single gate stays: never a reason to stop the store

    store_type.__init__ = init

    def to_data(function):
        def wrapped(*a, **kw):
            with data_domain():
                return function(*a, **kw)
        wrapped.__name__ = getattr(function, "__name__", "wrapped")
        wrapped._gate_split_wrapped = True
        return wrapped

    for owner, names in ((store_type, ("record_rank_snapshot",)),):
        for name in names:
            function = getattr(owner, name, None)
            if function is not None and not getattr(function, "_gate_split_wrapped", False):
                setattr(owner, name, to_data(function))
    try:
        if d_live is None:
            import d_live
        for cls_name in ("LivePaperRunner",):
            cls = getattr(d_live, cls_name, None)
            function = getattr(cls, "_persist_universe_db", None) if cls is not None else None
            if function is not None and not getattr(function, "_gate_split_wrapped", False):
                setattr(cls, "_persist_universe_db", to_data(function))
    except Exception:
        pass
    _INSTALLED[0] = True
    return True
