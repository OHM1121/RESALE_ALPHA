"""2026-12-12 (owner: coin MarketTrend wins ~60 % but one loss is too big). Re-simulates the coin MarketTrend replay entries (entries_all.json, strategy MT, 3 years, top-30 coins, 5-minute candles) with the app-like baseline exit
(B0 of scenario_study.py: 30 % at the first target, 35 % at the second, trailing stop; hard stop; NL1120 lookback-low-close stop; hold limit) and variants: hard stop S, time stop (no first target within H hours -> sell at the next close),
break-even stop (after +B the stop moves to the entry). Train = entries before 2025-12-11, test = from 2025-12-11. 200,000원 per entry. Usage: mt_stops.py <entries.json> <candle dir> <out json>"""
import json, sys, os, bisect, itertools, statistics, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario_study as ss

FIRST, SECOND, TRAIL, HOLD, FEE, SLIP, CUT = ss.FIRST, ss.SECOND, ss.TRAIL, ss.HOLD, ss.FEE, ss.SLIP, ss.CUT


def sim2(H, L, C, T, i0, entry, frame, kind, hold_h, lb, M, S, tstop, be):
    px = entry * (1 + FEE + 0.0005); t1 = entry * (1 + FIRST[frame]); t2 = t1 * (1 + SECOND[frame]); tr = TRAIL[kind][frame]
    stage, rem, got, peak = 0, 1.0, 0.0, 0.0; stop_lvl = entry * (1 - S); armed = False
    last = min(len(C) - 1, i0 + int(hold_h * 12))
    for i in range(i0, last + 1):
        h, l = H[i], L[i]
        if lb is not None and (T[i] + 300) % (M * 60) == 0 and C[i] < lb:
            got += rem * C[i] * (1 - SLIP - FEE); return got / px - 1
        if stage == 0:
            if l <= stop_lvl: got += rem * stop_lvl * (1 - SLIP - FEE); rem = 0; return got / px - 1
            if be is not None and not armed and h >= entry * (1 + be): armed = True; stop_lvl = max(stop_lvl, entry * 1.0)
            if h >= t1: got += .30 * t1 * (1 - FEE); rem -= .30; stage = 1
            elif tstop is not None and (T[i] + 300) % (M * 60) == 0 and (i - i0) >= tstop * 12: got += rem * C[i] * (1 - SLIP - FEE); return got / px - 1
        if stage == 1:
            if l <= t1 * .99: got += rem * t1 * .99 * (1 - SLIP - FEE); rem = 0; return got / px - 1
            if h >= t2: got += .35 * t2 * (1 - FEE); rem -= .35; stage = 2; peak = h
        elif stage == 2:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); rem = 0; return got / px - 1
    got += rem * C[last] * (1 - SLIP - FEE); return got / px - 1


LASTI = [0]


def sim3(H, L, C, T, i0, entry, frame, kind, hold_h, lb, M, S, tstop, after1, frac1, mult):
    px = entry * (1 + FEE + 0.0005); t1 = entry * (1 + FIRST[frame]); t2 = t1 * (1 + SECOND[frame]); tr = TRAIL[kind][frame] * mult
    stage, rem, got, peak = 0, 1.0, 0.0, 0.0
    last = min(len(C) - 1, i0 + int(hold_h * 12))
    for i in range(i0, last + 1):
        h, l = H[i], L[i]
        if lb is not None and (T[i] + 300) % (M * 60) == 0 and C[i] < lb:
            got += rem * C[i] * (1 - SLIP - FEE); LASTI[0] = i; return got / px - 1
        if stage == 0:
            if l <= entry * (1 - S): got += rem * entry * (1 - S) * (1 - SLIP - FEE); rem = 0; LASTI[0] = i; return got / px - 1
            if h >= t1:
                got += frac1 * t1 * (1 - FEE); rem -= frac1; stage = 1; peak = h
                if rem <= 1e-9: LASTI[0] = i; return got / px - 1
            elif tstop is not None and (T[i] + 300) % (M * 60) == 0 and (i - i0) >= tstop * 12: got += rem * C[i] * (1 - SLIP - FEE); LASTI[0] = i; return got / px - 1
        elif stage == 1:
            if after1 == "plus1": sl = entry * 1.01
            elif after1 == "first99": sl = t1 * .99
            elif after1 == "trail": peak = max(peak, h); sl = max(entry * 1.01, peak * (1 - tr))
            else: sl = entry * 1.03
            if l <= sl: got += rem * sl * (1 - SLIP - FEE); rem = 0; LASTI[0] = i; return got / px - 1
            if h >= t2: got += .35 * t2 * (1 - FEE); rem -= .35; stage = 2; peak = h
        elif stage == 2:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); rem = 0; LASTI[0] = i; return got / px - 1
    got += rem * C[last] * (1 - SLIP - FEE); LASTI[0] = last; return got / px - 1


