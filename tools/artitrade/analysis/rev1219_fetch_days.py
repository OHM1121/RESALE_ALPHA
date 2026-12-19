"""Daily candles for the swapping backtest: Upbit KRW (today's top-N by 24h value + BTC) and the Bybit linear perpetual of the same coin, 2023-06 .. yesterday.
Writes data/upbit_<M>.json and data/bybit_<SYM>.json ([(utc_day, o, h, l, c)] ascending). Skips files already present."""
import json, sys, time, urllib.request, urllib.parse, datetime as dt, pathlib
OUT = pathlib.Path(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 80
UA = {"Accept": "application/json", "User-Agent": "artitrade-backtest"}
def get(url):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            time.sleep(1 + k)
    raise RuntimeError(url)
STABLE = {"USDT", "USDC", "USDE", "USD1", "FDUSD", "TUSD", "DAI", "USDS", "PYUSD"}
markets = [m["market"] for m in get("https://api.upbit.com/v1/market/all?isDetails=false") if m["market"].startswith("KRW-") and m["market"][4:] not in STABLE]
tick = []
for i in range(0, len(markets), 100):
    tick += get("https://api.upbit.com/v1/ticker?markets=" + ",".join(markets[i:i+100])); time.sleep(0.15)
tick.sort(key=lambda t: -float(t["acc_trade_price_24h"]))
uni = ["KRW-BTC"] + [t["market"] for t in tick if t["market"] != "KRW-BTC"][:N]
(OUT / "universe.json").write_text(json.dumps({"at": dt.datetime.utcnow().isoformat(), "rank": [t["market"] for t in tick]}))
start = dt.datetime(2023, 6, 1, tzinfo=dt.timezone.utc)
for m in uni:
    p = OUT / f"upbit_{m}.json"
    if p.exists(): continue
    rows, to = {}, None
    while True:
        q = {"market": m, "count": 200}
        if to: q["to"] = to
        got = get("https://api.upbit.com/v1/candles/days?" + urllib.parse.urlencode(q)); time.sleep(0.12)
        if not got: break
        for r in got:
            d = dt.datetime.strptime(r["candle_date_time_utc"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
            rows[int(d.timestamp() // 86400)] = (r["opening_price"], r["high_price"], r["low_price"], r["trade_price"])
        first = min(rows)
        if len(got) < 200 or dt.datetime.fromtimestamp(first * 86400, dt.timezone.utc) <= start: break
        to = dt.datetime.fromtimestamp(first * 86400, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p.write_text(json.dumps(sorted([(d,) + tuple(v) for d, v in rows.items()])))
syms = {r["symbol"] for r in get("https://api.bybit.com/v5/market/tickers?category=linear")["result"]["list"]}
for m in uni:
    s = m[4:] + "USDT"
    p = OUT / f"bybit_{s}.json"
    if p.exists() or s not in syms: continue
    rows, end = {}, None
    while True:
        q = {"category": "linear", "symbol": s, "interval": "D", "limit": 1000}
        if end: q["end"] = end
        got = get("https://api.bybit.com/v5/market/kline?" + urllib.parse.urlencode(q))["result"]["list"]; time.sleep(0.12)
        if not got: break
        for r in got:
            rows[int(int(r[0]) // 1000 // 86400)] = tuple(float(x) for x in r[1:5])
        first = min(rows)
        if len(got) < 1000 or first * 86400 <= start.timestamp(): break
        end = first * 86400 * 1000 - 1
    p.write_text(json.dumps(sorted([(d,) + tuple(v) for d, v in rows.items()])))
print("universe", len(uni), "files", len(list(OUT.glob("*.json"))))
