"""Upbit 30-minute candles for today's top-N KRW coins (+BTC), from 2024-12-01 to now -> data30/<M>.json [(epoch, o, h, l, c, value)]."""
import json, sys, time, urllib.request, urllib.parse, datetime as dt, pathlib
DATA = pathlib.Path(sys.argv[1]); OUT = pathlib.Path(sys.argv[2]); N = int(sys.argv[3]); OUT.mkdir(exist_ok=True)
UA = {"Accept": "application/json", "User-Agent": "artitrade-backtest"}
def get(url):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception:
            time.sleep(1 + 2 * k)
    raise RuntimeError(url)
rank = json.loads((DATA / "universe.json").read_text())["rank"]
uni = ["KRW-BTC"] + [m for m in rank if m != "KRW-BTC"][:N]
start = dt.datetime(2024, 12, 1, tzinfo=dt.timezone.utc).timestamp()
for m in uni:
    p = OUT / f"{m}.json"
    if p.exists(): continue
    rows, to = {}, None
    while True:
        q = {"market": m, "count": 200}
        if to: q["to"] = to
        got = get("https://api.upbit.com/v1/candles/minutes/30?" + urllib.parse.urlencode(q)); time.sleep(0.11)
        if not got: break
        for r in got:
            t = int(dt.datetime.strptime(r["candle_date_time_utc"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp())
            rows[t] = (r["opening_price"], r["high_price"], r["low_price"], r["trade_price"], r["candle_acc_trade_price"])
        first = min(rows)
        if len(got) < 200 or first <= start: break
        to = dt.datetime.fromtimestamp(first, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p.write_text(json.dumps(sorted([(t,) + v for t, v in rows.items()])))
print("done", len(list(OUT.glob("*.json"))))