GRID = [(S, ts, a1, f1, mu) for S in (.15, .10) for ts in (None, 24) for a1 in ("plus1", "first99", "trail", "plus3") for f1 in (.30, .15, .50) for mu in (1.0, 1.5, 2.5)]


def work(args):
    src, ents = args; data = {}; out = []
    for e in ents:
        m = e["market"]
        if m not in data: data[m] = ss.load(os.path.join(src, "5m", m + ".csv"))
        t, H, L, C = data[m]; i0 = bisect.bisect_left(t, e["entry_epoch"])
        if i0 >= len(t) - 12: continue
        kind, frame, entry = e["strategy"], e["frame"], e["entry"]; hold = HOLD[kind][frame]
        if i0 + int(hold * 12) >= len(t): continue
        M = {"30m": 30, "60m": 60, "day": 1440}[frame]; nb = {"30m": 200, "60m": 90, "day": 90}[frame]; w = nb * M // 5; lb = None
        if i0 >= w:
            cand = min(L[i0 - w:i0]); lb = cand if cand <= entry else None
        out.append((e["entry_epoch"], frame, [sim3(H, L, C, t, i0, entry, frame, kind, hold, lb, M, *g) for g in GRID]))
    return out


def stats(rs):
    if not rs: return None
    w = [r for r in rs if r > 0]; l = [r for r in rs if r <= 0]
    return {"n": len(rs), "win": round(100 * len(w) / len(rs), 1), "mean": round(100 * sum(rs) / len(rs), 2), "avg_loss": round(100 * (sum(l) / len(l) if l else 0), 2), "worst": round(100 * min(rs), 1), "net_won": round(200000 * sum(rs)), "avg_win": round(100 * (sum(w) / len(w) if w else 0), 2)}


def main():
    ents = [e for e in json.load(open(sys.argv[1])) if e["strategy"] == "MT"]; src = sys.argv[2]
    chunks = [ents[i::8] for i in range(8)]
    with mp.Pool(8) as p: parts = p.map(work, [(src, c) for c in chunks])
    rows = [r for part in parts for r in part]; res = []
    for gi, g in enumerate(GRID):
        tr = [r[2][gi] for r in rows if r[0] < CUT]; te = [r[2][gi] for r in rows if r[0] >= CUT]
        res.append({"S": g[0], "tstop": g[1], "after1": g[2], "frac1": g[3], "mult": g[4], "train": stats(tr), "test": stats(te), "all": stats([r[2][gi] for r in rows])})
    json.dump(res, open(sys.argv[3], "w"), ensure_ascii=False)
    base = [x for x in res if x["S"] == .15 and x["tstop"] is None and x["after1"] == "plus1" and x["frac1"] == .30 and x["mult"] == 1.0][0]; print("BASE", base)
    ok = sorted([x for x in res if x["train"]["net_won"] > base["train"]["net_won"]], key=lambda x: -x["train"]["net_won"])[:8]
    for x in ok: print(x["S"], x["tstop"], x["after1"], x["frac1"], x["mult"], "train", x["train"], "test", x["test"])


if __name__ == "__main__": main()
