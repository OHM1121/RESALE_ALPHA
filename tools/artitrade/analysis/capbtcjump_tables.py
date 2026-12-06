"""2026-12-06 (owner: 'do not do it carelessly - bring it as a table, month by month, EVERY month'): two full monthly tables of candidate 5.
Table 1 = the condition behind the 18,920,959 won of ENTRY_EDGE section 57 (30m candles, 101 coins, BTC 24 h return first >= 5 %, ALL top-50 coins equal weight, hold 72 h, costs = fee + spread, seed 5,000,000 won, everything compounded, no withdrawal), event by event, booked in the month of the exit.
Table 2 = the realistic version of section 58 (1h candles, 60 research coins, the 5 most liquid coins, seed 2,000,000 won, 30 % of a positive month withdrawn), every month listed.
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capbtcjump as J


def ym(ts):
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc); return (d.year, d.month)


def months(a, b):
    y, m = a
    while (y, m) <= b:
        yield (y, m); y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def table1():
    T0, n, cb, O, Cc, cost = J.load(); rk = J.B.load_ranks(); coins = list(O)
    r24 = np.full(n, np.nan); r24[48:] = cb[48:] / cb[:-48] - 1
    eps = []; last = -10 ** 9
    for i in np.flatnonzero(np.nan_to_num(r24, nan=-1) >= 0.05):
        if i - last > 48: eps.append(int(i))
        last = int(i)
    seed = 5000000.0; cash = seed; busy = -1; ev = []
    for k in eps:
        if k <= busy or k + 300 >= n or k < 400: continue
        day = (T0 + k * 1800) // 86400 - 1; pool = []
        for m in coins:
            try: r_ = rk.at[day, m]
            except KeyError: continue
            if r_ <= 50 and np.isfinite(O[m][k + 1]) and np.isfinite(Cc[m][k + 144]): pool.append(m)
        if len(pool) < 5: continue
        rr = [100 * (Cc[m][k + 144] / O[m][k + 1] - 1) - cost[m] for m in pool]
        e = dict(t=T0 + k * 1800, tx=T0 + (k + 144) * 1800, btc=100 * r24[k], r=float(np.mean(rr)), n=len(rr), size=cash); e["pnl"] = cash * e["r"] / 100; cash += e["pnl"]
        ev.append(e); busy = k + 145
    by = collections.defaultdict(list)
    for e in ev: by[ym(e["tx"])].append(e)
    f = lambda v: format(round(v), "+,") + "원"
    print("### 표 1 — 앞서 1,800만 원이 나온 조건 (30분봉, 코인 101개, BTC 24시간 +5%% 첫 봉 → 거래대금 상위 50개 전부 동일 비중 매수 → 72시간 뒤 매도, 시드 %s원, 이익 전부 복리, 인출 없음)\n" % format(round(seed), ","))
    print("| 월(청산 기준) | 사건 날짜 (BTC 24시간 상승) | 사건 평균 수익률 | 거래 | 그 달 순수익 | 월말 계좌 | 시드 대비 |\n|---|---|---|---|---|---|---|")
    acct = seed; first = (2024, 10); last_m = (2026, 12)
    for key in months(first, last_m):
        es = by.get(key, []); p = sum(e["pnl"] for e in es); acct += p
        if es:
            print("| %d년 %d월 | %s | %s | %d건 | %s | %s원 | %+.1f%% |" % (key[0], key[1], ", ".join("%s(+%.1f%%)" % (dt.datetime.fromtimestamp(e["t"], dt.timezone.utc).strftime("%m-%d"), e["btc"]) for e in es), " / ".join("%+.1f%%" % e["r"] for e in es), sum(e["n"] for e in es), f(p), format(round(acct), ","), 100 * (acct / seed - 1)))
        else:
            print("| %d년 %d월 | 사건 없음 | - | 0건 | +0원 | %s원 | %+.1f%% |" % (key[0], key[1], format(round(acct), ","), 100 * (acct / seed - 1)))
    print("\n합계: 사건 %d번, 최종 %s원 (순수익 %s원, %+.1f%%), 플러스 사건 %d번, 이익 난 달 %d개월 / 손실 난 달 %d개월 (사건이 있었던 달 중)" % (len(ev), format(round(acct), ","), format(round(acct - seed), "+,"), 100 * (acct / seed - 1), sum(1 for e in ev if e["r"] > 0), sum(1 for k, v in by.items() if sum(e["pnl"] for e in v) > 0), sum(1 for k, v in by.items() if sum(e["pnl"] for e in v) < 0)))
    for y in (2024, 2025, 2026):
        ps = sum(e["pnl"] for e in ev if ym(e["tx"])[0] == y); print("%d년 순수익 %s원" % (y, format(round(ps), "+,")))


if __name__ == "__main__":
    table1()
