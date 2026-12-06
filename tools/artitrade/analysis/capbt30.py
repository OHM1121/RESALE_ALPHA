"""2026-12-06 (owner: 'backtest the existing strategies that are not on the discard list - coin MA and coin MarketTrend, best frame 30m - for 2 years, coin only').
Rebuilt from the app's own rules (new_legacy_1118_policy.py, ma_v067_policy.py, owner policy 11.20(2) / 0.8.0 / 0.9.6):
MA 30m REVERSAL_UP: MA5 / 10 / 20 / 60 each rising vs the previous completed bar AND all four below MA120, FIRST forming bar (the MA120 slope is not required for coins since 0.9.6); bought at the signal bar's close (the program submits 10 .. 2 s before the close); exits: -15 % stop, 80 h hold expiry, a completed bar closing below the lowest low of the 50 bars before the buy (ignored if above the entry), TP1 +3 % sells 30 %, then entry +1 % stop for the rest, TP2 = TP1 + 2 % sells 35 % of the original, then the rest trails 3 % from its peak with the first target as floor.
MarketTrend 30m: RSI(20) <= 30 starts a 24 h (48 bars) watch; only the FIRST completed bar after the touch that closes above its Bollinger(20) middle AND whose projected middle slope is inside (-15, +20) degrees (21-bar chart view, 180 px, 8 px per bar) may buy; a failed first bar uses the cycle up, a new cycle needs RSI > 30 then <= 30 again; bought at the next open; same ladder (TP1 +3 % 30 %, TP2 +2 % 35 %), -15 % stop, 100 h hold, lookback stop = AVERAGE of the lows of the 200 bars before the buy (closed-bar close below), trail 4 %.
Universe: the program's top 50 by previous-day KRW turnover of all KRW markets (only coins with >= 100 days in the top 50 were fetched = 74 % of the top-50 slot-days). Costs: fee 0.10 % round trip + the coin's spread (edgetest.coin_cost). One position per coin and strategy. Within a bar the stop is checked before targets. Env ARTITRADE_ANALYSIS_WORK = ARTITRADE_ANALYSIS_WORK2 = ana3y."""
import os, sys, json, glob, math, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import edgetest as E

W = os.environ["ARTITRADE_ANALYSIS_WORK"]
START = int(dt.datetime(2024, 12, 6, tzinfo=dt.timezone.utc).timestamp()); END = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp())
T1, T2X, F1, F2 = 0.03, 0.02, 0.30, 0.35


def load_ranks():
    cols = {}
    for f in sorted(glob.glob(os.path.join(W, "dayall", "KRW-*.json"))):
        rows = json.load(open(f))
        if rows:
            cols[os.path.basename(f)[:-5]] = pd.Series({int(d): float(v) for d, v in rows})
    return pd.DataFrame(cols).sort_index().rank(axis=1, ascending=False)


def wilder(c, p):
    s = pd.Series(c); d = s.diff(); up = d.clip(lower=0); dn = -d.clip(upper=0)
    au = up.ewm(alpha=1.0 / p, adjust=False).mean(); ad = dn.ewm(alpha=1.0 / p, adjust=False).mean()
    return (100 - 100 / (1 + au / ad.replace(0, np.nan))).values


def arrays(rows):
    t = np.array([r[0] for r in rows]); o = np.array([r[1] for r in rows], float); h = np.array([r[2] for r in rows], float); l = np.array([r[3] for r in rows], float); c = np.array([r[4] for r in rows], float)
    return t, o, h, l, c


def ma_events(c):
    s = pd.Series(c); m = {k: s.rolling(k).mean().values for k in (5, 10, 20, 60, 120)}
    n = len(c); shape = np.zeros(n, bool)
    for i in range(121, n):
        try:
            shape[i] = all(m[k][i] > m[k][i - 1] for k in (5, 10, 20, 60)) and all(m[k][i] < m[120][i] for k in (5, 10, 20, 60))
        except Exception:
            shape[i] = False
    return [i for i in range(122, n) if shape[i] and not shape[i - 1]]


def slope_ok(closes21):
    items = closes21; former = float(np.mean(items[:-1][-20:])); now = float(np.mean(items[-20:]))
    lo, hi = float(min(items)), float(max(items)); span = max(hi - lo, now * 0.001)
    pmin = max(1e-10, lo - span * 0.08); pmax = hi + span * 0.08
    if not (pmax > pmin > 0):
        return False
    ang = math.degrees(math.atan2((now - former) * 180.0 / (pmax - pmin), 8.0))
    return -15.0 < ang < 20.0


def mt_events(c):
    rsi = wilder(c, 20); mid = pd.Series(c).rolling(20).mean().values; n = len(c)
    out = []; watch_start = None; consumed = False; armed_prev_above = True   # 'armed_prev_above': RSI was > 30 since the last cycle ended
    for i in range(25, n):
        if np.isnan(rsi[i]):
            continue
        if rsi[i] <= 30:
            if armed_prev_above:
                watch_start = i; consumed = False; armed_prev_above = False
            elif not consumed:
                watch_start = i                                          # a new touch inside an open watch restarts the 24 h
        else:
            if consumed or watch_start is None:
                armed_prev_above = True
        if watch_start is not None and not consumed and i > watch_start:
            if i - watch_start > 48:
                watch_start = None; continue
            if c[i] > mid[i]:
                consumed = True
                if i >= 21 and slope_ok(c[i - 20:i + 1]):
                    out.append(i)
    return out


