"""0.3.33 (owner 2026-12-18): 뉴스매매 runs in the engine - directive folder read 07:30-08:10 (0.3.38), live Kiwoom quotes into the queue / exit bridge. PAPER only.

What it does (one daemon thread, started with the stock runner's market workers):
* DIRECTIVES (0.3.43, GEM news v2, owner 12-21): on KRX trading days the channel folder and Drive are read every 10 minutes inside nine 30-minute windows
  (07:00, 09:00, 10:00, 11:00, 12:00, 14:00, 15:00, 17:00 and 19:30 onwards); outside them there is no automatic read. The screen's '지시서 지금 읽기' button
  (rescan.request) reads at once at any hour of any day. Every directive counts once (the loader's own ledger); accepted ones go to `NewsBridge.enqueue`.
  Folder: environment ARTITRADE_NEWS_DIRECTIVE_DIR, else DEFAULT_DIR (CH_GEM_AG: the directives are named FROM-GEM_TO-AG). A missing folder is a status line, never an error.
* QUOTES, 09:00 ~ 15:30 only, only for codes the bridge needs (waiting rows, open positions, their leader stocks):
  - a FRESH Kiwoom real-time trade (0B) already received for the code (`runner._v066_quote_by_venue`, <= LIVE_MAX_AGE seconds) is used first;
  - otherwise ONE official inquiry per 2 seconds, round robin, through the shared Kiwoom pace (`kiwoom_rate_gate_v148`): the daily chart (ka10081: today's price,
    open, traded value and the previous day's close);
  - stock status (trading state, audit / warning) from the market lists (ka10099), once a day. A field that cannot be read leaves the status UNKNOWN, and the
    guard then refuses the entry (fail closed) and writes why - nothing is guessed.
  0.3.41: ONLY inquiries of the vendor core's allow list are used (ka10004 / ka10007 / ka10100 are refused by the core: 0.3.40 read no quote at all). There is
  no order book on that list, so the last trade price stands for the first ask: a waiting buy fills when a trade is at or below its limit.
  The same chart read gives the daily bars (ATR14, 5-day average, prior high, volume) and ka10099 the listed shares (market cap = shares x price).
  MARKET GUARD: KODEX 200 and KODEX 코스닥150 (index proxies) are read every 30 s; while either is unread or older than 120 s nothing is bought.
  Then `process_queue(now, quotes, status)`, `on_tick(code, price, now, bid1)` for every open position and `check_time(now)`.
* No order is real: the bridge's PaperSender only. No other strategy's ledger, wallet or vendor file is touched.
Known limit: without a WebSocket slot, a code gets a new price every 2 x (number of codes) seconds, so the 60-second flash-drop exit reacts later than on a streamed code. Kill switch: ARTITRADE_DISABLE_NEWS_RUNNER=1.
"""
from __future__ import annotations

import datetime as dt
import os
import threading
import time
from pathlib import Path

VERSION = "NEWS_RUNNER_V0343"
KST = dt.timezone(dt.timedelta(hours=9))
DEFAULT_DIR = r"G:\내 드라이브\ARTITRADE_LIVE\NEWS_TRADING_EXCHANGE\01_OPEN\CH_GEM_AG"
# 0.3.43 (GEM news v2): nine 30-minute windows on a trading day, one read every 10 minutes inside each (start, +10, +20, +30)
SCAN_WINDOWS = ((7, 0), (9, 0), (10, 0), (11, 0), (12, 0), (14, 0), (15, 0), (17, 0), (19, 30))
SCAN_STEP_MINUTES, SCAN_WINDOW_MINUTES = 10, 30
INDEX_CODES = ("069500", "229200")           # KODEX 200, KODEX 코스닥150: stand-ins for KOSPI / KOSDAQ (no index inquiry on the core's allow list)
INDEX_EVERY_SECONDS = 30.0
INDEX_STALE_SECONDS = 120.0
DAILY_BARS = 30
TRACK_EVERY = 5                              # every 5th pass asks the price of one fully sold stock (post-sale high)
QUOTE_FROM = dt.time(9, 0)
QUOTE_UNTIL = dt.time(15, 30)
LIVE_MAX_AGE = 5.0
LOOP_SECONDS = 2.0                          # one daily-chart read every 2 s: it goes through the same Kiwoom client the strategies use
INFO_API, INFO_PATH = "ka10081", "/api/dostk/chart"      # 일봉: today's price, open, traded value and the previous close
RESCAN_REQUEST = "rescan.request"          # an empty file of this name in stock/news asks for ONE read now (an urgent directive after 08:10)
STATUS_API, STATUS_PATH = "ka10099", "/api/dostk/stkinfo"   # 종목목록: state / audit / warning of every listed stock
STATUS_MARKETS = ("0", "10", "8")            # KOSPI, KOSDAQ, ETF
STATUS_RETRY_SECONDS = 60.0
BAD_WARNING = {"2": "정리매매", "3": "단기과열", "4": "투자위험", "5": "투자경고"}

