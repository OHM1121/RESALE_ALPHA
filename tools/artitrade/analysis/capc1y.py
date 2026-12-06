"""2026-12-06 (owner: 'candidate 1 only, 2024, seed 500 (= 5,000,000 won), compounding, 30 % withdrawal'). Candidate 1 (short) alone for the entries of 2024-01-01 .. 2024-12-31; account of 5,000,000 won, each entry 1/5 of the account at the start of the month, <= 5 positions, <= 2 entries a day, 30 % of a positive month profit withdrawn at the month end (70 % stays), a loss stays; profit booked at the exit day (positions still open on 2024-12-31 are closed by their own rule and settled in the final account). Line: U = Upbit KRW BTC 50-day average (as in capfinal.py), B = Binance BTCUSDT 50-day average (the line candidate 1 was found with). Costs as in capfinal.py. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, random, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C
import capwithdraw as WD
import capfinal as F

SEED = F.SEED
END = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())


def run(option):
    C.START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    tr = sorted([x for x in C.raw(option) if x["side"] == "숏" and x["t0"] < END], key=lambda x: x["t0"])
    taken, log, total, pool, acct, ent, cl = WD.simulate(tr, keep=0.70, frac=0.2, slots=5, first=(2024, 1), last=(2024, 12))
    return tr, taken, log, total, pool, acct, ent, cl


def main():
    f = lambda v: format(round(v), "+,") + "원"
    for option, label in (("U", "업비트 BTC 50일선"), ("B", "바이낸스 BTC 50일선(후보1을 찾은 기준)")):
        tr, taken, log, total, pool, acct, ent, cl = run(option)
        print("\n기준: %s — 숏 신호 %d건 중 진입 %d건" % (label, len(tr), len(taken)))
        print("| 월 | 숏 진입 | 청산 | 그 달 순수익(청산 기준) | 인출(30%) | 다음 달 시드 | 인출 누계 |\n|---|---|---|---|---|---|---|")
        for key, (P, added, out, base, p) in log.items():
            print("| %d년 %d월 | %d건 | %d건 | %s | %s | %s원 | %s원 |" % (key[0], key[1], ent[key][1], cl[key], f(P), f(-out) if out else "0원", format(round(base), ","), format(round(p), ",")))
        yp = sum(v[0] for v in log.values()); neg = sum(1 for v in log.values() if v[0] < 0)
        print("2024년 순수익 합 %s, 인출 합 %s원, 최종 계좌 %s원 + 인출 %s원 = 총 %s원 (%+.1f%%), 손실 난 달 %d개월 / %d개월, 연말 이후 청산분 포함" % (f(yp), format(round(pool), ","), format(round(acct), ","), format(round(pool), ","), format(round(total), ","), 100 * (total / SEED - 1), neg, len(log)))
        finals = []; rnd = random.Random(5)
        for _ in range(300):
            t2 = list(tr); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"]); finals.append(WD.simulate(t2, keep=0.70, frac=0.2, slots=5, first=(2024, 1), last=(2024, 12))[2])
        finals.sort()
        print("같은 날 후보를 무작위로 고른 300번의 총자산: 중앙값 %s원, 5%% %s원, 95%% %s원" % (format(round(statistics.median(finals)), ","), format(round(finals[15]), ","), format(round(finals[285]), ",")))
        print("신호가 나온 날 %d일, 평균 수익 %+.2f%%" % (len({x["t0"] // 86400 for x in tr}), statistics.mean(x["r"] for x in tr) if tr else 0))


if __name__ == "__main__":
    main()
