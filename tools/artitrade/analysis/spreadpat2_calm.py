"""spreadpat2 follow-up: does a spread spike warn BEFORE the price starts to move? Only windows where the price was still quiet (range of the last 5 min <= 0.3 %), top 3 % of the 2-min max spread
(and, as the true lead test, of the spread in the window 5..2 min ago only). Event = >= 2 % / 3 % / 4 % move (either direction) within 1 / 3 / 5 / 10 min. Args: AI_RESEARCH dbs."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spreadpat2 as sp2


def main(paths):
    allr = []
    for p in paths:
        allr += sp2.build(sp2.load(p))
    calm = [r for r in allr if r[2] <= 0.3]
    print("windows %d, price-quiet windows (5-min range <= 0.3 %%) %d" % (len(allr), len(calm)))
    for n in ("2min: max spread (x median)", "5min: max spread (x median)"):
        vals = [r[1][n] for r in calm]
        hi = sp2.q(vals, 0.97)
        top = [r for r in calm if r[1][n] >= hi]
        rest = [r for r in calm if r[1][n] < hi]
        print("== quiet price + top 3 %% of '%s' (>= %.1f x median): %d windows" % (n, hi, len(top)))
        for H in sp2.HS:
            for T in sp2.TS:
                f = lambda xs: 100 * sum(1 for r in xs if r[3][H][0] >= T or r[3][H][1] <= -T) / max(1, len(xs))
                a = sum(1 for r in top if r[3][H][0] >= T or r[3][H][1] <= -T)
                print("   within %2d min >= %.0f %%: after spike %5.2f %% (%d events of %d) | other quiet windows %5.2f %%" % (H, T, f(top), a, len(top), f(rest)))


if __name__ == "__main__":
    main(sys.argv[1:])
