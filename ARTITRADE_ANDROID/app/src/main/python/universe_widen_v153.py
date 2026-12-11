"""1.5.4 (owner 2026-12-11: "종가베팅·수급매매 조회 종목수 범위를 늘려라").

수급매매 (supply-demand): the D-close scan read only the 200 symbols of the live trading-value ranking (100 KOSPI + 100 KOSDAQ, `per_market=100`).
The scan is REST work (ka10059 per symbol) done AFTER the close, so it needs no live subscription: at 15:30 or later the ranking is read ONCE more with
`per_market=WIDE_PER_MARKET` (ka10032, the official close ranking of D), kept in `gmo_wide_rank_<D>.json` next to the ledger, and the scan universe is the union.
No later ranking is ever used for D (the 0.3.2 rule: no D+1 information): a day without a stored wide ranking scans the old universe only.
Every symbol scan waits for the shared Kiwoom pace (kiwoom_rate_gate_v148, 1.4.8) because the flow limit of the quote / chart category is 3 calls per second.
종가베팅 (close-betting): its universe is subscribed live (0B + 0D) inside 14:50-15:20; the Kiwoom session allows 200 slots and the app keeps CLOSE_WINDOW_MAX = 100 of them,
so the top 40 per market become the top CLOSE_PER_MARKET (50 + 50 = 100). More than that cannot be watched at the same time (a stale book disqualifies a candidate).
Nothing here creates a quote, an order or a fill."""
import datetime as dt
import json
import os
import threading
from pathlib import Path

WIDE_PER_MARKET = 200
CLOSE_PER_MARKET = 50
_STATE = {"installed": False, "lock": threading.Lock(), "fetched": {}}
KST = dt.timezone(dt.timedelta(hours=9))


def wide_file(root, day):
    return Path(root) / ("gmo_wide_rank_%s.json" % str(day).replace("-", ""))


def load_wide(root, day):
    try:
        data = json.loads(wide_file(root, day).read_text("utf8"))
        return {str(c): (str(v[0]), str(v[1])) for c, v in data.items()}
    except (OSError, ValueError, TypeError, IndexError):
        return {}


def save_wide(root, day, ranks):
    tmp = wide_file(root, day).with_suffix(".tmp")
    tmp.write_text(json.dumps({c: list(v) for c, v in ranks.items()}, ensure_ascii=False), encoding="utf8")
    os.replace(tmp, wide_file(root, day))


def scan_day(now, is_session):
    """The D the scan of this moment judges: today from 15:30 on a trading day, else the previous trading day (None when unknown)."""
    return now.date() if now.strftime("%H%M") >= "1530" and is_session(now.date()) else None


def report_depth(service, root, day, got):
    """Proof for the owner (the official page depth of ka10032 is not documented where it could be read): how many rows the broker really returned per market,
    written to gmo_wide_rank_<D>.meta.json and to the GMO log (code WIDE_RANK_V154), so the next export answers 'does the ranking go to 200?'."""
    counts = {"requested_per_market": WIDE_PER_MARKET, "KOSPI": 0, "KOSDAQ": 0}
    for market, _name in (got or {}).values():
        counts[market] = counts.get(market, 0) + 1
    counts["at"] = dt.datetime.now(KST).isoformat(timespec="seconds")
    counts["reached_requested"] = all(counts.get(m, 0) >= WIDE_PER_MARKET for m in ("KOSPI", "KOSDAQ"))
    try:
        wide_file(root, day).with_suffix(".meta.json").write_text(json.dumps(counts), encoding="utf8")
    except OSError:
        pass
    try:
        service._log("WIDE_RANK_V154", "", json.dumps(counts, ensure_ascii=False))
    except Exception:
        pass
    return counts


def merged_universe(base, wide):
    out = dict(base or {})
    for code, ident in (wide or {}).items():
        out.setdefault(code, ident)
    return out


def make_provider(service, api_provider, base_provider, now=None, fetch=None):
    """universe_provider for GMOService.start: the base ranking plus the stored (or, after 15:30 of D, freshly read) wide close ranking of D."""
    def provider():
        base = base_provider() or {}
        try:
            moment = now() if now else dt.datetime.now(KST)
            import d_gmo_runtime
            root = Path(service.root)
            is_session = lambda d: d_gmo_runtime._in_session(d, root)
            day = scan_day(moment, is_session)
            if day is None:
                # before 15:30: the scan judges the previous trading day, whose stored wide ranking (if any) is the newest file not from today
                prev = moment.date()
                for _ in range(10):
                    prev -= dt.timedelta(days=1)
                    if is_session(prev):
                        break
                return merged_universe(base, load_wide(root, prev))
            wide = load_wide(root, day)
            if not wide and not _STATE["fetched"].get(str(day)):
                api = api_provider()
                if api is not None:
                    _STATE["fetched"][str(day)] = True                     # one attempt a day once the API is there; a failure leaves the old universe
                    got = (fetch or (lambda a: a.ranks(per_market=WIDE_PER_MARKET, stex_tp="1")))(api)
                    if got:
                        save_wide(root, day, got); wide = got
                    report_depth(service, root, day, got)
            return merged_universe(base, wide)
        except Exception:
            return dict(base)
    return provider


def close_wrapper(original):
    def close_top_by_market(universe, per_market=40, *args, **kwargs):
        if per_market == 40:
            per_market = CLOSE_PER_MARKET
        return original(universe, per_market, *args, **kwargs)
    close_top_by_market._v153 = True
    return close_top_by_market


def install():
    if _STATE["installed"]:
        return
    import d_gmo_runtime
    import kiwoom_rate_gate_v148 as gate
    svc = d_gmo_runtime.GMOService
    original_start = svc.start
    original_scan = svc._scan_one

    def start(self, api_provider, universe_provider):
        return original_start(self, api_provider, make_provider(self, api_provider, universe_provider))

    def _scan_one(self, api, code, name, market, event_date):
        gate.wait()                                                   # 1.5.4: shared quote / chart pace for every symbol scan
        return original_scan(self, api, code, name, market, event_date)

    svc.start = start
    svc._scan_one = _scan_one
    try:
        import at_close_runner
        if not getattr(at_close_runner.close_top_by_market, "_v153", False):
            at_close_runner.close_top_by_market = close_wrapper(at_close_runner.close_top_by_market)
    except ImportError:
        pass
    _STATE["installed"] = True
