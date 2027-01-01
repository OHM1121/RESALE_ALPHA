"""1.3.3 (owner 2026-12-06): the 스와핑 (swapping) strategy = candidates 1 + 4 on ONE BTC 50-day line, with one account and a 30 % monthly withdrawal.

Pure rules, no I/O (the ledger and the daily scan live in swap_v133.py). Everything here is a line-by-line port of the research that chose the strategy (tools/artitrade/analysis:
capproof.engine / World.run, capproof1.eng, capcompound.raw, capwithdraw.simulate; ENTRY_EDGE §25, §44, §48, CANDIDATES.md), so a test can replay the same candles through both.

REGIME  BTC (Upbit KRW-BTC) daily close above its 50-day average -> the LONG sleeve (candidate 4) may place orders; at or below it -> the SHORT sleeve (candidate 1) may.
LONG    signal at the daily close (UTC day = 09:00 KST): RSI(2) < 10 (1.6.8; < 20 until 1.6.7), close > 150-day average, >= 6 coins of the universe closed down >= 5 % that day, regime up.
        Order for the NEXT day: resting BUY limit 4 % below the signal close; filled only if that day's low traded 0.4 % THROUGH it, at min(limit, open).
        Exit: a daily close above the coin's 5-day average -> sold at the next day's open; otherwise the close of the 10th day (the entry day is day 1). No stop.
SHORT   signal: RSI(2) > 95, regime NOT up, >= 6 coins closed up >= 5 % that day. Order: resting SELL limit 1 % above the signal close, filled only if the day's high traded 0.4 % through it,
        at max(limit, open). Exit: a daily close BELOW the 5-day average -> bought back at the next open, else the close of the 10th day. No stop. Funding is paid / received.
COSTS   long: fee 0.10 % round trip + the coin's spread (default 0.30 %) + 0.10 % exit slippage; short: 0.21 % (taker 0.055 % x 2 + slippage 0.05 % x 2) +/- the funding of the holding period.
ACCOUNT seed 2,000,000 won; one entry = 1/5 of the account (cash + invested, the withdrawn money excluded) AT THE MOMENT OF THE ENTRY (1.3.4, owner 2026-12-06, rule D of ENTRY_EDGE section 52: +2,035,334 won against +2,005,337 won with the month-start size; never more than the free cash); at most 5 positions, NO daily entry limit since 1.3.9 (PER_DAY = 5 = the slots; 1.3.3 - 1.3.8: 2 a day), one position per coin;
        at every month end 20 % of a POSITIVE month profit (month = month of the exit) leaves the account into the SAVINGS (the pool); a month that ends in a NET LOSS is made good from the savings: min(savings, the loss) goes back
        into the account (1.3.8, owner 2026-12-06 'withdraw 20 %, refill at the month end'; ENTRY_EDGE section 66); the base for the next month is cash + invested after that.
FLUSH   1.3.7 (owner 2026-12-06, candidate 6, ENTRY_EDGE section 63 / 64): a THIRD kind of entry inside the SAME account, the long in a bear panic. Signal: RSI(2) < 10, regime NOT up (BTC at or below its 50-day average),
        >= 6 coins of the universe closed down >= 5 % that day. Order for the NEXT day: resting BUY limit 8 % below the signal close, filled only if the day's low traded 0.4 % through it, at min(limit, open).
        Exit: a daily close above the coin's 5-day average -> sold at the next open; otherwise the close of the 3rd day (the entry day is day 1; the 10-day hold lost 385,897 won in the falling market of 2026-12, 3 days
        halves the month-end fall: ENTRY_EDGE section 64). No stop. Costs as the long. A coin listed less than 90 days is not bought (as the long). Switch: ENABLE_FLUSH.
NOT in the rule (researched and rejected, ENTRY_EDGE §48 / capsig.py): the 'skip a lone signal' filter - counted on the signals the program can know it keeps only 94 % of the profit and 6 of 24 months
are still losing months, which is a trade-off, not an effect (R26).
"""
from __future__ import annotations

