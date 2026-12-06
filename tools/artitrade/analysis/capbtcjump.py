"""2026-12-06 (owner's hint: 'BTC is up 7 % today, a move that is almost unprecedented for such a big coin - there must be a hint in it').
Event study + rule test on the 30m candles of the 101 coins (2024-10-15 .. 2026-12-01; the top-50 gate of the program: a coin may be bought only on days it was in the top 50 by KRW turnover the previous UTC day).
Event = the FIRST 30m bar at which BTC's 24 h return (48 bars) is >= X % (then 24 h of cooldown). Rule: at the close of that bar buy N altcoins (not BTC) at the next bar's open, sell at the close `hold` bars later; costs = fee 0.10 % + the coin's spread (edgetest.coin_cost, mean about 0.4 %), no stop. Selections: (L) the 5 most liquid (best turnover rank), (G) the 5 laggards (lowest own 24 h return) of the top 50, (A) all top-50 coins with data, equal weight.
Reported: trades, mean net % per trade, win rate, events with a positive mean, mean by thirds of the event dates, and the compounded account (all capital split equally over the coins of an event, events that overlap an open holding skipped, 5,000,000 won).
Selection caution: 4 thresholds x 3 selections x 2 holds = 24 variants on 11 - 61 events; survivorship (coins that exist today with >= 100 top-50 days). Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, json, glob, statistics
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capbt30 as B
import edgetest as E

W = B.W
COSTX = float(os.environ.get('COSTX', '1')); DELAY = int(os.environ.get('DELAY', '1'))        # sensitivity: cost multiplier, entry bar after the trigger (1 = the next bar's open, 2 = one hour later ...)


def load():
    btc = json.load(open(os.path.join(W, "c30", "KRW-BTC.json"))); T0 = btc[0][0]; n = (btc[-1][0] - T0) // 1800 + 1       # 2026-12-06 FIX: the grid is the TIME grid (the file has ~100 missing bars); before, n = len(rows) and the BTC series was in file order, i.e. shifted against the coins by up to 2 days
    O = {}; Cc = {}; cost = {}
    cb = np.full(n, np.nan)
    for r in btc:
        k = (r[0] - T0) // 1800
        if 0 <= k < n: cb[k] = r[4]
    cb = pd.Series(cb).ffill().values                                                                                  # a missing BTC bar keeps the last close
    for f in sorted(glob.glob(os.path.join(W, "c30", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        if m == "KRW-BTC": continue
        rows = json.load(open(f))
        if len(rows) <= 400: continue
        o = np.full(n, np.nan); c = np.full(n, np.nan)
        for r in rows:
            k = (r[0] - T0) // 1800
            if 0 <= k < n: o[k] = r[1]; c[k] = r[4]
        O[m] = o; Cc[m] = c; cost[m] = E.coin_cost(m, -1.0)
    return T0, n, cb, O, Cc, cost


def main():
    T0, n, cb, O, Cc, cost = load(); rk = B.load_ranks(); coins = list(O)
    r24 = np.full(n, np.nan); r24[48:] = cb[48:] / cb[:-48] - 1
    ret24 = {m: np.concatenate([np.full(48, np.nan), Cc[m][48:] / Cc[m][:-48] - 1]) for m in coins}
    res = {}
    for x in (4, 5, 6, 7):
        eps = []; last = -10 ** 9
        for i in np.flatnonzero(np.nan_to_num(r24, nan=-1) >= x / 100):
            if i - last > 48: eps.append(int(i))
            last = int(i)
        eps = [k for k in eps if k + 320 < n and k > 400]
        for sel in ("L", "G", "A"):
            for hold in (48, 144):
                trades = []; evrets = []; evtimes = []; busy = -1
                for k in eps:
                    if k <= busy: continue
                    day = (T0 + k * 1800) // 86400 - 1
                    pool = []
                    for m in coins:
                        try: r_ = rk.at[day, m]
                        except KeyError: continue
                        if r_ <= 50 and np.isfinite(O[m][k + DELAY]) and np.isfinite(Cc[m][k + DELAY - 1 + hold]) and np.isfinite(ret24[m][k]): pool.append((r_, ret24[m][k], m))
                    if len(pool) < 5: continue
                    pick = sorted(pool)[:5] if sel == "L" else sorted(pool, key=lambda p: p[1])[:5] if sel == "G" else pool
                    rr = [100 * (Cc[m][k + DELAY - 1 + hold] / O[m][k + DELAY] - 1) - COSTX * cost[m] for _, _, m in pick]
                    trades += rr; evrets.append(statistics.mean(rr)); evtimes.append(k); busy = k + DELAY + hold
                if len(evrets) < 6: continue
                th = [statistics.mean(evrets[i * len(evrets) // 3:(i + 1) * len(evrets) // 3]) for i in range(3)]
                acct = 5000000.0; peak = acct; mdd = 0.0
                for e in evrets:
                    acct *= 1 + e / 100; peak = max(peak, acct); mdd = max(mdd, (peak - acct) / peak)
                res[(x, sel, hold)] = dict(ev=len(evrets), tr=len(trades), mean=statistics.mean(trades), win=100 * sum(1 for v in trades if v > 0) / len(trades), evpos=sum(1 for e in evrets if e > 0), evmean=statistics.mean(evrets), th=th, acct=acct, mdd=mdd)
    lab = {"L": "유동성 상위 5개", "G": "상위 50개 중 24시간 덜 오른 5개", "A": "상위 50개 전부 동일 비중"}
    print("BTC 24시간 상승이 X%를 처음 넘은 봉의 종가에 알트를 사서 N시간 뒤 종가에 파는 규칙 (비용 포함, 손절 없음)")
    print("| X | 고르는 방법 | 보유 | 사건 | 거래 | 거래당 평균 | 이긴 비율 | 플러스 사건 | 사건 평균의 3구간 | 계좌 5,000,000원 → | 최대 하락 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for (x, sel, hold), r in sorted(res.items()):
        print("| BTC +%d%% | %s | %d시간 | %d번 | %d건 | %+.2f%% | %.0f%% | %d/%d | %s | %s원 | %.1f%% |" % (x, lab[sel], hold // 2, r["ev"], r["tr"], r["mean"], r["win"], r["evpos"], r["ev"], " / ".join("%+.1f%%" % v for v in r["th"]), format(round(r["acct"]), ","), 100 * r["mdd"]))


if __name__ == "__main__":
    main()
