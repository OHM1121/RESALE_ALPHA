"""2026-12-05 (owner: "very root cause + entries that make money"): entry study on public Upbit candles (fetchedge.py), NOT on our own ledger.
For every coin and every completed bar: indicators; a signal buys at the NEXT bar's open; result = close h bars later minus a round-trip cost (fee 0.05 % x 2 + spread).
'excess' = result minus the average result of ALL coins entered at the same time (removes the market's own up / down move = what the entry adds by itself).
One signal per coin per cool-down (no overlapping counts). Halves = first / second half of the period (find in one, check in the other). Interval = bootstrap over DAYS (days are not independent trades).
Env: ARTITRADE_ANALYSIS_WORK. Args: frame (60m / 15m) [cost_pct]."""
import os, sys, json, math, random, statistics, collections, glob, datetime as dt
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
random.seed(11)
LIFE = 12          # bars a reference-bar limit order stays valid in this study


def ma(a, n, i):
    return sum(a[i - n + 1:i + 1]) / n if i >= n - 1 else None


def wilder_rsi(c, p):
    n = len(c)
    out = [None] * n; ag = al = None
    for i in range(1, n):
        d = c[i] - c[i - 1]; g = max(d, 0); lo = max(-d, 0)
        if i < p:
            continue
        if ag is None:
            ds = [c[k] - c[k - 1] for k in range(i - p + 1, i + 1)]
            ag = sum(max(x, 0) for x in ds) / p; al = sum(max(-x, 0) for x in ds) / p
        else:
            ag = (ag * (p - 1) + g) / p; al = (al * (p - 1) + lo) / p
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def indicators(rows):
    o = [r[1] for r in rows]; h = [r[2] for r in rows]; l = [r[3] for r in rows]; c = [r[4] for r in rows]; v = [r[5] for r in rows]
    n = len(rows)
    rsi = wilder_rsi(c, 14)
    rsi20 = wilder_rsi(c, 20)
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    atr = [None] * n
    for i in range(14, n):
        atr[i] = sum(tr[i - 13:i + 1]) / 14
    out = []
    for i in range(n):
        m5, m10, m20, m60, m120 = ma(c, 5, i), ma(c, 10, i), ma(c, 20, i), ma(c, 60, i), ma(c, 120, i)
        sd = statistics.pstdev(c[i - 19:i + 1]) if i >= 19 else None
        vr = v[i] / (sum(v[i - 20:i]) / 20) if i >= 20 and sum(v[i - 20:i]) > 0 else None
        mid15 = m20
        out.append({"o": o[i], "h": h[i], "l": l[i], "c": c[i], "m5": m5, "m10": m10, "m20": m20, "m60": m60, "m120": m120, "rsi20": rsi20[i],
                    "lo_bb": m20 - 2 * sd if sd is not None else None, "rsi": rsi[i], "atr": atr[i], "vr": vr,
                    "hi20": max(h[i - 20:i]) if i >= 20 else None, "lo20": min(l[i - 20:i]) if i >= 20 else None})
    return out


def ma_shape(x, i):
    a, p = x[i], x[i - 1]
    try:
        return all(a[k] > p[k] for k in ("m5", "m10", "m20", "m60")) and all(a[k] < a["m120"] for k in ("m5", "m10", "m20", "m60"))
    except TypeError:
        return False


def mt_shape(x, i, per_day):
    """first completed bar closing above the Bollinger middle after an RSI20 <= 30 touch within one day (the touch bar itself excluded)."""
    a, p = x[i], x[i - 1]
    if a["m20"] is None or p["m20"] is None or not (a["c"] > a["m20"] and p["c"] <= p["m20"]):
        return False
    touch = [k for k in range(max(0, i - per_day), i) if x[k]["rsi20"] is not None and x[k]["rsi20"] <= 30]
    if not touch:
        return False
    return all(not (x[k]["c"] > x[k]["m20"] and x[k - 1]["c"] <= x[k - 1]["m20"]) for k in range(touch[-1] + 1, i) if x[k]["m20"] is not None and x[k - 1]["m20"] is not None)


