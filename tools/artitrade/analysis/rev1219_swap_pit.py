"""스와핑 re-analysis: the PROGRAM engine (swap_engine_v133.scan) with a POINT-IN-TIME universe (each day the top 60 Upbit KRW coins by the previous day's
trade value, as swap_v133.gather does live), Bybit perpetual daily bars, REAL Bybit funding (sum of rates while short), 2025-01-01 .. 2026-12-18.
Variant 'AG10': only the 10 coins of AG's 1h study (BTC ETH SOL XRP ADA DOGE NEAR ONDO ALGO) as the tradable universe."""
import json, sys, pathlib, collections, datetime as dt, importlib, bisect
ALL = pathlib.Path(sys.argv[1]); PERP = pathlib.Path(sys.argv[2]); sys.path.insert(0, sys.argv[3])
import swap_engine_v133 as E
NOT = ("USDT", "USDC", "USDE", "DAI", "TUSD", "FDUSD")
krw = {}; val = {}
for f in ALL.glob("KRW-*.json"):
    m = f.stem
    if m[4:] in NOT: continue
    rows = json.loads(f.read_text())
    if not rows: continue
    krw[m] = [(r[0], r[1], r[2], r[3], r[4]) for r in rows]; val[m] = {r[0]: r[5] for r in rows}
perp = {}
for f in PERP.glob("bybit_*.json"):
    perp["KRW-" + f.stem[6:-4]] = [tuple(r) for r in json.loads(f.read_text())]
fund = {}
for f in (ALL / "fund").glob("*.json"):
    rows = json.loads(f.read_text()); fund["KRW-" + f.stem[:-4]] = ([r[0] for r in rows], [r[1] for r in rows])
def funding(m, t_in, t_out):
    if m not in fund: return 0.0
    ts, rs = fund[m]; i = bisect.bisect_right(ts, t_in); j = bisect.bisect_right(ts, t_out)
    return 100.0 * sum(rs[i:j])
def run(start, end, mode="pit", n=60, with_funding=True):
    importlib.reload(E)
    st = E.new_state(); ev = []
    idx = {m: 0 for m in krw}
    for day in range(start, end + 1):
        if mode == "pit":
            ranked = sorted(((val[m].get(day, 0.0), m) for m in krw if day in val[m]), reverse=True)
            uni = [m for v, m in ranked[:n]]
        else:
            uni = [m for m in mode if m in krw]
        book = E.Book(state=st["book"])
        keep = set(uni) | {p["market"] for p in book.open} | {o["market"] for o in st["pending"]} | {"KRW-BTC"}
        k = {}; p = {}; opens = {}
        for m in keep:
            rows = krw.get(m)
            if not rows: continue
            i = bisect.bisect_right(rows, (day, float("inf")))
            if i: k[m] = rows[:i]
            if i < len(rows) and rows[i][0] == day + 1: opens[("LONG", m)] = rows[i][1]; opens[("FLUSH", m)] = rows[i][1]
            pr = perp.get(m)
            if pr:
                j = bisect.bisect_right(pr, (day, float("inf")))
                if j: p[m] = pr[:j]
                if j < len(pr) and pr[j][0] == day + 1: opens[("SHORT", m)] = pr[j][1]
        order = {m: r for r, m in enumerate(uni)}
        ev += E.scan(st, day, k, p, funding=funding if with_funding else None, create_orders=True, caps=True, order=order, opens=opens)
    ent = {e["id"]: e for e in ev if e["type"] == "ENTRY"}
    tr = [dict(side=e["side"], m=e["market"], d0=ent[e["id"]]["day"], d1=e["day"], pct=e["net_pct"], pnl=e["pnl"]) for e in ev if e["type"] == "EXIT" and e["id"] in ent]
    book = E.Book(state=st["book"]); ov = 0.0
    for pos in book.open:
        rows = (perp if pos["side"] == "SHORT" else krw).get(pos["market"]) or [(0, 0, 0, 0, pos["entry"])]
        ov += pos["size"] * E.net_percent(pos["side"], pos["entry"], rows[-1][4], pos.get("spread", E.DEFAULT_SPREAD)) / 100.0
    return tr, book, ov
def report(name, tr, book, ov):
    U = 400000
    mm = collections.defaultdict(float); yy = collections.defaultdict(float)
    for t in tr:
        d = dt.datetime.fromtimestamp(t["d1"] * 86400, dt.timezone.utc); mm[d.strftime("%Y-%m")] += t["pct"] * U / 100; yy[d.year] += t["pct"] * U / 100
    by = collections.defaultdict(lambda: [0, 0, 0.0])
    for t in tr: b = by[t["side"]]; b[0] += 1; b[1] += t["pct"] > 0; b[2] += t["pct"] * U / 100
    fixed = sum(t["pct"] for t in tr) * U / 100
    print(f"[{name}] compounding account realised {sum(t['pnl'] for t in tr):,.0f} won, open {ov:,.0f} won | fixed 400,000 won/trade {fixed:,.0f} won, trades {len(tr)}, losing months {sum(v<0 for v in mm.values())}/{len(mm)}, years { {k: round(v) for k, v in sorted(yy.items())} }")
    for s, b in sorted(by.items()): print(f"    {s}: n {b[0]} win {b[1]/max(1,b[0])*100:.0f}% fixed {b[2]:,.0f} won")
if __name__ == "__main__":
    s = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp() // 86400); e = int(dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc).timestamp() // 86400)
    AG10 = ["KRW-BTC", "KRW-ETH", "KRW-SOL", "KRW-XRP", "KRW-ADA", "KRW-DOGE", "KRW-NEAR", "KRW-ONDO", "KRW-ALGO"]
    for name, mode, wf in (("point-in-time top60 + funding", "pit", True), ("point-in-time top60, funding 0", "pit", False), ("AG 10 coins + funding", AG10, True)):
        tr, book, ov = run(s, e, mode, with_funding=wf); report(name, tr, book, ov)
