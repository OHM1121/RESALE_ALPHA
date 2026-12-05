"""1.0.8 (#232, owner 2026-12-04): VIRTUAL SHORT of the coin reference-bar and MA entries on the Bybit USDT perpetuals with the 50 highest 24 h turnover.

Idea (owner): the long strategies lose on the Upbit coins; at the SAME entry spots a short could win. The 17-day study of the Upbit ledger (FLIP_SHORT_20261204.md) supports it
for MA and the reference bar in a falling market only, so this module collects the evidence on the exchange the shorts would really run on - paper only, no key, no order endpoint.

What it does (one low-priority daemon thread, separate files, no ledger gate, no engine object of the app is touched):
* every 10 min: top-50 USDT perpetuals by `turnover24h`;
* when a 5m / 30m / 60m candle closes: the UNCHANGED strategy functions `d_upbit.ref_features` (reference bar) and `coin_ma_engine.ma_reference_decision` (MA) run on that
  symbol's closed Bybit candles; a qualified candidate becomes a pending virtual order at the strategy's own limit price (the reference-bar low), valid for the strategy's own order life;
* the order FILLS when a 1-minute candle trades down to the limit (the same event that would fill the long); the fill is taken at min(limit, candle open); the short is filled half
  a spread BELOW and the long counterpart half a spread ABOVE (spread from the exchange ticker at that moment);
* three legs are then followed from the SAME fill, each with its own barrier exits, so the comparison is like for like:
    LONG        take profit = entry x (1 + T), stop = entry x (1 - S)        (a simplified, one-stage version of the strategy's exits: the reference for the other two)
    SHORT_SAME  take profit = entry x (1 - T), stop = entry x (1 + S)        (same widths as the long)
    SHORT_MIRROR take profit = entry x (1 - S), stop = entry x (1 + T)       (the long's stop becomes the short's target: the mapping tested on the Upbit ledger)
  T = the strategy's first-target gain of the frame, S = its stop distance (reference: the bar's range; MA: 15 %) from `new_legacy_1118_policy.targets`; time exit = the strategy's holding time;
* costs: taker 0.055 % on every entry / stop / time exit, maker 0.02 % on a take profit (standard Bybit non-VIP linear rates), funding applied at every settlement the leg lives
  through (a long pays a positive rate, a short receives it; the rate read at the poll is used), stop slippage = half the spread;
* touches are decided on 1-minute candles, stop first when a candle touches both sides (conservative).
Output (travels with every ledger export): `coin/short_shadow_v108.jsonl` (signal / fill / exit rows), `coin/short_shadow_v108_state.json`, `coin/short_shadow_v108_status.json`.
The strategy long on Upbit is unchanged.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from decimal import Decimal
from pathlib import Path

import short_full_mirror_v111 as M
import short_ledger_v120 as LG

VERSION = "SHORT_SHADOW_V108"
UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))
FRAMES = ("5m", "30m", "60m", "day")
STEP = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}
BARS_NEEDED = {"5m": 320, "30m": 130, "60m": 150, "day": 160}
UNIVERSE_N = 50
UNIVERSE_EVERY = 600.0
POLL_EVERY = 15.0
PRICE_EVERY = 3.0                                                         # 1.2.1: the price of every OPEN trade is refreshed this often (own light request per symbol), inside the scan as well
CYCLE_SLEEP = 5.0
CYCLE_SLEEP_ACTIVE = 2.0
MAX_LOADS_PER_CYCLE = 6
LISTING_MIN_DAYS = 90                                                      # 1.2.7 (#253): the owner's "no coin listed less than 3 months", also for the virtual shorts
LAUNCH_EVERY = 6 * 3600.0
BEAT_EVERY = 10.0                                                          # 1.2.6: seconds between link-state writes while a scan runs
MAX_BACKOFF_STEPS = 3                                                      # 1.2.6: the pause after failures is 5 s x 2^n, at most 40 s (was up to 5 min: the app showed no answer for minutes after the network came back)
REQUEST_GAP = 0.12
TAKER = 0.055
MAKER = 0.02
SIMPLE_LEGS = ("LONG", "SHORT_SAME", "SHORT_MIRROR")      # two-line (target / stop) legs, like for like with each other
FULL_LEGS = ("LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR")                    # 1.1.1: the real long exit process, and its exact mirror (short_full_mirror_v111)
LEGS = SIMPLE_LEGS + FULL_LEGS
MAX_LINES = 12000
MAX_SEEN = 4000
FILE = "short_shadow_v108.jsonl"
STATE_FILE = "short_shadow_v108_state.json"
STATUS_FILE = "short_shadow_v108_status.json"
SUMMARY_FILE = "short_shadow_v108_summary.json"          # read by the phone screen (analysis tab)
RECENT_KEEP = 12
OFF_FLAG = "short_shadow_v108_off"


def _dec(x):
    return Decimal(repr(x)) if isinstance(x, float) else Decimal(str(x))


def _iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000.0, KST).isoformat(timespec="seconds")


class Shadow:
    def __init__(self, root, api=None):
        self.dir = Path(root) / "coin"
        self.dir.mkdir(parents=True, exist_ok=True)
        if api is None:
            import bybit_public_v108 as api
        self.api = api
        self.universe = []                       # [{symbol, turnover, ...}]
        self.universe_at = 0.0
        self.btc_change24h = None
        self.bars = {}                           # (symbol, frame) -> list of (start_ms, o, h, l, c, v) floats, oldest first
        self.evaluated = {}                      # (symbol, frame) -> last evaluated bar start ms
        self.ticks = {}                          # symbol -> tick Decimal
        self.state = {"version": VERSION, "trades": {}, "seen": {}, "counters": {"signals": 0, "fills": 0, "exits": 0, "expired": 0}, "agg": {}, "recent": []}
        self.status = {"version": VERSION, "errors": 0, "last_error": "", "last_ok_at": "", "cycles": 0, "universe": 0, "bars_loaded": 0}
        self.lines = 0
        self._last_poll = 0.0
        self._last_status = 0.0
        self._last_beat = 0.0
        self._launch = {}
        self._launch_at = 0.0
        self._dirty = False
        self._summary_due = True
        self.ledgers = {}
        import short_control_v125 as _ctl
        self.control = _ctl.Control(root)
        self._load_state()
        self._open_ledgers(root)
        self._beat(force=True)                   # 1.2.6: a restart no longer shows the old status file (hours old = "no answer") while the first scan runs

    def _open_ledgers(self, root):
        """1.2.0: the ledgers of 기준봉(S) / MA(S). A ledger that cannot be opened is left out - the shadow goes on without it."""
        scorer = None
        try:
            import trade_score_v104 as _ts
            scorer = lambda epoch: _ts.score_at(root, "coin", epoch)
        except Exception:
            pass
        for kind in LG.STRATEGIES:
            try:
                self.ledgers[kind] = LG.Ledger(root, kind, scorer)
            except Exception as exc:
                self._error(exc)

    def _ledger(self, trade):
        return self.ledgers.get(trade["kind"])

    # ------------------------------------------------------------------ files
    def _load_state(self):
        try:
            data = json.loads((self.dir / STATE_FILE).read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("trades"), dict):
                self.state.update(data)
        except (OSError, ValueError):
            pass

    def _save_state(self):
        if not self._dirty:
            return
        try:
            tmp = self.dir / (STATE_FILE + ".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(self.dir / STATE_FILE)
            self._dirty = False
        except OSError:
            self.status["errors"] += 1

    def _row(self, row):
        try:
            row = dict(row, at=dt.datetime.now(KST).isoformat(timespec="seconds"))
            path = self.dir / FILE
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
            self.lines += 1
            if self.lines % 500 == 0:
                lines = path.read_text(encoding="utf-8").splitlines()
                if len(lines) > MAX_LINES:
                    path.write_text("\n".join(lines[-MAX_LINES:]) + "\n", encoding="utf-8")
        except OSError:
            self.status["errors"] += 1

    def _write_status(self, now_mono, force=False):
        if not force and now_mono - self._last_status < 60.0 and not self._summary_due:
            return
        self._last_status = now_mono
        trades = self.state["trades"].values()
        self.status.update({"updated_at": dt.datetime.now(KST).isoformat(timespec="seconds"), "universe": len(self.universe),
                            "pending": sum(1 for t in trades if t["state"] == "PENDING"), "open": sum(1 for t in trades if t["state"] == "OPEN"),
                            "counters": dict(self.state["counters"]), "bars_keys": len(self.bars)})
        self.write_summary()
        try:
            tmp = self.dir / (STATUS_FILE + ".tmp")
            tmp.write_text(json.dumps(self.status, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.dir / STATUS_FILE)
        except OSError:
            pass

    def _beat(self, force=False):
        """1.2.6: the link state (last answer of Bybit) is written every BEAT_EVERY seconds from INSIDE the scan, not only when a whole cycle ends: a first scan after a restart / outage takes minutes and used to look like 'no answer'."""
        real = time.monotonic()
        if not force and real - self._last_beat < BEAT_EVERY:
            return
        self._last_beat = real
        try:
            ms = int(getattr(self.api, "last_ok_ms", lambda: 0)() or 0)
        except Exception:
            ms = 0
        if ms:
            iso = _iso(ms)
            if iso > str(self.status.get("last_ok_at") or ""):
                self.status["last_ok_at"] = iso
        self.status["updated_at"] = dt.datetime.now(KST).isoformat(timespec="seconds")
        try:
            tmp = self.dir / (STATUS_FILE + ".tmp")
            tmp.write_text(json.dumps(self.status, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.dir / STATUS_FILE)
        except OSError:
            pass

    def _error(self, exc):
        self.status["errors"] += 1
        self.status["last_error"] = (type(exc).__name__ + ": " + str(exc))[:160]
        self.status["last_error_at"] = dt.datetime.now(KST).isoformat(timespec="seconds")

    # --------------------------------------------------------------- universe
    def _young(self, now_mono):
        """1.2.7 (#253, owner rule "no coin listed less than 3 months"): symbols whose perpetual was launched < LISTING_MIN_DAYS ago.
        The launch times are read once per LAUNCH_EVERY; when they cannot be read the last known list is used (none known yet = no filter, counted)."""
        if now_mono - self._launch_at >= LAUNCH_EVERY or not self._launch:
            try:
                got = getattr(self.api, "fetch_launch_times", None)
                if got is not None:
                    self._launch = got() or self._launch
                    self._launch_at = now_mono
            except Exception as exc:
                self._error(exc)
        if not self._launch:
            self.status["listing_filter"] = "UNVERIFIED"
            return set()
        limit_ms = (time.time() - LISTING_MIN_DAYS * 86400) * 1000
        young = {s for s, ms in self._launch.items() if ms and ms > limit_ms}
        self.status["listing_filter"] = "OK"
        return young

    def refresh_universe(self, now_mono):
        rows = self.api.fetch_tickers()
        young = self._young(now_mono)
        rows = [r for r in rows if r["symbol"] not in young]
        self.status["young_skipped"] = len(young)
        top = self.api.top_by_turnover(rows, UNIVERSE_N)
        self.universe = [{"symbol": r["symbol"], "turnover": float(r["turnover"]), "rank": i + 1} for i, r in enumerate(top)]
        btc = next((r for r in rows if r["symbol"] == "BTCUSDT"), None)
        if btc is not None and btc["change24h"] is not None:
            self.btc_change24h = float(btc["change24h"]) * 100.0
        self.universe_at = now_mono
        self.status["last_ok_at"] = dt.datetime.now(KST).isoformat(timespec="seconds")

    # ------------------------------------------------------------------- bars
    def _store(self, symbol, frame, new_bars):
        key = (symbol, frame)
        have = {b[0]: b for b in self.bars.get(key, ())}
        for b in new_bars:
            ms = int(b["start"].timestamp() * 1000)
            have[ms] = (ms, float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]), float(b["volume"]))
        merged = [have[k] for k in sorted(have)][-BARS_NEEDED[frame]:]
        self.bars[key] = merged
        return merged

    def _closed(self, symbol, frame, now):
        """Stored candles back as the strategy dicts (Decimal) - only built when a bar has just closed."""
        out = []
        for ms, o, h, l, c, v in self.bars.get((symbol, frame), ()):
            out.append({"start": dt.datetime.fromtimestamp(ms / 1000.0, UTC), "open": _dec(o), "high": _dec(h), "low": _dec(l), "close": _dec(c), "volume": _dec(v)})
        return out

    def _expected_last(self, frame, now):
        step = STEP[frame]
        return (int(now.timestamp()) // step) * step - step              # start (s) of the newest candle that must already be closed

    def sync_bars(self, symbol, frame, now):
        """Load / top up one key. Returns (calls used, a new closed bar exists)."""
        key = (symbol, frame)
        have = self.bars.get(key)
        expected = self._expected_last(frame, now)
        if have and have[-1][0] // 1000 >= expected:
            return 0, False
        if now.timestamp() < expected + STEP[frame] + 2:                    # the candle closed less than 2 s ago: the exchange may not list it yet
            return 0, False
        limit = BARS_NEEDED[frame] if not have else 5
        bars = self.api.fetch_klines(symbol, frame, limit)
        if not bars:
            return 1, False
        self._store(symbol, frame, bars)
        self.status["bars_loaded"] += len(bars)
        return 1, True

    # ---------------------------------------------------------------- signals
    def _barriers(self, frame, kind, candidate):
        import new_legacy_1118_policy as pol
        limit = float(candidate["limit"])
        feat = candidate.get("features") or {}
        t = pol.targets(limit, frame, kind, feat.get("low"), feat.get("high"))
        gain = t["first"] / limit - 1.0
        stop = 1.0 - t["stop"] / limit
        return gain, max(stop, 0.0005)

    def evaluate(self, symbol, frame, now):
        """Run the two strategy functions on the newest closed candle of this key; create pending virtual orders."""
        key = (symbol, frame)
        bars = self.bars.get(key) or []
        if len(bars) < 122:
            return 0
        last_ms = bars[-1][0]
        if self.evaluated.get(key) == last_ms:
            return 0
        self.evaluated[key] = last_ms
        history = self._closed(symbol, frame, now)
        tick = self.ticks.get(symbol)
        if tick is None:
            tick = self.ticks[symbol] = self.api.infer_tick(history)
        import d_upbit
        made = 0
        candidates = []
        try:
            cand = d_upbit.ref_features(history, frame, symbol, tick, now)
            if cand:
                candidates.append(("reference", cand))
        except Exception as exc:
            self._error(exc)
        try:
            cand = self._ma_reversal_up(history, symbol, frame)
            if cand:
                candidates.append(("ma", cand))
        except Exception as exc:
            self._error(exc)
        lb_low = min(b["low"] for b in history[-50:]) if history else None
        for kind, cand in candidates:
            if self.control.paused(kind, frame):                                 # 1.2.5: a stopped strategy / time frame makes no new signal (held positions keep their exits)
                continue
            made += self._open_pending(kind, symbol, frame, cand, now, float(lb_low) if lb_low is not None else None)
        return made

    @staticmethod
    def _ma_reversal_up(history, symbol, frame):
        """1.2.9 (#255): the REAL coin MA entry on the closed Bybit candles - ma_v067_policy.prewatch_upward_alignment, the rule behind the Upbit MA trades: the four short lines 5 / 10 / 20 / 60 all rise
        AND all lie below MA120, first formed (the previous bar did not qualify); the coin MA does not check the MA120 slope. The real rule is judged at close - 10 .. 2 s with the live price; here the
        bar's close is that price (the bar has just closed). Before 1.2.9 the shadow called coin_ma_engine.ma_reference_decision, which the app replaces by the 'completed bear reversal' rule: 0 signals in 17 hours.
        The real MA buys at the ask at once, so the candidate is flagged `immediate` (filled at the open of the next 1-minute candle, no resting limit)."""
        import ma_v067_policy as policy
        if len(history) < 122:
            return None
        cur = history[-1]
        verdict = policy.prewatch_upward_alignment([b["close"] for b in history[:-1]], cur["close"], ma120_down=policy.ma120_down_required("coin"))
        if verdict.get("kind") != "REVERSAL_UP":
            return None
        return {"frame": frame, "market": symbol, "ref_at": cur["start"].isoformat(), "limit": cur["close"], "score": 80.0,
                "features": {"open": str(cur["open"]), "high": str(cur["high"]), "low": str(cur["low"]), "close": str(cur["close"]), "ma_v067_kind": "REVERSAL_UP",
                             "ma_120_delta": verdict.get("ma_120_delta"), "immediate": True}}

    def _open_pending(self, kind, symbol, frame, cand, now, lb_low=None):
        tid = "%s:%s:%s:%s" % (kind, symbol, frame, cand["ref_at"])
        if tid in self.state["seen"]:
            return 0
        self.state["seen"][tid] = int(now.timestamp())
        if len(self.state["seen"]) > MAX_SEEN:
            for k in sorted(self.state["seen"], key=self.state["seen"].get)[: MAX_SEEN // 4]:
                self.state["seen"].pop(k, None)
        for t in self.state["trades"].values():                              # one live virtual position per symbol / strategy / frame (like the real wallets)
            if t["state"] in ("PENDING", "OPEN") and (t["kind"], t["symbol"], t["frame"]) == (kind, symbol, frame):
                return 0
        try:
            gain, stop = self._barriers(frame, kind, cand)
        except Exception as exc:
            self._error(exc)
            return 0
        import d_upbit
        import new_legacy_1118_policy as pol
        life = int(d_upbit.ORDER_LIFE_SECONDS[frame])
        hold_h = pol.MA_HOLD_HOURS[frame] if kind == "ma" else float(d_upbit.HOLD_DAYS[frame]) * 24.0
        rank = next((u["rank"] for u in self.universe if u["symbol"] == symbol), 0)
        trade = {"id": tid, "kind": kind, "symbol": symbol, "frame": frame, "state": "PENDING", "limit": float(cand["limit"]), "gain": gain, "stop": stop,
                 "created_ms": int(now.timestamp() * 1000), "expires_ms": int((now.timestamp() + life) * 1000), "hold_hours": hold_h, "ref_at": cand["ref_at"],
                 "score": cand.get("score"), "rank": rank, "btc24h": self.btc_change24h, "legs": {},
                 "ref_low": (cand.get("features") or {}).get("low"), "ref_high": (cand.get("features") or {}).get("high"), "lb_low": lb_low,
                 "immediate": bool((cand.get("features") or {}).get("immediate"))}
        self.state["trades"][tid] = trade
        self.state["counters"]["signals"] += 1
        self._dirty = True
        self._row({"ev": "signal", "id": tid, "kind": kind, "symbol": symbol, "frame": frame, "limit": trade["limit"], "gain_pct": round(gain * 100, 3),
                   "stop_pct": round(stop * 100, 3), "rank": rank, "btc24h_pct": self.btc_change24h, "ref_at": cand["ref_at"], "score": cand.get("score")})
        return 1

    # -------------------------------------------------------------- following
    @staticmethod
    def _leg_levels(leg, entry, gain, stop):
        if leg == "LONG":
            return entry * (1 + gain), entry * (1 - stop)
        if leg == "SHORT_SAME":
            return entry * (1 - gain), entry * (1 + stop)
        return entry * (1 - stop), entry * (1 + gain)                       # SHORT_MIRROR

    def _fill(self, trade, bar, ticker):
        ms, o, h, l, c, v = bar
        spread_frac = float((ticker["ask"] - ticker["bid"]) / ((ticker["ask"] + ticker["bid"]) / 2)) if ticker else 0.0
        base = o if trade.get("immediate") else min(trade["limit"], o)
        half = spread_frac / 2.0
        trade["state"] = "OPEN"
        trade["filled_ms"] = ms
        trade["base"] = base
        trade["spread_pct"] = round(spread_frac * 100, 4)
        trade["checked_ms"] = ms + 60000                                   # exits are judged on the candles AFTER the fill candle
        trade["deadline_ms"] = ms + int(trade["hold_hours"] * 3600000)
        hours = int((ticker or {}).get("funding_hours") or 8)
        nxt = int((ticker or {}).get("next_funding_ms") or 0)
        while nxt and nxt - hours * 3600000 > ms:                              # the first settlement AFTER the fill
            nxt -= hours * 3600000
        trade.update(fund_hours=hours, next_funding_ms=nxt, fund_rate_pct=float((ticker or {}).get("funding") or 0) * 100.0)
        for leg in SIMPLE_LEGS:
            entry = base * (1 + half) if leg == "LONG" else base * (1 - half)
            tp, sl = self._leg_levels(leg, entry, trade["gain"], trade["stop"])
            trade["legs"][leg] = {"entry": entry, "tp": tp, "sl": sl, "open": True, "funding_pct": 0.0}
        for leg in FULL_LEGS:
            short = leg != "LONG_FULL"
            swap = leg == "SHORT_FULL_MIRROR"
            entry = base * (1 - half) if short else base * (1 + half)
            dist = (base - trade["lb_low"]) if (trade["kind"] == "ma" and trade.get("lb_low") is not None) else None
            try:
                full = M.init_leg(trade["kind"], trade["frame"], entry, short, trade.get("ref_low"), trade.get("ref_high"), dist, trade["deadline_ms"], swap=swap)
                full["entry"] = entry
                trade["legs"][leg] = full
            except Exception as exc:                                              # a leg that cannot be built is left out, the others go on
                self._error(exc)
        led = self._ledger(trade)
        if led is not None:
            for leg, L in trade["legs"].items():
                pid = led.open_position(trade, leg, L["entry"])
                if pid:
                    L["pid"] = pid
        self.state["counters"]["fills"] += 1
        self._dirty = True
        self._row({"ev": "fill", "id": trade["id"], "kind": trade["kind"], "symbol": trade["symbol"], "frame": trade["frame"], "at_bar": _iso(ms),
                   "base": base, "spread_pct": trade["spread_pct"], "gain_pct": round(trade["gain"] * 100, 3), "stop_pct": round(trade["stop"] * 100, 3),
                   "legs": {k: {kk: round(vv, 10) for kk, vv in v_.items() if kk in ("entry", "tp", "sl")} for k, v_ in trade["legs"].items()}})

    def _close_leg(self, trade, leg, price, reason, ms, maker, ambiguous=False):
        L = trade["legs"][leg]
        entry = L["entry"]
        gross = (price / entry - 1.0) * 100.0 if leg == "LONG" else (entry - price) / entry * 100.0
        fees = TAKER + (MAKER if maker else TAKER)
        net = gross - fees + L["funding_pct"]
        L.update(open=False, exit=price, reason=reason, exit_ms=ms, net_pct=round(net, 4), ambiguous=bool(ambiguous))
        led = self._ledger(trade)
        if led is not None:
            led.record_sale(trade, leg, ms, 1.0, price, gross, MAKER if maker else TAKER, reason, final=True, funding_pct=L["funding_pct"])
        self._agg_add(trade, leg, net, (ms - trade["filled_ms"]) / 60000.0, ambiguous)
        self.state["counters"]["exits"] += 1
        self._dirty = True
        self._row({"ev": "exit", "id": trade["id"], "kind": trade["kind"], "symbol": trade["symbol"], "frame": trade["frame"], "leg": leg, "reason": reason,
                   "entry": entry, "exit": price, "gross_pct": round(gross, 4), "fees_pct": round(fees, 4), "funding_pct": round(L["funding_pct"], 5),
                   "net_pct": round(net, 4), "hold_min": round((ms - trade["filled_ms"]) / 60000.0, 1), "btc24h_pct": trade.get("btc24h"),
                   "spread_pct": trade.get("spread_pct"), "rank": trade.get("rank"), "ambiguous": bool(ambiguous)})

    @staticmethod
    def _open(trade):
        return [k for k in LEGS if k in trade["legs"] and trade["legs"][k]["open"]]

    def _close_full(self, trade, leg, ms):
        L = trade["legs"][leg]
        net = M.net_pct(L)
        reason = ">".join(L["reasons"]) or "NONE"
        L.update(reason=reason, exit_ms=ms, net_pct=round(net, 4), ambiguous=False)
        self._agg_add(trade, leg, net, (ms - trade["filled_ms"]) / 60000.0, False)
        self.state["counters"]["exits"] += 1
        self._dirty = True
        self._row({"ev": "exit", "id": trade["id"], "kind": trade["kind"], "symbol": trade["symbol"], "frame": trade["frame"], "leg": leg, "reason": reason,
                   "entry": L["entry"], "gross_pct": round(L["gross"], 4), "fees_pct": round(L["fees"], 4), "funding_pct": round(L["funding_pct"], 5),
                   "net_pct": round(net, 4), "partials": L["events"], "hold_min": round((ms - trade["filled_ms"]) / 60000.0, 1), "btc24h_pct": trade.get("btc24h"),
                   "spread_pct": trade.get("spread_pct"), "rank": trade.get("rank"), "ambiguous": False})

    def _judge_full(self, trade, bar):
        half = trade["spread_pct"] / 200.0
        for leg in FULL_LEGS:
            L = trade["legs"].get(leg)
            if not L or not L["open"]:
                continue
            sales = M.step(L, bar, half, STEP[trade["frame"]])
            led = self._ledger(trade)
            for i, sale in enumerate(sales):
                if led is not None:
                    led.record_sale(trade, leg, bar[0], sale["frac"], sale["price"], sale["gross_pct"], sale["fee_pct"], sale["reason"].replace("NL1118_", "").replace("NL1120_", ""),
                                    final=(not L["open"]) and i == len(sales) - 1, funding_pct=L["funding_pct"])
                self._row({"ev": "partial", "id": trade["id"], "leg": leg, "reason": sale["reason"], "frac": round(sale["frac"], 4), "price": round(sale["price"], 10), "maker": sale["maker"], "at_bar": _iso(bar[0])})
            if not L["open"]:
                self._close_full(trade, leg, bar[0])

    def _judge_bar(self, trade, bar):
        ms, o, h, l, c, v = bar
        half = trade["spread_pct"] / 200.0
        self._judge_full(trade, bar)
        for leg in SIMPLE_LEGS:
            L = trade["legs"][leg]
            if not L["open"]:
                continue
            if leg == "LONG":
                if l <= L["sl"]:
                    self._close_leg(trade, leg, min(L["sl"], o) * (1 - half), "STOP", ms, False, ambiguous=h >= L["tp"])
                elif h >= L["tp"]:
                    self._close_leg(trade, leg, L["tp"], "TARGET", ms, True)
            else:
                if h >= L["sl"]:
                    self._close_leg(trade, leg, max(L["sl"], o) * (1 + half), "STOP", ms, False, ambiguous=l <= L["tp"])
                elif l <= L["tp"]:
                    self._close_leg(trade, leg, L["tp"], "TARGET", ms, True)
        if any(trade["legs"][k]["open"] for k in SIMPLE_LEGS) and ms + 60000 >= trade["deadline_ms"]:
            for leg in SIMPLE_LEGS:
                if trade["legs"][leg]["open"]:
                    px = c * (1 - half) if leg == "LONG" else c * (1 + half)
                    self._close_leg(trade, leg, px, "TIME", ms, False)

    @staticmethod
    def _funding_to(trade, until_ms):
        """Apply every funding settlement up to `until_ms` to the legs that are still open (long pays a positive rate, short receives it)."""
        nxt = int(trade.get("next_funding_ms") or 0)
        hours = int(trade.get("fund_hours") or 8)
        rate = float(trade.get("fund_rate_pct") or 0.0)
        guard = 0
        while nxt and until_ms >= nxt and guard < 200:
            for leg in LEGS:
                L = trade["legs"].get(leg)
                if L and L["open"]:
                    L["funding_pct"] += (-rate if leg.startswith("LONG") else rate) * float(L.get("rem", 1.0))
            nxt += hours * 3600000
            guard += 1
        trade["next_funding_ms"] = nxt

    def _agg_add(self, trade, leg, net, hold_min, ambiguous):
        agg = self.state.setdefault("agg", {})
        for key in ("ALL", trade["kind"], trade["frame"]):
            a = agg.setdefault("%s|%s" % (key, leg), {"n": 0, "wins": 0, "sum": 0.0, "pos": 0.0, "neg": 0.0, "hold": 0.0, "amb": 0})
            a["n"] += 1
            a["wins"] += 1 if net > 0 else 0
            a["sum"] += net
            a["pos" if net > 0 else "neg"] += net
            a["hold"] += hold_min
            a["amb"] += 1 if ambiguous else 0

    def _finish(self, trade):
        """All legs closed: the trade leaves the follow list and joins the short 'recent' list of the screen."""
        trade["state"] = "CLOSED"
        row = {"symbol": trade["symbol"], "kind": trade["kind"], "frame": trade["frame"], "at": _iso(max(L.get("exit_ms", 0) for L in trade["legs"].values())),
               "net": {k: v.get("net_pct") for k, v in trade["legs"].items()}, "reason": {k: v.get("reason") for k, v in trade["legs"].items()}}
        recent = self.state.setdefault("recent", [])
        recent.insert(0, row)
        del recent[RECENT_KEEP:]
        self._dirty = True
        self._summary_due = True

    def summary(self):
        """What the phone screen shows: per leg (overall, per strategy, per frame), counts, the recent trades and the link status."""
        def leg_stats(prefix):
            out = {}
            for leg in LEGS:
                a = self.state.get("agg", {}).get("%s|%s" % (prefix, leg))
                if not a or not a["n"]:
                    out[leg] = {"n": 0}
                    continue
                n = a["n"]
                out[leg] = {"n": n, "win_rate": round(100.0 * a["wins"] / n, 1), "avg": round(a["sum"] / n, 3), "sum": round(a["sum"], 2),
                            "profit_factor": round(a["pos"] / -a["neg"], 2) if a["neg"] < 0 else None, "hold_min": round(a["hold"] / n, 1), "ambiguous": a["amb"]}
            return out
        trades = list(self.state["trades"].values())
        active = [{"symbol": t["symbol"], "kind": t["kind"], "frame": t["frame"], "state": t["state"]} for t in trades if t["state"] in ("PENDING", "OPEN")]
        return {"version": VERSION, "updated_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
                "link": {"last_ok_at": self.status.get("last_ok_at", ""), "errors": self.status.get("errors", 0), "last_error": self.status.get("last_error", ""),
                         "universe": len(self.universe), "bars_keys": len(self.bars)},
                "counts": dict(self.state["counters"], pending=sum(1 for a in active if a["state"] == "PENDING"), open=sum(1 for a in active if a["state"] == "OPEN")),
                "all": leg_stats("ALL"), "by_kind": {k: leg_stats(k) for k in ("reference", "ma")}, "by_frame": {f: leg_stats(f) for f in FRAMES},
                "recent": list(self.state.get("recent", [])), "active": active[:20]}

    def write_summary(self):
        try:
            tmp = self.dir / (SUMMARY_FILE + ".tmp")
            tmp.write_text(json.dumps(self.summary(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(self.dir / SUMMARY_FILE)
            self._summary_due = False
        except OSError:
            self.status["errors"] += 1

    def _close_all_open(self, trade, price, reason, ms):
        half = (trade.get("spread_pct") or 0.0) / 200.0
        for leg in SIMPLE_LEGS:
            if leg in trade["legs"] and trade["legs"][leg]["open"]:
                self._close_leg(trade, leg, price, reason, ms, False)
        for leg in FULL_LEGS:
            L = trade["legs"].get(leg)
            if L and L["open"]:
                sale = M.force_close(L, price, half, reason)
                led = self._ledger(trade)
                if led is not None and sale is not None:
                    led.record_sale(trade, leg, ms, sale["frac"], sale["price"], sale["gross_pct"], sale["fee_pct"], reason, final=True, funding_pct=L["funding_pct"])
                self._close_full(trade, leg, ms)

    def poll(self, now):
        """Follow every pending / open virtual trade with the 1-minute candles since its last check."""
        now_ms = int(now.timestamp() * 1000)
        for tid, trade in list(self.state["trades"].items()):
            try:
                if trade["state"] not in ("PENDING", "OPEN"):
                    continue
                ticker = self.api.fetch_ticker(trade["symbol"])
                time.sleep(REQUEST_GAP)
                if trade["state"] == "OPEN":
                    if ticker:
                        trade["fund_rate_pct"] = float(ticker.get("funding") or 0) * 100.0
                    if now_ms - trade["checked_ms"] > 990 * 60000:                # more history than one call returns: no guess, flagged
                        self._close_all_open(trade, float(ticker["last"]) if ticker else trade["base"], "DATA_GAP", now_ms)
                        self._finish(trade)
                        continue
                since = trade["created_ms"] // 60000 * 60000 if trade["state"] == "PENDING" else trade["checked_ms"]
                need = max(3, min(1000, (now_ms - since) // 60000 + 3))
                raw = self.api.fetch_klines(trade["symbol"], "1m", need)
                time.sleep(REQUEST_GAP)
                bars = [(int(b["start"].timestamp() * 1000), float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]), float(b["volume"])) for b in raw]
                for bar in bars:
                    if trade["state"] == "PENDING":
                        if bar[0] < since:
                            continue
                        if bar[0] >= trade["expires_ms"]:
                            break
                        if bar[3] <= trade["limit"] or trade.get("immediate"):                 # 1.2.9: the coin MA buys at once (first minute after the signal)
                            self._fill(trade, bar, ticker)
                        continue
                    if bar[0] < trade["checked_ms"]:
                        continue
                    self._funding_to(trade, bar[0])
                    self._judge_bar(trade, bar)
                    trade["checked_ms"] = bar[0] + 60000
                    if not self._open(trade):
                        break
                if trade["state"] == "PENDING" and now_ms >= trade["expires_ms"] + 120000:       # judged only after the candles of its whole life were read
                    trade["state"] = "EXPIRED"
                    self.state["counters"]["expired"] += 1
                    self._dirty = True
                    self._row({"ev": "expired", "id": tid, "kind": trade["kind"], "symbol": trade["symbol"], "frame": trade["frame"]})
                if trade["state"] == "OPEN":
                    self._funding_to(trade, now_ms)
                    if not self._open(trade):
                        self._finish(trade)
                    else:
                        led = self._ledger(trade)                                  # 1.1.9: the price on the holding card = the latest ticker of this poll (was never written: it stayed at the entry)
                        if led is not None and ticker:
                            for leg in self._open(trade):
                                led.update_mark(trade, leg, float(ticker["last"]))
                    self._dirty = True
            except Exception as exc:
                self._error(exc)
        closed = [k for k, t in self.state["trades"].items() if t["state"] in ("CLOSED", "EXPIRED", "CANCELLED")]
        if len(closed) > 300:                                                  # the rows live in the jsonl; keep the state small
            for k in closed[:-300]:
                self.state["trades"].pop(k, None)
            self._dirty = True

    # ------------------------------------------------------------------ price lane
    _price_real_at = 0.0

    def _price_lane(self, force=False):
        """The latest ticker price of every OPEN trade into its open legs (the 'current price' of the holding cards). Called at the start of a cycle and from inside the scan loop, so a long scan never
        makes the price older than PRICE_EVERY. One small request per held symbol; a failure is counted and ignored (the scan and the exits go on)."""
        self._beat()
        real = time.monotonic()
        if not force and real - self._price_real_at < PRICE_EVERY:
            return
        self._price_real_at = real
        seen = {}
        for trade in self.state["trades"].values():
            if trade["state"] != "OPEN":
                continue
            led = self._ledger(trade)
            if led is None:
                continue
            symbol = trade["symbol"]
            try:
                if symbol not in seen:
                    ticker = self.api.fetch_ticker(symbol)
                    time.sleep(REQUEST_GAP)
                    seen[symbol] = float(ticker["last"]) if ticker else None
                price = seen[symbol]
                if price:
                    for leg in self._open(trade):
                        led.update_mark(trade, leg, price)
                    self.status["price_at_ms"] = int(time.time() * 1000)
            except Exception as exc:
                self._error(exc)

    # ------------------------------------------------------------------ cycle
    def _apply_control(self):
        """Settings from the phone screens (short_control_v125.json): seeds into the wallets, pending orders of a stopped strategy / frame cancelled. Cheap when nothing changed."""
        vals = self.control.refresh()
        if self.control.take_changed():
            for kind, led in self.ledgers.items():
                for frame, seed in (vals.get(kind, {}).get("seed") or {}).items():
                    led.set_seed(frame, seed)
        for trade in self.state["trades"].values():
            if trade["state"] == "PENDING" and self.control.paused(trade["kind"], trade["frame"]):
                trade["state"] = "CANCELLED"
                self.state["counters"]["cancelled"] = self.state["counters"].get("cancelled", 0) + 1
                self._dirty = True
                self._row({"ev": "cancelled", "id": trade["id"], "kind": trade["kind"], "symbol": trade["symbol"], "frame": trade["frame"], "why": "STRATEGY_STOPPED"})

    def step(self, now, now_mono):
        self.status["cycles"] += 1
        try:
            self._apply_control()
            if not self.universe or now_mono - self.universe_at >= UNIVERSE_EVERY:
                self.refresh_universe(now_mono)
            loads = 0
            calls_ok = calls_failed = 0
            self._price_lane()
            for u in self.universe:
                symbol = u["symbol"]
                self._price_lane()
                for frame in FRAMES:
                    initial = (symbol, frame) not in self.bars
                    if initial and loads >= MAX_LOADS_PER_CYCLE:
                        continue
                    try:
                        used, fresh = self.sync_bars(symbol, frame, now)
                        if used:
                            calls_ok += 1
                            time.sleep(REQUEST_GAP)
                            loads += 1 if initial else 0
                        if fresh:
                            self.evaluate(symbol, frame, now)
                            time.sleep(0.02)
                    except Exception as exc:                                  # one symbol failing (delisted, rate limit) must not stop the others
                        self._error(exc)
                        calls_failed += 1
                        time.sleep(REQUEST_GAP)
            active = any(t["state"] in ("PENDING", "OPEN") for t in self.state["trades"].values())
            if active and now_mono - self._last_poll >= POLL_EVERY:
                self._last_poll = now_mono
                self.poll(now)
            if calls_failed and not calls_ok:
                return False                                                  # the exchange cannot be reached: the loop backs off
            self.status["last_ok_at"] = dt.datetime.now(KST).isoformat(timespec="seconds")
        except Exception as exc:
            self._error(exc)
            return False
        finally:
            self._save_state()
            self._write_status(now_mono)
        return True


_STATE = {"thread": None, "stop": threading.Event()}


def _loop(root):
    shadow = Shadow(root)
    failures = 0
    while not _STATE["stop"].is_set():
        if (Path(root) / "coin" / OFF_FLAG).exists():
            _STATE["stop"].wait(60.0)
            continue
        ok = shadow.step(dt.datetime.now(UTC), time.monotonic())
        failures = 0 if ok else min(failures + 1, MAX_BACKOFF_STEPS)
        busy = any(t["state"] in ("PENDING", "OPEN") for t in shadow.state["trades"].values())
        _STATE["stop"].wait((CYCLE_SLEEP_ACTIVE if busy and failures == 0 else CYCLE_SLEEP) * (2 ** failures))      # 2 s while a trade is followed, else 5 s ... 5 min while the exchange cannot be reached


def start(root):
    if _STATE["thread"] is not None:
        return False
    th = threading.Thread(target=_loop, args=(root,), name="ARTITRADE_V108_SHORT_SHADOW", daemon=True)
    _STATE["thread"] = th
    th.start()
    return True