_STATE = {"thread": None, "installed": False, "last_slot": "", "scan_day": "", "scans": 0, "accepted": 0, "queued": 0, "inquiries": 0, "errors": 0,
          "last_error": "", "folder_status": "", "codes": 0, "bridge_error": "", "drive_status": "", "got_day": ""}
_LOCK = threading.Lock()


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("+", "").strip() or 0)
    except (TypeError, ValueError):
        return 0.0


def _abs_int(v):
    return int(abs(_num(v)))


def directive_dir():
    return Path(os.environ.get("ARTITRADE_NEWS_DIRECTIVE_DIR") or DEFAULT_DIR)


def is_trading_day(day):
    """KRX is open: a weekday that is not in the holiday table (a year the table does not know counts every weekday)."""
    if day.weekday() >= 5:
        return False
    try:
        from krx_session_v041 import CLOSED
    except ImportError:
        return True
    return day.isoformat() not in CLOSED.get(day.year, ())


def slot_of(now):
    """'YYYY-MM-DD HH:MM' of the read slot `now` lies in, or '' outside the windows and on closed days."""
    t = now.astimezone(KST)
    if not is_trading_day(t.date()):
        return ""
    minutes = t.hour * 60 + t.minute
    for hour, minute in SCAN_WINDOWS:
        offset = minutes - (hour * 60 + minute)
        if 0 <= offset <= SCAN_WINDOW_MINUTES:
            at = minutes - offset % SCAN_STEP_MINUTES
            return f"{t.date().isoformat()} {at // 60:02d}:{at % 60:02d}"
    return ""


def scan_due(now, last_slot):
    """The slot to read now, or '' when there is none or it has been read."""
    slot = slot_of(now)
    return slot if slot != last_slot else ""


def in_quote_session(now):
    t = now.astimezone(KST)
    return t.weekday() < 5 and QUOTE_FROM <= t.time() < QUOTE_UNTIL


def parse_info(data, code, day):
    """ka10081 daily chart -> {price, open, prev_close, trading_value} of `day` (yyyymmdd); None without a bar of that day (trde_prica is in 백만원)."""
    rows = data.get("stk_dt_pole_chart_qry") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return None
    returned = str(data.get("stk_cd") or code).strip().lstrip("A").split("_")[0]
    if returned and returned != code:
        return None
    bars = sorted((r for r in rows if isinstance(r, dict) and len(str(r.get("dt") or "")) == 8), key=lambda r: str(r["dt"]), reverse=True)
    if not bars or str(bars[0]["dt"]) != day:
        return None
    today = bars[0]
    price, open_ = _abs_int(today.get("cur_prc")), _abs_int(today.get("open_pric"))
    if price <= 0:
        return None
    base = _abs_int(bars[1].get("cur_prc")) if len(bars) > 1 else 0
    raw = str(today.get("trde_prica") or "").replace(",", "").replace("+", "").strip()
    value = int(raw) * 1_000_000 if raw.isdigit() else None
    volume = _abs_int(today.get("trde_qty"))
    if value is not None and volume and not 0.5 <= value / (volume * price) <= 2.0:
        value = None                                        # the unit is not what it should be: unknown, never a guess
    return {"price": price, "open": open_ or None, "prev_close": base or None, "trading_value": value}


