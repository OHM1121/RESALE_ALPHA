"""Live price overlay = refreshVisiblePriceViews / bindFastVisiblePrice / overlayLiveStockQuotes / liveQuoteRevision / displayPositionMark of the phone.
DISPLAY ONLY: it never changes a wallet, a fill, a decision or a stored ledger row; the records tree handed to the screens is a view copy that the
hub rebuilds from the engine every 8 s, and the original ledger value stays available as `ledger_last_price` / `ledger_unrealized_pnl`.

What the phone did and what this does:
  * stock rows: overlayLiveStockQuotes (snapshot.stock_quote_live_v086.quotes[code]) writes stock_quote_checked_v066 / status / source / venue / times /
    expires / stock_quote_display_price - exactly the fields positionMark() of the screens reads (pos_mark in model.py).
  * price plane (price_snapshot_v089, written by the service every 1.2 s): quotes for stock and coin; when a quote exists the row carries
    live_price / live_quote_fresh / live_quote_label / live_quote_time (what the dot + caption of the card said), coin rows additionally show the live price as
    last_price (the ledger value is kept in ledger_last_price) so every existing screen shows the 2.5 s mark, not the 8 s records mark."""
import math, time
from . import model as M

def _finite(v): return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
def _num(o, *keys):
    for k in keys:
        v = o.get(k) if isinstance(o, dict) else None
        if v is None or isinstance(v, bool): continue
        try:
            f = float(str(v).replace(",", "")) if not isinstance(v, (int, float)) else float(v)
            if math.isfinite(f): return f
        except ValueError: pass
    return float("nan")

def norm_code(code, market):
    """bindFastVisiblePrice: stock codes lose the A prefix and the _NX suffix; coin codes must be KRW-*."""
    code = str(code or "").strip()
    if market == "stock":
        if code.startswith("A") and len(code) == 7: code = code[1:]
        if code.endswith("_NX"): code = code[:-3]
        return code
    return code if code.startswith("KRW-") else ""

def _is_stock_code(code): c = str(code or "").strip(); return (len(c) == 7 and c[0] == "A" and c[1:].isdigit()) or (len(c) == 6 and c.isdigit())

def _code_of(row): return str(row.get("code") or row.get("symbol") or row.get("market") or "").strip()

def live_label(quote, market, now_ms):
    """The caption of the quote dot: (fresh, label, time_text)."""
    state = str(quote.get("status") or "LAST"); expires = int(_num(quote, "expires_ms") if _finite(_num(quote, "expires_ms")) else 0)
    fresh = state == "FRESH" and expires > now_ms; source = "키움" if market == "stock" else "업비트"
    trade_ms = int(_num(quote, "exchange_ms") if _finite(_num(quote, "exchange_ms")) else 0); text = str(quote.get("exchange_at") or "")
    if trade_ms > 0: text = f"{max(0, (now_ms - trade_ms) // 1000)}초 전 체결"
    elif len(text) >= 19: text = text[11:19] + " 체결"
    official_rest = market == "stock" and "REST" in str(quote.get("source") or "")
    label = f"실시간 {source} WS" if fresh else (f"{source} 공식 REST 조회값(실시간 WS 아님)" if official_rest else f"마지막 {source} 시세(실시간 아님)")
    venue = str(quote.get("venue") or "")
    if market == "stock" and venue: label += " · " + venue
    return fresh, label, text

def overlay_stock_quotes(snapshot, positions):
    """overlayLiveStockQuotes: only quote evidence of the engine's own live-quote table; a code without a quote gets NO price (no false live price)."""
    live = (snapshot or {}).get("stock_quote_live_v086") or ((snapshot or {}).get("strategy_runtime") or {}).get("stock_quote_live_v086") or {}
    quotes = live.get("quotes") or {}
    if not quotes or not positions: return 0
    n = 0
    for held in positions:
        if not isinstance(held, dict) or not _is_stock_code(_code_of(held)): continue
        q = quotes.get(norm_code(_code_of(held), "stock"))
        if not isinstance(q, dict): continue
        price = _num(q, "price")
        if not _finite(price) or price <= 0: continue
        held.update(stock_quote_checked_v066=True, stock_quote_status=str(q.get("status") or "NOT_RECEIVED"), stock_quote_source=str(q.get("source") or ""), stock_quote_venue=str(q.get("venue") or ""),
                    stock_quote_exchange_at=str(q.get("exchange_at") or ""), stock_quote_received_at=str(q.get("received_at") or ""), stock_quote_expires_ms=int(_num(q, "expires_ms")) if _finite(_num(q, "expires_ms")) else 0,
                    stock_quote_display_price=price)
        n += 1
    return n

def live_quote_revision(snapshot):
    q = ((snapshot or {}).get("stock_quote_live_v086") or ((snapshot or {}).get("strategy_runtime") or {}).get("stock_quote_live_v086")) or {}
    return str(q.get("revision") or "")