import datetime as dt

VERSION = "SWAP_ENGINE_V133"
UTC = dt.timezone.utc

SEED = 2000000
FRACTION = 0.20
SLOTS = 5
PER_DAY = 5                       # 1.3.9: the daily entry limit is lifted (owner 2026-12-06); the 5 slots are the only cap (1.3.3 - 1.3.8: 2 a day). Before ANY real order read docs/artitrade/LIVE_TRADING_PRECONDITIONS.md
WITHDRAW = 0.20                   # 1.3.8: 20 % of a positive month leaves the account (1.3.3 - 1.3.7: 30 %)
REFILL = True                     # 1.3.8: a net-loss month is made good from the savings (as far as they reach)
HOLD = 10
FLUSH_HOLD = 3                    # candidate 6: the 3rd day close
ENABLE_FLUSH = True               # candidate 6 (1.3.7); the replay tests of the 1.3.3 research switch it off
FLUSH_RSI = 10.0
FLUSH_LIMIT_PCT = 8.0
FLUSH_MIN_BARS = 30
FLUSH_D5_MIN = -0.30              # 0.3.46 (4y net-of-cost backtest 2023-2026): reject vertical freefall (5-day return < -30 %) in FLUSH; 23-24 OOS 0 % damage, 4y 5-slot +990.6만 -> +1,494.3만
MIN_ORDER_KRW = 5000              # 1.4.0: an entry below the exchange's minimum order amount is not an order (paper follows the real process, R15)
NO_DATA_EXTRA_DAYS = 2            # 1.4.0: a position whose coin has no daily bar for hold + 2 days (delisted / halted) is closed at its last close, it must never keep a slot forever
THROUGH = 0.4
BREADTH = 6
BREADTH_MOVE = 0.05
REGIME_DAYS = 50
LONG_RSI = 10.0                   # 1.6.8 (owner 2026-12-13, research SHORT_TERM_SEARCH 'loss months'): candidate 4 buys only deep dips, RSI(2) <= 10 (was < 20); 3 years: 842 -> 500 signals, +4.38 % -> +5.20 % per trade
LONG_TREND_DAYS = 150
LONG_LIMIT_PCT = 4.0
SHORT_RSI = 95.0
SHORT_LIMIT_PCT = 1.0
LONG_FEE = 0.10
LONG_SLIPPAGE = 0.10
DEFAULT_SPREAD = 0.30
SHORT_COST = 0.21
MIN_LISTING_DAYS = 90             # the owner's 'no coin listed less than 3 months' (1.2.7)
NEED_DAYS = 160                   # daily candles needed per coin for the 150-day average and a settled RSI


def rsi2(closes):
    """RSI with period 2 exactly as pandas `ewm(alpha=1/2, adjust=False)` of the up / down moves (the research); None until the second close."""
    out = [None] * len(closes)
    au = ad = None
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        up, dn = (d if d > 0 else 0.0), (-d if d < 0 else 0.0)
        au = up if au is None else 0.5 * au + 0.5 * up
        ad = dn if ad is None else 0.5 * ad + 0.5 * dn
        out[i] = None if ad == 0 else 100.0 - 100.0 / (1.0 + au / ad)      # the research replaces a zero average loss by NaN: no signal
    return out


def sma(values, n, i):
    """Average of the n values ending at index i, None when there are fewer."""
    if i + 1 < n or i < 0:
        return None
    return sum(values[i - n + 1:i + 1]) / n


def regime_up(btc_closes, i=None):
    """True: BTC close above its 50-day average at index i (default the last); False: at or below; None: fewer than 50 closes."""
    i = len(btc_closes) - 1 if i is None else i
    m = sma(btc_closes, REGIME_DAYS, i)
    return None if m is None else btc_closes[i] > m


