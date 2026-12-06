"""Second part of capmonthloss.py: robustness of the best candidate filters (age and weekday excluded: 'age' is the time since the data series started, i.e. a calendar proxy): the month circuit breakers and two-strike pauses, hold-out by year, random thinning null (same number of trades removed at random, 300 draws, losing months)."""
import os, sys, random, collections, statistics, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capmonthloss as L

SEED = L.SEED


def mask(df, f, q, op):
    cuts = {s: np.nanpercentile(df.loc[df["side"] == s, f].values, q) for s in ("롱", "숏")}
    keep = []
    for x in df.itertuples():
        v = getattr(x, f); c = cuts[x.side]
        keep.append(True if (v is None or np.isnan(v)) else (not ((v >= c) if op == ">=" else (v <= c))))
    return keep, cuts


def line(name, st, removed):
    return "| %s | %d건 | %d건 | %s원 | %+.1f%% | %d개월 | %s원 | %.1f%% | %d / %d / %d |" % (name, removed, st["n"], format(round(st["total"]), ","), 100 * (st["total"] / SEED - 1), st["neg"], format(round(st["negsum"]), ","), 100 * st["mdd"], st["yneg"][2024], st["yneg"][2025], st["yneg"][2026])


def main():
    df = L.load(); tr = L.to_trades(df); b = L.stats(tr)
    print("| 규칙 | 제외 | 진입 | 최종 총자산 | 수익률 | 손실 난 달 | 손실 달 합계 | 최대 하락 | 연도별 손실 난 달 |\n|---|---|---|---|---|---|---|---|---|")
    print(line("필터 없음", b, 0))
    for Y in (1, 2, 3, 5):
        print(line("월 손실이 월초 계좌의 %d%%에 닿으면 그 달 신규 진입 중단" % Y, L.stats(tr, breaker=Y / 100.0), 0))
    for Nd in (3, 5, 10):
        print(line("연속 2번 손실 청산 뒤 %d일 신규 진입 중단" % Nd, L.stats(tr, strike=Nd), 0))
    cands = [("cluster", 10, "<="), ("rsi2", 80, ">="), ("breadth", 20, "<="), ("vol14", 40, "<="), ("ret3", 50, "<=")]
    detail = {}
    for f, q, op in cands:
        keep, cuts = mask(df, f, q, op)
        kept = df[keep]; st = L.stats(L.to_trades(kept)); removed = len(df) - len(kept)
        detail[(f, q, op)] = (st, removed, cuts)
        print(line("%s %s %d%%분위(롱 %.2f / 숏 %.2f) 제외" % (f, op, q, cuts["롱"], cuts["숏"]), st, removed))
    print("\n연도별(2024 / 2025 / 2026) 그 해의 월 손익 합 기준선 → 필터 (손실 난 달):")
    base_y = collections.defaultdict(float)
    for k, v in b["log"].items():
        base_y[k[0]] += v[0]
    print("  기준: " + ", ".join("%d %s원 (%d개월)" % (y, format(round(base_y[y]), "+,"), b["yneg"][y]) for y in (2024, 2025, 2026)))
    for key, (st, removed, cuts) in detail.items():
        yy = collections.defaultdict(float)
        for k, v in st["log"].items():
            yy[k[0]] += v[0]
        print("  %s: " % (key,) + ", ".join("%d %s원 (%d개월)" % (y, format(round(yy[y]), "+,"), st["yneg"][y]) for y in (2024, 2025, 2026)))
    # random thinning null
    rnd = random.Random(9)
    for key in [("cluster", 10, "<="), ("breadth", 20, "<="), ("rsi2", 80, ">=")]:
        st, removed, cuts = detail[key]
        negs = []; totals = []
        for _ in range(300):
            idx = set(rnd.sample(range(len(df)), len(df) - removed))
            kept = df.iloc[sorted(idx)]
            s2 = L.stats(L.to_trades(kept)); negs.append(s2["neg"]); totals.append(s2["total"])
        print("무작위로 같은 수(%d건)를 뺀 300번: 손실 난 달 중앙값 %d개월, 5%% %d개월, 최소 %d개월; 이 필터 %d개월 (이하인 비율 %.1f%%); 최종 자산 중앙값 %s원" % (removed, statistics.median(negs), sorted(negs)[15], min(negs), st["neg"], 100 * np.mean(np.array(negs) <= st["neg"]), format(round(statistics.median(totals)), ",")))


if __name__ == "__main__":
    main()