def _walk_rows(node, depth=0):
    """Every list of dict rows under the keys positions / holdings / pending / candidates of the records tree."""
    if depth > 7: return
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("positions", "holdings", "pending", "pending_orders", "candidates") and isinstance(v, list):
                for r in v:
                    if isinstance(r, dict): yield r
            elif isinstance(v, (dict, list)): yield from _walk_rows(v, depth + 1)
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, (dict, list)): yield from _walk_rows(v, depth + 1)

def apply_price_overlay(records, snapshot, price_snap, now_ms=None):
    """Mutates `records` (the display copy) in place and returns it. Safe on empty / error inputs."""
    if not isinstance(records, dict) or not records: return records
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000); plane = price_snap if isinstance(price_snap, dict) and price_snap.get("ready") else None
    rows = list(_walk_rows(records)); stock_rows = [r for r in rows if _is_stock_code(_code_of(r))]
    overlay_stock_quotes(snapshot, stock_rows)
    for r in rows:
        code_raw = _code_of(r); market = "stock" if _is_stock_code(code_raw) else "coin" if code_raw.startswith("KRW-") else ""
        if not market: continue
        if plane is None:
            continue
        quote = (((plane.get(market) or {}).get("quotes")) or {}).get(norm_code(code_raw, market))
        if not isinstance(quote, dict):
            r["live_quote_label"] = "실시간 수신 미확인 · 이전 원장 평가가는 최신가 아님"; r["live_quote_fresh"] = False; r.pop("live_price", None)
            if "ledger_last_price" in r: r["last_price"] = r["ledger_last_price"]      # no quote any more: back to the ledger value, never a stale live print
            if "ledger_unrealized_pnl" in r and r["ledger_unrealized_pnl"] is not None:
                r["unrealized_pnl"] = r["net_pnl"] = r["ledger_unrealized_pnl"]; r["unrealized_pct"] = r.get("ledger_unrealized_pct")
            continue
        price = _num(quote, "price")
        if not _finite(price) or price <= 0: continue
        fresh, label, text = live_label(quote, market, now_ms)
        r["live_price"] = price; r["live_quote_fresh"] = fresh; r["live_quote_label"] = label + (" · " + text if text else "") + " · 화면용 가격 · 체결판단·원장 손익은 별도"; r["live_quote_time"] = text
        if market == "stock":
            r.update(stock_quote_checked_v066=True, stock_quote_status=str(quote.get("status") or "LAST"), stock_quote_source=str(quote.get("source") or ""), stock_quote_venue=str(quote.get("venue") or ""),
                     stock_quote_exchange_at=str(quote.get("exchange_at") or ""), stock_quote_expires_ms=int(_num(quote, "expires_ms")) if _finite(_num(quote, "expires_ms")) else 0, stock_quote_display_price=price)
        else:
            if r.get("perp") or r.get("short") or str(r.get("leg_side") or "").upper() == "SHORT":      # a perpetual is priced in USDT: an Upbit won price must never land on it
                continue
            if "ledger_last_price" not in r: r["ledger_last_price"] = r.get("last_price")
            r["last_price"] = price                                  # display-only live mark; original ledger value kept in ledger_last_price
            entry = _num(r, "entry_price", "entry", "avg_buy_price", "buy_price")
            qty = _num(r, "qty", "quantity", "holding_qty")
            if _finite(entry) and entry > 0 and _finite(qty) and qty > 0:
                if "ledger_unrealized_pnl" not in r:
                    stored = _num(r, "unrealized_pnl", "net_pnl", "paper_pnl")
                    r["ledger_unrealized_pnl"] = stored if _finite(stored) else None
                    r["ledger_unrealized_pct"] = r.get("unrealized_pct")
                live_pnl = coin_live_net(r, price, qty)
                if _finite(live_pnl):
                    r["unrealized_pnl"] = live_pnl
                    r["net_pnl"] = live_pnl
                    cost = M.pos_cost(r)
                    r["unrealized_pct"] = live_pnl / cost * 100.0 if _finite(cost) and cost > 0 else None
    return records

# sell-side cost of one more won of price, per market-panic rule (market_panic_engine_v159: slip + fee); everything else pays the fee only
_SELL_COST = {"PANIC": 0.0055, "FILL": 0.0015, "REL": 0.0035}

def coin_live_net(r, price, qty):
    """Open coin result at the live price WITH costs (0.3.42): the engine's own net result (fees, slippage already in it) moved by the price change since the engine's mark.
    The former (price - entry) x qty wiped the costs off the screen. Without an engine number: price x qty after the sell fee, minus the money paid including the buy fee."""
    base, mark = r.get("ledger_unrealized_pnl"), _num(r, "mark", "ledger_last_price")
    if isinstance(base, (int, float)) and _finite(base) and _finite(mark) and mark > 0:
        cost = 0.0025 if r.get("account") else _SELL_COST.get(str(r.get("rule") or "").upper(), M.COIN_FEE_RATE)      # `account` = a 유니파이드 전략 row (0.25 % a side)
        return base + (price - mark) * qty * (1.0 - cost)
    return M.coin_net_pnl(r, price)

