"""0.3.33 (owner 2026-12-18): 뉴스매매 runs in the engine - directive folder read 07:30-08:10 (0.3.38), live Kiwoom quotes into the queue / exit bridge. PAPER only.

What it does (one daemon thread, started with the stock runner's market workers):
* DIRECTIVES: on weekdays from 07:30 KST (0.3.38, owner: 07:30 .. 08:10 every 10 min) the GEM channel folder is scanned with `news_directive_loader.scan_folder` (the loader's own ledger makes every directive
  count once), then every RESCAN_SECONDS until the 08:10 read ONLY while no valid directive for today has been read (0.3.38: one a day; a late one is still read). Accepted, tradable results go to `NewsBridge.enqueue`.
  Folder: environment ARTITRADE_NEWS_DIRECTIVE_DIR, else DEFAULT_DIR (CH_GEM_AG: the directives are named FROM-GEM_TO-AG). A missing folder is a status line, never an error.
* QUOTES, 09:00 ~ 15:30 only, only for codes the bridge needs (waiting rows, open positions, their leader stocks):
  - a FRESH Kiwoom real-time trade (0B) already received for the code (`runner._v066_quote_by_venue`, <= LIVE_MAX_AGE seconds) is used first;
  - otherwise ONE official inquiry per 2 seconds, round robin, through the shared Kiwoom pace (`kiwoom_rate_gate_v148`): the daily chart (ka10081: today's price,
    open, traded value and the previous day's close);
  - stock status (trading state, audit / warning) from the market lists (ka10099), once a day. A field that cannot be read leaves the status UNKNOWN, and the
    guard then refuses the entry (fail closed) and writes why - nothing is guessed.
  0.3.41: ONLY inquiries of the vendor core's allow list are used (ka10004 / ka10007 / ka10100 are refused by the core: 0.3.40 read no quote at all). There is
  no order book on that list, so the last trade price stands for the first ask: a waiting buy fills when a trade is at or below its limit.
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

VERSION = "NEWS_RUNNER_V0333"
KST = dt.timezone(dt.timedelta(hours=9))
DEFAULT_DIR = r"G:\내 드라이브\ARTITRADE_LIVE\NEWS_TRADING_EXCHANGE\01_OPEN\CH_GEM_AG"
SCAN_FROM = dt.time(7, 30)                   # 0.3.38 (owner): 07:30, 07:40, 07:50, 08:00, 08:10
SCAN_UNTIL = dt.time(8, 11)                  # the 08:10 read is the last one of the day
RESCAN_SECONDS = 600.0
FOLDER_FROM, FOLDER_UNTIL, FOLDER_SECONDS = dt.time(7, 30), dt.time(15, 30), 3600.0   # owner 12-21: hourly by default; the screen's '지시서 지금 읽기' button reads at once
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

_STATE = {"thread": None, "installed": False, "last_scan": 0.0, "scan_day": "", "scans": 0, "accepted": 0, "queued": 0, "inquiries": 0, "errors": 0,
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


def scan_due(now, last_scan_mono, scan_day, mono):
    """True when the folder should be read now: weekday, 07:30 .. 08:10, first time today or RESCAN_SECONDS after the last read."""
    t = now.astimezone(KST)
    if t.weekday() >= 5 or not (SCAN_FROM <= t.time() < SCAN_UNTIL):
        return False
    if scan_day != t.date().isoformat():
        return True
    return mono - last_scan_mono >= RESCAN_SECONDS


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
        return parse_info(self._call(INFO_API, INFO_PATH, {"stk_cd": code, "base_dt": day, "upd_stkpc_tp": "1"}), code, day)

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
    """One loop pass (testable): directive scan when due, then quotes / queue / exits during the session."""
    import news_directive_loader as loader
    # 0.3.38 (owner): one directive a day - once today's valid directive has been read, the folder / Drive is not asked again today.
    manual = False
    try:
        (Path(bridge.path).parent / RESCAN_REQUEST).unlink()      # consumed first: one request = one read
        manual = True
    except OSError:
        pass
    local = now.astimezone(KST)
    read_window = manual or (_STATE["got_day"] != local.date().isoformat() and scan_due(now, _STATE["last_scan"], _STATE["scan_day"], mono))
    # the channel folder is read every hour 07:30-15:30 (Drive keeps the 07:30-08:10 rule); the screen's button (rescan.request) reads both at once
    folder_only = (not read_window and local.weekday() < 5 and FOLDER_FROM <= local.time() < FOLDER_UNTIL and mono - _STATE.get("last_folder", -1e9) >= FOLDER_SECONDS)
    if read_window or folder_only:
        _STATE["last_folder"] = mono
        if read_window:
            _STATE["last_scan"], _STATE["scan_day"] = mono, local.date().isoformat()
        folder = directive_dir()
        today = local.date()
        ledger = None
        results = []
        mirror = None
        base = Path(bridge.path).parent
        if read_window:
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
            if read_window:
                _STATE["scans"] += 1
            for res in results:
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
    if tracked and (not codes or feeder.passes % TRACK_EVERY == 0):
        feeder.price_only(tracked[(feeder.passes // TRACK_EVERY) % len(tracked)])
    else:
        feeder.step(codes)
    for code in tracked:
        q = feeder.quotes.get(code) or {}
        bridge.track_after_exit(code, q.get("price") or 0, q.get("price_at"), now)
    quotes = {c: dict(v) for c, v in feeder.quotes.items() if c in codes}
    bridge.process_queue(now, quotes, dict(feeder.status))
    for code, q in quotes.items():
        if q.get("price"):
            bridge.on_tick(code, q["price"], now, q.get("bid1"))
    bridge.check_time(now)


def _loop(runner, root):
    import news_execution_bridge as nb
    bridge = nb.NewsBridge(nb.db_path(root))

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