def signals(x, i, per_day):
    """name -> bool for completed bar i (uses bars <= i only)."""
    a, p = x[i], x[i - 1]
    if a["m120"] is None or a["rsi"] is None or p["rsi"] is None or a["atr"] is None or a["vr"] is None:
        return {}
    ret_bar = a["c"] / a["o"] - 1
    r24 = a["c"] / x[i - per_day]["c"] - 1 if i >= per_day else 0
    rng = a["h"] - a["l"]
    wick = (min(a["o"], a["c"]) - a["l"]) / rng if rng > 0 else 0
    up = a["m20"] > a["m60"] > a["m120"]
    rsi_low_recent = min(x[k]["rsi"] for k in range(i - 5, i)) if all(x[k]["rsi"] is not None for k in range(i - 5, i)) else 100
    s = {
        # chasing strength (what the reference bar / MA cross strategies do)
        "MOM 20봉 신고가 돌파+거래대금2배": a["c"] > a["hi20"] and a["vr"] >= 2,
        "MOM 급등 장대양봉(기준봉형)": ret_bar >= 2.5 * a["atr"] / a["c"] and a["vr"] >= 3,
        "MOM 골든크로스 MA5>MA20": p["m5"] is not None and p["m5"] <= p["m20"] and a["m5"] > a["m20"],
        # buying weakness that turns
        "MR RSI<25 첫 진입": a["rsi"] < 25 <= p["rsi"],
        "MR 볼린저 하단 이탈": a["c"] < a["lo_bb"] and p["lo_bb"] is not None and p["c"] >= p["lo_bb"],
        "MR RSI<30 후 전봉 고가 돌파(반전 확인)": rsi_low_recent < 30 and a["c"] > p["h"],
        "MR 24h -10% 이상 급락": r24 <= -0.10,
        "MR 투매(20봉 신저가+아랫꼬리60%+거래대금3배)": a["l"] <= a["lo20"] and wick >= 0.6 and a["vr"] >= 3,
        # our own strategies, rebuilt on the public candles
        "OURS MA형(5/10/20/60 상승·모두 MA120 아래, 첫 형성)": ma_shape(x, i) and not ma_shape(x, i - 1),
        "OURS 마켓트렌드형(RSI20<=30 터치 후 첫 중심선 위 종가)": mt_shape(x, i, per_day),
        # trend pullbacks
        "TP 상승추세 눌림 RSI<40": up and a["rsi"] < 40 <= p["rsi"],
        "TP 상승추세 MA20 재돌파": up and p["c"] < p["m20"] and a["c"] > a["m20"],
    }
    return s


def coin_cost(m, cost):
    """cost < 0: fee 0.10 % + the coin's own spread from <WORK>/edge/spread.json (median of 3 order-book snapshots); else the fixed cost."""
    if cost >= 0:
        return cost
    try:
        sp = json.load(open(os.path.join(WORK, "edge", "spread.json")))
    except OSError:
        sp = {}
    return 0.10 + sp.get(m, 0.30)


