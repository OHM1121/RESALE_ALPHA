"""0.3.33: news trading (뉴스매매) hard-coded Risk Guard. Every limit here is a CONSTANT of this file: a directive, a settings file or the UI cannot raise it.

One question per call: `evaluate(order, ctx)` -> may this BUY order be placed now, at what price and quantity? Pure function (no clock, no file, no network, no order):
the caller passes the time, the book and the wallet state, so every limit is provable by a unit test.

Limits (GEM directive #007 section 2):
  * seed 2,000,000원, at most 5 slots (a slot = one stock held or waiting; DAILY + WEEKLY + MONTHLY are added together, one stock never takes two slots)
  * 6-character KRX code; trading halt / administrative issue / investment warning or risk / unknown status -> blocked (fail closed)
  * KRX tick size: the buy limit is rounded DOWN to a valid tick (never pays more than the directive); the ETF/ETN tick is 5원
  * no entry before 09:10:00 KST (the opening 허수 호가 window) and none from 15:20:00 (closing auction); the quote must itself be stamped at or after 09:10
  * gap-up chase ban: an entry price more than +7 % above the previous close is blocked (exactly +7.00 % is allowed)
  * NO per-stock loss cap (owner 12-21, GEM news v2: the fixed 2 % of the seed was removed). The stop itself must exist and lie below the entry price;
    the estimated loss at the stop is still reported. What limits a loss now is the seed, the order size GEM asks for and the stop
  * market guard: while KODEX 200 or KODEX 코스닥150 (index proxies) trade at or below `index_block_pct` (default -2.0 %) new buys wait

PAPER only. Real orders are not part of this module (R15/R28). Assumptions marked UNVERIFIED: the 15:20 end, the fee/tax estimate (same rates as
market_trend_wallet_v043: fee 0.015 % each way, sell tax 0.20 %), the tick table (KRX table in force since 2023-01-25; confirm against the official notice before any real use).
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

VERSION = "NEWS_RISK_GUARD_V0333"
KST = dt.timezone(dt.timedelta(hours=9))

SEED_KRW = 2_000_000
MAX_SLOTS = 5
LOSS_PCT_MIN = 1.5
LOSS_PCT_MAX = 2.0
GAP_UP_HARD_PCT = 20.0          # GEM #004 (12-21): never above +20 % over the previous close, whatever a directive says
GAP_UP_TIER_PCT = {"DAILY": 12.0, "WEEKLY": 15.0, "MONTHLY": 12.0}      # default when the order names none (MONTHLY not given: the stricter value)
MIN_TRADING_VALUE_DEFAULT = 30_000_000_000      # GEM #004: today's traded value (won) below this = wait, when the order names none
INDEX_BLOCK_PCT_DEFAULT = -2.0
ENTRY_OPEN = dt.time(9, 10, 0)
ENTRY_CLOSE = dt.time(15, 20, 0)
FEE_RATE = 0.00015                  # same value as market_trend_wallet_v043.STOCK_FEE
SELL_TAX_RATE = 0.002               # same value as market_trend_wallet_v043.STOCK_SELL_TAX
CODE_RE = re.compile(r"^[0-9]{4}[0-9A-Z]{2}$")
BAD_WARNING_LEVELS = ("WARNING", "RISK", "DANGER", "투자경고", "투자위험")

# reason codes (stable strings: tests, queue rows and the UI wait text use them)
R_CODE = "INVALID_CODE"
R_SIDE = "SIDE_NOT_BUY"
R_PRICE = "INVALID_PRICE"
R_QTY = "INVALID_QTY"
R_TIER = "INVALID_TIER"
R_DUP = "CODE_ALREADY_HELD_OR_WAITING"
R_SLOTS = "SLOT_LIMIT_5"
R_SEED = "SEED_LIMIT_2000000"
R_STATUS_UNKNOWN = "STATUS_UNKNOWN"
R_HALT = "TRADING_HALTED"
R_ADMIN = "ADMINISTRATIVE_ISSUE"
R_WARN = "INVESTMENT_WARNING_OR_RISK"
R_EARLY = "BEFORE_0910_OPENING_NOISE"
R_QUOTE_EARLY = "QUOTE_STAMPED_BEFORE_0910"
R_LATE = "AFTER_1520_CLOSING_AUCTION"
R_NO_QUOTE = "NO_QUOTE"
R_NO_PREV = "NO_PREVIOUS_CLOSE"
R_GAP = "GAP_UP_OVER_LIMIT"
R_VALUE_UNKNOWN = "TRADING_VALUE_UNKNOWN"
R_VALUE_LOW = "TRADING_VALUE_TOO_LOW"
R_NO_STOP = "NO_STOP_LOSS"
R_LOSS = "MAX_LOSS_PER_STOCK"
R_ASK_ABOVE = "ASK1_ABOVE_LIMIT"
R_ASK_QTY = "ASK1_QTY_TOO_SMALL"
R_TICK = "PRICE_BELOW_ONE_TICK"
R_INDEX = "INDEX_SHOCK_BUY_HOLD"
R_INDEX_UNKNOWN = "INDEX_NOT_READ"

# reasons that can clear later in the same session (the order stays waiting); every other reason cancels the order
TRANSIENT = frozenset({R_EARLY, R_QUOTE_EARLY, R_NO_QUOTE, R_ASK_ABOVE, R_ASK_QTY, R_STATUS_UNKNOWN, R_NO_PREV, R_SLOTS, R_SEED, R_LATE,      # no time limit on an order (owner 12-21): after 15:20 it waits for the next session
                       R_GAP, R_VALUE_UNKNOWN, R_VALUE_LOW, R_INDEX, R_INDEX_UNKNOWN})     # a pullback order waits below the gap line / for the traded value until valid_until


# ---------------------------------------------------------------- KRX tick size
_TICKS = ((2_000, 1), (5_000, 5), (20_000, 10), (50_000, 50), (200_000, 100), (500_000, 500))


def tick_size(price, etf=False):
    """KRX price unit (호가단위) for a stock price in won; ETF / ETN: 5원."""
    p = float(price)
    if etf:
        return 5
    for upper, tick in _TICKS:
        if p < upper:
            return tick
    return 1000


def round_down_to_tick(price, etf=False):
    """Largest valid price <= `price` (a buy limit must never exceed the directive's limit). Uses the tick of the price band it lands in."""
    p = int(price)
    t = tick_size(p, etf)
    r = (p // t) * t
    t2 = tick_size(r, etf) if r > 0 else t
    return (r // t2) * t2 if t2 != t else r


def round_up_to_tick(price, etf=False):
    p = int(price)
    t = tick_size(p, etf)
    r = -(-p // t) * t
    t2 = tick_size(r, etf)
    return -(-r // t2) * t2 if t2 != t else r


def is_valid_tick(price, etf=False):
    p = int(price)
    return p > 0 and p % tick_size(p, etf) == 0


def loss_cap_krw(pct=LOSS_PCT_MAX):
    """Max loss of ONE stock in won. The pct is clamped into 1.5 ~ 2.0 % of the 2,000,000원 seed whatever the caller passes."""
    try:
        v = float(pct)
    except (TypeError, ValueError):
        v = LOSS_PCT_MAX
    v = min(LOSS_PCT_MAX, max(LOSS_PCT_MIN, v))
    return int(round(SEED_KRW * v / 100.0))


def estimated_loss_krw(entry, stop, qty):
    """Loss if the position is closed at its stop: price gap + buy fee + sell fee + sell tax (estimate)."""
    gap = max(0, int(entry) - int(stop)) * int(qty)
    cost = int(round(int(entry) * int(qty) * FEE_RATE)) + int(round(int(stop) * int(qty) * (FEE_RATE + SELL_TAX_RATE)))
    return gap + cost


def stop_price_of(order):
    """Hard stop price in won (valid tick, rounded UP so the stop is never looser than asked). 0 when the order carries no stop."""
    sp = int(order.get("stop_loss_price") or 0)
    if sp > 0:
        return sp
    pct = float(order.get("stop_loss_pct") or 0.0)
    lp = int(order.get("limit_price") or 0)
    if pct > 0 and lp > 0:
        return round_up_to_tick(lp * (1.0 - pct / 100.0))
    return 0


# ---------------------------------------------------------------- guard
@dataclass
class GuardResult:
    allowed: bool
    reasons: list = field(default_factory=list)
    price: int = 0                      # tick-valid buy limit price
    qty: int = 0
    amount: int = 0
    stop_price: int = 0
    est_max_loss: int = 0
    loss_cap: int = 0
    gap_pct: float = float("nan")
    notes: list = field(default_factory=list)

    @property
    def transient(self):
        return bool(self.reasons) and all(r in TRANSIENT for r in self.reasons)

    @property
    def text(self):
        return ", ".join(self.reasons) if self.reasons else "OK"


def _num(v, default=0):
    try:
        f = float(v)
        return f if f == f else default
    except (TypeError, ValueError):
        return default


def _field(order, key):
    v = order.get(key)
    return v if v not in (None, "") else (order.get("extra") or {}).get(key)


def slots_used(held, pending):
    """Distinct stocks held or waiting (all three tiers together)."""
    return {str(x.get("code")) for x in list(held) + list(pending) if x.get("code")}


def committed_krw(held, pending):
    """Money already tied up: cost of the held positions + the reserved amount of the waiting orders."""
    t = 0
    for h in held:
        t += int(_num(h.get("cost", h.get("buy_amount", 0))))
    for p in pending:
        t += int(_num(p.get("reserved", p.get("amount", 0))))
    return t


def evaluate(order, ctx):
    """order: dict (Order.to_dict() shape + `tier`). ctx keys:
         now (aware datetime), held [{code,cost}], pending [{code,reserved}] (the order itself excluded), status {code,halted,administrative,warning,etf},
         quote {ask1, ask1_qty, bid1, open, prev_close, price, trading_value (won, today), stamp (aware datetime)}, loss_pct (optional, clamped).
    The result carries every reason found (not only the first), so the wait row can say all of them."""
    why = []
    notes = []
    code = str(order.get("code") or "").strip().upper()
    tier = str(order.get("tier") or "").upper()
    now = ctx.get("now")
    held, pending = list(ctx.get("held") or []), list(ctx.get("pending") or [])
    quote = ctx.get("quote") or {}
    st = (ctx.get("status") or {})
    st = st.get(code) if isinstance(st.get(code), dict) else (st if "halted" in st or "administrative" in st else None)

    if not CODE_RE.match(code):
        why.append(R_CODE)
    if str(order.get("side") or "BUY").upper() != "BUY":
        why.append(R_SIDE)
    if tier not in ("DAILY", "WEEKLY", "MONTHLY"):
        why.append(R_TIER)

    # --- stock status (fail closed)
    etf = False
    if st is None:
        why.append(R_STATUS_UNKNOWN)
    else:
        etf = bool(st.get("etf"))
        if st.get("halted") is not False:
            why.append(R_HALT)
        if st.get("administrative") is not False:
            why.append(R_ADMIN)
        if str(st.get("warning") or "").upper() in BAD_WARNING_LEVELS or str(st.get("warning") or "") in BAD_WARNING_LEVELS:
            why.append(R_WARN)

    # --- clock
    if not isinstance(now, dt.datetime) or now.tzinfo is None:
        why.append(R_EARLY)
        notes.append("no aware clock given: treated as before 09:10")
    else:
        t = now.astimezone(KST).time()
        if t < ENTRY_OPEN:
            why.append(R_EARLY)
        elif t >= ENTRY_CLOSE:
            why.append(R_LATE)
        stamp = quote.get("stamp")
        if isinstance(stamp, dt.datetime) and stamp.tzinfo is not None:
            s = stamp.astimezone(KST)
            if s.time() < ENTRY_OPEN or s.date() != now.astimezone(KST).date():
                why.append(R_QUOTE_EARLY)

    # --- price: LIMIT_ASK1 capped by the directive limit, rounded down to a valid tick
    limit = int(_num(order.get("limit_price")))
    ask1 = int(_num(quote.get("ask1")))
    if limit <= 0:
        why.append(R_PRICE)
    if ask1 <= 0:
        why.append(R_NO_QUOTE)
    price = 0
    if limit > 0 and ask1 > 0:
        if ask1 > limit:
            why.append(R_ASK_ABOVE)
        price = min(round_down_to_tick(limit, etf), ask1)
        if not is_valid_tick(price, etf):
            price = round_down_to_tick(price, etf)
        if price <= 0:
            why.append(R_TICK)

    # --- gap-up chase ban (integer arithmetic: exactly +7.00 % passes)
    prev = int(_num(quote.get("prev_close", order.get("prev_close"))))
    gap_pct = float("nan")
    asked = _num(_field(order, "max_entry_gap_pct"))
    gap_limit = min(GAP_UP_HARD_PCT, asked if asked > 0 else GAP_UP_TIER_PCT.get(tier, min(GAP_UP_TIER_PCT.values())))      # the order's own value first, capped at +20 %
    gap_bp = int(round(gap_limit * 100))
    if asked > GAP_UP_HARD_PCT:
        notes.append(f"directive gap limit {asked:g}% is held at the hard {GAP_UP_HARD_PCT:g}%")
    if prev <= 0:
        why.append(R_NO_PREV)
    elif price > 0:
        gap_pct = (price - prev) * 100.0 / prev
        if (price - prev) * 10000 > gap_bp * prev:
            why.append(R_GAP)
    ref_for_gap = int(_num(quote.get("price")))
    if prev > 0 and ref_for_gap > 0 and (ref_for_gap - prev) * 10000 > gap_bp * prev and R_GAP not in why:
        why.append(R_GAP)                       # the market itself already trades above the line: no chase even when the limit is low

    # --- traded value of the day (the order's line, else 300억; unknown = wait)
    need = int(_num(_field(order, "min_trading_value_krw"))) or MIN_TRADING_VALUE_DEFAULT
    traded = _num(quote.get("trading_value"), -1)
    if traded < 0:
        why.append(R_VALUE_UNKNOWN)
    elif traded < need:
        why.append(R_VALUE_LOW)

    # --- quantity
    qty = int(_num(order.get("qty")))
    if qty <= 0 and int(_num(order.get("budget_krw"))) > 0 and price > 0:
        qty = int(_num(order.get("budget_krw"))) // price
    if qty <= 0:
        why.append(R_QTY)
    amount = price * qty if price > 0 and qty > 0 else 0

    # --- ask quantity (a paper fill needs the whole size at the first ask)
    aq = quote.get("ask1_qty")
    if aq is not None and qty > 0 and _num(aq, -1) >= 0 and int(_num(aq)) < qty:
        why.append(R_ASK_QTY)

    # --- seed and slots (held + waiting, three tiers together)
    used = slots_used(held, pending)
    if code in used:
        why.append(R_DUP)
    elif len(used) >= MAX_SLOTS:
        why.append(R_SLOTS)
    if amount > 0 and committed_krw(held, pending) + amount > SEED_KRW:
        why.append(R_SEED)

    # --- market guard (index proxies). `index_required` = the engine reads them; unknown = wait, never a guess
    index = [float(v) for v in (ctx.get("index_pct") or {}).values() if v is not None]
    if ctx.get("index_required") and len(index) < 2:
        why.append(R_INDEX_UNKNOWN)
    block = _num(order.get("index_block_pct"), INDEX_BLOCK_PCT_DEFAULT) or INDEX_BLOCK_PCT_DEFAULT
    if index and min(index) <= block:
        why.append(R_INDEX)

    # --- stop (required); the estimated loss at the stop is reported, not capped
    stop = stop_price_of({**order, "limit_price": price or limit})
    cap = loss_cap_krw(ctx.get("loss_pct", LOSS_PCT_MAX))
    est = 0
    if stop <= 0 or (price > 0 and stop >= price):
        why.append(R_NO_STOP)
    elif price > 0 and qty > 0:
        est = estimated_loss_krw(price, stop, qty)

    why = list(dict.fromkeys(why))
    return GuardResult(allowed=not why, reasons=why, price=price, qty=qty, amount=amount, stop_price=stop, est_max_loss=est, loss_cap=cap, gap_pct=gap_pct, notes=notes)


def max_qty_for_loss(price, stop, loss_pct=LOSS_PCT_MAX):
    """Largest quantity whose estimated stop loss stays inside the cap (a helper for the directive writer; the guard itself blocks, it never shrinks an order)."""
    if price <= 0 or stop <= 0 or stop >= price:
        return 0
    per = estimated_loss_krw(price, stop, 1000) / 1000.0
    return int(loss_cap_krw(loss_pct) // per) if per > 0 else 0


STATIC_REASONS = frozenset({R_CODE, R_SIDE, R_TIER, R_DUP, R_SLOTS, R_SEED, R_NO_STOP, R_LOSS, R_QTY, R_PRICE, R_TICK})


def static_check(order, held, pending, loss_pct=LOSS_PCT_MAX):
    """Limits that do not depend on the clock or the book: code, tier, slots, seed, duplicate, stop, one-stock loss. Used when a directive is queued;
    the live checks (09:10, gap, status, book, index) run again at placement. Priced at the directive's own limit."""
    limit = int(_num(order.get("limit_price")))
    quote = {"ask1": limit, "ask1_qty": None, "prev_close": limit, "price": limit, "stamp": dt.datetime(2000, 1, 1, 10, 0, tzinfo=KST)}
    ctx = {"now": dt.datetime(2000, 1, 1, 10, 0, tzinfo=KST), "held": held, "pending": pending, "loss_pct": loss_pct, "quote": quote,
           "status": {"halted": False, "administrative": False, "warning": "", "etf": bool(order.get("etf"))}}
    r = evaluate(order, ctx)
    r.reasons = [x for x in r.reasons if x in STATIC_REASONS]
    r.allowed = not r.reasons
    return r