def day_move(closes, i):
    """Close-to-close return of the coin at index i (None for the first bar)."""
    if i < 1 or closes[i - 1] <= 0:
        return None
    return closes[i] / closes[i - 1] - 1.0


def breadth(histories, day):
    """(down, up): how many coins closed down >= 5 % / up >= 5 % on `day` among `histories` {coin: [(day, o, h, l, c), ...]}."""
    down = up = 0
    for rows in histories.values():
        idx = _index_of(rows, day)
        if idx is None:
            continue
        r = day_move([r[4] for r in rows], idx)
        if r is None:
            continue
        if r <= -BREADTH_MOVE:
            down += 1
        if r >= BREADTH_MOVE:
            up += 1
    return down, up


def _index_of(rows, day):
    if rows and rows[-1][0] == day:
        return len(rows) - 1
    for i in range(len(rows) - 1, -1, -1):
        if rows[i][0] == day:
            return i
        if rows[i][0] < day:
            return None
    return None


def long_signal(rows, i, up, down_breadth):
    """Candidate 4 on the coin's bar i: returns (limit_price, rsi) or None."""
    if not up or down_breadth < BREADTH or i < 1:
        return None
    closes = [r[4] for r in rows[:i + 1]]
    r = rsi2(closes)[i]
    m150 = sma(closes, LONG_TREND_DAYS, i)
    if r is None or m150 is None or not (r < LONG_RSI) or not (closes[i] > m150):
        return None
    return closes[i] * (1.0 - LONG_LIMIT_PCT / 100.0), r


def short_signal(rows, i, up, up_breadth):
    """Candidate 1 on the perpetual's bar i: returns (limit_price, rsi) or None (the regime must be 'not up' and known)."""
    if up is None or up or up_breadth < BREADTH or i < 1:
        return None
    closes = [r[4] for r in rows[:i + 1]]
    r = rsi2(closes)[i]
    if r is None or not (r > SHORT_RSI):
        return None
    return closes[i] * (1.0 + SHORT_LIMIT_PCT / 100.0), r


FILL = "FILL"                     # 1.6.8: the idle-seed filler (채움) of the 스와핑 account, a 4th kind of position (swap_filler_v168): fixed size, its own exits, never decided by the daily scan
FILL_FEE = 0.0005
FILL_SLIP = 0.001                 # a market buy / market sale; the +3 % target is a resting limit sale (no slippage, R35)


def fill_net_pct(entry, price):
    """Net percent of a FILL position after the 0.05 % fee of the buy and of the sale (the slippage is already inside `entry` and `price`)."""
    return 100.0 * (price * (1.0 - FILL_FEE) / entry * (1.0 - FILL_FEE) - 1.0)


def is_upbit(side):
    """The position lives on Upbit KRW (LONG, FLUSH and FILL)."""
    return side in ("LONG", "FLUSH", FILL)


def is_long(side):
    """LONG (candidate 4) and FLUSH (candidate 6) are both bought on Upbit and booked with the long costs; SHORT is the Bybit perpetual."""
    return side in ("LONG", "FLUSH")


def hold_of(side):
    return FLUSH_HOLD if side == "FLUSH" else HOLD


def flush_signal(rows, i, up, down_breadth):
    """Candidate 6 on the coin's bar i: returns (limit_price, rsi) or None. The regime must be known and NOT up."""
    if up is None or up or down_breadth < BREADTH or i < 1:
        return None
    if FLUSH_D5_MIN is not None and i >= 5 and rows[i - 5][4] > 0:
        if rows[i][4] / rows[i - 5][4] - 1.0 < FLUSH_D5_MIN - 1e-12:
            return None
    r = rsi2([x[4] for x in rows[:i + 1]])[i]
    if r is None or not (r < FLUSH_RSI):
        return None
    return rows[i][4] * (1.0 - FLUSH_LIMIT_PCT / 100.0), r


