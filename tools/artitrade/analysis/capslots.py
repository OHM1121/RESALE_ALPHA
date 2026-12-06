"""2026-12-06 (owner: 'while holding, a signal on another coin cannot be entered - is that counted in the profit?'). Yes: capnew2.book() skips an entry when 4 positions are open or 2 entries were already taken that day. This script shows the size of the skipping and how much the arbitrary choice among same-day candidates matters.
Per candidate: all signals (no limit, 25 % each) vs the capital-limited book (<= 2 a day, <= 4 open) vs 500 random orders of the candidates inside the same day (stable sort by entry day after a shuffle). Seed 2,000,000 won, 500,000 won per entry. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, pickle, random, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capnew2 as N
import capproof as P
import capproof1 as P1

SEED = 2000000


def report(name, tr):
    allp = sum(0.25 * SEED * x["r"] / 100 for x in tr)
    tk = N.book(list(tr)); pnl = sum(x["pnl"] for x in tk) / 200 * SEED
    outs = []; rnd = random.Random(11)
    for _ in range(500):
        t2 = list(tr); rnd.shuffle(t2)
        t2.sort(key=lambda x: x["t0"])                              # stable: the shuffled order decides inside a day
        outs.append(sum(x["pnl"] for x in N.book(t2)) / 200 * SEED)
    outs.sort()
    taken_keys = {(x["t0"], x["t1"], x.get("m"), x["r"]) for x in tk}
    skipped = [x for x in tr if (x["t0"], x["t1"], x.get("m"), x["r"]) not in taken_keys]
    print("%s: signals-as-trades %d, taken by the book %d, skipped %d (%.0f %%); profit if every signal could be entered %s원; book %s원; random order inside a day: median %s원, 5 %% %s원, 95 %% %s원" % (
        name, len(tr), len(tk), len(skipped), 100.0 * len(skipped) / len(tr), format(round(allp), ","), format(round(pnl), ","), format(round(statistics.median(outs)), ","), format(round(outs[25]), ","), format(round(outs[475]), ",")))
    if skipped:
        print("   mean return per trade: taken %+.2f %%, skipped %+.2f %%" % (statistics.mean(x["r"] for x in tk), statistics.mean(x["r"] for x in skipped)))


def main():
    W = P.World(M.daily_all())
    report("candidate 4", W.run((20, 150, 6, 4, "ma5")))
    res = pickle.load(open(os.path.join(M.W, "capshort2_trades.pkl"), "rb"))
    report("candidate 1", res[P1.KEY_S1])


if __name__ == "__main__":
    main()
