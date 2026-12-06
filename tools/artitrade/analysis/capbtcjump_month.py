"""2026-12-06 (owner: 'bring the monthly profit from 2024 to now'): monthly result of candidate 5 (BTC jump follow, ENTRY_EDGE section 57) on the 1-hour candles of the 60 research coins, 2024-01 .. now (data end 2026-12-06 04:00 UTC).
Event = the first 1h bar at which BTC's 24 h return (24 bars) is >= 5 % (24 h cooldown); buy at the next bar's open, sell at the close 72 bars after the entry bar's open; coins = the 5 most liquid (best turnover rank of the previous UTC day among the top 50 of all 304 KRW markets that have a candle); costs = research cost (fee 0.10 % + the coin's spread) + 0.10 % exit slippage; one event at a time. Account: 2,000,000 won, the capital split in 1/5 per coin at the entry (compounding), 30 % of a positive month (month = month of the exit) withdrawn at the month end. Also: the equal-weight average of ALL top-50 coins with a candle per event (information, not an account).
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, json, glob, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np, pandas as pd
import capmasters as M

W = os.environ["ARTITRADE_ANALYSIS_WORK"]; X = 5.0; HOLD = 72; SEED = 2000000


def ranks():
    cols = {}
    for f in sorted(glob.glob(os.path.join(W, "dayall", "KRW-*.json"))):
        rows = json.load(open(f))
        if rows: cols[os.path.basename(f)[:-5]] = pd.Series({int(d): float(v) for d, v in rows})
    return pd.DataFrame(cols).sort_index().rank(axis=1, ascending=False)


def ym(ts):
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc); return (d.year, d.month)


def main():
    T0, n, arr = M.A.load(); rk = ranks(); coins = [m for m in arr if m != "KRW-BTC"]
    rows = []
    cb = np.where(arr["KRW-BTC"]["has"] > 0, arr["KRW-BTC"]["C"], np.nan)
    r24 = np.full(n, np.nan); r24[24:] = cb[24:] / cb[:-24] - 1
    eps = []; last = -10 ** 9
    for i in np.flatnonzero(np.nan_to_num(r24, nan=-1) >= X / 100):
        if i - last > 24: eps.append(int(i))
        last = int(i)
    cash = float(SEED); pool = 0.0; busy = -1; month_pnl = collections.defaultdict(float); ev_by = collections.defaultdict(list)
    log = collections.OrderedDict(); open_ev = None; cur = (2024, 1)

    def month_end_ts(key):
        y, m = key; ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        return int(dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc).timestamp())

    def close_until(ts):
        nonlocal cash, pool, cur
        while cur <= (2026, 12) and month_end_ts(cur) <= ts:
            P = month_pnl[cur]; out = 0.0
            if P > 0: out = 0.3 * P; cash -= out; pool += out
            log[cur] = (P, out, cash, pool)
            cur = (cur[0] + 1, 1) if cur[1] == 12 else (cur[0], cur[1] + 1)

    for k in eps:
        if k <= busy or k + 1 >= n: continue
        day = (T0 + k * 3600) // 86400 - 1; pool_c = []
        for m in coins:
            try: r_ = rk.at[day, m]
            except KeyError: continue
            if r_ <= 50 and arr[m]["has"][k + 1] > 0: pool_c.append((r_, m))
        if len(pool_c) < 5: continue
        pool_c.sort(); top5 = [m for _, m in pool_c[:5]]
        done = k + HOLD < n
        kx = k + HOLD if done else n - 1                                           # an event still open at the data end is marked at the last candle
        def res(m):
            a = arr[m]; e = a["O"][k + 1]; x = a["C"][kx] if a["has"][kx] > 0 else np.nan
            return 100 * (x / e - 1) - a["cost"] - 0.1 if np.isfinite(x) else np.nan
        r5 = [v for v in (res(m) for m in top5) if v == v]
        rall = [v for v in (res(m) for _, m in pool_c) if v == v]
        if not r5: continue
        close_until(T0 + (k + 1) * 3600)                                            # months that ended before the entry are settled (30 % withdrawn) first
        ev = dict(k=k, t=T0 + k * 3600, tx=T0 + kx * 3600, btc=100 * r24[k], r5=float(np.mean(r5)), rall=float(np.mean(rall)), n5=len(r5), nall=len(rall), done=done, top=[m[4:] for m in top5])
        busy = k + HOLD + 1
        ev["size"] = cash; ev["pnl"] = cash * ev["r5"] / 100.0
        if done:
            cash += ev["pnl"]; month_pnl[ym(ev["tx"])] += ev["pnl"]
        else:
            open_ev = ev
        rows.append(ev); ev_by[ym(ev["tx"])].append(ev)
    close_until(int(dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc).timestamp()))
    f = lambda v: format(round(v), "+,") + "원"
    print("후보5 (BTC 24시간 +5%% 첫 봉 -> 유동성 상위 5개 알트 매수 -> 72시간 뒤 매도), 시드 %s원, 1/5씩, 월 이익의 30%% 인출" % format(SEED, ","))
    print("| 월 | 사건(BTC 24시간 상승률, 청산 기준 월) | 거래 | 5개 평균 수익률 | 그 달 순수익 | 인출 | 월말 계좌 | 인출 누계 | (참고) 상위 50개 전부 평균 |\n|---|---|---|---|---|---|---|---|---|")
    for (y, mth), (P, out, acct, pl) in log.items():
        es = ev_by.get((y, mth), [])
        if not es:
            print("| %d년 %d월 | 사건 없음 | 0건 | - | +0원 | 0원 | %s원 | %s원 | - |" % (y, mth, format(round(acct), ","), format(round(pl), ","))); continue
        print("| %d년 %d월 | %s | %d건 | %s | %s | %s | %s원 | %s원 | %s |" % (y, mth, ", ".join("%s(+%.1f%%)%s" % (dt.datetime.fromtimestamp(e["t"], dt.timezone.utc).strftime("%m-%d"), e["btc"], "" if e["done"] else " 진행 중") for e in es), sum(e["n5"] for e in es), " / ".join("%+.1f%%" % e["r5"] for e in es), f(P) if all(e["done"] for e in es) else f(P) + " (+진행 중 평가 %s)" % f(sum(e["pnl"] for e in es if not e["done"])), "-" + format(round(out), ",") + "원" if out else "0원", format(round(acct), ","), format(round(pl), ","), " / ".join("%+.1f%%(%d개)" % (e["rall"], e["nall"]) for e in es)))
    done = [e for e in rows if e["done"]]
    tot = cash + pool
    print("\n사건 %d번(끝난 것 %d번), 끝난 사건 평균 %+.2f%%(5개) / %+.2f%%(상위 50개 전부), 플러스 사건 %d번" % (len(rows), len(done), np.mean([e["r5"] for e in done]), np.mean([e["rall"] for e in done]), sum(1 for e in done if e["r5"] > 0)))
    print("끝난 사건만의 최종: 계좌 %s원 + 인출 %s원 = %s원 (시드 대비 %+.1f%%)" % (format(round(cash), ","), format(round(pool), ","), format(round(tot), ","), 100 * (tot / SEED - 1)))
    for y in (2024, 2025, 2026):
        ps = sum(v[0] for k_, v in log.items() if k_[0] == y); neg = sum(1 for k_, v in log.items() if k_[0] == y and v[0] < 0); pos = sum(1 for k_, v in log.items() if k_[0] == y and v[0] > 0)
        print("%d년 순수익 %s원, 이익 난 달 %d / 손실 난 달 %d" % (y, format(round(ps), "+,"), pos, neg))
    if open_ev: print("진행 중 사건: %s 발생, BTC 24시간 %+.1f%%, 5개 %s, 지금까지 평균 %+.2f%%" % (dt.datetime.fromtimestamp(open_ev["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), open_ev["btc"], open_ev["top"], open_ev["r5"]))


if __name__ == "__main__":
    main()