def parse_daily(data, code, day):
    """The same ka10081 reply -> what the schema 2 exit rules need: today's high / traded value / volume and the finished days before (newest first)."""
    info = parse_info(data, code, day)
    if info is None:
        return None
    rows = sorted((r for r in data["stk_dt_pole_chart_qry"] if isinstance(r, dict) and len(str(r.get("dt") or "")) == 8), key=lambda r: str(r["dt"]), reverse=True)

    def bar(r):
        return {"date": str(r["dt"]), "high": _abs_int(r.get("high_pric")), "low": _abs_int(r.get("low_pric")), "close": _abs_int(r.get("cur_prc")), "volume": _abs_int(r.get("trde_qty"))}

    today = rows[0]
    return {"day": day, "prev_close": info["prev_close"], "high": _abs_int(today.get("high_pric")), "value": info["trading_value"],
            "volume": _abs_int(today.get("trde_qty")) if str(today.get("trde_qty") or "").strip() else None, "bars": [bar(r) for r in rows[1:DAILY_BARS + 1]]}


def parse_status(data, code):
    """One ka10099 list row -> {halted, administrative, warning, etf} or None when the fields are not there (the guard then blocks: status unknown)."""
    if not isinstance(data, dict):
        return None
    returned = str(data.get("code") or data.get("stk_cd") or code).strip().lstrip("A")
    if returned and returned != code:
        return None
    if "state" not in data and "auditInfo" not in data and "orderWarning" not in data:
        return None
    state = str(data.get("state") or "") + "|" + str(data.get("auditInfo") or "")
    warning = BAD_WARNING.get(str(data.get("orderWarning") or "").strip(), "") or next((w for w in ("투자위험", "투자경고") if w in state), "")
    return {"halted": "거래정지" in state, "administrative": "관리종목" in state, "warning": warning,
            "etf": "ETF" in str(data.get("marketName") or "").upper() or "ETN" in str(data.get("marketName") or "").upper()}


def needed_codes(bridge):
    """Waiting rows, open positions and their leader stocks of the bridge (its in-memory copy of its own SQLite rows)."""
    codes = []
    try:
        with bridge._lock:
            for q in list(bridge.queue.values()):
                codes.append(str(q.get("code") or ""))
            for p in list(bridge.positions.values()):
                codes.append(str(p.get("code") or ""))
                codes.append(str(p.get("leader_code") or ""))
    except Exception as exc:
        _STATE["bridge_error"] = "CODES:" + type(exc).__name__
    out = []
    for c in codes:
        c = c.strip().lstrip("A")
        if len(c) == 6 and c not in out:
            out.append(c)
    return out


def live_trade(runner, code, mono_now=None):
    """A fresh real-time 0B trade already received for the code, or None."""
    lock = getattr(runner, "_v066_quote_lock", None)
    if lock is None:
        return None
    with lock:
        events = [v for (c, _venue), v in (getattr(runner, "_v066_quote_by_venue", {}) or {}).items() if c == code]
    if not events:
        return None
    best = max(events, key=lambda e: e.get("exchange_ms", 0))
    now_ms = time.time() * 1000.0
    if now_ms - float(best.get("received_ms") or 0) > LIVE_MAX_AGE * 1000.0:
        return None
    return {"price": int(best["price"]), "stamp": dt.datetime.fromtimestamp(float(best["exchange_ms"]) / 1000.0, KST)}


