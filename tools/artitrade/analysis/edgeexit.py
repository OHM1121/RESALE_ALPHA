"""2026-12-05: exits for the entry signals of edgetest.py, chosen on the FIRST half of the period and reported on the SECOND half (out of sample), plus a split by the BTC trend at the signal.
Exit families: hold h bars; ATR barriers (stop ks x ATR below the entry, target kt x ATR above, at most H bars, stop first when one bar touches both); 'back to the middle line' (target = MA20 at the signal, stop ks x ATR).
Cost per coin = fee 0.10 % + the coin's own spread (edgetest.coin_cost). Args: frame signal-name-substring [more substrings]."""
import os, sys, statistics, collections
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E


def barrier(rows, x, i, ks, kt, H, mid_target=False):
    e = rows[i + 1][1]
    atr = x[i]["atr"]
    stop = e - ks * atr
    tgt = x[i]["m20"] if mid_target else e + kt * atr
    if tgt is None or tgt <= e:
        tgt = e + kt * atr
    for k in range(i + 1, min(i + 1 + H, len(rows))):
        if rows[k][3] <= stop:
            return min(stop, rows[k][1]) / e - 1          # a gap below the stop fills at the open
        if rows[k][2] >= tgt:
            return max(tgt, rows[k][1]) / e - 1 if k > i + 1 else tgt / e - 1
    k = min(i + H, len(rows) - 1)
    return rows[k][4] / e - 1


def main(frame, needles):
    mx = os.environ.get("MAXSPREAD")
    res, data, base, hs, t_mid = E.run(frame, -1.0, float(mx) if mx else None)
    btc_rows, btc_x = data.get("KRW-BTC", (None, None))
    btc_up = {}
    if btc_rows:
        for i, r in enumerate(btc_rows):
            if btc_x[i]["m120"] is not None:
                btc_up[r[0]] = r[4] > btc_x[i]["m120"]
    idx = {m: {r[0]: i for i, r in enumerate(rows)} for m, (rows, _) in data.items()}
    rules = [("hold %d" % h, None) for h in hs]
    for ks in (1, 1.5, 2, 3):
        for kt in (1, 1.5, 2, 3, 4):
            for H in (hs[1], hs[2], 2 * hs[2]):
                rules.append(("ATR stop %s target %s max %d" % (ks, kt, H), (ks, kt, H, False)))
        for H in (hs[1], hs[2]):
            rules.append(("ATR stop %s target MA20 max %d" % (ks, H), (ks, 2, H, True)))
    for name in [n for n in res if any(s in n for s in needles)]:
        ev = res[name]
        print("\n== %s  %s  n %d" % (frame, name, len(ev)))
        table = []
        for label, rule in rules:
            vals1, vals2 = [], []
            for d in ev:
                rows, x = data[d["m"]]
                i = idx[d["m"]][d["t"]]
                if rule is None:
                    h = int(label.split()[1])
                    r = rows[i + h][4] / rows[i + 1][1] - 1
                else:
                    r = barrier(rows, x, i, *rule)
                v = 100 * r - E.coin_cost(d["m"], -1.0)
                (vals1 if d["t"] < t_mid else vals2).append(v)
            if len(vals1) < 10 or len(vals2) < 10:
                continue
            table.append((statistics.mean(vals1), label, statistics.mean(vals2), 100 * sum(1 for v in vals2 if v > 0) / len(vals2), len(vals1), len(vals2),
                          100 * sum(1 for v in vals1 if v > 0) / len(vals1)))
        table.sort(key=lambda t: -t[0])
        print("   top 5 chosen on the 1st half -> what they did in the 2nd half (out of sample)")
        for t in table[:5]:
            print("   %-32s 1st half %+.2f%% (win %.0f%%, n %d) -> 2nd half %+.2f%% (win %.0f%%, n %d)" % (t[1], t[0], t[6], t[4], t[2], t[3], t[5]))
        hold = [t for t in table if t[1].startswith("hold")]
        for t in hold:
            print("   %-32s 1st half %+.2f%% -> 2nd half %+.2f%% (win %.0f%%)" % (t[1], t[0], t[2], t[3]))
        if btc_up:
            for flag, lab in ((True, "BTC above its 1h MA120"), (False, "BTC below its 1h MA120")):
                sel = [d for d in ev if btc_up.get(d["t"]) is flag]
                if len(sel) >= 10:
                    v = [100 * d["r"][1] - E.coin_cost(d["m"], -1.0) for d in sel]
                    print("   %s: n %d, hold %d net %+.2f%%, win %.0f%%" % (lab, len(sel), hs[1], statistics.mean(v), 100 * sum(1 for z in v if z > 0) / len(v)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
