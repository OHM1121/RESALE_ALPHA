"""Replay the PROGRAM swapping engine (swap_engine_v133.scan) day by day on fetched daily candles; variants by module constants; short-stop overlay on the trade list."""
import json, sys, os, pathlib, collections, datetime as dt, importlib
DATA = pathlib.Path(sys.argv[1]); SRC = sys.argv[2]; sys.path.insert(0, SRC)
import swap_engine_v133 as E
uni_rank = json.loads((DATA / "universe.json").read_text())["rank"]
def load(p): return [tuple(r) for r in json.loads(p.read_text())]
def run(start, end, n=60, flush=True, flush_limit=None, flush_hold=None, long_rsi=None):
    importlib.reload(E)
    E.ENABLE_FLUSH = flush
    if flush_limit is not None: E.FLUSH_LIMIT_PCT = flush_limit
    if flush_hold is not None: E.FLUSH_HOLD = flush_hold
    if long_rsi is not None: E.LONG_RSI = long_rsi
    uni = ["KRW-BTC"] + [m for m in uni_rank if m != "KRW-BTC" and (DATA / f"upbit_{m}.json").exists()][:n]
    krw = {m: load(DATA / f"upbit_{m}.json") for m in uni}
    pp = {m: load(DATA / f"bybit_{m[4:]}USDT.json") for m in uni if (DATA / f"bybit_{m[4:]}USDT.json").exists()}
    order = {m: i for i, m in enumerate(uni)}
    st = E.new_state(); ev = []
    idx = {m: 0 for m in krw}; pidx = {m: 0 for m in pp}
    for day in range(start, end + 1):
        k = {}; p = {}
        for m, rows in krw.items():
            while idx[m] < len(rows) and rows[idx[m]][0] <= day: idx[m] += 1
            if idx[m]: k[m] = rows[:idx[m]]
        for m, rows in pp.items():
            while pidx[m] < len(rows) and rows[pidx[m]][0] <= day: pidx[m] += 1
            if pidx[m]: p[m] = rows[:pidx[m]]
        opens = {}
        for m, rows in krw.items():
            if idx[m] < len(rows) and rows[idx[m]][0] == day + 1:
                opens[("LONG", m)] = rows[idx[m]][1]; opens[("FLUSH", m)] = rows[idx[m]][1]
        for m, rows in pp.items():
            if pidx[m] < len(rows) and rows[pidx[m]][0] == day + 1: opens[("SHORT", m)] = rows[pidx[m]][1]
        ev += E.scan(st, day, k, p, create_orders=True, caps=True, order=order, opens=opens)
    book = E.Book(state=st["book"])
    ent = {e["id"]: e for e in ev if e["type"] == "ENTRY"}
    trades = [dict(side=e["side"], m=e["market"], d0=ent[e["id"]]["day"], d1=e["day"], pct=e["net_pct"], pnl=e["pnl"], entry=ent[e["id"]].get("price"), size=ent[e["id"]].get("size")) for e in ev if e["type"] == "EXIT" and e["id"] in ent]
    open_val = 0.0
    for pos in book.open:
        rows = (pp if pos["side"] == "SHORT" else krw)[pos["market"]]
        last = rows[-1][4]
        pct = E.net_percent(pos["side"], pos["entry"], last, pos.get("spread", E.DEFAULT_SPREAD))
        open_val += pos["size"] * pct / 100.0
    return trades, book, krw, pp, open_val
def months(trades):
    mm = collections.defaultdict(float)
    for t in trades: mm[dt.datetime.fromtimestamp(t["d1"] * 86400, dt.timezone.utc).strftime("%Y-%m")] += t["pnl"]
    return mm
def summary(name, trades, book, open_val):
    by = collections.defaultdict(lambda: [0, 0, 0.0])
    for t in trades:
        b = by[t["side"]]; b[0] += 1; b[1] += t["pnl"] > 0; b[2] += t["pnl"]
    mm = months(trades); neg = sum(1 for v in mm.values() if v < 0)
    tot = sum(t["pnl"] for t in trades)
    print(f"{name}: realised {tot:,.0f} won, open {open_val:,.0f} won, trades {len(trades)}, losing months {neg}/{len(mm)}, cash {book.cash:,.0f} pool {book.pool:,.0f}")
    for s, b in sorted(by.items()): print(f"   {s}: n {b[0]} win {b[1]} pnl {b[2]:,.0f}")
    return tot, mm
if __name__ == "__main__":
    start = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp() // 86400)
    end = int(dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc).timestamp() // 86400)
    import pickle
    out = {}
    for name, kw in [("V0_current", {}), ("V1_no_flush", {"flush": False})]:
        tr, book, krw, pp, ov = run(start, end, **kw)
        out[name] = tr
        summary(name, tr, book, ov)
    pickle.dump(out, open(DATA.parent / "swap_runs.pkl", "wb"))
