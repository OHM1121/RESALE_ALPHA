"""0.3.32: supply-demand (수급매매) answers "is the price I evaluate on still the price now?" with ONE official order-book inquiry, instead of refusing a late trade print.

Owner 2026-12-18 (and GEM decision #008 CC-2 = ACCEPT: share the inquiry pace, keep the existing fill-safety rules): a 0B trade print of a stock that is waiting for its entry is refused by the vendor when its exchange or receipt time is
older than 3 s (`ENTRY_BLOCKED_STALE_0B`). A print that is late only because the feed was busy is still a real print of a real price. The question a trader asks is the one 종가베팅 already answers (0.3.30): is that price inside
the book NOW? So the gate is not loosened. Where the vendor would refuse, ONE ka10004 inquiry (`rest_book_confirm_v0580.confirm`, the same shared 3-per-second pace) is made. Only when the book is valid and the print price lies inside
[bid, ask] the print is handed on with its stamps renewed to the moment of that inquiry, and the fresh official book is stored as the stock's KRX book. Otherwise the vendor sees the original print and refuses it exactly as before.

Not changed: vendor core, the 3 s rule itself, the candidate list, the entry commit checks (book age, ask quantity, opener / ceiling rules), wallets, orders. The print price and volume are the print's own; nothing is invented. An entry
candidate only (waiting signal, no position yet), KRX only, a print not older than MAX_AGE_SECONDS, one inquiry per stock per COOLDOWN_SECONDS. Every rescue and every refusal is written to `files/ARTITRADE_MISSED_AUDIT/gmo_rescue_<day>.jsonl`.
Real-trading portability: only a book inquiry is used; nothing depends on paper money. Kill switch: env ARTITRADE_DISABLE_GMO_BOOK_RESCUE=1.
"""
from __future__ import annotations

import datetime as dt
import os
import threading
import time
import types
from pathlib import Path

VERSION = "GMO_STALE_BOOK_V0332"
KST = dt.timezone(dt.timedelta(hours=9))
FRESH_SECONDS = 3.0                 # the vendor rule (d_minute_repair_fast.exchange_stamp_is_fresh); never changed here
MAX_AGE_SECONDS = 120.0             # a print older than this is not a "late delivery"; it is left to the vendor
COOLDOWN_SECONDS = 2.0              # one inquiry per stock in this window; a second late print of the same stock reuses the book
SESSION_START = "0900"
SESSION_END = "1520"
_LOCK = threading.Lock()
_STATE = {"installed": False, "error": "", "last": {}, "stats": {"late": 0, "rescued": 0, "outside_book": 0, "no_answer": 0, "reused": 0, "skipped_old": 0, "skipped_scope": 0}}


def exchange_stamp_is_fresh(exchange_iso, received_iso, now=None, max_age=FRESH_SECONDS):
    """Same body as the vendor function (both stamps must be fresh, fail closed)."""
    now = now or dt.datetime.now(KST)
    try:
        e = dt.datetime.fromisoformat(str(exchange_iso))
        r = dt.datetime.fromisoformat(str(received_iso))
        if not e.tzinfo or not r.tzinfo:
            return False
        er = (now - e).total_seconds()
        rr = (now - r).total_seconds()
        return -0.5 <= er <= max_age and -0.5 <= rr <= max_age and (r - e).total_seconds() <= max_age
    except (ValueError, TypeError, OverflowError):
        return False


def _history(service):
    try:
        import missed_buy_audit_v0330 as mb
        return mb, Path(service.root).resolve().parent.parent / mb.DIR_NAME
    except Exception:
        return None, None


def _age_seconds(iso, now):
    try:
        stamp = dt.datetime.fromisoformat(str(iso))
        if not stamp.tzinfo:
            return None
        return (now - stamp).total_seconds()
    except (ValueError, TypeError):
        return None