_FUNDING_CACHE = {}   # (symbol, entry_sec) -> (fetched_mono, pct_float_or_None)

def _bybit_perp_symbol(code_raw: str) -> str:
    s = str(code_raw or "").strip().upper()
    if s.startswith("KRW-"): s = s[4:]
    elif s.startswith("USDT-"): s = s[5:]
    return s if s.endswith("USDT") else (s + "USDT" if s else "")

def _fetch_bybit_funding_pct(code_raw: str, entry_sec: int, now_sec: int):
    """Cached (5m) read-only Bybit public funding history sum (%) over (entry_sec, now_sec] for an open SHORT."""
    sym = _bybit_perp_symbol(code_raw)
    if not sym or entry_sec <= 0 or now_sec <= entry_sec: return None
    key = (sym, int(entry_sec))
    now_m = time.monotonic()
    hit = _FUNDING_CACHE.get(key)
    if hit is not None and now_m - hit[0] < 300.0:
        return hit[1]
    pct = None
    try:
        import urllib.request, urllib.parse, json as _json
        qs = urllib.parse.urlencode({"category": "linear", "symbol": sym, "startTime": int(entry_sec) * 1000, "endTime": int(now_sec) * 1000, "limit": 200})
        req = urllib.request.Request("https://api.bybit.com/v5/market/funding/history?" + qs, headers={"User-Agent": "ARTITRADE-PC"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            obj = _json.loads(resp.read().decode("utf-8", "replace"))
        rows = ((obj.get("result") or {}).get("list")) or []
        total = 0.0
        for row in rows:
            ts = int(row.get("fundingRateTimestamp") or 0) // 1000
            if entry_sec < ts <= now_sec:
                total += float(row.get("fundingRate") or 0.0)
        pct = round(100.0 * total, 4)
    except Exception:
        pct = hit[1] if hit is not None else None
    _FUNDING_CACHE[key] = (now_m, pct)
    return pct

def _apply_live_short_funding(records, now_ms: int):
    now_sec = int(now_ms // 1000)
    for r in _walk_rows(records):
        if not (r.get("short") or str(r.get("leg_side") or "").upper() == "SHORT"): continue
        if str(r.get("status") or "").upper() not in ("", "OPEN"): continue
        fp_existing = _num(r, "funding_pct")
        if _finite(fp_existing) and r.get("_funding_live_src") != "bybit":
            continue
        entry_raw = _num(r, "entry_at", "buy_at", "entry_ts", "created_at")
        entry_sec = int(entry_raw // 1000) if _finite(entry_raw) and entry_raw > 1e11 else (int(entry_raw) if _finite(entry_raw) and entry_raw > 1e8 else 0)
        if entry_sec <= 0: continue
        fp = _fetch_bybit_funding_pct(_code_of(r), entry_sec, now_sec)
        if fp is None: continue
        r["funding_pct"] = fp; r["_funding_live_src"] = "bybit"
        entry = _num(r, "entry_price", "entry", "avg_buy_price", "buy_price")
        mark = _num(r, "last_price", "mark", "current_price", "market_price")
        size = _num(r, "buy_amount", "size", "entry_amount")
        if _finite(entry) and entry > 0 and _finite(mark) and mark > 0 and _finite(size) and size > 0:
            net_pct = -100.0 * (mark / entry - 1.0) + fp - 0.21
            net_krw = size * net_pct / 100.0
            r["unrealized_pnl"] = net_krw
            r["net_pnl"] = net_krw
            r["unrealized_pct"] = net_pct
            r["return_pct"] = net_pct

class PriceOverlay:
    """Callable for Hub.overlays: pulls the price plane (cheap, own lock) and applies it. Failures never reach the screen path."""
    def __init__(self, bridge, min_gap=1.0, clock=time.time):
        self.bridge, self.min_gap, self.clock = bridge, min_gap, clock; self._plane = None; self._at = 0.0; self._rev = ""; self.last_revision = ""
    def __call__(self, records, snapshot):
        try:
            now = self.clock()
            if self.bridge is not None and now - self._at >= self.min_gap:
                self._at = now; snap = self.bridge.price_snapshot()
                if isinstance(snap, dict) and snap.get("ready"):                    # same rule as the service: publish only when ready and the revision changed
                    self._plane = snap; self._rev = str(snap.get("revision") or snap.get("updated_at_ms") or int(now * 1000))
            apply_price_overlay(records, snapshot, self._plane, int(now * 1000))
            _apply_live_short_funding(records, int(now * 1000))
            srev = live_quote_revision(snapshot)
            self.last_revision = f"{srev}|{self._rev}" if (srev or self._rev) else ""
        except Exception:
            pass
        return records