def fill_price(side, limit, bar):
    """The next day's bar (day, o, h, l, c): the resting limit is filled only when the bar traded THROUGH it by 0.4 %."""
    _, o, h, l, _c = bar
    if is_long(side):
        return min(limit, o) if l <= limit * (1.0 - THROUGH / 100.0) else None
    return max(limit, o) if h >= limit * (1.0 + THROUGH / 100.0) else None


def exit_rule(side, rows, i, entry_index):
    """Evaluated on the CLOSED bar i of a position that was filled on bar `entry_index`.
    Returns ('TIME', close) on the 10th day (sold / bought back at that close), ('NEXT_OPEN', None) when the close is on the exit side of the 5-day average (executed at the next open), else None."""
    if i - entry_index >= hold_of(side) - 1:
        return "TIME", rows[i][4]
    closes = [r[4] for r in rows[:i + 1]]
    m5 = sma(closes, 5, i)
    if m5 is None:
        return None
    if is_long(side) and closes[i] > m5:
        return "NEXT_OPEN", None
    if side == "SHORT" and closes[i] < m5:
        return "NEXT_OPEN", None
    return None


def net_percent(side, entry, exit_price, spread=DEFAULT_SPREAD, funding_pct=0.0):
    """Net result of one trade in percent of its size, after costs (and funding for the short)."""
    if is_long(side):
        return 100.0 * (exit_price / entry - 1.0) - (LONG_FEE + spread) - LONG_SLIPPAGE
    return -100.0 * (exit_price / entry - 1.0) + funding_pct - SHORT_COST


class _AllMarkets:
    """`m in BLOCK_ALL` is always true: the warning list could not be read, no long order is made."""

    def __contains__(self, item):
        return True


BLOCK_ALL = _AllMarkets()


def month_key(ts):
    d = dt.datetime.fromtimestamp(ts, UTC)
    return d.year, d.month


class Book:
    """The account. `entries` are offered in the order of the day; `exits` are booked with the UTC time of the exit. Mirrors capwithdraw.simulate (30 % withdrawal, month = exit month)."""

    def __init__(self, seed=SEED, state=None):
        s = state or {}
        self.seed = int(s.get("seed", seed))
        self.cash = float(s.get("cash", seed))
        self.base = float(s.get("base", seed))                 # the account at the last month end (display / research comparison only since 1.3.4)
        self.pool = float(s.get("pool", 0.0))                  # withdrawn money, kept apart
        self.month = tuple(s["month"]) if s.get("month") else None
        self.month_pnl = float(s.get("month_pnl", 0.0))
        self.invested = float(s.get("invested", 0.0))
        self.open = list(s.get("open", []))                     # {id, size, side, market, ...}
        self.per_day = dict(s.get("per_day", {}))
        self.months = list(s.get("months", []))                # closed months: {key, pnl, withdrawn, base, pool}

    def to_dict(self):
        return {"seed": self.seed, "cash": self.cash, "base": self.base, "pool": self.pool, "month": list(self.month) if self.month else None, "month_pnl": self.month_pnl,
                "invested": self.invested, "open": self.open, "per_day": self.per_day, "months": self.months}

    def equity(self):
        return self.cash + self.invested

    def can_enter(self, day_key, market):
        if len(self.open) >= SLOTS or self.per_day.get(day_key, 0) >= PER_DAY:
            return False
        if any(p["market"] == market for p in self.open):
            return False
        return self.cash > 0

    def enter(self, day_key, pos):
        """pos: dict with id, market, side ...; returns the size in won (0 when there is no cash) and adds the position."""
        size = min(FRACTION * (self.cash + self.invested), self.cash)        # 1.3.4: the account of this moment, not the account of the month start
        if size < MIN_ORDER_KRW:                                              # 1.4.0: below the minimum order amount no real order exists
            return 0.0
        self.cash -= size
        self.invested += size
        self.per_day[day_key] = self.per_day.get(day_key, 0) + 1
        self.open.append(dict(pos, size=size))
        return size

    def close(self, pos_id, net_pct):
        """Books the exit of position pos_id with its net percent; returns the profit in won."""
        for k, p in enumerate(self.open):
            if p["id"] == pos_id:
                del self.open[k]
                pnl = p["size"] * net_pct / 100.0
                self.cash += p["size"] + pnl
                self.invested -= p["size"]
                self.month_pnl += pnl
                return pnl
        return 0.0

    def close_month(self, key):
        """Month end: 20 % of a positive month goes to the savings; a net-loss month is made good from the savings (min(savings, loss) back into the account, REFILL);
        the base of the next month is the account after that. Returns (withdrawn, refilled)."""
        p = self.month_pnl
        out = back = 0.0
        if p > 0:
            out = WITHDRAW * p
            self.cash -= out
            self.pool += out
        elif p < 0 and REFILL:
            back = min(self.pool, -p)
            self.cash += back
            self.pool -= back
        self.base = self.cash + self.invested
        self.months.append({"key": list(key), "pnl": round(p), "withdrawn": round(out), "refilled": round(back), "base": round(self.base), "pool": round(self.pool)})
        self.month_pnl = 0.0
        return out, back

    def total(self):
        return self.cash + self.invested + self.pool


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# The daily scan: one call per CLOSED UTC day (09:00 KST), in the order the research accounted it (so a replay gives the same trades).
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def new_state(seed=SEED):
    return {"version": VERSION, "book": Book(seed).to_dict(), "pending": [], "next_id": 1, "blocked": {}, "last_day": None, "decided": {}}


