"""2026-12-11 scenario study step 4 (owner: "show the countermeasure per scenario"). Reuses scenario_study2 (same entries, baseline B0, split: learn on the first 2 years, report the last year).
Output: (1) per scenario type: share, baseline result, what actions A (early exit) / C (hold longer) changed and earned; (2) RECOGNITION: probability of each scenario at checkpoints 2/6/12/24/48 h given the state (return so far x deepest drawdown so far), learned on train, accuracy on test;
(3) the countermeasure text per scenario is written by hand from these tables in SCENARIO_STUDY_20261211.md. Usage: scenario_playbook.py <entries.json> <candle dir> <out json>"""
import json, sys, os, bisect, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario_study as S
import scenario_study2 as S2
FIRST, HOLD, CUT = S.FIRST, S.HOLD, S.CUT
LABELS = ["S1", "S2", "S3", "S4", "S5R", "S5N"]


def label(H, L, C, i0, entry):
    j = min(i0 + 864, len(C) - 1); mx = max(H[i0:j + 1]) / entry - 1; mn = min(L[i0:j + 1]) / entry - 1; end = C[j] / entry - 1
    if mn <= -.08:
        seg = L[i0:j + 1]; k = seg.index(min(seg)); return "S5R" if max(H[i0 + k:j + 1]) >= entry else "S5N"
    if mx >= .03 and mn > -.015: return "S1"
    if mx >= .03: return "S2"
    if end <= -.03: return "S4"
    return "S3"


def main():
    entries = json.load(open(sys.argv[1])); src = sys.argv[2]; data = {}; rows = []
    for e in entries:
        m = e["market"]
        if m not in data: data[m] = S.load(os.path.join(src, "5m", m + ".csv"))
        T, H, L, C = data[m]; i0 = bisect.bisect_left(T, e["entry_epoch"])
        if i0 >= len(T) - 12: continue
        kind, frame, entry = e["strategy"], e["frame"], e["entry"]; hold = HOLD[kind][frame]
        if i0 + int(hold * 12) >= len(T) or i0 + 864 >= len(T): continue
        M = {"30m": 30, "60m": 60, "day": 1440}[frame]; nb = {"MA": 50}.get(kind) or {"30m": 200, "60m": 90, "day": 90}[frame]; w = nb * M // 5
        lb = None
        if i0 >= w:
            cand = min(L[i0 - w:i0]); lb = cand if cand <= entry else None
        probe = S2.run(H, L, C, T, i0, entry, frame, kind, hold, lb, M); a = probe["t1_i"]
        base = S2.run(H, L, C, T, i0, entry, frame, kind, hold, lb, M)
        row = {"t": e["entry_epoch"], "kind": kind, "frame": frame, "lab": label(H, L, C, i0, entry), "base": base["final"], "exit_i": base["exit_i"], "A": {}, "R": {}, "C": None}
        for k in S.CHECK:
            j = i0 + k * 12
            if j >= len(T): continue
            r = C[j] / entry - 1; dd = min(L[i0:j + 1]) / entry - 1
            row["R"][k] = S.bucket(r, dd)                                  # recognition state (every entry, whatever its stage)
            if j < base["exit_i"] and max(H[i0:j + 1]) < entry * (1 + FIRST[frame]):
                row["A"][k] = (S.bucket(r, dd), r - S.FEE - S.SLIP - 0.0005 - S.FEE, base["final"])
        if a is not None:
            hr = S2.run(H, L, C, T, i0, entry, frame, kind, hold, lb, M, runner_at=a)
            row["C"] = (S2.c_state(i0, a, H, L, C, entry), hr["final"], base["final"])
        rows.append(row)
    train = [r for r in rows if r["t"] < CUT]; test = [r for r in rows if r["t"] >= CUT]
    tabA, tabC = {}, {}
    for r in train:
        for k, (b, now, fin) in r["A"].items(): tabA.setdefault((k, b), []).append(fin - now)
        if r["C"]: tabC.setdefault(r["C"][0], []).append(r["C"][1] - r["C"][2])
    exitA = {k for k, v in tabA.items() if len(v) >= 30 and statistics.mean(v) < -S.MARGIN}
    holdC = {k for k, v in tabC.items() if len(v) >= 30 and statistics.mean(v) > S2.MARGIN}
    out = {"n_train": len(train), "n_test": len(test), "per_scenario": {}, "recognition": {}}
    for name, rs in (("train", train), ("test", test)):
        for lab in LABELS:
            g = [r for r in rs if r["lab"] == lab]
            if not g: continue
            dA = dC = 0.0; nA = nC = 0
            for r in g:
                for k in S.CHECK:
                    if k in r["A"] and (k, r["A"][k][0]) in exitA:
                        dA += r["A"][k][1] - r["base"]; nA += 1; break
                if r["C"] and r["C"][0] in holdC:
                    dC += r["C"][1] - r["C"][2]; nC += 1
            out["per_scenario"]["%s|%s" % (name, lab)] = {"n": len(g), "share_pct": round(100 * len(g) / len(rs), 1), "base_mean_pct": round(100 * statistics.mean(r["base"] for r in g), 2),
                                                          "A_changed": nA, "A_net_won_200k": round(200000 * dA), "C_changed": nC, "C_net_won_200k": round(200000 * dC)}
    # recognition: P(label | checkpoint, state) learned on train; test accuracy of "most likely scenario"
    for k in S.CHECK:
        tab = {}
        for r in train:
            if k in r["R"]: tab.setdefault(r["R"][k], {}).setdefault(r["lab"], 0); tab[r["R"][k]][r["lab"]] += 1
        right = tot = 0
        top = []
        for b, c in tab.items():
            n = sum(c.values())
            if n >= 30:
                best = max(c, key=c.get); top.append((n, b, best, round(100 * c[best] / n), {l: round(100 * c.get(l, 0) / n) for l in LABELS}))
        for r in test:
            b = r["R"].get(k)
            if b in tab and sum(tab[b].values()) >= 30:
                tot += 1; right += (max(tab[b], key=tab[b].get) == r["lab"])
        top.sort(reverse=True)
        out["recognition"][str(k)] = {"test_accuracy_pct": round(100 * right / tot, 1) if tot else None, "test_n": tot, "major_states": [list(x) for x in top[:8]]}
    # base rate accuracy of always guessing the most common label (test)
    from collections import Counter
    cnt = Counter(r["lab"] for r in test); out["test_always_most_common_pct"] = round(100 * max(cnt.values()) / len(test), 1)
    out["exitA_states"] = len(exitA); out["holdC_states"] = len(holdC)
    json.dump(out, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
    print("done", len(rows), len(train), len(test))


if __name__ == "__main__": main()
