"""0.9.7 (#220): the ledger price (`positions.mark`) of every OPEN coin position is refreshed from the live price every few seconds, whatever path failed.

Owner report 2026-12-01 19:58 (coin reference bar, BERA, bought 123 at 19:15): the card said 평가손익 +24,166 (+12.09 %, gauge "현재 138원") while the live price text of the same card said 117
and the price never traded at 138 after the buy. The card draws the profit, the percentage and the gauge from the LEDGER mark; only the small "현재가" text is a separate live overlay
(`price_snapshot_v089`, fed by the Upbit WebSocket trade prices `_v086_last_trade_by_code`).

Why the ledger mark can stand still (CONFIRMED in the vendor source `d_upbit.UpbitPaperRunner`, the 12-01 ledger itself is not in the session so the first stale value is INFERRED):
* a mark is written only by (a) `process_book` for a book accepted by the freshness rule (up to 120 s old while the line is alive, 0.6.8), (b) the WebSocket ticker path, and only when the coin is in `_held_codes`
  and the last mark is more than 2 s old, (c) `_rest_quotes`, which marks held coins only if they are ALSO in `tracked` (the top-50 universe) and only every 30 s while the WebSocket is fresh;
* `_held_codes` is rebuilt by `_rest_books`, which runs through `_try_public_operation` with a back-off, so a rate limit or a failing orderbook call (1,705 `UPBIT_PUBLIC_API` and 5,038
  `UPBIT_WS_BOOK_BACKLOG` rows in the 11-30 coin ledger) stops all marks of a freshly bought coin; a coin that fell out of the top 50 never gets a REST mark at all;
* there is no timestamp of the mark, so nothing could notice that it was old.

What this module does (display / valuation only: marks never change cash, realized P&L, a stop, a target or an order; exits keep using the book bid):
every public cycle (throttled to REFRESH_SECONDS) it takes the codes of all OPEN positions of the reference-bar and MA ledgers, uses the WebSocket trade price of that coin when it is at most WS_MAX_AGE_SECONDS old, and
asks the public REST ticker for the remaining codes (one call for all of them), then hands every price to the runner's own `_dispatch_public_mark` (same plausibility guard as before: wrong scale / 5x jump is rejected).
"""
from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation

VERSION = "COIN_MARK_REFRESH_V097"
REFRESH_SECONDS = 4.0
WS_MAX_AGE_SECONDS = 30.0
REST_MIN_SECONDS = 15.0
_INSTALLED = False


def _dec(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return number if number.is_finite() and number > 0 else None


def open_codes(ledger):
    """Markets with an OPEN position in this ledger (never raises)."""
    if ledger is None:
        return set()
    try:
        with ledger.lock, ledger.connect() as c:
            return {str(r[0]) for r in c.execute("SELECT market FROM positions WHERE status='OPEN'")}
    except Exception:
        return set()


def refresh(runner, now=None):
    """One refresh pass. Returns {code: source} of the marks handed to the ledgers."""
    now = time.time() if now is None else float(now)
    codes = open_codes(getattr(runner, "ledger", None)) | open_codes(getattr(runner, "ma_ledger", None))
    stats = runner.__dict__.setdefault("_v097_mark_stats", {"passes": 0, "ws": 0, "rest": 0, "rest_failed": 0, "last_at": 0.0})
    stats["passes"] += 1
    stats["last_at"] = now
    if not codes:
        return {}
    last = dict(getattr(runner, "_v086_last_trade_by_code", {}) or {})
    marks = {}
    missing = []
    for code in sorted(codes):
        point = last.get(code)
        price = None
        if isinstance(point, (tuple, list)) and len(point) >= 2:
            try:
                age = now * 1000.0 - float(point[0])
                if -2000.0 <= age <= WS_MAX_AGE_SECONDS * 1000.0:
                    price = _dec(point[1])
            except (TypeError, ValueError, OverflowError):
                price = None
        if price is None:
            missing.append(code)
        else:
            marks[code] = (price, "WS_TRADE")
    if missing and now - float(runner.__dict__.get("_v097_rest_at", 0.0)) >= REST_MIN_SECONDS:
        runner.__dict__["_v097_rest_at"] = now
        try:
            rows = runner.client.get("/v1/ticker", {"markets": ",".join(missing)})
            for row in rows if isinstance(rows, list) else []:
                code = str(row.get("market") or "")
                price = _dec(row.get("trade_price"))
                if code in missing and price is not None:
                    marks[code] = (price, "REST_TICKER")
        except Exception:
            stats["rest_failed"] += 1
    done = {}
    for code, (price, source) in marks.items():
        try:
            runner._dispatch_public_mark(code, price, None)
            done[code] = source
            stats["ws" if source == "WS_TRADE" else "rest"] += 1
        except Exception:
            continue
    return done


def install():
    """Wrap the public cycle of the coin runner so the refresh runs inline after the original cycle (at most every REFRESH_SECONDS), never raising."""
    global _INSTALLED
    if _INSTALLED:
        return
    import d_upbit
    native = d_upbit.UpbitPaperRunner._run_public_cycle

    def cycle(self, *args, **kwargs):
        result = native(self, *args, **kwargs)
        try:
            now = time.monotonic()
            if now - float(self.__dict__.get("_v097_mark_at", 0.0)) >= REFRESH_SECONDS:
                self.__dict__["_v097_mark_at"] = now
                refresh(self)
        except Exception:
            pass
        return result

    cycle._v097 = True
    d_upbit.UpbitPaperRunner._run_public_cycle = cycle
    _INSTALLED = True