def _bar(rows, day):
    i = _index_of(rows, day)
    return None if i is None else (i, rows[i])


def _ts(day, offset=0):
    return day * 86400 + offset


def _next_month(day):
    """True when UTC day+1 is the first day of a month."""
    return dt.datetime.fromtimestamp(_ts(day + 1), UTC).day == 1


def scan(state, day, krw, perp, spreads=None, funding=None, create_orders=True, caps=True, order=None, opens=None, late_at=None, partial=None, entries=True, long_blocked=None, marks=None):
    """Process the closed UTC day `day`.
    krw   {'KRW-BTC': [(day, o, h, l, c), ...]} ascending daily bars of the universe (BTC must be inside), the last bar being `day` or older
    perp  {'KRW-BTC': [(day, o, h, l, c), ...]} the Bybit perpetual of the SAME coin (the short leg); a coin without a perpetual is simply missing
    spreads {market: percent} the coin's measured spread for the long cost (default 0.30)
    funding callable(market, t_in, t_out) -> percent sum of the funding paid to a short in that period (default 0)
    order {market: rank} who is offered the free slots first on the same day (the live program passes the turnover rank: the more liquid coin first); default alphabetical
    opens {(side, market): price} the OPEN of the day after `day` (the exits decided on this close are executed at once at that price; missing -> they are executed by the next scan from its bar)
    caps  False lifts the slot / per-day / cash limits (used by the replay test of the engine itself)
    long_blocked  markets under an Upbit delisting warning (1.4.1): no NEW order and no fill for the long legs (candidate 4 / 6) in them; BLOCK_ALL when the warning list is unknown; the short leg and every exit are not touched
    entries  False (the strategy is stopped, 1.4.0): the resting orders of an earlier scan are not filled any more, they expire - a stopped strategy takes no new entry
    late_at  epoch seconds: the orders created by THIS scan were placed late (after the order window): they are marked, and judged only on the hourly candles after that moment (1.4.0)
    partial  {order id: (o, h, l, c)} the candle of the order's valid day made only of the hours AFTER the placement of a late order; a late order without one expires (never judged on the whole day)
    Returns the list of events: ENTRY, EXIT, EXPIRED, SKIPPED, ORDER, MONTH. `state` is changed in place."""
    ev = []
    blocked_long = long_blocked if long_blocked is not None else ()
    spreads = spreads or {}
    book = Book(state=state["book"])
    if book.month is None:
        book.month = month_key(_ts(day))
    pend = state["pending"]
    blocked = state["blocked"]
    big = (not caps)

    def booked(day_exit, pos, price, kind, ts_out, late=False):
        m = pos["market"]
        fund = 0.0
        if pos["side"] == "SHORT" and funding is not None:
            try:
                fund = float(funding(m, _ts(pos["entry_day"], 43200), ts_out) or 0.0)
            except Exception:
                fund = 0.0
        pct = net_percent(pos["side"], pos["entry"], price, pos.get("spread", DEFAULT_SPREAD), fund)
        if book.month != month_key(_ts(day_exit)):
            pass
        pnl = book.close(pos["id"], pct)
        blocked["%s|%s" % (pos["side"], m)] = day_exit
        ev.append({"type": "EXIT", "id": pos["id"], "side": pos["side"], "market": m, "day": day_exit, "price": price, "kind": kind, "net_pct": round(pct, 4), "pnl": round(pnl),
                   "funding_pct": round(fund, 4), "late": late, "cash": round(book.cash)})

    # 1. exits decided on the previous close are executed at the open of this day
    for pos in list(book.open):
        if pos["side"] == FILL:
            continue
        if state["decided"].get(str(pos["id"])) != "NEXT_OPEN":
            continue
        rows = (perp if pos["side"] == "SHORT" else krw).get(pos["market"]) or []
        b = _bar(rows, day)
        if b is None:
            continue                                                       # no bar for this day yet: stays decided, executed at the first scan that has it
        booked(day, pos, b[1][1], "MA5", _ts(day), late=(rows[-1][0] > day))
        state["decided"].pop(str(pos["id"]), None)

    # 2. positions that reach the 10th day are closed at that close (the research books them at the start of the day, before the entries of the day)
    for pos in list(book.open):
        if pos["side"] == FILL:
            continue
        rows = (perp if pos["side"] == "SHORT" else krw).get(pos["market"]) or []
        b = _bar(rows, day)
        if b is None:
            continue
        i = b[0]
        j0 = _index_of(rows, pos["entry_day"])
        if j0 is not None and i - j0 >= hold_of(pos["side"]) - 1:
            booked(day, pos, b[1][4], "TIME", _ts(day, 86400))
            state["decided"].pop(str(pos["id"]), None)

    # 2b. 1.4.0: a position whose coin has had no daily bar for hold + 2 days (delisted / halted / a perpetual taken off) is closed at its last close: it must not keep one of the 5 slots for ever
    for pos in list(book.open):
        if pos["side"] == FILL:
            continue
        seen = pos.get("last_seen_day", pos["entry_day"])
        rows = (perp if pos["side"] == "SHORT" else krw).get(pos["market"]) or []
        b = _bar(rows, day) if rows else None
        if b is None and day - seen > hold_of(pos["side"]) + NO_DATA_EXTRA_DAYS:
            booked(day, pos, pos.get("last_close") or pos["entry"], "NO_DATA", _ts(day, 86400))
            state["decided"].pop(str(pos["id"]), None)

    # 3. the resting orders of the previous scan: filled or expired on this day's bar; entries in the research order (longs first, then shorts, coins alphabetical)
    day_key = str(day)
    todo = [o for o in pend if o["valid_day"] == day]
    stale = [o for o in pend if o["valid_day"] < day]
    pend[:] = [o for o in pend if o["valid_day"] > day]
    for o in stale:
        ev.append({"type": "EXPIRED", "id": o["id"], "side": o["side"], "market": o["market"], "day": o["valid_day"], "reason": "missed scan"})
    order = order or {}
    for o in sorted(todo, key=lambda o: ({"LONG": 0, "SHORT": 1}.get(o["side"], 2), order.get(o["market"], 10 ** 6), o["market"])):       # the research order: candidate 4, candidate 1, then candidate 6
        if not entries:
            ev.append({"type": "EXPIRED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "strategy stopped"})
            continue
        if is_long(o["side"]) and o["market"] in blocked_long:
            ev.append({"type": "EXPIRED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "delisting warning (or warning list unknown)"})
            continue
        rows = (perp if o["side"] == "SHORT" else krw).get(o["market"]) or []
        b = _bar(rows, day)
        if b is None:
            ev.append({"type": "EXPIRED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "no bar"})
            continue
        bar = b[1]
        if o.get("late_at"):                                               # 1.4.0: placed after the order window: only the hours after the placement count
            pb = (partial or {}).get(o["id"])
            if not pb:
                ev.append({"type": "EXPIRED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "late order: no hourly candles after the placement"})
                continue
            bar = (day, pb[0], pb[1], pb[2], pb[3])
        px = fill_price(o["side"], o["limit"], bar)
        if px is None:
            ev.append({"type": "EXPIRED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "not traded through the limit"})
            continue
        if big:
            book.cash = max(book.cash, 1e18); book.base = max(book.base, 1e12)
            fits = not any(p["market"] == o["market"] and p["side"] == o["side"] for p in book.open)
        else:
            _yield_fill(book, o["market"], day, day_key, marks, ev)         # 1.6.8: a FILL position gives its slot / cash / coin to a 스와핑 entry
            fits = book.can_enter(day_key, o["market"])
        if not fits:
            ev.append({"type": "SKIPPED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "slots / entries of the day / cash"})
            continue
        pos = {"id": o["id"], "market": o["market"], "side": o["side"], "entry": px, "entry_day": day, "signal_day": o["signal_day"], "limit": o["limit"], "rsi": o["rsi"], "spread": o.get("spread", DEFAULT_SPREAD),
               "last_seen_day": day, "last_close": b[1][4]}
        size = book.enter(day_key, pos)
        if size <= 0:
            ev.append({"type": "SKIPPED", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "reason": "no cash or below the minimum order amount"})
            continue
        ev.append({"type": "ENTRY", "id": o["id"], "side": o["side"], "market": o["market"], "day": day, "price": px, "size": round(size), "limit": o["limit"], "rsi": o["rsi"]})

    # 4. close-based exit decision for every open position
    decided_now = []
    for pos in list(book.open):
        if pos["side"] == FILL:
            continue
        rows = (perp if pos["side"] == "SHORT" else krw).get(pos["market"]) or []
        b = _bar(rows, day)
        if b is None:
            continue
        pos["last_seen_day"] = day                                         # 1.4.0: the coin still trades
        pos["last_close"] = b[1][4]
        j0 = _index_of(rows, pos["entry_day"])
        if j0 is None:
            continue
        r = exit_rule(pos["side"], rows, b[0], j0)
        if r and r[0] == "NEXT_OPEN":
            state["decided"][str(pos["id"])] = "NEXT_OPEN"
            decided_now.append(pos)

    # 5. month end: the 20 % withdrawal / the refill of a loss month happens after every exit of the month is booked, before the first entry / exit of the next month
    if _next_month(day):
        key = month_key(_ts(day))
        out, back = book.close_month(key)
        ev.append({"type": "MONTH", "key": list(key), "pnl": book.months[-1]["pnl"], "withdrawn": round(out), "refilled": round(back), "base": round(book.base), "pool": round(book.pool)})
        book.month = month_key(_ts(day + 1))

    # 5b. the exits decided on this close are executed at the open of the next day as soon as that open is known (the research books them at that open)
    for pos in decided_now:
        px = (opens or {}).get(("LONG" if is_long(pos["side"]) else "SHORT", pos["market"]))
        if px:
            booked(day + 1, pos, px, "MA5", _ts(day + 1))
            state["decided"].pop(str(pos["id"]), None)

    # 6. new signals of this close become the resting orders of the next day
    if create_orders:
        btc = (krw.get("KRW-BTC") or [])
        bb = _bar(btc, day)
        up = regime_up([r[4] for r in btc[:bb[0] + 1]]) if bb else None
        held = {(p["side"], p["market"]) for p in book.open}
        have = {(o["side"], o["market"]) for o in pend}
        down, _u = breadth(krw, day)
        _d, upb = breadth(perp, day)
        if up is True:
            for m in sorted(krw):
                rows = krw[m]
                b = _bar(rows, day)
                if b is None or len(rows) < NEED_DAYS or (day - rows[0][0]) < MIN_LISTING_DAYS:
                    continue
                if m in blocked_long or ("LONG", m) in held or ("LONG", m) in have or blocked.get("LONG|%s" % m, -1) >= day:
                    continue
                s = long_signal(rows, b[0], True, down)
                if s:
                    _queue(state, ev, "LONG", m, day, s, spreads.get(m, DEFAULT_SPREAD), late_at)
        elif up is False:
            for m in sorted(perp):
                rows = perp[m]
                b = _bar(rows, day)
                if b is None or len(rows) < 20:
                    continue
                if ("SHORT", m) in held or ("SHORT", m) in have or blocked.get("SHORT|%s" % m, -1) >= day:
                    continue
                s = short_signal(rows, b[0], False, upb)
                if s:
                    _queue(state, ev, "SHORT", m, day, s, DEFAULT_SPREAD, late_at)
            if ENABLE_FLUSH:
                for m in sorted(krw):
                    rows = krw[m]
                    b = _bar(rows, day)
                    if b is None or len(rows) < FLUSH_MIN_BARS or (day - rows[0][0]) < MIN_LISTING_DAYS:
                        continue
                    if m in blocked_long or ("FLUSH", m) in held or ("FLUSH", m) in have or blocked.get("FLUSH|%s" % m, -1) >= day:
                        continue
                    s = flush_signal(rows, b[0], False, down)
                    if s:
                        _queue(state, ev, "FLUSH", m, day, s, spreads.get(m, DEFAULT_SPREAD), late_at)
    state["book"] = book.to_dict()
    state["last_day"] = day
    return ev


def _yield_fill(book, market, day, day_key, marks, ev):
    """Sells the worst-marked FILL positions at the market (mark minus FILL_SLIP; the entry price when no mark) until a 스와핑 entry of `market` has its slot, its coin and its full size
    (20 % of the equity) - or no FILL position is left. Research: the filler without yielding blocks 스와핑 longs (2025 -152,053원), with yielding it adds."""
    marks = marks or {}
    while True:
        fills = [p for p in book.open if p["side"] == FILL]
        if not fills:
            return
        need = len(book.open) >= SLOTS or any(p["market"] == market for p in book.open) or book.cash < FRACTION * (book.cash + book.invested) - 1e-6
        if not need or book.per_day.get(day_key, 0) >= PER_DAY:
            return
        same = [p for p in fills if p["market"] == market]
        victims = same if same else fills
        victim = min(victims, key=lambda p: (marks.get(p["market"]) or p["entry"]) / p["entry"])
        px = (marks.get(victim["market"]) or victim["entry"]) * (1.0 - FILL_SLIP)
        pct = fill_net_pct(victim["entry"], px)
        pnl = book.close(victim["id"], pct)
        ev.append({"type": "EXIT", "id": victim["id"], "side": FILL, "market": victim["market"], "day": day, "price": px, "kind": "YIELD", "net_pct": round(pct, 4), "pnl": round(pnl),
                   "funding_pct": 0.0, "late": False, "cash": round(book.cash)})


def _queue(state, ev, side, market, day, sig, spread, late_at=None):
    limit, rsi = sig
    oid = state["next_id"]
    state["next_id"] = oid + 1
    order = {"id": oid, "side": side, "market": market, "signal_day": day, "valid_day": day + 1, "limit": limit, "rsi": round(rsi, 3), "spread": spread}
    if late_at:
        order["late_at"] = int(late_at)
    state["pending"].append(order)
    ev.append(dict(order, type="ORDER"))