def rescue(service, tick, confirm=None, now_fn=None):
    """Returns the tick to hand to the vendor (the original, or a renewed copy). Never raises."""
    try:
        if os.environ.get("ARTITRADE_DISABLE_GMO_BOOK_RESCUE") == "1":
            return tick
        if len(tick) < 9 or tick[7] != "KRX":
            return tick
        code = tick[0]
        now = now_fn() if now_fn else dt.datetime.now(KST)
        if exchange_stamp_is_fresh(tick[8], tick[6], now):
            return tick
        hm = now.strftime("%H%M")
        signals = getattr(service.engine, "signals", {})
        positions = getattr(service.engine, "positions", {})
        if code not in signals or code in positions or not (SESSION_START <= hm < SESSION_END):
            _STATE["stats"]["skipped_scope"] += 1
            return tick
        exchange_age = _age_seconds(tick[8], now)
        receipt_age = _age_seconds(tick[6], now)
        if exchange_age is None or receipt_age is None or max(exchange_age, receipt_age) > MAX_AGE_SECONDS or min(exchange_age, receipt_age) < -0.5:
            _STATE["stats"]["skipped_old"] += 1
            return tick
        _STATE["stats"]["late"] += 1
        price = float(tick[4])
        folder_mod, folder = _history(service)
        info = {"code": code, "price": tick[4], "exchange_age_sec": round(exchange_age, 3), "receipt_age_sec": round(receipt_age, 3)}
        if confirm is None:
            import rest_book_confirm_v0580 as rb
            confirm = rb.confirm
        api = service._api_provider() if getattr(service, "_api_provider", None) else None
        if api is None:
            _STATE["stats"]["no_answer"] += 1
            info["outcome"] = "NO_API"
            if folder_mod:
                folder_mod.write(folder, "gmo_rescue", info)
            return tick
        with _LOCK:
            last = _STATE["last"].get(code)
            reuse = last is not None and (time.monotonic() - last[0]) <= COOLDOWN_SECONDS
        token = ("GMO_LATE", code, int(time.monotonic() // COOLDOWN_SECONDS))
        snap = confirm(types.SimpleNamespace(api=api), code, price, token, None)
        with _LOCK:
            _STATE["last"][code] = (time.monotonic(), snap is not None)
            if len(_STATE["last"]) > 2000:
                _STATE["last"].clear()
        if reuse:
            _STATE["stats"]["reused"] += 1
        if snap is None:
            _STATE["stats"]["no_answer"] += 1
            info["outcome"] = "NOT_VERIFIED"
            try:
                import rest_book_confirm_v0580 as _rb
                info["why"] = _rb.last_why(code) or "NO_INQUIRY_MADE_OR_CACHED_ANSWER"
            except Exception:
                pass
            if folder_mod:
                folder_mod.write(folder, "gmo_rescue", info)
            return tick
        if not (snap["bid"] <= price <= snap["ask"]):
            _STATE["stats"]["outside_book"] += 1
            info.update(outcome="PRICE_OUTSIDE_BOOK", bid=snap["bid"], ask=snap["ask"])
            if folder_mod:
                folder_mod.write(folder, "gmo_rescue", info)
            return tick
        stamp = snap["at"].isoformat()
        renewed = list(tick)
        renewed[6] = stamp
        renewed[8] = stamp
        with service._lock:
            book = service.last_book.get(code)
            if book is None or book[4] <= snap["at"]:
                service.last_book[code] = (snap["ask"], snap["bid"], snap["ask_qty"], snap["bid_qty"], snap["at"])
        _STATE["stats"]["rescued"] += 1
        info.update(outcome="VERIFIED_BY_BOOK", bid=snap["bid"], ask=snap["ask"], ask_qty=snap["ask_qty"], book_at=stamp)
        if folder_mod:
            folder_mod.write(folder, "gmo_rescue", info)
        return type(tick)(renewed) if isinstance(tick, tuple) else renewed
    except Exception as exc:                                     # the vendor behaviour must never depend on this helper
        _STATE["error"] = "%s: %s" % (type(exc).__name__, str(exc)[:120])
        return tick


def patch_service(module, confirm=None, now_fn=None):
    cls = getattr(module, "GMOService", None)
    if cls is None or getattr(cls.on_live_tick, "_v0332_rescue", False):
        return False
    original = cls.on_live_tick

    def on_live_tick(self, tick):
        return original(self, rescue(self, tick, confirm, now_fn))

    on_live_tick._v0332_rescue = True
    on_live_tick.__wrapped__ = original
    cls.on_live_tick = on_live_tick
    return True


def _background():
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        try:
            import d_gmo_runtime
            if patch_service(d_gmo_runtime):
                _STATE["installed"] = True
                return
            if getattr(d_gmo_runtime.GMOService.on_live_tick, "_v0332_rescue", False):
                _STATE["installed"] = True
                return
        except ImportError:
            pass
        except Exception as exc:
            _STATE["error"] = "%s: %s" % (type(exc).__name__, str(exc)[:120])
        time.sleep(2.0)


def install():
    if os.environ.get("ARTITRADE_DISABLE_GMO_BOOK_RESCUE") == "1":
        return False
    threading.Thread(target=_background, name="ARTITRADE_V0332_GMO_RESCUE_INSTALL", daemon=True).start()
    return True


def stats():
    out = dict(_STATE["stats"])
    out["installed"] = _STATE["installed"]
    out["error"] = _STATE["error"]
    return out
