"""코인 MA (current program rule, frames now running: 30m with the 1.5.8 BTC bear gate, day without gate) account replay, 2025-01-01 .. 2026-12-18.
Entry REVERSAL_UP (ma_v067_policy, coin: MA120 slope not required): at a bar close the four short means 5/10/20/60 all rise and are all below MA120, and the previous bar did not.
Gate 30m (ma_bear_gate_v158): BTC last daily close <= 50-day mean x (1-10.255 %), BTC 24 h return >= 0, coin 24 h mean range >= 0.814 %, lookback-low stop <= 15 % below.
Exits (ma_v067_policy.up_exit): -15 %, hold 80 h (30m) / 360 h (day), close below the 50-bar lookback low, first target 3 % / 4 % sells 30 %, after it entry +3 % (gated) / +1 %,
second target first x 1.02 / 1.03 sells 35 %, after it the first target floor and a 3 % / 4 % trail; gated: no first sale in 24 h -> sell all.
Universe: each UTC day the top 50 by the previous day's trade value; 30m only for the 60 coins with 30-minute files. Seed 2,000,000 won, slots 10 (30m) / 4 (day),
size = (seed + realised) / slots, fee 0.05 %/side, slippage 0.1 % on market fills (entry, stops, floors), targets at the target price. Inside a bar the low is checked before the high."""
import json, sys, pathlib, collections, datetime as dt, bisect
import numpy as np
B = pathlib.Path(sys.argv[1])
FEE, SLIP = 0.0005, 0.001
day = {f.stem: json.loads(f.read_text()) for f in (B / "dayall").glob("KRW-*.json")}
NOT = ("USDT", "USDC", "USDE", "DAI", "TUSD", "FDUSD")
top = {}
for m, rows in day.items():
    if m[4:] in NOT or m == "KRW-BTC": continue
    for r in rows: top.setdefault(r[0], []).append((r[5], m))
