"""종가베팅 (AT_CLOSE CLOSE, current at_close_engine.evaluate + POLICY) account simulation.
Universe each day: top 80 by KRX trading value; market value >= 1조 (shares now x price). Decision at 15:15 (window 15:10-15:20): price = 5-minute close of 15:10 bar
('min' mode) or the KRX close ('day' mode); daily candle = today's open/high/low so far + price; entry at price + 1 tick (best ask), fee 0.015 %.
Exits (POLICY CLOSE): -2 % hard stop, break-even after +0.45 %, +1.2 % target sells all, deadline next trading day 15:19 (all sells at the bid = price - 1 tick, fee 0.015 % + tax 0.2 %).
Seed 2,000,000 won, 2 slots, per-stock limit = equity / 2 (compounding). The book checks (spread, walls) cannot be replayed and are assumed passed."""
import sqlite3, sys, json, collections, pathlib
sys.path.insert(0, sys.argv[3])
from projectgmo.prices import tick_size
Y = pathlib.Path(sys.argv[2]); STOCK = sys.argv[1]
shares = json.loads((Y / "shares.json").read_text())
day = {p.stem: [r for r in json.loads(p.read_text()) if r[1] and r[4]] for p in Y.glob("[0-9]*.json") if p.stem in shares}
FEE, TAX = 0.00015, 0.002
mins = {}
def load_min():
    a = sqlite3.connect("file:" + STOCK + "/all_venue_bars_v0440.sqlite3?mode=ro", uri=True, timeout=30)
    for c in day:
        b = collections.defaultdict(list)
        for ts, o, h, l, cl in a.execute("select ts, open, high, low, close from bars_all where code=? and frame='5m' and ts>='20260925' order by ts", (c,)):
            if "0900" <= ts[8:12] < "1530" and o: b[ts[:8]].append((ts[8:12], float(o), float(h), float(l), float(cl)))
        mins[c] = b
def run(mode, start, end):
    if mode == "min" and not mins: load_min()
    val = collections.defaultdict(list)
    for c, rows in day.items():
        for r in rows: val[r[0]].append((r[4] * (r[5] or 0), c))
    dates = sorted(d for d in val if start <= d <= end)
    idx = {c: {r[0]: i for i, r in enumerate(rows)} for c, rows in day.items()}
    cash = 2000000.0; pos = {}; trades = []
    for d in dates:
        # exits of positions bought earlier (next-day path)
        for c in list(pos):
            p = pos[c]
            if d <= p["d0"]: continue
            if mode == "min":
                bars = mins[c].get(d)
                if not bars: continue
                pts = []
                for t, o, h, l, cl in bars:
                    if t >= "1520": break
                    pts += [o, l, h, cl] if cl >= o else [o, h, l, cl]
            else:
                r = day[c][idx[c][d]] if d in idx[c] else None
                if not r: continue
                pts = [r[1], r[3], r[2], r[4]] if mode == "worst" else [r[1], r[2], r[3], r[4]]
            out = None; e = p["e"]; armed = p["armed"]
            for j, x in enumerate(pts):
                bid = x - tick_size(int(x)); first = (j == 0)
                if bid <= e * 0.98: out = (bid if first else e * 0.98 - tick_size(int(e)), "STOP"); break
                if armed and bid <= e: out = (bid if first else e - tick_size(int(e)), "BE"); break
                if bid >= e * 1.012: out = (bid if first else e * 1.012, "TARGET"); break
                if (bid / e - 1) * 100 >= 0.45: armed = True
            if not out: out = (pts[-1] - tick_size(int(pts[-1])), "DEADLINE")
            v = p["q"] * out[0] * (1 - FEE - TAX); cash += v
            trades.append(dict(c=c, d0=p["d0"], d1=d, pnl=v - p["cost"], pct=(v / p["cost"] - 1) * 100, why=out[1])); del pos[c]
        # entries at 15:15
        ranked = [c for v, c in sorted(val[d], reverse=True)[:80]]
        for c in ranked:
            if len(pos) >= 2 or c in pos: continue
            i = idx[c].get(d)
            if i is None or i < 20: continue
            o = day[c][i][1]
            if mode == "min":
                bars = [b for b in mins[c].get(d, []) if b[0] <= "1510"]
                if not bars or bars[-1][0] != "1510": continue
                hi = max(b[2] for b in bars); lo = min(b[3] for b in bars); price = bars[-1][4]; o = bars[0][1]
            else:
                hi, lo, price = day[c][i][2], day[c][i][3], day[c][i][4]
            if shares[c] * price < 1e12 or hi <= lo: continue
            closes = [r[4] for r in day[c][i-19:i]] + [price]; s20 = sum(closes) / 20
            chg = (price / day[c][i-1][4] - 1) * 100
            lower = (min(o, price) - lo) / (hi - lo); pos_ = (price - lo) / (hi - lo)
            if not (price > o and lower >= .35 and pos_ >= .65 and lo < s20 * .995 and price >= lo * 1.02 and chg < 25): continue
            equity = cash + sum(p["cost"] for p in pos.values())
            ask = price + tick_size(int(price)); budget = min(cash, equity / 2)
            q = int(budget // (ask * (1 + FEE)))
            if q < 1: continue
            cost = q * ask * (1 + FEE); cash -= cost
            pos[c] = dict(q=q, e=ask, cost=cost, d0=d, armed=False)
            if mode == "min":                       # rest of the entry day (15:15-15:20 prints)
                pass
    openv = sum(p["cost"] for p in pos.values())
    return trades, cash + openv - 2000000.0
if __name__ == "__main__":
    for mode, s, e in (("min", "20261001", "20261218"), ("worst", "20261001", "20261218"), ("best", "20261001", "20261218"), ("worst", "20250301", "20261218"), ("best", "20250301", "20261218")):
        tr, pnl = run(mode, s, e); w = sum(t["pnl"] > 0 for t in tr)
        mm = collections.defaultdict(float)
        for t in tr: mm[t["d1"][:6]] += t["pnl"]
        print(f"[{mode} {s}-{e}] trades {len(tr)} win {w} ({w/max(1,len(tr))*100:.0f}%) account result {pnl:,.0f} won losing months {sum(v<0 for v in mm.values())}/{len(mm)} exits {dict(collections.Counter(t['why'] for t in tr))} avg {sum(t['pct'] for t in tr)/max(1,len(tr)):.2f}%")
        if mode == "min": print("   12-16:", [(t["c"], t["d0"][4:], round(t["pct"], 2), t["why"]) for t in tr if t["d0"] == "20261216"], "stop losses", sorted(round(t["pct"], 1) for t in tr if t["why"] == "STOP")[:8])
