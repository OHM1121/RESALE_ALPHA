"""2026-12-06 (owner: 'seed 5,000,000 won, one position at most 1/5 of the whole seed, withdraw 30 % of each month's net profit at month end, monthly profits for 2024-2026; are slippage, fees and tax included?').
Candidates 1 (short) + 4 (long) on ONE BTC 50-day line (Upbit KRW BTC), one shared account. Rules unchanged from capcompound.py / capwithdraw.py except: seed 5,000,000 won; each entry = 1/5 of the account equity at the START of the month (capped by free cash); at most 5 positions open at once (5 x 1/5 = 100 %); at most 2 new entries a day; at every month end 30 % of a positive month profit is withdrawn (70 % stays), a loss stays in the account.
Costs inside every trade return: long = Upbit fee 0.10 % round trip + the coin's own order-book spread (median of 3 snapshots, 0.30 % default) + 0.1 % exit slippage; short = Binance perp taker 0.055 % x 2 + slippage 0.05 % x 2 = 0.21 % + the REALISED 8-hour funding of the days held. Tax: NOT included (printed separately as a sensitivity).
Env ARTITRADE_ANALYSIS_WORK = ARTITRADE_ANALYSIS_WORK2 = the data dir (ana3y = from 2024-01). Args: [start YYYY-MM-DD]"""
import os, sys, random, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C
import capwithdraw as WD

SEED = 5000000
WD.SEED = SEED; C.SEED = SEED


def run(start, withdraw=0.30, frac=0.2, slots=5):
    st = int(dt.datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())
    C.START = st
    tr = sorted(C.raw("U"), key=lambda x: x["t0"])
    return tr


def months(first, last):
    out = []; y, m = first
    while (y, m) <= last:
        out.append((y, m)); m += 1
        if m == 13:
            y += 1; m = 1
    return out


def main():
    start = sys.argv[1] if len(sys.argv) > 1 else "2024-01-01"
    d0 = dt.datetime.strptime(start, "%Y-%m-%d"); first = (d0.year, d0.month)
    tr = run(start)
    allm = [m for m in months(first, (2026, 11))]
    res = WD.simulate(tr, keep=0.70, frac=0.2, slots=5, first=first, last=(2026, 11))
    taken, log, total, pool, acct, ent, cl = res
    f = lambda v: format(round(v), "+,") + "원"
    print("신호 %d건 중 진입 %d건 (롱 %d건, 숏 %d건)" % (len(tr), len(taken), sum(1 for o in taken if o["side"] == "롱"), sum(1 for o in taken if o["side"] == "숏")))
    print("| 월 | 롱 진입 | 숏 진입 | 청산 | 그 달 순수익(청산 기준) | 인출(30%) | 다음 달 시드 | 인출 누계 |\n|---|---|---|---|---|---|---|---|")
    yearP = collections.defaultdict(float); yearW = collections.defaultdict(float)
    for key in allm:
        if key not in log:
            continue
        P, added, out, base, p = log[key]
        yearP[key[0]] += P; yearW[key[0]] += out
        print("| %d년 %d월 | %d건 | %d건 | %d건 | %s | %s | %s원 | %s원 |" % (key[0], key[1], ent[key][0], ent[key][1], cl[key], f(P), f(-out) if out else "0원", format(round(base), ","), format(round(p), ",")))
    for y in sorted(yearP):
        print("**%d년**: 순수익 %s, 인출 %s" % (y, f(yearP[y]), f(-yearW[y]) if yearW[y] else "0원"))
    neg = sum(1 for v in log.values() if v[0] < 0)
    print("최종: 계좌 %s원 + 인출한 돈 %s원 = 총 %s원 (수익률 %+.1f%%), 손실 난 달 %d개월 / %d개월" % (format(round(acct), ","), format(round(pool), ","), format(round(total), ","), 100 * (total / SEED - 1), neg, len(log)))
    peak = SEED; mdd = 0.0
    for key in allm:
        if key in log:
            P, added, out, base, p = log[key]; w = base + p; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    print("총자산 월말 기준 최대 하락 %.1f%%" % (100 * mdd))
    finals = []; rnd = random.Random(5)
    for _ in range(300):
        t2 = list(tr); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"]); finals.append(WD.simulate(t2, keep=0.70, frac=0.2, slots=5, first=first, last=(2026, 11))[2])
    finals.sort()
    print("같은 날 후보를 무작위로 고른 300번의 총자산: 중앙값 %s원, 5%% %s원, 95%% %s원" % (format(round(statistics.median(finals)), ","), format(round(finals[15]), ","), format(round(finals[285]), ",")))
    tax = 0.0
    for y in sorted(yearP):
        taxable = max(0.0, yearP[y] - 2500000.0); tax += 0.22 * taxable
        print("  (참고) %d년 연 순수익 %s → 가상자산 과세(공제 2,500,000원, 22%%)를 가정하면 세금 %s원" % (y, f(yearP[y]), format(round(0.22 * taxable), ",")))
    print("  (참고) 세 해 합계 세금 가정 %s원 → 총자산 %s원" % (format(round(tax), ","), format(round(total - tax), ",")))


if __name__ == "__main__":
    main()
