"""마켓패닉 replay with the PROGRAM engine (market_panic_engine_v159.scan, unchanged): 패닉 + REL sleeves on Upbit daily candles of every current KRW market
(stablecoins excluded as the program does), seed 2,000,000 won, sizes/caps/fees/slippage of the engine, 2025-01-01 .. 2026-12-18.
Volume per day = trade value / typical price (the candle file keeps the value only). FILL (5-minute) and the trend sleeve are replayed separately / not here."""
import json, sys, pathlib, collections, datetime as dt, importlib, bisect
ALL = pathlib.Path(sys.argv[1]); sys.path.insert(0, sys.argv[2])
import market_panic_engine_v159 as E
NOT = ("USDT", "USDC", "USDE", "DAI", "TUSD", "FDUSD")
rows = {}
for f in ALL.glob("KRW-*.json"):
    if f.stem[4:] in NOT: continue
    r = json.loads(f.read_text())
    rows[f.stem] = [(d, o, h, l, c, (v / ((h + l + c) / 3) if c else 0.0), v) for d, o, h, l, c, v in r if c]
def run(start, end):
    importlib.reload(E); st = E.new_state(); ev = []
    for day in range(start, end + 1):
        bars = {}; opens = {}
        for m, rr in rows.items():
            i = bisect.bisect_right(rr, (day, float("inf")))
            if i and rr[i - 1][0] == day:
                bars[m] = rr[max(0, i - E.HISTORY_DAYS):i]
                if i < len(rr) and rr[i][0] == day + 1: opens[m] = rr[i][1]
        ev += E.scan(st, day, bars, opens)
    ent = {e["id"]: e for e in ev if e["type"] == "ENTRY"}
    tr = [dict(side=ent[e["id"]]["side"], m=e["market"], d0=ent[e["id"]]["day"], d1=e["day"], pct=e["net_pct"], pnl=e["pnl"], kind=e["kind"]) for e in ev if e["type"] == "EXIT" and e["id"] in ent]
    ov = 0.0
    for p in st["open"]:
        last = rows[p["market"]][-1][4]; ov += p["qty"] * last * (1 - E.FEE) - p["cost"]
    return tr, st, ov
if __name__ == "__main__":
    s = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp() // 86400); e = int(dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc).timestamp() // 86400)
    tr, st, ov = run(s, e)
    mm = collections.defaultdict(float); by = collections.defaultdict(lambda: [0, 0, 0.0])
    for t in tr:
        mm[dt.datetime.fromtimestamp(t["d1"] * 86400, dt.timezone.utc).strftime("%Y-%m")] += t["pnl"]
        b = by[t["side"]]; b[0] += 1; b[1] += t["pct"] > 0; b[2] += t["pnl"]
    eq = 2000000; peak = eq; dd = 0
    for t in sorted(tr, key=lambda t: t["d1"]): eq += t["pnl"]; peak = max(peak, eq); dd = min(dd, eq / peak - 1)
    print(f"realised {st['realized']:,} won open {ov:,.0f} won trades {len(tr)} losing months {sum(v<0 for v in mm.values())}/{len(mm)} max fall {dd*100:.1f}%")
    for k, b in by.items(): print(f"  {k}: n {b[0]} win {b[1]/max(1,b[0])*100:.0f}% pnl {b[2]:,.0f} won")
    print("  months", {k: round(v) for k, v in sorted(mm.items())})
    print("  worst", sorted((round(t["pct"], 1), t["m"], t["side"]) for t in tr)[:5])
    h = sorted(tr, key=lambda t: t["d0"]); n = len(h) // 2; print("  halves", sum(t["pnl"] for t in h[:n]), sum(t["pnl"] for t in h[n:]))