top = {d: {m for v, m in sorted(l, reverse=True)[:50]} for d, l in top.items()}
btcd = day["KRW-BTC"]; bd = [r[0] for r in btcd]; bc = np.array([r[4] for r in btcd])
def btc_regime_ok(ts):
    dnum = int(ts // 86400); i = bisect.bisect_left(bd, dnum) - 1          # last COMPLETED day
    if i < 50: return False
    return bc[i] <= bc[i - 49:i + 1].mean() * (1 - 0.10255)
def sma(c, k): s = np.cumsum(np.insert(c, 0, 0.0)); out = np.full(len(c), np.nan); out[k - 1:] = (s[k:] - s[:-k]) / k; return out
def events(c):
    m = {k: sma(c, k) for k in (5, 10, 20, 60, 120)}
    q = np.zeros(len(c), bool)
    for i in range(121, len(c)):
        q[i] = all(m[k][i] > m[k][i - 1] and m[k][i] < m[120][i] for k in (5, 10, 20, 60))
    return [i for i in range(122, len(c)) if q[i] and not q[i - 1]]
def build(frame):
    cand = []
    if frame == "30m":
        btc = json.loads((B / "data30" / "KRW-BTC.json").read_text()); bts = [r[0] for r in btc]; bcl = [r[4] for r in btc]
        files = [f for f in (B / "data30").glob("KRW-*.json") if f.stem != "KRW-BTC"]
    else:
        files = [B / "dayall" / f"KRW-{m[4:]}.json" for m in day if m != "KRW-BTC" and m[4:] not in NOT]
    data = {}
    for f in files:
        rows = json.loads(f.read_text())
        if len(rows) < 200: continue
        t = np.array([r[0] if frame == "30m" else r[0] * 86400 for r in rows], float)
        o, h, l, c = (np.array([r[k] for r in rows], float) for k in (1, 2, 3, 4))
        data[f.stem] = (t, o, h, l, c)
        for i in events(c):
            ts = t[i]
            if ts < START or ts > END: continue
            if f.stem not in top.get(int(ts // 86400) - (0 if frame == "30m" else 0) - 1, set()) and f.stem not in top.get(int(ts // 86400) - 1, set()): continue
            lb = float(l[i - 50:i].min()); e = c[i]
            if frame == "30m":
                j = bisect.bisect_right(bts, ts) - 1; j24 = bisect.bisect_right(bts, ts - 86400) - 1
                if j < 0 or j24 < 0 or bcl[j] < bcl[j24] or not btc_regime_ok(ts + 1800): continue
                rng = np.mean((h[i - 47:i + 1] - l[i - 47:i + 1]) / c[i - 47:i + 1]) * 2 * 0.5   # 48 x 30m ~ 24 hourly ranges (half-hour ranges understate; scaled below)
                hr = [(max(h[k], h[k + 1]) - min(l[k], l[k + 1])) / c[k + 1] for k in range(i - 47, i, 2)]
                if np.mean(hr) < 0.00814: continue
                if not (lb >= e or (e - lb) / e <= 0.15): continue
            cand.append((ts, f.stem, i, lb))
    cand.sort()
    return cand, data
P = {"30m": dict(t1=.03, x2=.02, trail=.03, hold=160, after1=.03, slots=10, gate=True),
     "day": dict(t1=.04, x2=.03, trail=.04, hold=15, after1=.01, slots=4, gate=False)}
def run(frame):
    cand, data = build(frame); pr = P[frame]
    cash = 2000000.0; real = 0.0; pos = []; tr = []
    def close_pos(p, px, ts, why):
        nonlocal cash, real
        v = p["q"] * px * (1 - FEE); p["proc"] += v; cash += v; p["q"] = 0
        pnl = p["proc"] - p["cost"]; real += pnl; tr.append(dict(m=p["m"], ts0=p["ts0"], ts1=ts, pnl=pnl, pct=(p["proc"] / p["cost"] - 1) * 100, why=why))
    def step_until(ts_lim):
        for p in list(pos):
            t, o, h, l, c = data[p["m"]]
            while p["k"] < len(c) and t[p["k"]] < ts_lim and p["q"] > 0:
                k = p["k"]; e = p["e"]; t1 = e * (1 + pr["t1"]); t2 = t1 * (1 + pr["x2"])
                if k - p["i"] > pr["hold"]: close_pos(p, o[k] * (1 - SLIP), t[k], "HOLD"); break
                if l[k] <= .85 * e: close_pos(p, min(o[k], .85 * e) * (1 - SLIP), t[k], "STOP15"); break
                if p["st"] == 1 and l[k] <= e * (1 + pr["after1"]): close_pos(p, min(o[k], e * (1 + pr["after1"])) * (1 - SLIP), t[k], "AFTER1"); break
                if p["st"] == 2:
                    lev = max(t1, p["pk"] * (1 - pr["trail"]))
                    if l[k] <= lev: close_pos(p, min(o[k], lev) * (1 - SLIP), t[k], "TRAIL"); break
                    p["pk"] = max(p["pk"], h[k])
                if p["st"] == 0 and h[k] >= t1:
                    q = p["q0"] * .30; v = q * t1 * (1 - FEE); p["q"] -= q; p["proc"] += v; cash_add(v); p["st"] = 1
                    if c[k] <= e * (1 + pr["after1"]) and h[k] < t2: close_pos(p, c[k] * (1 - SLIP), t[k], "AFTER1"); break
                if p["st"] == 1 and h[k] >= t2:
                    q = p["q0"] * .35; v = q * t2 * (1 - FEE); p["q"] -= q; p["proc"] += v; cash_add(v); p["st"] = 2; p["pk"] = h[k]
                if c[k] < p["lb"]: close_pos(p, c[k] * (1 - SLIP), t[k], "LB_CLOSE"); break
                if pr["gate"] and p["st"] == 0 and t[k] + 1800 - p["ts0"] >= 86400: close_pos(p, c[k] * (1 - SLIP), t[k], "NO_T1_24H"); break
                p["k"] += 1
            if p["q"] <= 0: pos.remove(p)
    def cash_add(v):
        nonlocal cash
        cash += v
    for ts, m, i, lb in cand:
        step_until(ts + 1)
        if len(pos) >= pr["slots"] or any(p["m"] == m for p in pos): continue
        e = data[m][4][i] * (1 + SLIP); size = min(cash, (2000000.0 + real) / pr["slots"])
        if size < 5000: continue
        cash -= size
        pos.append(dict(m=m, i=i, k=i + 1, e=e, q=size * (1 - FEE) / e, q0=size * (1 - FEE) / e, cost=size, proc=0.0, st=0, pk=0.0, lb=lb, ts0=ts))
    step_until(1e12)
    openv = sum(p["proc"] + p["q"] * data[p["m"]][4][-1] - p["cost"] for p in pos)
    return tr, real, openv, len(cand)
START = dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp(); END = dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc).timestamp()
if __name__ == "__main__":
    for fr in ("30m", "day"):
        tr, real, ov, nc = run(fr)
        mm = collections.defaultdict(float)
        for t in tr: mm[dt.datetime.fromtimestamp(t["ts1"], dt.timezone.utc).strftime("%Y-%m")] += t["pnl"]
        w = sum(t["pnl"] > 0 for t in tr)
        print(f"[{fr}] signals {nc} trades {len(tr)} win {w/max(1,len(tr))*100:.0f}% realised {real:,.0f} won open {ov:,.0f} won losing months {sum(v<0 for v in mm.values())}/{len(mm)} exits {dict(collections.Counter(t['why'] for t in tr))}")
        print("   years", {y: round(sum(v for k, v in mm.items() if k.startswith(y))) for y in ("2025", "2026")}, "Dec 2026", round(mm.get("2026-12", 0)))
