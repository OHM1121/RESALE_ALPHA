"""2026-12-05: BTC as a REACTION trigger instead of a prediction (BTC bottom study found nothing). Ledger of the 12-04 export (326 closed coin positions), BTC and coin 5-minute closes (public Upbit).
(A) EXIT rule: while a position is open, if BTC falls by >= D % from its highest 5-min close since the entry (D = 0.5 / 0.8 / 1.0 / 1.5 / 2.0), every part of the position still unsold is sold at the coin's next 5-min close (0.1 % extra cost);
parts sold earlier stay as they were. Result = the ledger result with that change, compared with the real result.
(B) ENTRY gate: skip a buy when BTC fell >= X % in the previous 1 h (X = 0.3 / 0.5 / 1.0): what the skipped trades earned.
Env ARTITRADE_LEDGER_ROOT, ARTITRADE_ANALYSIS_WORK (edge/5mv/*.json)."""
import os, sys, json, bisect, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import load as L

C5 = {}


def candles(m):
    if m not in C5:
        f = os.path.join(L.WORK, "edge", "5mv", m + ".json")
        if not os.path.exists(f):
            C5[m] = None
        else:
            r = json.load(open(f)); C5[m] = ([x[0] for x in r], [x[4] for x in r])
    return C5[m]


def px(m, t, after=False):
    c = candles(m)
    if c is None:
        return None
    ts, cl = c
    i = bisect.bisect_right(ts, t) - 1
    if after:
        i += 1
    if i < 0 or i >= len(cl):
        return None
    return cl[i]


def main():
    P = [p for p in L.all_coin() if not (p["src"] == "coin_ma" and len(p["sells"]) > 20)]
    usable = []
    for p in P:
        if candles(p["symbol"]) is None or p["exit_t"] <= p["entry_t"]:
            continue
        usable.append(p)
    print("positions %d, with 5-minute candles of the coin %d" % (len(P), len(usable)))
    bts, bcl = candles("KRW-BTC")
    base = [p["ret"] for p in usable]
    print("real result: mean %+.2f %%, win %.0f %%, sum %+.0f %% over %d positions" % (statistics.mean(base), 100 * sum(1 for r in base if r > 0) / len(base), sum(base), len(base)))
    print()
    print("(A) exit when BTC falls D % from its high since the entry (all unsold parts sold at the coin's next 5-min close, +0.1 %% cost):")
    print("| D | positions cut early | mean result with the rule | win | sum of results | change vs real (sum) | the positions it cut: real mean -> with rule |")
    print("|---|---|---|---|---|---|---|")
    for D in (0.5, 0.8, 1.0, 1.5, 2.0):
        new = []; cut = []; real_cut = []
        for p in usable:
            i0 = bisect.bisect_right(bts, p["entry_t"]) - 1; i1 = bisect.bisect_right(bts, p["exit_t"]) - 1
            hi = bcl[i0]; trig = None
            for k in range(i0 + 1, i1 + 1):
                hi = max(hi, bcl[k])
                if bcl[k] <= hi * (1 - D / 100):
                    trig = bts[k] + 300; break
            ret = p["ret"]
            if trig is not None and trig < p["exit_t"]:
                qtot = sum(s[2] for s in p["sells"]); adj = 0.0
                cpx = px(p["symbol"], trig - 1, after=True)
                if cpx is not None:
                    for (t, pr, q) in p["sells"]:
                        if t > trig:
                            adj += (q / qtot) * (cpx * 0.999 - pr) / p["entry"] * 100
                    cut.append(p); real_cut.append(p["ret"]); ret = p["ret"] + adj
                    new.append(ret); cut_new = ret
                    p["_new"] = ret
                    continue
            new.append(ret)
        newcut = [p["_new"] for p in cut]
        print("| %.1f %% | %d | %+.2f %% | %.0f %% | %+.0f %% | %+.0f %% | %+.2f %% -> %+.2f %% |" % (D, len(cut), statistics.mean(new), 100 * sum(1 for r in new if r > 0) / len(new), sum(new), sum(new) - sum(base), statistics.mean(real_cut) if real_cut else 0, statistics.mean(newcut) if newcut else 0))
    print()
    print("(B) entry gate: BTC change in the 1 h BEFORE the buy:")
    for X in (0.3, 0.5, 1.0):
        sk = []; kp = []
        for p in usable:
            i0 = bisect.bisect_right(bts, p["entry_t"]) - 1; j = bisect.bisect_right(bts, p["entry_t"] - 3600) - 1
            if j < 0:
                continue
            ch = 100 * (bcl[i0] / bcl[j] - 1)
            (sk if ch <= -X else kp).append(p["ret"])
        print("   BTC <= -%.1f %% in the previous hour: skipped %d positions (mean %+.2f %%, win %.0f %%), kept %d (mean %+.2f %%, win %.0f %%)" % (X, len(sk), statistics.mean(sk) if sk else 0, 100 * sum(1 for r in sk if r > 0) / max(1, len(sk)), len(kp), statistics.mean(kp), 100 * sum(1 for r in kp if r > 0) / len(kp)))


if __name__ == "__main__":
    main()