class Feeder:
    """Round-robin inquiries: one daily-chart read per pass; the market lists (status) once a day."""

    def __init__(self, post, gate=None, clock=None):
        self.post, self.gate = post, gate
        self.clock = clock or (lambda: dt.datetime.now(KST))
        self.quotes, self.status, self._next = {}, {}, 0
        self.listing, self.listed, self.retry_at = {}, set(), 0.0
        self.daily, self.index, self.index_tried = {}, {}, {}      # daily bars per code; index proxy -> (change %, read at)
        self.day = ""
        self.passes = 0

    def roll(self, now):
        """A new day drops every quote and status: yesterday's traded value must never satisfy today's line."""
        day = now.astimezone(KST).date().isoformat()
        if day != self.day:
            self.day = day
            self.quotes.clear()
            self.status.clear()
            self.listing.clear()
            self.listed.clear()
            self.daily.clear()
            self.index.clear()
            self.index_tried.clear()

    def _call(self, api, path, body, *page):
        if self.gate is not None:
            self.gate()
        _STATE["inquiries"] += 1
        return self.post(api, path, body, *page)

    def _failed(self, exc):
        _STATE["errors"] += 1
        _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]

    def _market(self, market):
        rows, cont, key = [], "N", ""
        for _page in range(50):
            data = self._call(STATUS_API, STATUS_PATH, {"mrkt_tp": market}, cont, key)
            part = data.get("list") if isinstance(data, dict) else None
            if not isinstance(part, list):
                raise RuntimeError("ka10099 list field missing")
            rows.extend(r for r in part if isinstance(r, dict))
            cont, key = str(data.get("_page_cont_yn", "N")).upper(), str(data.get("_page_next_key") or "")
            if cont != "Y" or not key:
                return rows
        raise RuntimeError("ka10099 pagination exceeded limit")

    def read_status(self, code):
        if code in self.status:
            return
        for market in STATUS_MARKETS:
            if code in self.listing:
                break
            if market in self.listed:
                continue
            if time.monotonic() < self.retry_at:
                return
            try:
                rows = self._market(market)
            except Exception as exc:
                self.retry_at = time.monotonic() + STATUS_RETRY_SECONDS
                self._failed(exc)
                return
            self.listed.add(market)
            self.listing.update({str(r.get("code") or "").strip().lstrip("A"): r for r in rows})
        row = self.listing.get(code)
        st = parse_status(row, code) if row is not None else None
        if st is not None:
            self.status[code] = st

    def _info(self, code, now):
        day = now.astimezone(KST).strftime("%Y%m%d")
        data = self._call(INFO_API, INFO_PATH, {"stk_cd": code, "base_dt": day, "upd_stkpc_tp": "1"})
        daily = parse_daily(data, code, day)
        if daily is not None:
            self.daily[code] = daily
        return parse_info(data, code, day)

    def shares(self, code):
        """Listed shares from the market list (0 = the list does not say)."""
        row = self.listing.get(code)
        return _abs_int(row.get("listCount")) if row else 0

    def index_due(self, now):
        """The index proxy whose reading is due, or ''."""
        for code in INDEX_CODES:
            tried = self.index_tried.get(code)
            if tried is None or (now - tried).total_seconds() >= INDEX_EVERY_SECONDS:
                return code
        return ""

    def read_index(self, code):
        now = self.clock()
        self.index_tried[code] = now
        try:
            info = self._info(code, now)
            if info is not None and info["prev_close"]:
                self.index[code] = (round((info["price"] - info["prev_close"]) * 100.0 / info["prev_close"], 2), now)
        except Exception as exc:
            self._failed(exc)

    def index_values(self, now):
        return {c: v for c, (v, at) in self.index.items() if (now - at).total_seconds() <= INDEX_STALE_SECONDS}

    def price_only(self, code):
        """One current-price inquiry (a fully sold stock: only its high is wanted)."""
        now = self.clock()
        try:
            info = self._info(code, now)
            if info is not None:
                self.quotes.setdefault(code, {}).update(price=info["price"], stamp=now, price_at=now)
        except Exception as exc:
            self._failed(exc)

    def step(self, codes):
        """One inquiry for the next code. Returns that code or None."""
        if not codes:
            return None
        code = codes[self._next % len(codes)]
        self._next += 1
        now = self.clock()
        q = self.quotes.setdefault(code, {})
        self.read_status(code)
        try:
            info = self._info(code, now)
            if info is not None:
                # no order book on the core's allow list: the last trade stands for the first ask, its size unknown
                q.update(price=info["price"], ask1=info["price"], stamp=now, price_at=now)
                for k in ("open", "prev_close"):
                    if info[k]:
                        q[k] = info[k]
                if info["trading_value"] is not None:
                    q["trading_value"] = info["trading_value"]
        except Exception as exc:
            self._failed(exc)
        return code


