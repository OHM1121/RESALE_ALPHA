"""2026-12-11 scenario study step 3 (owner: "also while the trade is in profit: take the profit earlier when the learned scenario says the profit will shrink, and hold longer when a scenario says it will grow").
Three learned actions, each learned on the first two years and tested on the last year (same split and baseline B0 as scenario_study.py):
 A  loss / early exit before the first target (the 11 states of step 2),
 B  PROFIT PROTECTION: after the first target, at checkpoints 1,3,6,12,24 h after it: sell the rest now when the learned continuation of B0 is worse than selling now,
 C  HOLD LONGER: at the moment the first target is hit, do NOT sell the 30 % (runner: trailing stop from the peak, no partial sales) when the learned state says the runner beats the baseline sale.
Usage: scenario_study2.py <entries.json> <candle dir> <out json>"""
import json, sys, os, bisect, random, statistics, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario_study as S
FIRST, SECOND, TRAIL, HOLD, FEE, SLIP, STOP = S.FIRST, S.SECOND, S.TRAIL, S.HOLD, S.FEE, S.SLIP, S.STOP
POST = (1, 3, 6, 12, 24)                     # hours after the first target
MIN_N, MARGIN, CUT = 30, 0.003, S.CUT


def run(H, L, C, T, i0, entry, frame, kind, hold_h, lb, M, snap_after=None, runner_at=None):
    """B0 walk with: snapshots of (stage, rem, got, peak) at bar indices in snap_after (dict idx->None); optional runner mode from bar `runner_at`
    (the first-target sale is skipped, the whole position trails from the peak). Returns dict(final, exit_i, t1_i, snaps)."""
    px = entry * (1 + FEE + 0.0005); t1 = entry * (1 + FIRST[frame]); t2 = t1 * (1 + SECOND[frame]); tr = TRAIL[kind][frame]
    stage, rem, got, peak, t1_i = 0, 1.0, 0.0, 0.0, None
    runner = False
    last = min(len(C) - 1, i0 + int(hold_h * 12)); snaps = {}
    for i in range(i0, last + 1):
        h, l = H[i], L[i]
        if snap_after and i in snap_after: snaps[i] = (stage, rem, got, peak)
        if lb is not None and (T[i] + 300) % (M * 60) == 0 and C[i] < lb:
            got += rem * C[i] * (1 - SLIP - FEE); return {"final": got / px - 1, "exit_i": i, "t1_i": t1_i, "snaps": snaps}
        if runner:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); return {"final": got / px - 1, "exit_i": i, "t1_i": t1_i, "snaps": snaps}
            continue
        if stage == 0:
            if l <= entry * (1 - STOP): got += rem * entry * (1 - STOP) * (1 - SLIP - FEE); return {"final": got / px - 1, "exit_i": i, "t1_i": t1_i, "snaps": snaps}
            if h >= t1:
                t1_i = i
                if runner_at is not None and i == runner_at: runner = True; peak = h; continue
                got += .30 * t1 * (1 - FEE); rem -= .30; stage = 1; peak = max(peak, h)
        if stage == 1:
            peak = max(peak, h)
            if l <= t1 * .99: got += rem * t1 * .99 * (1 - SLIP - FEE); rem = 0; return {"final": got / px - 1, "exit_i": i, "t1_i": t1_i, "snaps": snaps}
            if h >= t2: got += .35 * t2 * (1 - FEE); rem -= .35; stage = 2; peak = h
        elif stage == 2:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); return {"final": got / px - 1, "exit_i": i, "t1_i": t1_i, "snaps": snaps}
    got += rem * C[last] * (1 - SLIP - FEE)
    return {"final": got / px - 1, "exit_i": last, "t1_i": t1_i, "snaps": snaps}


def b_state(stage, entry, c, peak, rem):
    ret = (c / entry - 1) * 100; ret_bin = sum(ret > e for e in (2, 3, 4, 6, 9))
    retr = (peak / c - 1) * 100 if peak else 0; retr_bin = sum(retr > e for e in (0.5, 1.5, 3))
    return (stage, ret_bin, retr_bin)