def trade(kind, o, h, l, c, i, cost, lb_stop):
    """kind 'MA': entry at c[i]; 'MT': entry at o[i+1]. returns (net %, exit bar, first target hit)."""
    n = len(c); first = i + 1
    if first >= n - 2:
        return None
    e = c[i] if kind == "MA" else o[first]
    trail = 0.03 if kind == "MA" else 0.04; hold = 160 if kind == "MA" else 200
    t1 = e * (1 + T1); t2 = t1 * (1 + T2X); stage = 0; pnl = 0.0; qty = 1.0; peak = e; hit = False
    ignore_lb = lb_stop is None or lb_stop >= e
    for k in range(first, min(n, first + hold + 1)):
        if k >= first + hold:
            pnl += qty * (o[k] / e - 1); return 100 * pnl - cost, k, hit
        if l[k] <= 0.85 * e:
            pnl += qty * (min(0.85 * e, o[k]) / e - 1); return 100 * pnl - cost, k, hit
        if stage == 1 and l[k] <= 1.01 * e:
            pnl += qty * (min(1.01 * e, o[k]) / e - 1); return 100 * pnl - cost, k, hit
        if stage == 2:
            peak = max(peak, h[k]); lev = max(peak * (1 - trail), t1)
            if l[k] <= lev:
                pnl += qty * (min(lev, o[k]) / e - 1); return 100 * pnl - cost, k, hit
        if stage == 0 and h[k] >= t1:
            pnl += F1 * (t1 / e - 1); qty -= F1; stage = 1; hit = True
        if stage == 1 and h[k] >= t2:
            pnl += F2 * (t2 / e - 1); qty -= F2; stage = 2; peak = max(peak, h[k])
        if not ignore_lb and c[k] < lb_stop:
            pnl += qty * (c[k] / e - 1); return 100 * pnl - cost, k, hit
    k = min(n - 1, first + hold)
    pnl += qty * (c[k] / e - 1); return 100 * pnl - cost, k, hit


def main():
    rk = load_ranks()
    coins = {}
    for f in sorted(glob.glob(os.path.join(W, "c30", "KRW-*.json"))):
        rows = json.load(open(f))
        if len(rows) > 400:
            coins[os.path.basename(f)[:-5]] = rows
    print("coins with 30m data: %d" % len(coins), flush=True)
    res = {"MA": [], "MT": []}; counts = collections.Counter()
    for m, rows in coins.items():
        t, o, h, l, c = arrays(rows); cost = E.coin_cost(m, -1.0)
        evs = {"MA": ma_events(c), "MT": mt_events(c)}
        for kind in ("MA", "MT"):
            free = -1
            for i in evs[kind]:
                counts[(kind, "signals")] += 1
                tt = int(t[i])
                if not (START <= tt < END) or i <= free:
                    continue
                day = tt // 86400 - 1
                try:
                    r_ = rk.at[day, m]
                except KeyError:
                    continue
                if not (r_ <= 50):
                    continue
                counts[(kind, "in universe")] += 1
                lb = float(np.min(l[i - 49:i + 1])) if kind == "MA" else (float(np.mean(l[i - 199:i + 1])) if i >= 199 else None)
                out = trade(kind, o, h, l, c, i, cost, lb)
                if out is None:
                    continue
                r, kx, hit = out
                free = kx
                res[kind].append(dict(m=m, side="롱", t0=int(t[i + 1] if kind == "MT" else t[i]), t1=int(t[kx]), r=r, hit=hit))
    import pickle
    pickle.dump(res, open(os.path.join(W, "capbt30_trades.pkl"), "wb"))
    print(dict(counts))
    for kind, name in (("MA", "코인 MA 30분"), ("MT", "코인 마켓트렌드 30분")):
        tr = res[kind]
        if not tr:
            print(name, "거래 없음"); continue
        r = [x["r"] for x in tr]
        gp = sum(x for x in r if x > 0); gl = -sum(x for x in r if x < 0)
        yr = collections.defaultdict(list)
        for x in tr:
            yr[dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).year].append(x["r"])
        print("%s: 거래 %d건, 이긴 거래 %.0f%%, 1차 목표 도달 %.0f%%, 평균 %+.2f%%, 중앙값 %+.2f%%, 이익/손실 합 %.2f, 연도별 평균 %s" % (name, len(tr), 100 * sum(1 for x in r if x > 0) / len(r), 100 * sum(1 for x in tr if x["hit"]) / len(tr), statistics.mean(r), statistics.median(r), gp / gl if gl else float("inf"), {y: "%+.2f%% (%d건)" % (statistics.mean(v), len(v)) for y, v in sorted(yr.items())}))


if __name__ == "__main__":
    main()
