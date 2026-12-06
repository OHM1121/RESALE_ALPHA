"""2026-12-06 (owner 'yes'): close a short at the next open when BTC (Upbit KRW) closes above its 50-day line during the hold (A) or at least 2 % above it (B); entries as candidate 1 (Upbit line). Long sleeve unchanged. Accounts: (1) candidate 1 alone, 5,000,000 won, 1/4 per position, <= 4 positions, compounding, no withdrawal; (2) candidates 1 + 4, 5,000,000 won, 1/5, <= 5 positions, 30 % of a positive month withdrawn. 2024-01 .. 2026-11, costs and funding as capfinal.py. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections, statistics, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capmasters as M
import capshort2 as S
import capproof as P
import capproof1 as P1
import capcompound as C
import capwithdraw as WD
import capfinal as F

SEED = F.SEED


def shorts(kill_gap):
    ad = M.daily_all(); perp = S.load_perp()
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    reg = {int(d): bool(k[d] > kma[d]) for d in k.index if not np.isnan(kma[d])}
    kill = None
    if kill_gap is not None:
        kill = {int(d): bool(k[d] > kma[d] * (1 + kill_gap / 100.0)) for d in k.index if not np.isnan(kma[d])}
    Pp = P1.prepare(perp)
    for coin, pc in Pp.items():
        pc["ok"]["BTC<50d"] = np.array([(not reg[int(d)]) if int(d) in reg else False for d in pc["dd"]])
    thr, trend, bn, brd, lim, stop = P1.KEY_S1; sh = []; st = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    for coin, pc in Pp.items():
        ent = (pc["rsi"] > thr) & ~np.isnan(pc["rsi"])
        sh += [dict(x, side="숏", m=coin) for x in P1.eng(pc, ent, pc["ok"][bn] & pc["brd"], lim, stop, kill=kill) if x["t0"] >= st]
    return sorted(sh, key=lambda x: x["t0"])


def acct(tr, keep, frac, slots):
    taken, log, total, pool, acc, ent, cl = WD.simulate(tr, keep=keep, frac=frac, slots=slots, first=(2024, 1), last=(2026, 11))
    yp = collections.defaultdict(float)
    for (y, m), v in log.items():
        yp[y] += v[0]
    peak = SEED; mdd = 0.0
    for k_, (Pm, a, o, b, p) in log.items():
        w = b + p; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    worst = min(x["r"] for x in tr)
    return len(taken), total, yp, sum(1 for v in log.values() if v[0] < 0), mdd, worst


def main():
    C.START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    longs = [x for x in C.raw("U") if x["side"] == "롱"]
    variants = [("지금 규칙(고정)", None), ("A: BTC 종가가 50일선 위로 올라오면 다음 시가에 청산", 0.0), ("B: BTC 종가가 50일선 2% 위로 올라오면 청산", 2.0)]
    print("| 숏 청산 규칙 | 숏 신호 | 숏 평균 수익 | 숏 최악 거래 | 후보1 단독 최종 | 수익률 | 손실 난 달 | 최대 하락 | 후보1+4 최종 | 수익률 | 손실 난 달 | 최대 하락 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, g in variants:
        sh = shorts(g)
        n1, t1, y1, neg1, md1, w1 = acct(sh, 1.0, 0.25, 4)
        both = sorted(sh + longs, key=lambda x: x["t0"])
        n2, t2, y2, neg2, md2, w2 = acct(both, 0.70, 0.2, 5)
        print("| %s | %d건 | %+.2f%% | %+.1f%% | %s원 | %+.1f%% | %d개월 | %.1f%% | %s원 | %+.1f%% | %d개월 | %.1f%% |" % (name, len(sh), statistics.mean(x["r"] for x in sh), w1, format(round(t1), ","), 100 * (t1 / SEED - 1), neg1, 100 * md1, format(round(t2), ","), 100 * (t2 / SEED - 1), neg2, 100 * md2))
        print("   연도별 순수익(후보1 단독): 2024 %s, 2025 %s, 2026 %s / (후보1+4): 2024 %s, 2025 %s, 2026 %s" % tuple(format(round(v), "+,") for v in (y1[2024], y1[2025], y1[2026], y2[2024], y2[2025], y2[2026])))
        big = [x for x in sh if x["r"] <= -6]
        print("   큰 손실(-6%% 이하) 숏 %d건, 그 손실 합 %+.1f%%p, 이익 거래 %d건 합 %+.1f%%p" % (len(big), sum(x["r"] for x in big), sum(1 for x in sh if x["r"] > 0), sum(x["r"] for x in sh if x["r"] > 0)))


if __name__ == "__main__":
    main()