def c_state(i0, a, H, L, C, entry):
    hrs = (a - i0) / 12; hb = sum(hrs > e for e in (1, 3, 12))
    dd = (min(L[i0:a + 1]) / entry - 1) * 100; db = sum(dd > e for e in (-5, -3, -1.5))
    mom = (C[a] / C[max(i0, a - 12)] - 1) * 100; mb = sum(mom > e for e in (0.3, 1.0, 2.0))
    return (hb, db, mb)


def main():
    entries = json.load(open(sys.argv[1])); src = sys.argv[2]; data = {}; rows = []
    for e in entries:
        m = e["market"]
        if m not in data: data[m] = S.load(os.path.join(src, "5m", m + ".csv"))
        T, H, L, C = data[m]; i0 = bisect.bisect_left(T, e["entry_epoch"])
        if i0 >= len(T) - 12: continue
        kind, frame, entry = e["strategy"], e["frame"], e["entry"]; hold = HOLD[kind][frame]
        if i0 + int(hold * 12) >= len(T): continue
        M = {"30m": 30, "60m": 60, "day": 1440}[frame]; nb = {"MA": 50}.get(kind) or {"30m": 200, "60m": 90, "day": 90}[frame]; w = nb * M // 5
        lb = None
        if i0 >= w:
            cand = min(L[i0 - w:i0]); lb = cand if cand <= entry else None
        probe = run(H, L, C, T, i0, entry, frame, kind, hold, lb, M)
        a = probe["t1_i"]
        snap_idx = {a + h * 12: None for h in POST} if a is not None else None
        base = run(H, L, C, T, i0, entry, frame, kind, hold, lb, M, snap_after=snap_idx)
        row = {"m": m, "kind": kind, "frame": frame, "t": e["entry_epoch"], "base": base["final"], "exit_i": base["exit_i"], "A": {}, "B": {}, "C": None}
        # A: stage-0 checkpoints (as step 2)
        for k in S.CHECK:
            j = i0 + k * 12
            if j >= base["exit_i"] or j >= len(T): continue
            if max(H[i0:j + 1]) >= entry * (1 + FIRST[frame]): continue
            r = C[j] / entry - 1; dd = min(L[i0:j + 1]) / entry - 1
            row["A"][k] = (S.bucket(r, dd), r - FEE - SLIP - 0.0005 - FEE, base["final"])
        if a is not None:
            px = entry * (1 + FEE + 0.0005)
            for h in POST:
                j = a + h * 12
                if j in base["snaps"] and j < base["exit_i"]:
                    st, rem, got, peak = base["snaps"][j]
                    if rem <= 0: continue
                    now_final = (got + rem * C[j] * (1 - SLIP - FEE)) / px - 1
                    row["B"][h] = (b_state(st, entry, C[j], peak, rem), now_final, base["final"])
            hold_run = run(H, L, C, T, i0, entry, frame, kind, hold, lb, M, runner_at=a)
            row["C"] = (c_state(i0, a, H, L, C, entry), hold_run["final"], base["final"])
        rows.append(row)
    train = [r for r in rows if r["t"] < CUT]; test = [r for r in rows if r["t"] >= CUT]
    print("entries", len(rows), "train", len(train), "test", len(test), flush=True)
    # learn A (as step 2), B, C
    tabA, tabB, tabC = {}, {}, {}
    for r in train:
        for k, (b, now, fin) in r["A"].items(): tabA.setdefault((k, b), []).append(fin - now)
        for h, (b, now, fin) in r["B"].items(): tabB.setdefault((h, b), []).append(fin - now)
        if r["C"]: tabC.setdefault(r["C"][0], []).append(r["C"][1] - r["C"][2])
    exitA = {k for k, v in tabA.items() if len(v) >= MIN_N and statistics.mean(v) < -S.MARGIN}
    exitB = {k for k, v in tabB.items() if len(v) >= MIN_N and statistics.mean(v) < -MARGIN}
    holdC = {k for k, v in tabC.items() if len(v) >= MIN_N and statistics.mean(v) > MARGIN}
    print("rules A", len(exitA), "B", len(exitB), "C", len(holdC), flush=True)

    def value(r, use):
        """(result, which action) for one entry with the actions in `use` (precedence A > C > B)."""
        if "A" in use:
            for k in S.CHECK:
                if k in r["A"] and (k, r["A"][k][0]) in exitA: return r["A"][k][1], "A"
        if "C" in use and r["C"] and r["C"][0] in holdC: return r["C"][1], "C"
        if "B" in use:
            for h in POST:
                if h in r["B"] and (h, r["B"][h][0]) in exitB: return r["B"][h][1], "B"
        return r["base"], None

    out = {"rules": {"A_exit_states": len(exitA), "B_profit_protect_states": len(exitB), "C_hold_states": len(holdC)}}
    for name, rs in (("train", train), ("test", test)):
        for use in ("A", "B", "C", "ABC"):
            vals = [value(r, use) for r in rs]; d = [v - r["base"] for (v, w), r in zip(vals, rs)]
            ch = [x for x, (v, w) in zip(d, vals) if w]
            out["%s_%s" % (name, use)] = {"n": len(rs), "changed": len(ch), "base_mean_pct": round(100 * statistics.mean(r["base"] for r in rs), 3), "policy_mean_pct": round(100 * statistics.mean(v for v, w in vals), 3),
                                          "gain_won_per_200k": round(200000 * sum(x for x in ch if x > 0)), "loss_won_per_200k": round(-200000 * sum(x for x in ch if x < 0)), "net_won_per_200k": round(200000 * sum(ch))}
    # robustness for the test set (all actions)
    for use in ("A", "B", "C", "ABC"):
        tt = sorted(test, key=lambda r: r["t"]); pairs = []
        for r in tt:
            v, w = value(r, use); pairs.append((r["t"], v - r["base"], w is not None))
        half = len(pairs) // 2; ch = sorted((d for _, d, c in pairs if c), reverse=True)
        days = {}
        for t0, d, c in pairs:
            days.setdefault(int(t0 // 86400), 0.0); days[int(t0 // 86400)] += d if c else 0.0
        keys = list(days); random.seed(1); boots = sorted(200000 * sum(days[random.choice(keys)] for _ in keys) for _ in range(1500))
        out["test_%s_robust" % use] = {"halves": [round(200000 * sum(d for _, d, c in pairs[:half] if c)), round(200000 * sum(d for _, d, c in pairs[half:] if c))],
                                       "without_best1": round(200000 * (sum(ch) - (ch[0] if ch else 0))), "without_best2": round(200000 * (sum(ch) - sum(ch[:2]))),
                                       "bootstrap95": [round(boots[37]), round(boots[1462])], "days_with_change": sum(1 for v in days.values() if abs(v) > 0)}
    out["B_states"] = {"%d|%s" % (k[0], k[1]): [round(statistics.mean(tabB[k]) * 100, 2), len(tabB[k])] for k in sorted(exitB)}
    out["C_states"] = {str(k): [round(statistics.mean(tabC[k]) * 100, 2), len(tabC[k])] for k in sorted(holdC)}
    out["C_all_states"] = {str(k): [round(statistics.mean(v) * 100, 2), len(v)] for k, v in sorted(tabC.items()) if len(v) >= MIN_N}
    out["base_by_group_test"] = {}
    for r in test:
        g = out["base_by_group_test"].setdefault("%s_%s" % (r["kind"], r["frame"]), [0, 0.0]); g[0] += 1; g[1] += r["base"]
    out["base_by_group_test"] = {k: [v[0], round(100 * v[1] / v[0], 3)] for k, v in out["base_by_group_test"].items()}
    json.dump(out, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in out if k.startswith("test_") or k == "rules"}, ensure_ascii=False)[:3000])


if __name__ == "__main__": main()
