"""2026-12-11 scenario study step 5 (owner: "run the last year, act ONLY on the scenario rules as if the future were unknown, give the 1-year profit").
Causal replay of one year of entries (coin MA + MarketTrend, the app's own entry rules, no split into halves):
 * the scenario tables (A early-exit states, C hold-longer states) come ONLY from entries before the year starts (5-minute data, 2023-12 .. 2025-12-10): the year being judged never takes part in learning;
 * inside the year every decision uses only prices up to that moment (checkpoint state at 2 / 6 / 12 / 24 / 48 h, first-target moment state); the path after the decision is read only to execute it;
 * exits are simulated on the resolution of <res> (5m or 1m candles; 1m is the owner's request). Money: every entry 200,000 won (no slot limit, owner choice), fee 0.05 % per side, 0.1 % slippage on market-type exits.
Baseline B0 and its simplifications as in scenario_study.py. Usage: scenario_year.py <entries.json> <5m dir> <1m dir or 5m dir> <res 1|5> <out json>"""
import json, sys, os, bisect, statistics, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario_study as S
FIRST, SECOND, TRAIL, HOLD, FEE, SLIP, STOP, CUT = S.FIRST, S.SECOND, S.TRAIL, S.HOLD, S.FEE, S.SLIP, S.STOP, S.CUT
POST_MARGIN = 0.003; BAR = 1000
UNIT = 200000


def load(path):
    t, h, l, c = [], [], [], []
    for r in __import__("csv").reader(open(path)):
        t.append(int(float(r[0]))); h.append(float(r[2])); l.append(float(r[3])); c.append(float(r[4]))
    z = sorted(zip(t, h, l, c)); return [x[0] for x in z], [x[1] for x in z], [x[2] for x in z], [x[3] for x in z]


def run(T, H, L, C, i0, entry, frame, kind, hold_h, lb, M, bph, bsec, runner_at=None):
    px = entry * (1 + FEE + 0.0005); t1 = entry * (1 + FIRST[frame]); t2 = t1 * (1 + SECOND[frame]); tr = TRAIL[kind][frame]
    stage, rem, got, peak, t1_i, runner = 0, 1.0, 0.0, 0.0, None, False
    last = min(len(C) - 1, i0 + int(hold_h * bph))
    for i in range(i0, last + 1):
        h, l = H[i], L[i]
        if lb is not None and (T[i] + bsec) % (M * 60) == 0 and C[i] < lb:
            got += rem * C[i] * (1 - SLIP - FEE); return got / px - 1, i, t1_i
        if runner:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); return got / px - 1, i, t1_i
            continue
        if stage == 0:
            if l <= entry * (1 - STOP): got += rem * entry * (1 - STOP) * (1 - SLIP - FEE); return got / px - 1, i, t1_i
            if h >= t1:
                t1_i = i
                if runner_at is not None and i == runner_at: runner = True; peak = h; continue
                got += .30 * t1 * (1 - FEE); rem -= .30; stage = 1; peak = max(peak, h)
        if stage == 1:
            peak = max(peak, h)
            if l <= t1 * .99: got += rem * t1 * .99 * (1 - SLIP - FEE); return got / px - 1, i, t1_i
            if h >= t2: got += .35 * t2 * (1 - FEE); rem -= .35; stage = 2; peak = h
        elif stage == 2:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); return got / px - 1, i, t1_i
    got += rem * C[last] * (1 - SLIP - FEE)
    return got / px - 1, last, t1_i


def c_state(i0, a, H, L, C, entry, bph):
    hrs = (a - i0) / bph; hb = sum(hrs > e for e in (1, 3, 12))
    dd = (min(L[i0:a + 1]) / entry - 1) * 100; db = sum(dd > e for e in (-5, -3, -1.5))
    mom = (C[a] / C[max(i0, a - bph)] - 1) * 100; mb = sum(mom > e for e in (0.3, 1.0, 2.0))
    return (hb, db, mb)


