"""De-biased 수급 universe: every listed common share (KOSPI + KOSDAQ, today's list), KRX daily prices from Yahoo, and investor flows (Naver trend)
for every code that was ever in the top 400 by daily KRX trading value in 2025-04 .. 2026-12 and is not already in the program's flow table.
Delisted stocks are still missing. Rate: one request at a time with a pause. argv: <bt dir> <program stock dir>"""
import json, sys, time, pathlib, urllib.request, sqlite3, collections
B = pathlib.Path(sys.argv[1]); UA = {"User-Agent": "Mozilla/5.0"}
def get(u, tries=3):
    for k in range(tries):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))
        except Exception as e:
            if "404" in str(e) or "400" in str(e): return None
            time.sleep(3 + 5 * k)
    return None
lst = B / "all_codes.json"
if not lst.exists():
    codes = {}
    for mk in ("KOSPI", "KOSDAQ"):
        page = 1
        while True:
            j = get(f"https://m.stock.naver.com/api/stocks/marketValue/{mk}?page={page}&pageSize=100"); time.sleep(0.15)
            if not j or not j.get("stocks"): break
            for s in j["stocks"]:
                c = s["itemCode"]
                if s.get("stockEndType") == "stock" and c.endswith("0"): codes[c] = mk
            if page * 100 >= j["totalCount"]: break
            page += 1
    lst.write_text(json.dumps(codes))
codes = json.loads(lst.read_text()); print("listed common", len(codes), flush=True)
ydir = B / "yday"; n = 0
for c, mk in codes.items():
    if (ydir / f"{c}.json").exists(): continue
    for s in ([".KQ", ".KS"] if mk == "KOSDAQ" else [".KS", ".KQ"]):
        j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{c}{s}?period1=1738368000&period2=1798000000&interval=1d"); time.sleep(0.2)
        try:
            r = j["chart"]["result"][0]; q = r["indicators"]["quote"][0]; ts = r["timestamp"]
            rows = [[time.strftime("%Y%m%d", time.gmtime(t + 32400)), o, h, l, cl, v] for t, o, h, l, cl, v in zip(ts, q["open"], q["high"], q["low"], q["close"], q["volume"]) if o and cl]
        except Exception: continue
        if rows and max(x[5] or 0 for x in rows) > 0: (ydir / f"{c}.json").write_text(json.dumps(rows)); break
    n += 1
    if n % 200 == 0: print("prices", n, flush=True)
print("prices done", flush=True)
val = collections.defaultdict(list)
for p in ydir.glob("[0-9]*.json"):
    if p.stem not in codes: continue
    for r in json.loads(p.read_text()):
        if r[0] >= "20250425" and r[4] and r[5]: val[r[0]].append((r[4] * r[5], p.stem))
hot = set()
for d, l in val.items(): hot.update(c for v, c in sorted(l, reverse=True)[:400])
db = sqlite3.connect("file:" + sys.argv[2] + "/PROJECTGMO_V1.0_research.sqlite3?mode=ro", uri=True, timeout=30)
have = {r[0] for r in db.execute("select distinct code from gmo_flow")}
need = sorted(hot - have)
print("ever top400", len(hot), "already in program table", len(hot & have), "to fetch", len(need), flush=True)
nd = B / "nflow"
def num(x): return int(str(x).replace(",", "").replace("+", "") or 0)
for i, c in enumerate(need):
    f = nd / f"{c}.json"
    if f.exists(): continue
    out = {}; biz = ""
    for _ in range(12):
        j = get(f"https://m.stock.naver.com/api/stock/{c}/trend?pageSize=50" + (f"&bizdate={biz}" if biz else "")); time.sleep(0.12)
        if not j: break
        for x in j: out[x["bizdate"]] = [num(x["individualPureBuyQuant"]), num(x["foreignerPureBuyQuant"]), num(x["organPureBuyQuant"])]
        oldest = j[-1]["bizdate"]
        if oldest <= "20250320" or oldest == biz: break
        biz = oldest
    f.write_text(json.dumps(out))
    if i % 50 == 0: print("flows", i, "/", len(need), flush=True)
print("DONE", flush=True)
