"""2026-12-06 (owner: 'the plain basket is flat - build a strategy that earns after a BTC jump'). The only lead of the cross-section / regime study (ENTRY_EDGE section 62): the jump counts only while BTC is ABOVE its 50-day line (daily close of the previous UTC day above the 50-day average of daily closes, the same line as the swapping strategy).
Rule R5: BTC 24 h return first >= 5 % (24 h cooldown) AND BTC above its daily 50-day line -> buy at the next bar's open every top-50 coin (previous UTC day) that has a candle, equal weight, all capital; sell 72 h later; costs = research cost + 0.10 %; one event at a time. Account: 2,000,000 won, compounded, 30 % of a positive month (exit month) withdrawn at the month end. Two aligned data sets: 1h / 60 research coins and 30m / 101 coins.
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np, pandas as pd
import capbtcjump_xs as X

SEED = 2000000; HOLD = 72


def events(D, start_ts, regime=True):
    b = D["b"]; n = D["n"]; cb = D["cb"]; coins = list(D["C"]); w24 = 24 * b; hold = HOLD * b
    t = D["T0"] + np.arange(n) * D["step"]; day = t // 86400
    dclose = pd.Series(cb, index=day).groupby(level=0).last(); ma50 = dclose.rolling(50).mean()
    r24 = np.full(n, np.nan); r24[w24:] = cb[w24:] / cb[:-w24] - 1
    eps = []; last = -10 ** 9
    for i in np.flatnonzero(np.nan_to_num(r24, nan=-1) >= 0.05):
        if i - last > w24: eps.append(int(i))
        last = int(i)
    out = []; busy = -1
    for k in eps:
        tt = D["T0"] + k * D["step"]
        if k <= busy or k < 400 or tt < start_ts or k + 1 + hold >= n: continue
        d = tt // 86400
        if not np.isfinite(ma50.get(d - 1, np.nan)): continue
        up = dclose[d - 1] > ma50[d - 1]
        if regime and not up: continue
        rr = []
        for m in coins:
            try: r_ = D["rk"].at[d - 1, m]
            except KeyError: continue
            if r_ > 50: continue
            a, x = D["O"][m][k + 1], D["C"][m][k + hold]
            if np.isfinite(a) and np.isfinite(x): rr.append(100 * (x / a - 1) - D["cost"][m])
        if len(rr) < 5: continue
        out.append(dict(trig=tt, tin=D["T0"] + (k + 1) * D["step"], tx=D["T0"] + (k + hold) * D["step"], btc=100 * r24[k], r=float(np.mean(rr)), n=len(rr)))
        busy = k + hold + 1
    return out


def ym(ts):
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc); return (d.year, d.month)


def mend(key):
    y, m = key; ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return int(dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc).timestamp())


def account(ev, first, last):
    cash = float(SEED); pool = 0.0; mp = collections.defaultdict(float); cur = first; log = collections.OrderedDict()
    def close_until(ts):
        nonlocal cash, pool, cur
        while cur <= last and mend(cur) <= ts:
            P = mp[cur]; out = 0.3 * P if P > 0 else 0.0
            cash -= out; pool += out; log[cur] = (P, out, cash, pool); cur = (cur[0] + 1, 1) if cur[1] == 12 else (cur[0], cur[1] + 1)
    for e in ev:
        close_until(e["tin"]); e["pnl"] = cash * e["r"] / 100; cash += e["pnl"]; mp[ym(e["tx"])] += e["pnl"]
    close_until(mend(last) + 1)
    return log, cash, pool


def main():
    start = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    sets = (("A 1시간봉·연구 코인 60개", X.prep_1h()), ("B 30분봉·코인 101개", X.prep_30m()))
    res = {}
    for lab, D in sets:
        ev = events(D, start, True); log, cash, pool = account(ev, (2025, 1), (2026, 12)); res[lab] = (ev, log, cash, pool)
        evall = events(D, start, False); log0, c0, p0 = account(evall, (2025, 1), (2026, 12)); res[lab + "_all"] = (evall, log0, c0, p0)
    print("규칙: BTC 24시간 +5%% 첫 봉이고 BTC가 일봉 50일선 위일 때만 → 다음 시가에 상위 50개 알트 동일 비중 매수 → 72시간 뒤 매도 (시드 %s원, 월말 30%% 인출)\n" % format(SEED, ","))
    months = [(y, m) for y in (2025, 2026) for m in range(1, 13)]
    print("월 순수익(원) — 사건이 없는 달은 0")
    print("| 구분 | " + " | ".join("%d월" % m for m in range(1, 13)) + " | 연 합계 |\n|---|" + "---|" * 13)
    for lab, _ in sets:
        ev, log, cash, pool = res[lab]
        for y in (2025, 2026):
            vals = [log[(y, m)][0] for m in range(1, 13)]
            print("| %s %d년 | " % (lab[0], y) + " | ".join(("%+d" % round(v) if abs(v) >= 0.5 else "0") for v in vals) + " | **%s** |" % format(round(sum(vals)), "+,"))
    print("\n| 구분 | 사건 | 플러스 사건 | 사건 평균 | 최종 계좌 | 빼낸 돈 | 최종 총자산 | 수익률 |\n|---|---|---|---|---|---|---|---|")
    for lab, _ in sets:
        ev, log, cash, pool = res[lab]; tot = cash + pool
        print("| %s | %d번 | %d번 | %+.2f%% | %s원 | %s원 | %s원 | %+.1f%% |" % (lab, len(ev), sum(1 for e in ev if e["r"] > 0), np.mean([e["r"] for e in ev]), format(round(cash), ","), format(round(pool), ","), format(round(tot), ","), 100 * (tot / SEED - 1)))
        evall, l0, c0, p0 = res[lab + "_all"]
        print("| (비교) %s, 50일선 조건 없이 | %d번 | %d번 | %+.2f%% | %s원 | %s원 | %s원 | %+.1f%% |" % (lab[0], len(evall), sum(1 for e in evall if e["r"] > 0), np.mean([e["r"] for e in evall]), format(round(c0), ","), format(round(p0), ","), format(round(c0 + p0), ","), 100 * ((c0 + p0) / SEED - 1)))
    print()
    for lab, _ in sets:
        ev = res[lab][0]
        print(lab, "사건:", ", ".join("%s(%+.1f%%)" % (dt.datetime.fromtimestamp(e["trig"], dt.timezone.utc).strftime("%y-%m-%d"), e["r"]) for e in ev))


if __name__ == "__main__":
    main()