def build(e, data, bph, bsec):
    T, H, L, C = data
    i0 = bisect.bisect_left(T, e["entry_epoch"])
    if i0 >= len(T) - bph: return None
    kind, frame, entry = e["strategy"], e["frame"], e["entry"]; hold = HOLD[kind][frame]
    if i0 + int(hold * bph) >= len(T): return None
    M = {"30m": 30, "60m": 60, "day": 1440}[frame]; nb = {"MA": 50}.get(kind) or {"30m": 200, "60m": 90, "day": 90}[frame]; w = nb * M * 60 // bsec
    lb = None
    if i0 >= w:
        cand = min(L[i0 - w:i0]); lb = cand if cand <= entry else None
    base, exit_i, a = run(T, H, L, C, i0, entry, frame, kind, hold, lb, M, bph, bsec)
    row = {"t": e["entry_epoch"], "kind": kind, "frame": frame, "m": e["market"], "base": base, "A": {}, "C": None}
    for k in S.CHECK:
        j = i0 + k * bph
        if j >= exit_i or j >= len(T): continue
        if max(H[i0:j + 1]) >= entry * (1 + FIRST[frame]): continue
        r = C[j] / entry - 1; dd = min(L[i0:j + 1]) / entry - 1
        row["A"][k] = (S.bucket(r, dd), r - FEE - SLIP - 0.0005 - FEE)          # state known at j and the value of selling right now
    if a is not None:
        hr, _, _ = run(T, H, L, C, i0, entry, frame, kind, hold, lb, M, bph, bsec, runner_at=a)
        row["C"] = (c_state(i0, a, H, L, C, entry, bph), hr)
    return row


def main():
    entries = json.load(open(sys.argv[1])); d5 = sys.argv[2]; dres = sys.argv[3]; res = int(sys.argv[4])
    bph, bsec = (12, 300) if res == 5 else (60, 60)
    cache5, cacheR = {}, {}
    def get(cache, d, m, unit):
        if m not in cache: cache[m] = load(os.path.join(d, "%dm" % unit, m + ".csv"))
        return cache[m]
    train = []; test = []
    for e in entries:
        if e["entry_epoch"] < CUT:
            r = build(e, get(cache5, d5, e["market"], 5), 12, 300)
            if r:
                # learning labels use the baseline continuation of the same row
                train.append(r)
        else:
            p = os.path.join(dres, "%dm" % res, e["market"] + ".csv")
            if not os.path.exists(p): continue
            r = build(e, get(cacheR, dres, e["market"], res), bph, bsec)
            if r: test.append(r)
    print("train", len(train), "test", len(test), flush=True)
    tabA, tabC = {}, {}
    for r in train:
        for k, (b, now) in r["A"].items(): tabA.setdefault((k, b), []).append(r["base"] - now)
        if r["C"]: tabC.setdefault(r["C"][0], []).append(r["C"][1] - r["base"])
    exitA = {k for k, v in tabA.items() if len(v) >= 30 and statistics.mean(v) < -S.MARGIN}
    holdC = {k for k, v in tabC.items() if len(v) >= 30 and statistics.mean(v) > POST_MARGIN}
    out = {"resolution_min": res, "train_n": len(train), "test_n": len(test), "A_states": len(exitA), "C_states": len(holdC)}
    tot_b = tot_p = 0.0; nA = nC = 0; by = {}; month = {}
    for r in test:
        v = r["base"]; act = None
        for k in S.CHECK:
            if k in r["A"] and (k, r["A"][k][0]) in exitA: v = r["A"][k][1]; act = "A"; break
        if act is None and r["C"] and r["C"][0] in holdC: v = r["C"][1]; act = "C"
        tot_b += r["base"]; tot_p += v; nA += act == "A"; nC += act == "C"
        g = by.setdefault("%s_%s" % (r["kind"], r["frame"]), [0, 0.0, 0.0]); g[0] += 1; g[1] += r["base"]; g[2] += v
        mo = dt.datetime.fromtimestamp(r["t"], dt.timezone.utc).strftime("%Y-%m"); mm = month.setdefault(mo, [0, 0.0, 0.0]); mm[0] += 1; mm[1] += r["base"]; mm[2] += v
    out.update({"entries": len(test), "A_exits": nA, "C_holds": nC, "baseline_total_won": round(UNIT * tot_b), "scenario_total_won": round(UNIT * tot_p), "difference_won": round(UNIT * (tot_p - tot_b)),
                "baseline_mean_pct": round(100 * tot_b / len(test), 3), "scenario_mean_pct": round(100 * tot_p / len(test), 3),
                "by_group": {k: {"n": v[0], "baseline_won": round(UNIT * v[1]), "scenario_won": round(UNIT * v[2])} for k, v in sorted(by.items())},
                "by_month": {k: {"n": v[0], "baseline_won": round(UNIT * v[1]), "scenario_won": round(UNIT * v[2])} for k, v in sorted(month.items())}})
    json.dump(out, open(sys.argv[5], "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in out if k not in ("by_month",)}, ensure_ascii=False))


if __name__ == "__main__": main()
