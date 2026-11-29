"""0.8.1 (#200, owner 2026-11-29): the coin MA scan / waiting list covers the top 50 coins by 24h KRW trading value instead of 35.

Evidence: owner screenshot (KERNEL/KRW 30m, 2026-11-29 22:00): the unchanged MA rule fired on the 21:30 bar close (replay on public candles), but the coin ranked 51st of 302 by
24h value, outside the vendor `MARKET_LIMIT = 35`, so it was neither scanned, listed in the MA waiting tab nor bought.

Mechanism: the unmodified vendor `UpbitPaperRunner._universe` slices `rows[:MARKET_LIMIT]` (a module global read at call time) for the scan list (`entry_markets`, candles, books, tickers) and publishes the
same list to both ledgers with `set_top35_for_new_trades`. This module sets `d_upbit.MARKET_LIMIT = 50` and wraps `CoinLedger.set_top35_for_new_trades` so that ONLY the MA ledger gets all 50;
the coin REFERENCE ledger keeps its new-entry gate at the first 35 of the rank-ordered list (its behaviour is unchanged unless the owner asks). Held positions stay tracked as before.
"""
from __future__ import annotations

MARKET_LIMIT = 50
REFERENCE_LIMIT = 35
_STATE = {"installed": False}


def install(d_upbit=None):
    """Idempotent."""
    if _STATE["installed"]:
        return True
    if d_upbit is None:
        import d_upbit
    from coin_ma_engine import MACoinLedger
    native = d_upbit.CoinLedger.set_top35_for_new_trades

    def set_top35_for_new_trades(self, codes, at=None):
        if not isinstance(self, MACoinLedger) and isinstance(codes, (list, tuple)):
            codes = list(codes)[:REFERENCE_LIMIT]            # `_universe` passes the list in rank order
        return native(self, codes, at)

    d_upbit.CoinLedger.set_top35_for_new_trades = set_top35_for_new_trades
    d_upbit.MARKET_LIMIT = MARKET_LIMIT
    _STATE["installed"] = True
    return True
