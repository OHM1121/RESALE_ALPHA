"""Bybit linear daily bars for every Upbit KRW coin that has a perpetual and no file yet (data/bybit_<SYM>.json)."""
import json, sys, time, urllib.request, urllib.parse, datetime as dt, pathlib
OUT = pathlib.Path(sys.argv[1]); UA = {"Accept": "application/json", "User-Agent": "artitrade-backtest"}
def get(url):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r: return json.loads(r.read().decode())
        except Exception: time.sleep(1 + 2 * k)
    raise RuntimeError(url)
start = dt.datetime(2023, 6, 1, tzinfo=dt.timezone.utc).timestamp()
markets = [m["market"] for m in get("https://api.upbit.com/v1/market/all?isDetails=false") if m["market"].startswith("KRW-")]
syms = {r["symbol"] for r in get("https://api.bybit.com/v5/market/tickers?category=linear")["result"]["list"]}
n = 0
for m in markets:
    s = m[4:] + "USDT"; p = OUT / f"bybit_{s}.json"
    if s not in syms or p.exists(): continue
    rows, end = {}, None
    while True:
        q = {"category": "linear", "symbol": s, "interval": "D", "limit": 1000}
        if end: q["end"] = end
        got = get("https://api.bybit.com/v5/market/kline?" + urllib.parse.urlencode(q))["result"]["list"]; time.sleep(0.12)
        if not got: break
        for r in got: rows[int(int(r[0]) // 1000 // 86400)] = tuple(float(x) for x in r[1:5])
        first = min(rows)
        if len(got) < 1000 or first * 86400 <= start: break
        end = first * 86400 * 1000 - 1
    p.write_text(json.dumps(sorted([(d,) + tuple(v) for d, v in rows.items()]))); n += 1
print("new perp files", n)
