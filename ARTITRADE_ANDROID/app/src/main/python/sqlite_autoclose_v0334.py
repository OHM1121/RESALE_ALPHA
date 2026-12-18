"""0.3.34 (owner 12-18): close SQLite connections that are opened for one `with` block and never closed.

Root of the engine's growth and of the long full-collector pauses (0.3.33 measured up to 13,968 ms): Python's sqlite3
context manager commits but does not close. A connection is a reference cycle, so every `with store.connect() as c:`
leaves a live connection behind until the oldest-generation collector walks the whole heap. 0.3.32: 15,033 live
connections, 59,828 statements, working set 2.5 GB.

The vendor already has the right tool (d_storage._AutocloseConnection, used by its own Storage.connect). Three
vendor stores and the AI research capture do not use it; every call site of these four methods is a `with` block
(checked: no call keeps the connection after the block). This module gives those four methods the same factory.
Connections that are deliberately kept open (short_ledger_v120, market_panic_ledger_v159, news_execution_bridge)
are untouched. Kill switch: ARTITRADE_DISABLE_SQLITE_AUTOCLOSE=1.
"""
from __future__ import annotations

import os
import sqlite3

VERSION = "SQLITE_AUTOCLOSE_V0334"
_STATE = {"installed": False, "patched": [], "skipped": ""}


class AutocloseConnection(sqlite3.Connection):
    """Same behaviour as d_storage._AutocloseConnection: commit / roll back as before, then close."""
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


def _at_close_connect(self):
    c = sqlite3.connect(self.db_path, timeout=15, isolation_level=None, factory=AutocloseConnection)
    c.row_factory = sqlite3.Row; c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA synchronous=NORMAL'); c.execute('PRAGMA busy_timeout=15000')
    return c


def _journal_db(self):
    c = sqlite3.connect(str(self.path), timeout=10, factory=AutocloseConnection); c.row_factory = sqlite3.Row
    return c


def _history_connect(self):
    c = sqlite3.connect(str(self.path), timeout=10, factory=AutocloseConnection)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA busy_timeout=10000')
    return c


_TARGETS = (("at_close_store", "AtCloseStore", "connect", _at_close_connect),
            ("android_live_bridge", "Journal", "_db", _journal_db),
            ("at_accumulate_history_v11", "HistoricalVolumeStore", "_connect", _history_connect))


def install() -> dict:
    if _STATE["installed"]:
        return dict(_STATE)
    if os.environ.get("ARTITRADE_DISABLE_SQLITE_AUTOCLOSE") == "1":
        _STATE["skipped"] = "KILL_SWITCH"; return dict(_STATE)
    import importlib
    for mod_name, cls_name, meth, fn in _TARGETS:
        try:
            cls = getattr(importlib.import_module(mod_name), cls_name)
            if getattr(getattr(cls, meth, None), "_v0334_autoclose", False):
                continue
            fn._v0334_autoclose = True
            setattr(cls, meth, fn)
            _STATE["patched"].append(f"{mod_name}.{cls_name}.{meth}")
        except Exception as exc:                      # a store that is not present stays as it was
            _STATE["skipped"] += f"{mod_name}:{type(exc).__name__};"
    _STATE["installed"] = True
    return dict(_STATE)


def stats() -> dict:
    return dict(_STATE)
