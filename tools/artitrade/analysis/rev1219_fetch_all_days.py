"""Daily candles WITH trade value for EVERY current Upbit KRW market (point-in-time top-60 universe) + Bybit funding history of every perpetual we have, 2023-06 .. now."""
import json, sys, time, urllib.request, urllib.parse, datetime as dt, pathlib
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(exist_ok=True); (OUT / "fund").mkdir(exist_ok=True)
UA = {"Accept": "application/json", "User-Agent": "artitrade-backtest"}
def get(url):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception:
            time.sleep(1 + 2 * k)
    raise RuntimeError(url)
start = dt.datetime(2023, 6, 1, tzinfo=dt.timezone.utc)
markets = [m["market"] for m in get("https://api.upbit.com/v1/market/all?isDetails=false") if m["market"].startswith("KRW-")]
for m in markets:
    p = OUT / f"{m}.json"
    if p.exists(): continue
    rows, to = {}, None
    while True:
        q = {"market": m, "count": 200}
        if to: q["to"] = to
        got = get("https://api.upbit.com/v1/candles/days?" + urllib.parse.urlencode(q)); time.sleep(0.13)
        if not got: break
        for r in got:
            d = dt.datetime.strptime(r["candle_date_time_utc"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
            rows[int(d.timestamp() // 86400)] = (r["opening_price"], r["high_price"], r["low_price"], r["trade_price"], r["candle_acc_trade_price"])
        first = min(rows)
        if len(got) < 200 or dt.datetime.fromtimestamp(first * 86400, dt.timezone.utc) <= start: break
        to = dt.datetime.fromtimestamp(first * 86400, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p.write_text(json.dumps(sorted([(d,) + tuple(v) for d, v in rows.items()])))
syms = {r["symbol"] for r in get("https://api.bybit.com/v5/market/tickers?category=linear")["result"]["list"]}
for m in markets:
    s = m[4:] + "USDT"
    p = OUT / "fund" / f"{s}.json"
    if s not in syms or p.exists(): continue
    rows, end = {}, None
    while True:
        q = {"category": "linear", "symbol": s, "limit": 200}
        if end: q["endTime"] = end
        got = get("https://api.bybit.com/v5/market/funding/history?" + urllib.parse.urlencode(q))["result"]["list"]; time.sleep(0.12)
        if not got: break
        for r in got: rows[int(r["fundingRateTimestamp"]) // 1000] = float(r["fundingRate"])
        first = min(rows)
        if len(got) < 200 or first <= start.timestamp(): break
        end = first * 1000 - 1
    p.write_text(json.dumps(sorted(rows.items())))
print("markets", len(markets), "files", len(list(OUT.glob("*.json"))), "funding", len(list((OUT / "fund").glob("*.json"))))