def run_once(bridge, runner, feeder, now, mono):
    """One loop pass (testable): directive read when a slot or the button asks for it, then quotes / queue / exits during the session."""
    import news_directive_loader as loader
    manual = False
    try:
        (Path(bridge.path).parent / RESCAN_REQUEST).unlink()      # consumed first: one request = one read
        manual = True
    except OSError:
        pass
    local = now.astimezone(KST)
    due = scan_due(now, _STATE["last_slot"])
    if manual or due:
        if slot_of(now):
            _STATE["last_slot"] = slot_of(now)
        _STATE["scan_day"] = local.date().isoformat()
        folder = directive_dir()
        today = local.date()
        ledger = None
        results = []
        mirror = None
        base = Path(bridge.path).parent
        # 0.3.38: GEM's Google Docs are read through the Drive API into a local mirror first (a .gdoc body cannot be read from the disk).
        try:
            import news_gdoc_reader_v0338 as gdoc
            mirror = gdoc.sync(base, now)
            _STATE["drive_status"] = gdoc.status()["status"]
        except Exception as exc:                                  # noqa: BLE001 - the channel folder scan must still run
            _STATE["drive_status"] = "ERROR:" + type(exc).__name__
        if mirror is not None and Path(mirror).is_dir():
            ledger = loader.DirectiveLedger(str(Path(bridge.path).with_name("news_directives.sqlite3")))
            results += loader.scan_folder(mirror, ledger, today=today)
        if not folder.is_dir():
            _STATE["folder_status"] = "FOLDER_NOT_FOUND"
        else:
            _STATE["folder_status"] = "OK"
            ledger = ledger or loader.DirectiveLedger(str(Path(bridge.path).with_name("news_directives.sqlite3")))
            results += loader.scan_folder(folder, ledger, today=today)
        if ledger is not None:
            _STATE["scans"] += 1
            # oldest instruction first, whichever source it came from: a later one must be applied on top of an earlier one
            for res in sorted(results, key=lambda r: getattr(r.directive, "directive_id", "") if r.directive else ""):
                d = getattr(res, "directive", None)
                if d is not None and d.date == today.isoformat() and res.status in (loader.NEW, loader.NO_TRADE, loader.DUPLICATE, loader.CONFLICT):
                    _STATE["got_day"] = today.isoformat()
                if d is None or res.status not in (loader.NEW, loader.NO_TRADE):
                    continue
                if res.tradable:
                    _STATE["accepted"] += 1
                try:
                    bridge.enqueue(res, now)
                    if res.tradable:
                        _STATE["queued"] += 1
                except Exception as exc:
                    _STATE["bridge_error"] = "ENQUEUE:" + type(exc).__name__ + ":" + str(exc)[:60]
        try:                                                          # the screen shows when the folder was read last and what came of it
            bridge.set_state("last_read", {"at": local.isoformat(timespec="seconds"), "manual": manual, "folder": _STATE["folder_status"],
                                           "new": sum(1 for r in results if r.status in (loader.NEW, loader.NO_TRADE))})
        except Exception as exc:                                      # noqa: BLE001
            _STATE["bridge_error"] = "STATE:" + type(exc).__name__
    if not in_quote_session(now):
        return
    feeder.roll(now)
    codes = needed_codes(bridge)
    tracked = bridge.tracking_codes(now)
    _STATE["codes"] = len(codes)
    if not codes and not tracked:
        return
    for code in set(codes) | set(tracked):
        live = live_trade(runner, code) if runner is not None else None
        if live is not None:
            feeder.quotes.setdefault(code, {}).update(price=live["price"], ask1=live["price"], stamp=live["stamp"], price_at=live["stamp"])
    feeder.passes += 1
    index_code = feeder.index_due(now) if codes else ""
    if index_code:
        feeder.read_index(index_code)
    elif tracked and (not codes or feeder.passes % TRACK_EVERY == 0):
        feeder.price_only(tracked[(feeder.passes // TRACK_EVERY) % len(tracked)])
    else:
        feeder.step(codes)
    for code in tracked:
        q = feeder.quotes.get(code) or {}
        bridge.track_after_exit(code, q.get("price") or 0, q.get("price_at"), now)
    quotes = {c: dict(v) for c, v in feeder.quotes.items() if c in codes}
    for code in codes:
        if code in feeder.daily:
            bridge.set_market(code, feeder.daily[code], feeder.shares(code))
    index = feeder.index_values(now)
    bridge.set_index(index, now)
    bridge.process_queue(now, quotes, dict(feeder.status), market={"required": True, "index_pct": index})
    for code, q in quotes.items():
        if q.get("price"):
            bridge.on_tick(code, q["price"], now, q.get("bid1"))
    bridge.check_time(now)


def _loop(runner, root):
    import news_execution_bridge as nb
    bridge = _STATE["bridge"] = nb.NewsBridge(nb.db_path(root))

    def post(api_id, path, body, cont_yn="N", next_key=""):
        current = getattr(runner, "api", None)
        if current is None:
            raise RuntimeError("KIWOOM_API_NOT_READY")
        return current.post(api_id, path, body, cont_yn, next_key)

    def gate():
        import kiwoom_rate_gate_v148 as g
        g.wait()

    feeder = Feeder(post, gate)
    while not runner.stop_event.is_set():
        try:
            run_once(bridge, runner, feeder, dt.datetime.now(KST), time.monotonic())
        except Exception as exc:
            _STATE["errors"] += 1
            _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        runner.stop_event.wait(LOOP_SECONDS)


def start(runner, root):
    if str(os.environ.get("ARTITRADE_DISABLE_NEWS_RUNNER", "")).strip() == "1":
        _STATE["folder_status"] = "KILL_SWITCH"
        return False
    with _LOCK:
        thread = _STATE.get("thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_loop, args=(runner, root), name="ARTITRADE_V0333_NEWS_RUNNER", daemon=True)
        _STATE["thread"] = thread
        thread.start()
    return True


def install():
    """Start with the stock runner's market workers (the same hook rest_book_confirm uses)."""
    if _STATE["installed"]:
        return
    import d_live
    native = d_live.LivePaperRunner._start_market_workers

    def _start_market_workers(self):
        native(self)
        try:
            import android_runtime_v078 as bridge
            rt = getattr(getattr(bridge, "_core", None), "_RUNTIME", None)
            root = getattr(rt, "root", None)
            if root is not None:
                start(self, root)
                try:                                              # 0.3.38: first start with a client file and no token opens Google's sign-in page once
                    import news_gdoc_reader_v0338 as gdoc
                    gdoc.ensure_login_async()
                except Exception as exc:                          # noqa: BLE001
                    _STATE["drive_status"] = "LOGIN_START:" + type(exc).__name__
        except Exception as exc:
            _STATE["last_error"] = "START:" + type(exc).__name__

    d_live.LivePaperRunner._start_market_workers = _start_market_workers
    _STATE["installed"] = True


def stats():
    return {k: _STATE[k] for k in ("scans", "accepted", "queued", "inquiries", "errors", "last_error", "folder_status", "codes", "bridge_error", "scan_day",
                                   "drive_status", "got_day")}
