"""KRX-session daily prices (public Yahoo chart, .KS / .KQ; close = KRX 15:30 close) for every code of the supply-demand flow table, 2025-02-01 .. 2026-12-19."""
import sqlite3, sys, json, time, urllib.request, pathlib, datetime as dt
OUT = pathlib.Path(sys.argv[3]); UA = {"User-Agent": "Mozilla/5.0"}
f = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True, timeout=30)
d = sqlite3.connect("file:" + sys.argv[2] + "?mode=ro", uri=True, timeout=30)
mk = dict(d.execute("select code, max(market) from bars where frame='day' group by code").fetchall())
codes = [r[0] for r in f.execute("select distinct code from gmo_flow")]
def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r: return json.loads(r.read().decode())
        except Exception as e:
            if "404" in str(e): return None
            time.sleep(2 + 3 * k)
    return None
n = miss = 0
for c in codes:
    p = OUT / f"{c}.json"
    if p.exists(): continue
    sfx = [".KQ", ".KS"] if mk.get(c) == "KOSDAQ" else [".KS", ".KQ"]
    rows = None
    for s in sfx:
        j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{c}{s}?period1=1738368000&period2=1798000000&interval=1d")
        time.sleep(0.25)
        try:
            r = j["chart"]["result"][0]; q = r["indicators"]["quote"][0]
            rows = [(dt.datetime.fromtimestamp(t + 32400, dt.UTC).strftime("%Y%m%d"), o, h, l, cl, v) for t, o, h, l, cl, v in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if o and cl]
            if rows: break
        except Exception: rows = None
    if not rows: miss += 1; continue
    p.write_text(json.dumps(rows)); n += 1
print("codes", len(codes), "fetched", n, "missing", miss)
