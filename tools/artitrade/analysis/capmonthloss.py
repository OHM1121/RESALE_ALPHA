"""2026-12-06 (owner: 'a little less profit is fine - find a filter that cuts the number of losing months'). Pair account of candidates 1 + 4 (every signal of capbigloss.py, 412 trades, Upbit KRW BTC line, 5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, compounding with 30 % of a positive month withdrawn, 2024-01 .. 2026-11, month = exit month).
Families: (E) one entry condition on a signal feature (16 features x 9 per-sleeve quantile cuts x 2 directions); (M) month circuit breaker: no new entry for the rest of a month once that month's realised loss reaches Y % of the month-start account (Y = 1, 2, 3, 5); (T) two-strike pause: no new entry for N days after two consecutive losing exits (N = 3, 5, 10).
Objective: fewest losing months with a final total of at least 80 % of the baseline profit; train 2024-2025 / test 2026; random thinning of the same share of trades as the null. Needs bigloss_df.pkl. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections, statistics, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capwithdraw as WD
import capfinal as F

SEED = F.SEED
FEATS = ["ret1", "ret3", "ret7", "prior30", "rsi2", "volx", "rank", "closepos", "vol14", "breadth", "btc_dist", "btc7", "cluster", "age", "dow", "fund"]


def ym(t):
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc); return (d.year, d.month)


def sim(trades, breaker=None, strike=None, keep=0.70, frac=0.2, slots=5, per_day=2, first=(2024, 1), last=(2026, 11)):
    """as WD.simulate plus the month breaker (loss fraction of the month-start base) and the two-strike pause (days)."""
    cash = float(SEED); invested = 0.0; openp = []; perday = collections.Counter(); taken = []; pool = 0.0
    month_pnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first; base = float(SEED); exits = []

    def month_end(y, m):
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        return int(dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc).timestamp())

    def settle(upto):
        nonlocal cash, invested, openp
        keepl = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                cash += o["size"] + o["pnl"]; invested -= o["size"]; month_pnl[ym(o["t1"])] += o["pnl"]; exits.append((o["t1"], o["pnl"]))
            else:
                keepl.append(o)
        openp = keepl

    def close_month(key):
        nonlocal cash, pool, base
        settle(month_end(*key) - 1)
        P = month_pnl[key]; out = 0.0
        if P > 0:
            out = (1 - keep) * P; cash -= out; pool += out
        base = cash + invested
        log[key] = (P, out, base, pool)

    def advance(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)

    mb = {}                                                    # month-start base
    for x in trades:
        advance(x["t0"]); settle(x["t0"])
        key = ym(x["t0"])
        if key not in mb:
            mb[key] = base
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day:
            continue
        if breaker is not None and month_pnl[key] <= -breaker * mb[key]:
            continue
        if strike is not None and len(exits) >= 2 and exits[-1][1] < 0 and exits[-2][1] < 0 and x["t0"] - exits[-1][0] < strike * 86400:
            continue
        size = min(frac * base, cash)
        if size <= 0:
            continue
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o)
    advance(month_end(*last) + 1); settle(10 ** 12)
    return taken, log, cash + pool


def stats(trades, **kw):
    taken, log, total = sim(trades, **kw)
    neg = [k for k, v in log.items() if v[0] < 0]
    peak = SEED; mdd = 0.0
    for k, v in log.items():
        w = v[2] + v[3]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    yneg = collections.Counter(k[0] for k in neg)
    return dict(total=total, neg=len(neg), negk=neg, negsum=sum(v[0] for v in log.values() if v[0] < 0), mdd=mdd, n=len(taken), yneg=yneg, log=log)


def load():
    df = pd.read_pickle("/tmp/claude-0/ana3y/bigloss_df.pkl")
    return df


def to_trades(d):
    return sorted([dict(t0=x.t0, t1=x.t1, r=x.r, side=x.side, m=x.coin) for x in d.itertuples()], key=lambda z: z["t0"])


def main():
    df = load()
    base_tr = to_trades(df)
    b = stats(base_tr)
    prof0 = b["total"] - SEED
    print("기준(필터 없음): 진입 %d건, 최종 %s원 (+%.1f%%), 손실 난 달 %d개월 %s, 손실 달 합계 %s원, 최대 하락 %.1f%%" % (b["n"], format(round(b["total"]), ","), 100 * (b["total"] / SEED - 1), b["neg"], ["%d-%02d" % k for k in b["negk"]], format(round(b["negsum"]), ","), 100 * b["mdd"]))
    results = []
    # E: entry conditions
    for f in FEATS:
        if f not in df or df[f].notna().sum() < 30:
            continue
        for q in (10, 20, 30, 40, 50, 60, 70, 80, 90):
            cuts = {s: np.nanpercentile(df.loc[df["side"] == s, f].values, q) if df.loc[df["side"] == s, f].notna().sum() >= 10 else np.nan for s in ("롱", "숏")}
            for op in (">=", "<="):
                keepmask = []
                for x in df.itertuples():
                    v = getattr(x, f); c = cuts[x.side]
                    if v is None or np.isnan(v) or np.isnan(c):
                        keepmask.append(True)                # no value: keep
                    else:
                        bad = (v >= c) if op == ">=" else (v <= c)
                        keepmask.append(not bad)
                if sum(1 for k in keepmask if not k) == 0:
                    continue
                kept = df[keepmask]
                st = stats(to_trades(kept))
                results.append(("E: %s 제외(%s 상위 %d%%)" % (f, op, q) if False else "E: %s %s %d%%분위 제외" % (f, op, q), st, len(df) - len(kept)))
    for Y in (1, 2, 3, 5):
        results.append(("M: 월 손실이 월초 계좌의 %d%%에 닿으면 그 달 신규 진입 중단" % Y, stats(base_tr, breaker=Y / 100.0), 0))
    for Nd in (3, 5, 10):
        results.append(("T: 연속 2번 손실 청산 뒤 %d일간 신규 진입 중단" % Nd, stats(base_tr, strike=Nd), 0))
    ok = [r for r in results if r[1]["total"] - SEED >= 0.8 * prof0]
    ok.sort(key=lambda r: (r[1]["neg"], -r[1]["total"]))
    print("\n수익(이익)이 기준의 80%% 이상 남는 변형 %d개 중 손실 난 달이 적은 순:" % len(ok))
    print("| 규칙 | 제외 신호 | 진입 | 최종 총자산 | 수익률 | 손실 난 달 | 손실 달 합계 | 최대 하락 | 연도별 손실 난 달(2024/2025/2026) |\n|---|---|---|---|---|---|---|---|---|")
    for name, st, removed in ok[:12]:
        print("| %s | %d건 | %d건 | %s원 | %+.1f%% | %d개월 | %s원 | %.1f%% | %d / %d / %d |" % (name, removed, st["n"], format(round(st["total"]), ","), 100 * (st["total"] / SEED - 1), st["neg"], format(round(st["negsum"]), ","), 100 * st["mdd"], st["yneg"][2024], st["yneg"][2025], st["yneg"][2026]))
    import pickle
    pickle.dump([(n, {k: v for k, v in st.items() if k != "log"}, rm) for n, st, rm in results], open("/tmp/claude-0/ana3y/monthloss_results.pkl", "wb"))
    print("baseline yearly losing months: %s" % dict(b["yneg"]))


if __name__ == "__main__":
    main()
