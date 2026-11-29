"""0.8.1 (#200) / 0.8.2 (#201, owner 2026-11-29): the coin scan, the MA entries AND the reference entries cover the top 50 coins by 24h KRW trading value instead of 35.

Evidence: owner screenshot (KERNEL/KRW 30m, 2026-11-29 22:00): the unchanged MA rule fired on the 21:30 bar close (replay on public candles), but the coin ranked 51st of 302 by
24h value, outside the vendor `MARKET_LIMIT = 35`, so it was neither scanned, listed in the MA waiting tab nor bought.

Mechanism: the unmodified vendor `UpbitPaperRunner._universe` slices `rows[:MARKET_LIMIT]` (a module global read at call time) for the scan list (`entry_markets`, candles, books, tickers) and
publishes the same rank-ordered list to both ledgers with `set_top35_for_new_trades`. Setting `d_upbit.MARKET_LIMIT = 50` is the whole change. (0.8.1 additionally wrapped
`set_top35_for_new_trades` to keep the REFERENCE ledger at its first 35; the owner asked for 50 there too, so 0.8.2 removed that wrapper.) Held positions stay tracked as before.
"""
from __future__ import annotations

MARKET_LIMIT = 50
_STATE = {"installed": False}


def install(d_upbit=None):
    """Idempotent."""
    if _STATE["installed"]:
        return True
    if d_upbit is None:
        import d_upbit
    d_upbit.MARKET_LIMIT = MARKET_LIMIT
    _STATE["installed"] = True
    return True
