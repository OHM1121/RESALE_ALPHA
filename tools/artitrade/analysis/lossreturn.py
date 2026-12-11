"""Loss exits (sell price < buy price): how long until the price came back to the buy price AFTER the exit.

Owner question 2026-12-11. Reads the coin MA wallet of an export (read-only) and the PUBLIC Upbit 5-minute candles
after each exit (window up to 168 h, never past 'now'). Return = first 5-minute candle that STARTS after the exit and has
high >= buy price (the candle that contains the exit is not used: no look-ahead into the exit minute).
Usage: ARTITRADE_LEDGER_ROOT=<restored export> python3 lossreturn.py [out.json]   (needs outbound HTTPS to api.upbit.com)
"""
import json, os, sys, time, datetime as dt, sqlite3, urllib.request, urllib.parse, statistics as st

ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger")
DB = os.path.join(ROOT, "coin/ma_epoch_v067/upbit_paper.sqlite3")
UTC = dt.timezone.utc
WINDOW_H = 168


def candles(market, start, end):
    """5-minute candles covering [start, end) (epoch seconds), oldest first."""
    out, to = {}, end
    for _ in range(14):
        q = urllib.parse.urlencode({"market": market, "count": 200,
                                    "to": dt.datetime.fromtimestamp(to, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
        data = None
        for _try in range(5):
            try:
                data = json.load(urllib.request.urlopen("https://api.upbit.com/v1/candles/minutes/5?" + q, timeout=20))
                break
            except Exception:
                time.sleep(1.0)
        time.sleep(0.15)
        if not data:
            break
        for r in data:
            t = int(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC).timestamp())
            out[t] = (float(r["high_price"]), float(r["low_price"]))
        oldest = min(int(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC).timestamp()) for r in data)
        if oldest <= start:
            break
        to = oldest
    return sorted(out.items())


def main(out_path=None):
    db = sqlite3.connect("file:" + DB + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    ts = lambda s: dt.datetime.fromisoformat(s).timestamp()
    now = int(time.time())
    cases = []
    for p in db.execute("select id,market,tf,entry,entry_at from positions order by id"):
        en = float(p["entry"])
        for e in db.execute("select at,price,reason from executions where position_id=? and side='SELL' "
                            "and cast(price as real)<? order by at", (p["id"], en)):
            xt = ts(e["at"]); px = float(e["price"])
            end = min(int(xt) + WINDOW_H * 3600, now)
            cs = [(t, h, l) for t, (h, l) in candles(p["market"], int(xt) - 300, end) if t >= xt and t < end]
            # first candle that starts at/after the exit; high reaching the buy price
            ret = next(((t, h) for t, h, l in cs if h >= en), None)
            cov = (cs[-1][0] + 300 - xt) / 3600 if cs else 0.0
            cases.append(dict(id=p["id"], market=p["market"], tf=p["tf"], entry=en, exit=px, exit_at=e["at"],
                              reason=e["reason"], dip_pct=None,
                              depth_pct=(px / en - 1) * 100,
                              returned=bool(ret), return_at=(dt.datetime.fromtimestamp(ret[0], dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes") if ret else None),
                              hours=((ret[0] - xt) / 3600 if ret else None), coverage_h=cov,
                              max_high=max((h for t, h, l in cs), default=None),
                              max_rise_pct_from_exit=((max(h for t, h, l in cs) / px - 1) * 100 if cs else None)))
    if out_path:
        json.dump(cases, open(out_path, "w"), ensure_ascii=False, indent=1)
    return cases


if __name__ == "__main__":
    c = main(sys.argv[1] if len(sys.argv) > 1 else None)
    for x in c:
        print(x["id"], x["market"], x["reason"][-26:], x["entry"], x["exit"], x["exit_at"][5:16], "ret", x["return_at"], round(x["hours"], 1) if x["hours"] is not None else None, "cov", round(x["coverage_h"], 1), "rise%", round(x["max_rise_pct_from_exit"], 1))
