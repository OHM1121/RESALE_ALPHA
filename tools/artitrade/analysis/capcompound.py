"""2026-12-06 (owner: 'seed 2,000,000 won, compounding, at most 2 positions at once, each entry = 1/2 of the whole seed: what are the monthly profits?').
Candidates 1 (short) + 4 (long) on ONE BTC 50-day line (U = Upbit KRW BTC, B = Binance BTCUSDT), 2025-01-01 .. 2026-11, one shared account: start 2,000,000 won; every entry takes 1/2 of the CURRENT realised equity (capped by the free cash); <= 2 positions open at once (both sleeves together), <= 2 entries a day; a position's profit = size x net return (shorts incl. funding and costs); the profit is booked at the exit day (monthly table by EXIT month) and the equity compounds. Same-day candidates are taken in the fixed list order of the coins; 500 random orders are printed as a range.
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, random, statistics, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capshort2 as S
import capproof as P
import capproof1 as P1
import capregime as R

SEED = 2000000
START = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())


def raw(option, stop_pct=None):
    ad = M.daily_all(); perp = S.load_perp()
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    p = perp["BTC"][0].set_index("d")["c"]; pma = p.rolling(50).mean()
    reg = {int(d): bool(k[d] > kma[d]) for d in k.index if not np.isnan(kma[d])} if option == "U" else {int(d): bool(p[d] > pma[d]) for d in p.index if not np.isnan(pma[d])}
    W = P.World(ad); W.up = reg
    for m, pc in W.coins.items():
        pc["up"] = np.array([reg.get(int(d), False) for d in pc["dd"]])
    lg = [dict(x, side="롱") for x in W.run(R.C4)]
    Pp = P1.prepare(perp)
    for coin, pc in Pp.items():
        pc["ok"]["BTC<50d"] = np.array([(not reg[int(d)]) if int(d) in reg else False for d in pc["dd"]])
    thr, trend, bn, brd, lim, stop = P1.KEY_S1; sh = []
    for coin, pc in Pp.items():
        ent = (pc["rsi"] > thr) & ~np.isnan(pc["rsi"])
        sh += [dict(x, side="숏", m=coin) for x in P1.eng(pc, ent, pc["ok"][bn] & pc["brd"], lim, stop_pct if stop_pct else stop)]
    return [x for x in lg + sh if x["t0"] >= START]


def simulate(trades, slots=2, frac=0.5, per_day=2):
    cash = float(SEED); E_cost = 0.0; openp = []; perday = collections.Counter(); taken = []; events = []; skipped = 0
    def settle(upto):
        nonlocal cash, E_cost, openp
        keep = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                cash += o["size"] + o["pnl"]; E_cost -= o["size"]; events.append((o["t1"], o["pnl"]))
            else:
                keep.append(o)
        openp = keep
    for x in trades:
        settle(x["t0"])
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day:
            skipped += 1; continue
        E = cash + E_cost
        size = min(frac * E, cash)
        if size <= 0:
            skipped += 1; continue
        cash -= size; E_cost += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o)
    settle(10 ** 12)
    return taken, events, cash, skipped


def monthly(taken, events):
    ent = collections.defaultdict(lambda: [0, 0]); cl = collections.Counter(); pn = collections.defaultdict(float)
    for o in taken:
        d = dt.datetime.fromtimestamp(o["t0"], dt.timezone.utc); ent[(d.year, d.month)][0 if o["side"] == "롱" else 1] += 1
    for t1, pnl in events:
        d = dt.datetime.fromtimestamp(t1, dt.timezone.utc); cl[(d.year, d.month)] += 1; pn[(d.year, d.month)] += pnl
    return ent, cl, pn


def main():
    for option, label in (("U", "업비트 BTC(원화) 50일선 하나로"), ("B", "바이낸스 BTC(USDT) 50일선 하나로")):
        tr = sorted(raw(option), key=lambda x: x["t0"])
        taken, events, final, skipped = simulate(tr)
        ent, cl, pn = monthly(taken, events)
        eq = SEED; peak = SEED; mdd = 0.0; neg = 0; worst = 0
        print("\n기준: " + label + " — 신호 %d건 중 진입 %d건, 건너뜀 %d건" % (len(tr), len(taken), skipped))
        print("| 월 | 롱 진입 | 숏 진입 | 청산 | 그 달 손익(청산 기준) | 월말 시드 |\n|---|---|---|---|---|---|")
        for y in (2025, 2026):
            for mo in range(1, 13):
                if (y, mo) > (2026, 11):
                    continue
                k = (y, mo); eq += pn[k]; peak = max(peak, eq); mdd = max(mdd, (peak - eq) / peak)
                neg += pn[k] < 0; worst = min(worst, pn[k])
                print("| %d년 %d월 | %d건 | %d건 | %d건 | %s원 | %s원 |" % (y, mo, ent[k][0], ent[k][1], cl[k], format(round(pn[k]), "+,"), format(round(eq), ",")))
        print("최종 %s원 (수익률 %+.1f%%), 월말 기준 최대 하락 %.1f%%, 손실 난 달 %d개월, 최악의 달 %s원, 진입 롱 %d건 숏 %d건" % (format(round(eq), ","), 100 * (eq / SEED - 1), 100 * mdd, neg, format(round(worst), ","), sum(1 for o in taken if o["side"] == "롱"), sum(1 for o in taken if o["side"] == "숏")))
        finals = []; rnd = random.Random(5)
        for _ in range(500):
            t2 = list(tr); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"])
            finals.append(simulate(t2)[2])
        finals.sort()
        print("같은 날 후보를 무작위로 고른 500번의 최종 자산: 중앙값 %s원, 5%% %s원, 95%% %s원" % (format(round(statistics.median(finals)), ","), format(round(finals[25]), ","), format(round(finals[475]), ",")))


def scenarios():
    """size and short-stop comparison on the Upbit line, 2 slots, compounding."""
    base = {}
    for stop in (None, 15, 10):
        base[stop] = sorted(raw("U", stop), key=lambda x: x["t0"])
    print("| 시나리오 | 최종 자산 | 수익률 | 월말 최대 하락 | 손실 난 달 | 최악의 달 | 진입 | 무작위 순서 중앙값 |\n|---|---|---|---|---|---|---|---|")
    for stop in (None, 15, 10):
        for frac, lab in ((0.5, "1/2"), (1 / 3, "1/3"), (0.25, "1/4")):
            tr = base[stop]
            taken, events, final, skipped = simulate(tr, slots=2, frac=frac)
            ent, cl, pn = monthly(taken, events)
            eq = SEED; peak = SEED; mdd = 0.0; neg = 0; worst = 0
            for y in (2025, 2026):
                for mo in range(1, 13):
                    if (y, mo) > (2026, 11):
                        continue
                    k = (y, mo); eq += pn[k]; peak = max(peak, eq); mdd = max(mdd, (peak - eq) / peak); neg += pn[k] < 0; worst = min(worst, pn[k])
            finals = []; rnd = random.Random(5)
            for _ in range(300):
                t2 = list(tr); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"]); finals.append(simulate(t2, slots=2, frac=frac)[2])
            print("| 숏 손절 %s · 1진입 시드의 %s | %s원 | %+.1f%% | %.1f%% | %d개월 | %s원 | %d건 | %s원 |" % ("없음" if not stop else "%d%%" % stop, lab, format(round(eq), ","), 100 * (eq / SEED - 1), 100 * mdd, neg, format(round(worst), ","), len(taken), format(round(statistics.median(finals)), ",")))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "scen":
        scenarios()
    else:
        main()
