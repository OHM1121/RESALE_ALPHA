"""0.4.4: a stock that is held is always in the price feed.

Found 2027-01-02 in the paper ledger: 두산밥캣 (bought 12-14, holding limit 12-22, closing-price stop confirmed 12-18) and 크라우드웍스 (limit 12-14) were never sold. The feed takes a stock only when its
market (KOSPI / KOSDAQ) is known; that came from today's ranking or from the memory of the running program. A holding that left the ranking before a restart had neither, was dropped
from the feed without a word, and a strategy that sees no price never sells. Supply-demand holdings had the ranking only. Every price rule, stop and time limit was affected."""
MARKETS = ("KOSPI", "KOSDAQ")
LIMIT = 200


def identity(runner, code, market="", name=""):
    """(market, name): today's ranking, what the position knows, the table of every stock ever ranked; a holding is never refused, the label is only used to build the subscription."""
    for table in ("market_map", "krx_market_map", "nxt_market_map"):
        found = (getattr(runner, table, None) or {}).get(code)
        if found and found[0] in MARKETS:
            return found[0], found[1]
    if market in MARKETS:
        return market, name or code
    try:
        with runner.store.connect() as db:
            row = db.execute("SELECT market,name FROM stocks WHERE code=?", (code,)).fetchone()
        if row and row[0] in MARKETS:
            return row[0], row[1] or name or code
    except Exception:
        pass
    return "KOSPI", name or code


def held(runner, trend):
    """{code: (market, name)} of everything the stock strategies hold that the feed's own list may miss."""
    out = {}
    if trend is not None:
        with trend.lock:
            for p in tuple(trend._positions.values()):
                if p.market == "stock" and p.qty > 0:
                    out[str(p.symbol)] = (p.__dict__.get("market_id", ""), p.__dict__.get("company_name", ""))
    for code in getattr(getattr(runner, "gmo", None), "holding_codes", tuple)():
        out.setdefault(str(code), ("", ""))
    return out


def held_stock_pins(runner, pinned, trend):
    """`pinned` with every holding in it. Should the 200 places ever be taken, a supply-demand candidate that is not held gives way."""
    mine = held(runner, trend)
    for code, known in mine.items():
        if code in pinned:
            continue
        if len(pinned) >= LIMIT:
            waiting = {str(c) for c in getattr(getattr(runner, "gmo", None), "watchlist", tuple)()}
            spare = next((c for c in reversed(list(pinned)) if c in waiting and c not in mine), None)
            if spare is None:
                break
            pinned.pop(spare)
        pinned[code] = identity(runner, code, *known)
    return pinned
