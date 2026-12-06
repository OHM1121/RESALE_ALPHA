"""2026-12-06 (owner: 'instead of 30 % of a positive MONTH, take 30 % of the net profit of EVERY winning trade out at once and compound the other 70 %: what happens?').
Pair of candidates 1 + 4 (plain, Upbit KRW-BTC line, 417 signals), seed 2,000,000 won (the strategy's seed), 1/5 per entry, <= 5 positions, <= 2 entries a day, 2024-01 .. 2026-11, month = exit month.
Variants: (A) the built rule: 30 % of a positive month at the month end, entry size = 1/5 of the account at the START of the month; (B) 30 % of every winning trade at its exit (a losing trade stays in the account), entry size as in A;
(C) as B but the entry size = 1/5 of the account at the moment of the entry (true per-trade compounding); (D) as A (30 % of a positive month at the month end) but the entry size = 1/5 of the account (cash + invested, withdrawn money excluded) at the moment of the entry. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C, capwithdraw as WD
SEED = 2000000; WD.SEED = SEED; C.SEED = SEED
ym = WD.ym; month_end = WD.month_end


def sim(trades, mode, first=(2024, 1), last=(2026, 11), slots=5, per_day=2, frac=0.2, wd=0.30):
    cash = float(SEED); invested = 0.0; openp = []; perday = collections.Counter(); taken = []; pool = 0.0
    mpnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first; base = float(SEED); cl = collections.Counter(); ent = collections.Counter()

    def settle(upto):
        nonlocal cash, invested, openp, pool
        keep = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                out = wd * o["pnl"] if (mode in ("B", "C") and o["pnl"] > 0) else 0.0
                cash += o["size"] + o["pnl"] - out; pool += out; invested -= o["size"]; mpnl[ym(o["t1"])] += o["pnl"]; cl[ym(o["t1"])] += 1
            else:
                keep.append(o)
        openp = keep

    def close_month(key):
        nonlocal cash, pool, base
        settle(month_end(*key) - 1)
        P = mpnl[key]; out = 0.0
        if mode in ("A", "D") and P > 0:
            out = wd * P; cash -= out; pool += out
        base = cash + invested
        log[key] = (P, base, pool)

    def advance(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)

    for x in trades:
        advance(x["t0"]); settle(x["t0"])
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day:
            continue
        b = (cash + invested) if mode in ("C", "D") else base
        size = min(frac * b, cash)
        if size <= 0:
            continue
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o); ent[ym(x["t0"])] += 1
    advance(month_end(*last) + 1); settle(10 ** 12)
    return taken, log, cash + pool, pool, cash, ent, cl


def main():
    C.START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    tr = sorted(C.raw("U"), key=lambda x: x["t0"])
    res = {m: sim(tr, m) for m in "ABCD"}
    names = {"A": "A 지금 만든 규칙(월 이익의 30% 인출, 진입 크기는 월초 계좌의 1/5)", "B": "B 이긴 거래마다 순수익의 30% 즉시 인출(진입 크기는 월초 계좌의 1/5)", "C": "C 이긴 거래마다 30% 즉시 인출 + 진입 크기는 그 순간 계좌의 1/5", "D": "D 월 이익의 30% 월말 인출(A와 같음) + 진입 크기는 그 순간 계좌의 1/5"}
    f = lambda v: format(round(v), "+,") + "원"
    for m, (taken, log, total, pool, cash, ent, cl) in res.items():
        neg = sum(1 for v in log.values() if v[0] < 0); pos = sum(1 for v in log.values() if v[0] > 0)
        peak = SEED; mdd = 0.0
        for k, v in log.items():
            w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
        wins = sum(1 for o in taken if o["pnl"] > 0)
        print("%s: 진입 %d건(이긴 %d건), 최종 총액 %s원 = 계좌 %s원 + 빼낸 돈 %s원 (순수익 %s, %+.1f%%), 이익 난 달 %d / 손실 난 달 %d (35개월), 월말 총자산 최대 하락 %.1f%%" % (names[m], len(taken), wins, format(round(total), ","), format(round(cash), ","), format(round(pool), ","), f(total - SEED), 100 * (total / SEED - 1), pos, neg, 100 * mdd))
    print("\n| 월 | A 월 순수익 | D 월 순수익 | A 계좌 | D 계좌 | A 빼낸 누계 | D 빼낸 누계 | A 진입 | D 진입 |\n|---|---|---|---|---|---|---|---|---|")
    for k in res["A"][1]:
        a, d = res["A"][1][k], res["D"][1][k]
        print("| %d년 %d월 | %s | %s | %s원 | %s원 | %s원 | %s원 | %d건 | %d건 |" % (k[0], k[1], f(a[0]), f(d[0]), format(round(a[1]), ","), format(round(d[1]), ","), format(round(a[2]), ","), format(round(d[2]), ","), res["A"][5][k], res["D"][5][k]))
    for y in (2024, 2025, 2026):
        print("%d년 월 순수익 합: " % y + " / ".join("%s %s" % (m, f(sum(v[0] for k, v in res[m][1].items() if k[0] == y))) for m in "ABCD"))
    big = {m: max((o["size"] for o in res[m][0]), default=0) for m in "ABCD"}
    print("가장 큰 1회 진입 금액: " + " / ".join("%s %s원" % (m, format(round(big[m]), ",")) for m in "ABCD"))
    worst = {m: min((o["pnl"] for o in res[m][0]), default=0) for m in "ABCD"}
    print("가장 큰 1회 손실: " + " / ".join("%s %s원" % (m, format(round(worst[m]), ",")) for m in "ABCD"))


if __name__ == "__main__":
    main()
