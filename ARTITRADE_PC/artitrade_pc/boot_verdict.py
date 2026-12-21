"""0.3.34: ONE decision, used by every caller, on what an engine error means for the red banner.

Recurrence (family LEDGER_GUARD_BLOCK, PC side): the banner 'engine start blocked - ledger guard refused' was shown for
errors that were never a guard answer. 0.3.32 fixed only the start path for ConnectionRefused/Reset; on 12-18 22:01 the
periodic recheck (every 600 s) timed out ('TimeoutError: timed out') while the engine was busy and the same banner came back,
and the recheck thread stopped for good. The root defect was that each caller decided on its own ('any exception = blocked').

Rule (fail-closed where it matters, never a false block):
- 'transport': the screen got no answer in time / the connection failed (every OSError: TimeoutError, ConnectionError ...).
  The engine enforces its own guard (host.recheck stops the engine itself on a refusal), so a missing answer is NOT a block.
  A real refusal is still seen: the next recheck answers LEDGER_ROLLBACK_PREVIOUSLY_BLOCKED.
- 'guard': the engine answered with a GuardBlocked refusal.
- 'failure': the engine answered with another error (did not start). Not described as a guard refusal.
"""
from __future__ import annotations

import json
import time

from . import paths

TRANSPORT, GUARD, FAILURE = "transport", "guard", "failure"


def kind(exc) -> str:
    if isinstance(exc, OSError):                      # TimeoutError, socket.timeout, ConnectionRefused/Reset/Aborted, other socket errors
        return TRANSPORT
    if type(exc).__name__ == "GuardBlocked" or "GuardBlocked" in str(exc):
        return GUARD
    return FAILURE


def kind_of_text(text: str) -> str:
    t = str(text or "")
    if "GuardBlocked" in t: return GUARD
    head = t.split(":", 1)[0].strip()
    if head in ("TimeoutError", "timeout", "ConnectionRefusedError", "ConnectionResetError", "ConnectionAbortedError",
                "ConnectionError", "BrokenPipeError", "OSError"):
        return TRANSPORT
    return FAILURE


def detail(exc) -> str:
    return f"{type(exc).__name__}: {exc}"


def note(event: str, info: dict) -> None:
    """Small evidence file (pc_state/engine_answer_v0334.json): last recheck time, durations, transport misses."""
    try:
        p = paths.state_dir() / "engine_answer_v0334.json"
        try: cur = json.loads(p.read_text(encoding="utf-8"))
        except Exception: cur = {}
        row = dict(info); row["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        cur[event] = row
        hist = list(cur.get("history") or [])[-49:]; hist.append({"event": event, **row}); cur["history"] = hist
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8"); tmp.replace(p)
    except Exception:
        pass
