"""2026-12-05 (owner: "forget my entry rules; think about crowd psychology - when do people want to buy / panic-sell; which situations before an entry carry a high / low loss probability"):
a feature scan on public Upbit candles (80 most traded KRW coins; frame 60m = 5 months; 15m = ~2 months): for every completed bar of every coin, ~25 features that describe the CROWD STATE
(panic depth, exhaustion of sellers, euphoria, relative weakness vs BTC, where price sits in its 24 h / 7 d range, stop-run wicks, volume spikes, session hour ...), and the forward result of buying the NEXT open
and holding H bars ('excess' = result minus the average result of all coins bought at that same bar, so the market's own up / down move is removed). For each feature: Spearman correlation with the forward excess in the
first and second half of the period (a real effect keeps its sign), the mean excess of the lowest and highest fifth, and the net result of the best fifth after the coin's own cost. Args: frame [H bars] [max_spread %].
Env: ARTITRADE_ANALYSIS_WORK (edge/<frame>/<coin>.json, edge/spread.json)."""
import os, sys, json, glob, math, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E

KST = dt.timezone(dt.timedelta(hours=9))


def rank(a):
    order = sorted(range(len(a)), key=lambda i: a[i]); r = [0.0] * len(a)
    for k, i in enumerate(order):
        r[i] = k
    return r


def spearman(x, y):
    if len(x) < 30:
        return float("nan")
    rx, ry = rank(x), rank(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")


def build(frame, H, max_spread):
    per_day = {"60m": 24, "15m": 96}[frame]
    series = {}
    for f in sorted(glob.glob(os.path.join(E.WORK, "edge", frame, "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        rows = json.load(open(f))
        if len(rows) < 600:
            continue
        if max_spread is not None and E.coin_cost(m, -1.0) - 0.10 > max_spread and m != "KRW-BTC":
            continue
        series[m] = rows
    btc = {r[0]: i for i, r in enumerate(series["KRW-BTC"])} if "KRW-BTC" in series else {}
    btcrows = series.get("KRW-BTC")
    cross = collections.defaultdict(list)
    recs = []
    for m, rows in series.items():
        x = E.indicators(rows)
        n = len(rows)
        for i in range(per_day * 7 + 5, n - H - 1):
            a = x[i]
            if a["m60"] is None or a["rsi"] is None or a["atr"] is None or a["vr"] is None:
                continue
            e = rows[i + 1][1]
            fwd = rows[i + H][4] / e - 1
            cross[rows[i][0]].append(fwd)
            c, o, h, l = a["c"], a["o"], a["h"], a["l"]
            rng = h - l
            hi24 = max(r[2] for r in rows[i - per_day + 1:i + 1]); lo24 = min(r[3] for r in rows[i - per_day + 1:i + 1])
            hi7 = max(r[2] for r in rows[i - per_day * 7 + 1:i + 1])
            prev_lo = min(r[3] for r in rows[i - 20:i])
            b24 = None
            if btcrows is not None and rows[i][0] in btc and btc[rows[i][0]] > per_day:
                bi = btc[rows[i][0]]
                b24 = btcrows[bi][4] / btcrows[bi - per_day][4] - 1
            ret24 = c / rows[i - per_day][4] - 1
            f = {
                "dd7d (낙폭: 7일 고점 대비 %)": 100 * (c / hi7 - 1),
                "ret24 (24h 등락 %)": 100 * ret24,
                "pos24 (24h 범위 내 위치 0-1)": (c - lo24) / (hi24 - lo24) if hi24 > lo24 else 0.5,
                "ret3 (3봉 수익 %)": 100 * (c / rows[i - 3][4] - 1),
                "ret1 (마지막 봉 %)": 100 * (c / o - 1),
                "volx (거래대금/20봉평균)": a["vr"],
                "lowwick (아랫꼬리 비율)": (min(o, c) - l) / rng if rng > 0 else 0,
                "upwick (윗꼬리 비율)": (h - max(o, c)) / rng if rng > 0 else 0,
                "close_loc (봉 내 종가 위치)": (c - l) / rng if rng > 0 else 0.5,
                "rsi14": a["rsi"],
                "ma20gap (MA20 대비 %)": 100 * (c / a["m20"] - 1),
                "ma60gap (MA60 대비 %)": 100 * (c / a["m60"] - 1),
                "atr% (변동성)": 100 * a["atr"] / c,
                "sweep (직전 20봉 저점 이탈 후 회복)": 1.0 if (l < prev_lo and c > prev_lo) else 0.0,
                "vs_btc24 (코인24h - BTC24h %p)": 100 * (ret24 - b24) if b24 is not None else None,
                "btc24 (BTC 24h %)": 100 * b24 if b24 is not None else None,
                "hour_kst": float(dt.datetime.fromtimestamp(rows[i][0], KST).hour),
            }
            recs.append((rows[i][0], m, f, fwd))
    base = {t: sum(v) / len(v) for t, v in cross.items() if len(v) >= 10}
    return recs, base, series


def main(frame, H, max_spread):
    recs, base, series = build(frame, H, max_spread)
    recs = [r for r in recs if r[0] in base]
    recs.sort(key=lambda r: r[0])
    mid = len(recs) // 2
    print("== %s hold %d bars, coins %d, observations %d (%s .. %s)%s" % (frame, H, len(series), len(recs), dt.datetime.fromtimestamp(recs[0][0], dt.timezone.utc).date(), dt.datetime.fromtimestamp(recs[-1][0], dt.timezone.utc).date(),
          "" if max_spread is None else ", spread <= %.2f %%" % max_spread))
    print("   feature | corr 1st half | corr 2nd half | lowest fifth excess % (n) | highest fifth excess % | best fifth: net % after cost (1st / 2nd half)")
    names = list(recs[0][2].keys())
    for name in names:
        pts = [(r[2][name], 100 * (r[3] - base[r[0]]), 100 * r[3] - E.coin_cost(r[1], -1.0), r[0] < recs[mid][0]) for r in recs if r[2].get(name) is not None]
        if len(pts) < 500:
            continue
        c1 = spearman([p[0] for p in pts if p[3]][::7], [p[1] for p in pts if p[3]][::7]); c2 = spearman([p[0] for p in pts if not p[3]][::7], [p[1] for p in pts if not p[3]][::7])
        order = sorted(pts, key=lambda p: p[0]); k = len(order) // 5
        if name.startswith("sweep") or name.startswith("hour"):
            groups = collections.defaultdict(list)
            for p in pts:
                groups[p[0]].append(p)
            best = max(groups.values(), key=lambda g: statistics.mean(p[2] for p in g) if len(g) > 200 else -99)
            lo, hi = None, None
        else:
            q = [order[:k], order[k:2 * k], order[2 * k:3 * k], order[3 * k:4 * k], order[4 * k:]]
            lo, hi = q[0], q[4]
            best = max(q, key=lambda g: statistics.mean(p[2] for p in g))
        b1 = [p[2] for p in best if p[3]]; b2 = [p[2] for p in best if not p[3]]
        print("   %-40s | %+.3f | %+.3f | %s | %s | %+.2f (%+.2f / %+.2f, n %d)" % (name, c1, c2,
              "%+.2f (%d)" % (statistics.mean(p[1] for p in lo), len(lo)) if lo else "-", "%+.2f" % statistics.mean(p[1] for p in hi) if hi else "-",
              statistics.mean(p[2] for p in best), statistics.mean(b1) if b1 else float("nan"), statistics.mean(b2) if b2 else float("nan"), len(best)))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12, float(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "-" else None)
