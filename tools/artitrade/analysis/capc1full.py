"""2026-12-06 (owner: 'candidate 1 only, 2024-2026 monthly profit, seed 500 (= 5,000,000 won), compounding, 1/4 per position'). Candidate 1 (short) alone, entries 2024-01-01 .. 2026-11; account 5,000,000 won; each entry = 1/4 of the account at the START of the month (capped by free cash); at most 4 positions open (4 x 1/4 = 100 %); at most 2 new entries a day; all profit stays in the account (no withdrawal; a 30 %-withdrawal total is printed for comparison); profit booked at the exit day, month table by exit month. Line: U = Upbit KRW BTC 50-day average, B = Binance BTCUSDT 50-day average (candidate 1's own). Costs and funding as capfinal.py. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, random, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C
import capwithdraw as WD
import capfinal as F

SEED = F.SEED


def run(option, keep=1.0):
    C.START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    tr = sorted([x for x in C.raw(option) if x["side"] == "숏"], key=lambda x: x["t0"])
    return tr, WD.simulate(tr, keep=keep, frac=0.25, slots=4, first=(2024, 1), last=(2026, 11))


def main():
    f = lambda v: format(round(v), "+,") + "원"
    for option, label in (("U", "업비트 BTC 50일선"), ("B", "바이낸스 BTC 50일선(후보1 본래 기준)")):
        tr, (taken, log, total, pool, acct, ent, cl) = run(option)
        print("\n기준: %s — 숏 신호 %d건 중 진입 %d건" % (label, len(tr), len(taken)))
        print("| 월 | 숏 진입 | 청산 | 그 달 순수익(청산 기준) | 월말 시드 |\n|---|---|---|---|---|")
        yp = collections.defaultdict(float); eq = SEED; peak = SEED; mdd = 0.0
        for key, (P, added, out, base, p) in log.items():
            yp[key[0]] += P
            eq = base; peak = max(peak, eq); mdd = max(mdd, (peak - eq) / peak)
            print("| %d년 %d월 | %d건 | %d건 | %s | %s원 |" % (key[0], key[1], ent[key][1], cl[key], f(P), format(round(base), ",")))
        neg = sum(1 for v in log.values() if v[0] < 0)
        print("연도별 순수익: " + ", ".join("%d년 %s" % (y, f(v)) for y, v in sorted(yp.items())))
        print("최종 %s원 (수익률 %+.1f%%), 진입 %d건, 손실 난 달 %d개월 / %d개월, 월말 기준 최대 하락 %.1f%%" % (format(round(total), ","), 100 * (total / SEED - 1), len(taken), neg, len(log), 100 * mdd))
        finals = []; rnd = random.Random(5)
        for _ in range(300):
            t2 = list(tr); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"])
            finals.append(WD.simulate(t2, keep=1.0, frac=0.25, slots=4, first=(2024, 1), last=(2026, 11))[2])
        finals.sort()
        print("같은 날 후보를 무작위로 고른 300번의 최종 자산: 중앙값 %s원, 5%% %s원, 95%% %s원" % (format(round(statistics.median(finals)), ","), format(round(finals[15]), ","), format(round(finals[285]), ",")))
        w = WD.simulate(tr, keep=0.70, frac=0.25, slots=4, first=(2024, 1), last=(2026, 11))
        print("(비교) 월말에 순수익의 30%%를 인출하면: 총 %s원 (계좌 %s원 + 인출 %s원)" % (format(round(w[2]), ","), format(round(w[4]), ","), format(round(w[3]), ",")))


if __name__ == "__main__":
    main()
