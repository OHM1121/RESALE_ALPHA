"""2026-12-05 (owner: "1-2 trades a day is enough; find conditions with a HIGH win rate AND a high return").
Events: every liquid coin (spread <= 0.20 %) 60-min bar with a 24 h fall >= 5 % (loose), one event per coin per 12 h, buy at the next open. 14 features of the situation at the signal bar (fall depth, 4 h / 1 h return, close location, turnover, RSI14 / RSI20,
distance to the 20-bar low and to the Bollinger lower band, ATR %, hour, BTC 24 h return, market breadth = how many liquid coins are down >= 5 % in 24 h right now, lower wick). Exits on the hourly path (stop first when a bar touches both),
stop 5 / 8 / 10 %, target none / 3 / 5 / 8 %, hold 24 / 48 h, net of the coin's own cost. Search: all single and two-condition rules; chosen on the FIRST half (win >= 60 %, n >= 20, best mean), reported on the SECOND half.
The number of rules tried is printed: with that many tries, many good-looking rules arise by chance, so only rules that also hold on the unseen half count. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, glob, itertools, statistics, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E

WORK = E.WORK
STOPS = (5, 8, 10)
TARGETS = (None, 3, 5, 8)
HOLDS = (24, 48)


def load_all(max_spread=0.20):
    coins = {}
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        cost = E.coin_cost(m, -1.0)
        if cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        if len(rows) < 600:
            continue
        coins[m] = (rows, E.indicators(rows), cost)
    return coins


def exit_ret(rows, i, stop, target, hold):
    e = rows[i + 1][1]
    sp = e * (1 - stop / 100); tp = e * (1 + target / 100) if target else None
    for k in range(i + 1, min(i + 1 + hold, len(rows))):
        if rows[k][3] <= sp:
            return 100 * (min(sp, rows[k][1]) / e - 1)
        if tp is not None and rows[k][2] >= tp:
            return 100 * (max(tp, rows[k][1]) / e - 1)
    return 100 * (rows[min(i + hold, len(rows) - 1)][4] / e - 1)


def build():
    coins = load_all()
    btc = coins.get("KRW-BTC")
    bt = {r[0]: j for j, r in enumerate(btc[0])} if btc else {}
    # breadth per timestamp
    down = {}
    for m, (rows, x, cost) in coins.items():
        for i in range(24, len(rows)):
            if rows[i][4] / rows[i - 24][4] - 1 <= -0.05:
                down[rows[i][0]] = down.get(rows[i][0], 0) + 1
    ev = []
    for m, (rows, x, cost) in coins.items():
        cool = -1
        for i in range(24 * 7, len(rows) - 50):
            a = x[i]
            if i < cool or a["vr"] is None or a["atr"] is None or a["rsi"] is None or a["lo_bb"] is None or a["lo20"] is None:
                continue
            r24 = a["c"] / rows[i - 24][4] - 1
            if r24 > -0.05:
                continue
            cool = i + 12
            rng = a["h"] - a["l"]
            f = {
                "fall24 (%)": -100 * r24,
                "ret4h (%)": 100 * (a["c"] / rows[i - 4][4] - 1),
                "last bar ret (%)": 100 * (a["c"] / rows[i][1] - 1),
                "close location in bar": (a["c"] - a["l"]) / rng if rng > 0 else 0.5,
                "turnover x avg": a["vr"],
                "rsi14": a["rsi"],
                "rsi20": a["rsi20"] if a["rsi20"] is not None else 50,
                "dist above 20-bar low (%)": 100 * (a["c"] / a["lo20"] - 1),
                "below Bollinger lower band (%)": 100 * (a["lo_bb"] / a["c"] - 1),
                "atr %": 100 * a["atr"] / a["c"],
                "lower wick (%)": 100 * (min(a["o"], a["c"]) - a["l"]) / a["c"],
                "hour KST": (dt.datetime.fromtimestamp(rows[i][0], dt.timezone.utc).hour + 9) % 24,
                "btc 24h (%)": 100 * (btc[0][bt[rows[i][0]]][4] / btc[0][bt[rows[i][0]] - 24][4] - 1) if rows[i][0] in bt and bt[rows[i][0]] >= 24 else 0.0,
                "breadth: coins down >= 5%": down.get(rows[i][0], 0),
            }
            exits = {}
            for S in STOPS:
                for T in TARGETS:
                    for H in HOLDS:
                        exits[(S, T, H)] = exit_ret(rows, i, S, T, H) - cost
            ev.append((rows[i][0], m, f, exits))
    ev.sort(key=lambda e: e[0])
    return ev


def main():
    ev = build()
    n = len(ev)
    names = list(ev[0][2].keys())
    F = np.array([[e[2][k] for k in names] for e in ev])
    cfgs = list(ev[0][3].keys())
    R = np.array([[e[3][c] for c in cfgs] for e in ev])      # n x cfg
    cut = n // 2
    print("events: %d (coins %d), first half %d (to %s), second half %d" % (n, len({e[1] for e in ev}), cut, dt.datetime.fromtimestamp(ev[cut][0], dt.timezone.utc).strftime("%Y-%m-%d"), n - cut))
    base_mean = R.mean(axis=0); base_win = (R > 0).mean(axis=0)
    j = cfgs.index((8, None, 48))
    print("base (no filter) stop 8 %%, hold 48 h: mean %+.2f %%, win %.0f %%" % (base_mean[j], 100 * base_win[j]))
    # condition pool
    conds = []
    for k, nm in enumerate(names):
        for q in (0.25, 0.5, 0.75, 0.9):
            t = np.quantile(F[:cut, k], q)
            conds.append((nm, ">=", t, F[:, k] >= t))
        for q in (0.1, 0.25, 0.5, 0.75):
            t = np.quantile(F[:cut, k], q)
            conds.append((nm, "<=", t, F[:, k] <= t))
    masks = [(None, np.ones(n, bool))] + [(c, c[3]) for c in conds]
    tried = 0
    results = []
    for a in range(len(masks)):
        for b in range(a, len(masks)):
            if a == 0 and b == 0:
                continue
            m = masks[a][1] & masks[b][1]
            tr = m[:cut]
            if tr.sum() < 20:
                continue
            Rt = R[:cut][tr]
            win = (Rt > 0).mean(axis=0); mean = Rt.mean(axis=0)
            ok = np.where(win >= 0.60)[0]
            tried += len(cfgs)
            if not len(ok):
                continue
            ci = ok[np.argmax(mean[ok])]
            te = m[cut:]
            Rs = R[cut:][te]
            results.append((mean[ci], a, b, ci, int(tr.sum()), win[ci], len(Rs), (Rs[:, ci] > 0).mean() if len(Rs) else float("nan"), Rs[:, ci].mean() if len(Rs) else float("nan")))
    print("rule x exit combinations evaluated on the first half: %d" % tried)
    results.sort(key=lambda r: -r[0])

    def desc(a, b):
        out = []
        for z in (a, b):
            if masks[z][0] is not None:
                c = masks[z][0]
                out.append("%s %s %.2f" % (c[0], c[1], c[2]))
        return " AND ".join(out)
    print()
    print("TOP 12 rules by FIRST-half mean (win >= 60 %, n >= 20) and what they did on the unseen SECOND half:")
    for r in results[:12]:
        S, T, H = cfgs[r[3]]
        print("  %-92s stop %d%% target %s hold %dh | 1st half n %3d win %2.0f%% mean %+.2f%% -> 2nd half n %3d win %2.0f%% mean %+.2f%%" % (desc(r[1], r[2]), S, ("+%d%%" % T) if T else "none", H, r[4], 100 * r[5], r[0], r[6], 100 * r[7], r[8]))
    good = [r for r in results if r[6] >= 12 and r[7] >= 0.6 and r[8] >= 1.5]
    print()
    print("rules whose first-half pick ALSO gave win >= 60 %% and mean >= +1.5 %% on the unseen half (n >= 12): %d of %d tested rules (%.1f %%)" % (len(good), len(results), 100 * len(good) / max(1, len(results))))
    good.sort(key=lambda r: -(r[8] * min(1, r[6] / 30.0)))
    for r in good[:15]:
        S, T, H = cfgs[r[3]]
        print("  %-92s stop %d%% target %s hold %dh | 1st n %3d win %2.0f%% %+.2f%% -> 2nd n %3d win %2.0f%% %+.2f%%" % (desc(r[1], r[2]), S, ("+%d%%" % T) if T else "none", H, r[4], 100 * r[5], r[0], r[6], 100 * r[7], r[8]))
    # chance level: shuffle labels of the second half? quick: share of rules that pass on a shuffled order
    rng = np.random.default_rng(5)
    perm = rng.permutation(n)
    R2 = R[perm]
    cnt = 0; tot = 0
    for a in range(len(masks)):
        for b in range(a, len(masks)):
            if a == 0 and b == 0:
                continue
            m = masks[a][1] & masks[b][1]
            tr = m[:cut]
            if tr.sum() < 20:
                continue
            Rt = R2[:cut][tr]; win = (Rt > 0).mean(axis=0); mean = Rt.mean(axis=0)
            ok = np.where(win >= 0.60)[0]
            if not len(ok):
                continue
            ci = ok[np.argmax(mean[ok])]
            te = m[cut:]; Rs = R2[cut:][te]
            tot += 1
            if len(Rs) >= 12 and (Rs[:, ci] > 0).mean() >= 0.6 and Rs[:, ci].mean() >= 1.5:
                cnt += 1
    print()
    print("CHANCE CHECK (outcomes shuffled between events, same search): %d of %d rules pass the same test (%.1f %%)" % (cnt, tot, 100 * cnt / max(1, tot)))


if __name__ == "__main__":
    main()
