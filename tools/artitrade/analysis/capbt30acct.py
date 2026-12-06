"""2026-12-06 (owner: 'run a 2-year backtest of the best existing coin strategies, MA and MarketTrend, coin only').
Reads capbt30_trades.pkl (capbt30.py) and runs the common account: 5,000,000 won, 1/5 of the account per entry (fixed at month start), <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn, month = exit month, months 2024-12..2026-11. Prints MA alone, MarketTrend alone, MA+MarketTrend, and the candidate 1+4 pair over the same months for comparison."""
import os, sys, pickle, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C, capwithdraw as WD
SEED = 5000000; WD.SEED = SEED; C.SEED = SEED
W = os.environ["ARTITRADE_ANALYSIS_WORK"]
FIRST, LAST = (2024, 12), (2026, 11)
f = lambda v: format(round(v), "+,") + "원"


def months():
    y, m = FIRST
    while (y, m) <= LAST:
        yield (y, m); y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def report(name, tr, detail=True):
    tr = sorted(tr, key=lambda x: x["t0"])
    taken, log, total, pool, acct, ent, cl = WD.simulate(tr, keep=0.70, frac=0.2, slots=5, first=FIRST, last=LAST)
    neg = sum(1 for v in log.values() if v[0] < 0)
    peak = SEED; mdd = 0.0
    for key, (P, a, out, base, p) in log.items():
        w = base + p; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    wins = sum(1 for o in taken if o["r"] > 0)
    print("\n### %s: 신호 %d건 중 진입 체결 %d건, 총 %s원 (수익 %s원, %+.1f%%), 손실 난 달 %d개월/%d개월, 월말 총자산 최대 하락 %.1f%%, 이긴 거래 %d건(%.0f%%)" % (name, len(tr), len(taken), format(round(total), ","), format(round(total - SEED), "+,"), 100 * (total / SEED - 1), neg, len(log), 100 * mdd, wins, 100 * wins / max(1, len(taken))))
    if detail:
        print("| 월 | 진입 체결 | 청산 체결 | 그 달 순수익(청산 기준) | 인출(30%) | 다음 달 시드 |\n|---|---|---|---|---|---|")
        for key, (P, a, out, base, p) in log.items():
            print("| %d년 %d월 | %d건 | %d건 | %s | %s | %s원 |" % (key[0], key[1], sum(ent[key]), cl[key], f(P), f(-out) if out else "0원", format(round(base), ",")))
    return log, total


def main():
    res = pickle.load(open(os.path.join(W, "capbt30_trades.pkl"), "rb"))
    ma, mt = res["MA"], res["MT"]
    a, _ = report("코인 MA 30분", ma)
    b, _ = report("코인 마켓트렌드 30분", mt)
    c, _ = report("MA + 마켓트렌드 함께", ma + mt)
    C.START = int(dt.datetime(2024, 12, 6, tzinfo=dt.timezone.utc).timestamp())
    pair = sorted(C.raw("U"), key=lambda x: x["t0"])
    d, _ = report("(비교) 후보1+4 짝", pair, detail=False)
    print("\n| 월 | MA | 마켓트렌드 | MA+MT | 후보1+4 |\n|---|---|---|---|---|")
    for k in months():
        g = lambda L: f(L[k][0]) if k in L else "-"
        print("| %d년 %d월 | %s | %s | %s | %s |" % (k[0], k[1], g(a), g(b), g(c), g(d)))


if __name__ == "__main__":
    main()