def run(frame, cost, max_spread=None, min_spread=None):
    per_day = {"60m": 24, "15m": 96, "30m": 48}[frame]
    hs = {"60m": (4, 12, 24), "15m": (4, 16, 48), "30m": (2, 8, 24)}[frame]
    files = sorted(glob.glob(os.path.join(WORK, "edge", frame, "KRW-*.json")))
    series = {}
    for f in files:
        rows = json.load(open(f))
        if len(rows) < 400:
            continue
        m = os.path.basename(f)[:-5]
        sp = coin_cost(m, -1.0) - 0.10
        if (max_spread is not None and sp > max_spread and m != "KRW-BTC") or (min_spread is not None and sp < min_spread and m != "KRW-BTC"):
            continue
        series[m] = rows
    # cross-section: mean forward return of all coins entered at the same open
    fwd = collections.defaultdict(lambda: collections.defaultdict(list))
    data = {}
    for m, rows in series.items():
        x = indicators(rows)
        data[m] = (rows, x)
        for i in range(150, len(rows) - max(hs) - 1):
            e = rows[i + 1][1]
            for h in hs:
                fwd[h][rows[i][0]].append(rows[i + h][4] / e - 1)
    base = {h: {t: sum(v) / len(v) for t, v in fwd[h].items()} for h in hs}
    t_all = sorted({rows[i][0] for rows, _ in data.values() for i in range(len(rows))})
    t_mid = t_all[len(t_all) // 2]
    res = collections.defaultdict(list)
    for m, (rows, x) in data.items():
        cool = {}
        for i in range(150, len(rows) - max(hs) - 1):
            s = signals(x, i, per_day)
            for name, ok in s.items():
                if not ok or i < cool.get(name, -1):
                    continue
                cool[name] = i + hs[1]
                e = rows[i + 1][1]
                r = [rows[i + h][4] / e - 1 for h in hs]
                res[name].append({"t": rows[i][0], "m": m, "r": r, "x": [r[k] - base[h][rows[i][0]] for k, h in enumerate(hs)]})
                if name.startswith("MOM 급등"):
                    # our reference-bar mechanics: a resting buy limit at the surge bar's LOW, valid LIFE bars; fills only if the price comes back down to it
                    limit = x[i]["l"]
                    for k in range(i + 1, min(i + 1 + LIFE, len(rows) - max(hs) - 1)):
                        if rows[k][3] <= limit:
                            fe = min(limit, rows[k][1])
                            rr = [rows[k + h][4] / fe - 1 for h in hs]
                            res["OURS 기준봉형(급등봉 저가 지정가, 되돌림 체결)"].append({"t": rows[k][0], "m": m, "r": rr, "x": [rr[q] - base[h].get(rows[k][0], 0) for q, h in enumerate(hs)]})
                            break
    # all-bars baseline (buy at a random time)
    allr = {h: statistics.mean(v for lst in fwd[h].values() for v in lst) for h in hs}
    avg_cost = statistics.mean(coin_cost(m, cost) for m in data)
    print("== %s  coins %d  bars %s..%s  cost %.2f%% (avg)  baseline (buy any time) %s" % (frame, len(data), dt.datetime.fromtimestamp(t_all[0], dt.timezone.utc).date(), dt.datetime.fromtimestamp(t_all[-1], dt.timezone.utc).date(), avg_cost,
          " ".join("%d봉 %+.2f%%" % (h, 100 * allr[h] - avg_cost) for h in hs)))
    print("   signal | n | coins | net after %d / %d / %d bars | win (mid) | excess vs market (mid) | 1st half / 2nd half (mid, net) | day-bootstrap 90%% (mid, net)" % hs)
    rows_out = []
    for name, lst in res.items():
        if len(lst) < 20:
            continue
        net = [[100 * v - coin_cost(d["m"], cost) for v in d["r"]] for d in lst]
        exc = [100 * d["x"][1] for d in lst]
        mid = [z[1] for z in net]
        a1 = [z[1] for d, z in zip(lst, net) if d["t"] < t_mid]; a2 = [z[1] for d, z in zip(lst, net) if d["t"] >= t_mid]
        days = collections.defaultdict(list)
        for d, z in zip(lst, net):
            days[d["t"] // 86400].append(z[1])
        dk = list(days)
        boots = []
        for _ in range(1000):
            pick = [random.choice(dk) for _ in dk]
            vals = [v for k in pick for v in days[k]]
            boots.append(sum(vals) / len(vals))
        boots.sort()
        rows_out.append((statistics.mean(mid), name, len(lst), len({d["m"] for d in lst}), [statistics.mean(z[k] for z in net) for k in range(3)], 100 * sum(1 for v in mid if v > 0) / len(mid), statistics.mean(exc),
                         statistics.mean(a1) if a1 else float("nan"), statistics.mean(a2) if a2 else float("nan"), boots[50], boots[949]))
    rows_out.sort(key=lambda r: -r[0])
    for r in rows_out:
        print("   %-34s | %4d | %2d | %+.2f / %+.2f / %+.2f | %3.0f%% | %+.2f | %+.2f / %+.2f | [%+.2f, %+.2f]" % (r[1], r[2], r[3], r[4][0], r[4][1], r[4][2], r[5], r[6], r[7], r[8], r[9], r[10]))
    return res, data, base, hs, t_mid


if __name__ == "__main__":
    frame = sys.argv[1]
    cost = float(sys.argv[2]) if len(sys.argv) > 2 else -1.0
    mx = float(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "-" else None
    mn = float(sys.argv[4]) if len(sys.argv) > 4 else None
    run(frame, cost, mx, mn)
