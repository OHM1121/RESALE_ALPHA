"""2026-12-06 (owner: 'apply the best condition you chose from 2025-01 to now; seed 200 (= 2,000,000 won), 30 % withdrawn at every month end').
Condition D3 of ENTRY_EDGE section 59: BTC 24 h return first >= 5 % (24 h cooldown) -> 3 hours later buy, at the next open, every coin of the program's top 50 (previous UTC day, turnover rank) that has a candle, equal weight, all capital; sell 72 hours after the entry; costs = research cost + 0.10 % exit slippage; one event at a time. Account: 2,000,000 won, compounded, 30 % of a positive month (month = month of the exit) withdrawn at the month end. Two data sets: 1h candles of the 60 research coins (to 2026-12-06 04:00 UTC) and 30m candles of the 101 coins (to 2026-12-01).
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capbtcjump_entry as EN

SEED = 2000000; HOLD = 72; DELAY = 3
START = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())


def events(D):
    b = D["b"]; n = D["n"]; cb = D["cb"]; coins = list(D["O"]); hold = HOLD * b; w24 = 24 * b
    r24 = np.full(n, np.nan); r24[w24:] = cb[w24:] / cb[:-w24] - 1
    eps = []; last = -10 ** 9
    for i in np.flatnonzero(np.nan_to_num(r24, nan=-1) >= 0.05):
        if i - last > w24: eps.append(int(i))
        last = int(i)
    out = []; busy = -1
    for k in eps:
        t_trig = D["T0"] + k * D["step"]
        if k <= busy or k < 400 or t_trig < START or k + DELAY * b + 1 + hold >= n: continue
        day = t_trig // 86400 - 1; e = k + DELAY * b; rr = []
        for m in coins:
            try: r_ = D["rk"].at[day, m]
            except KeyError: continue
            if r_ > 50: continue
            a, x = D["O"][m][e + 1], D["C"][m][e + hold]
            if np.isfinite(a) and np.isfinite(x): rr.append(100 * (x / a - 1) - D["cost"][m])
        if len(rr) < 5: continue
        out.append(dict(trig=t_trig, tin=D["T0"] + (e + 1) * D["step"], tx=D["T0"] + (e + hold) * D["step"], btc=100 * r24[k], r=float(np.mean(rr)), n=len(rr), wins=sum(1 for v in rr if v > 0)))
        busy = e + hold + 1
    return out


def ym(ts):
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc); return (d.year, d.month)


def month_end_ts(key):
    y, m = key; ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return int(dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc).timestamp())


def account(ev, last_month):
    cash = float(SEED); pool = 0.0; mp = collections.defaultdict(float); cur = (2025, 1); log = collections.OrderedDict()

    def close_until(ts):
        nonlocal cash, pool, cur
        while cur <= last_month and month_end_ts(cur) <= ts:
            P = mp[cur]; out = 0.0
            if P > 0: out = 0.3 * P; cash -= out; pool += out
            log[cur] = (P, out, cash, pool); cur = (cur[0] + 1, 1) if cur[1] == 12 else (cur[0], cur[1] + 1)
    for e in ev:
        close_until(e["tin"]); e["size"] = cash; e["pnl"] = cash * e["r"] / 100.0; cash += e["pnl"]; mp[ym(e["tx"])] += e["pnl"]
    close_until(month_end_ts(last_month) + 1)
    return log, cash, pool


def show(title, D, last_month):
    ev = events(D); log, cash, pool = account(ev, last_month)
    by = collections.defaultdict(list)
    for e in ev: by[ym(e["tx"])].append(e)
    f = lambda v: format(round(v), "+,") + "원"
    print("### " + title)
    print("| 월 | 사건(BTC 24시간 상승 날짜) | 산 코인 수 | 사건 평균 수익률 | 그 달 순수익 | 인출 | 월말 계좌 | 인출 누계 |\n|---|---|---|---|---|---|---|---|")
    for key, (P, out, acct, pl) in log.items():
        es = by.get(key, [])
        if es:
            print("| %d년 %d월 | %s | %s | %s | %s | %s | %s원 | %s원 |" % (key[0], key[1], ", ".join("%s(+%.1f%%)" % (dt.datetime.fromtimestamp(e["trig"], dt.timezone.utc).strftime("%m-%d"), e["btc"]) for e in es), "/".join(str(e["n"]) for e in es), " / ".join("%+.1f%%" % e["r"] for e in es), f(P), "−" + format(round(out), ",") + "원" if out else "0원", format(round(acct), ","), format(round(pl), ",")))
        else:
            print("| %d년 %d월 | 사건 없음 | - | - | +0원 | 0원 | %s원 | %s원 |" % (key[0], key[1], format(round(acct), ","), format(round(pl), ",")))
    tot = cash + pool
    print("\n사건 %d번 (플러스 %d번), 평균 %+.2f%%, 이긴 코인 비율 %.0f%%; 최종 계좌 %s원 + 빼낸 돈 %s원 = %s원 (시드 대비 %+.1f%%, 순수익 %s원)" % (len(ev), sum(1 for e in ev if e["r"] > 0), np.mean([e["r"] for e in ev]), 100 * sum(e["wins"] for e in ev) / sum(e["n"] for e in ev), format(round(cash), ","), format(round(pool), ","), format(round(tot), ","), 100 * (tot / SEED - 1), format(round(tot - SEED), "+,")))
    for y in (2025, 2026):
        ps = sum(v[0] for k, v in log.items() if k[0] == y); print("%d년 순수익 %s원, 이익 난 달 %d / 손실 난 달 %d" % (y, format(round(ps), "+,"), sum(1 for k, v in log.items() if k[0] == y and v[0] > 0), sum(1 for k, v in log.items() if k[0] == y and v[0] < 0)))
    peak = SEED; mdd = 0.0
    for k, v in log.items():
        w = v[2] + v[3]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    print("월말 총자산 기준 최대 하락 %.1f%%\n" % (100 * mdd))


def main():
    show("표 A — 1시간봉·연구 코인 60개 (2025-01 ~ 2026-12-06 새벽까지의 데이터)", EN.load_1h(), (2026, 12))
    show("표 B — 30분봉·코인 101개 (2025-01 ~ 2026-12-01까지의 데이터)", EN.load_30m(), (2026, 12))


if __name__ == "__main__":
    main()
