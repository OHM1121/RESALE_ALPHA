"""2026-12-05 (owner: "the DAILY close was the condition - change it to the 4-HOUR close"): the dump / takeover logic stays on the day scale, only the moment the rule is checked changes: every 4-hour bar close (6 times a day) instead of the 09:00 daily close.
At each 4 h bar close T (UTC multiples of 4 h):
  dump  = net taker selling (taker sell - taker buy, Binance 1 h klines) of the LAST 24 h >= M x the mean of the positive net sells of the 20 previous 24 h windows (the windows ending T-24h, T-48h ... T-480h; >= 5 of them positive) [same dump as the daily rule];
  takeover = net taker flow of the last 6 h >= 0 (aggressive buyers took over);
  down A = the 4 h bar closes below the previous 4 h bar's close (the owner's 'the 4 h close falls');  down B = the close is below the close 24 h earlier (the daily meaning of 'down', checked every 4 h).
Entry in the next 4 h: limit d % below the 4 h close (fills inside the next 4 h, else no trade), target +5 %, stop 8 %, hold <= 16 d, Upbit hourly path, net of cost, one open trade per coin. Env ARTITRADE_ANALYSIS_WORK. Args: max_spread."""
import os, sys, json, glob, statistics, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E
import capsupply as S
WORK = E.WORK


def build(max_spread):
    ev = []
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        bf = os.path.join(WORK, "binance1h", m[4:] + ".json")
        if not os.path.exists(bf):
            continue
        cost = E.coin_cost(m, -1.0)
        if cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        idx = {r[0]: k for k, r in enumerate(rows)}
        b = {r[0]: r for r in json.load(open(bf))}
        t_first = max(rows[0][0], min(b)) + 25 * 86400
        t = (t_first // 14400) * 14400
        t_end = min(rows[-1][0], max(b)) - 8 * 3600
        while t < t_end:
            t += 14400
            # the 4 h bar that closes at t covers hours t-4h .. t-1h
            k_last = idx.get(t - 3600)
            k_prev = idx.get(t - 3600 - 4 * 3600)
            k_24 = idx.get(t - 3600 - 24 * 3600)
            if k_last is None or k_prev is None or k_24 is None:
                continue
            def net(t0, n):
                s = 0.0; c = 0
                for h in range(n):
                    r = b.get(t0 + h * 3600)
                    if r is None:
                        return None
                    s += (r[5] - r[6]) - r[6]; c += 1
                return s
            cur = net(t - 24 * 3600, 24)
            if cur is None or cur <= 0:
                continue
            prev = []
            for j in range(1, 21):
                v = net(t - 24 * 3600 * (j + 1), 24)
                if v is not None and v > 0:
                    prev.append(v)
            if len(prev) < 5:
                continue
            late = net(t - 6 * 3600, 6)
            if late is None:
                continue
            ev.append({"m": m, "cost": cost, "rows": rows, "t": t, "mult": cur / (sum(prev) / len(prev)), "late": late <= 0,
                       "downA": rows[k_last][4] < rows[k_prev][4], "downB": rows[k_last][4] < rows[k_24][4], "next": k_last + 1, "dclose": rows[k_last][4]})
    return ev


def run(ev, pred, d, target, stop):
    trades = []; busy = {}
    for e in sorted(ev, key=lambda e: e["t"]):
        if not pred(e) or busy.get(e["m"], 0) > e["t"]:
            continue
        rows = e["rows"]; s = e["next"]
        if s + 10 >= len(rows):
            continue
        lim = e["dclose"] * (1 - d / 100)
        fill = None
        for k in range(s, s + 4):
            if rows[k][3] <= lim:
                fill = k; break
        if fill is None:
            continue
        entry = min(lim, rows[fill][1]) if d > 0 else rows[s][1]
        if d == 0:
            fill = s
        r, why, kx = S.sim(rows, fill, entry, stop, target, 16 * 24)
        busy[e["m"]] = rows[kx][0]
        trades.append((e["t"], e["m"], r - e["cost"], why))
    return trades


def main(max_spread):
    ev = build(max_spread)
    ts = sorted(e["t"] for e in ev); tm = ts[len(ts) // 2]
    days = (max(ts) - min(ts)) / 86400
    print("4 h closes with a 24 h net taker dump (>= 5 positive prior windows): %d on %d coins, %.0f days; downA %.0f %%, downB %.0f %%, takeover %.0f %%" % (len(ev), len({e['m'] for e in ev}), days,
          100 * sum(1 for e in ev if e["downA"]) / len(ev), 100 * sum(1 for e in ev if e["downB"]) / len(ev), 100 * sum(1 for e in ev if e["late"]) / len(ev)))
    f = lambda z: ("n %2d %3.0f%% %+.2f" % (z[0], z[1], z[2])) if z else "n  0"
    for lab, key in (("A: the 4 h bar closes down vs the previous 4 h close", "downA"), ("B: close below the close 24 h earlier (daily meaning)", "downB")):
        print()
        print("== " + lab)
        for M in (2.0, 2.5, 3.0):
            for d in (0.0, 1.0):
                tr = run(ev, lambda e, M=M, key=key: e[key] and e["mult"] >= M and e["late"], d, 5, 8)
                s = S.stat(tr)
                if not s:
                    print("   dump >= %.1fx + takeover, d %.0f %%: n 0" % (M, d)); continue
                a = S.stat([x for x in tr if x[0] < tm]); b2 = S.stat([x for x in tr if x[0] >= tm])
                print("   dump >= %.1fx + takeover, d %.0f %%: n %3d (%.1f/month) win %3.0f%% mean %+.2f%% worst %+.1f%% | 1st %s | 2nd %s" % (M, d, s[0], s[0] / days * 30, s[1], s[2], s[3], f(a), f(b2)))
        tr = run(ev, lambda e, key=key: e[key] and e["late"] and e["mult"] < 1.0, 1.0, 5, 8)
        s = S.stat(tr)
        print("   control (takeover, no dump), d 1 %%: %s" % (("n %d win %.0f%% mean %+.2f%%" % (s[0], s[1], s[2])) if s else "n 0"))
        tr = run(ev, lambda e, key=key: e[key] and e["mult"] >= 2.5 and not e["late"], 1.0, 5, 8)
        s = S.stat(tr)
        print("   control (dump 2.5x, NO takeover), d 1 %%: %s" % (("n %d win %.0f%% mean %+.2f%%" % (s[0], s[1], s[2])) if s else "n 0"))


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 0.20)
