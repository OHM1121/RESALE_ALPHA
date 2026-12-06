"""2026-12-06 (owner: 'show how much the profit AND the loss decrease when the filter is applied'). Pair account of candidates 1 + 4 (417 signals, Upbit line, 5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, compounding with 30 % of a positive month withdrawn, 2024-01 .. 2026-11): for the filters of capmonthloss2.py the sum of the profit trades, the sum of the losing trades (won, realised), net profit, and the same by month (profit months / losing months), plus what the filter removed. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capmonthloss as L
import capmonthloss2 as L2

SEED = L.SEED


def figures(df, keep=None):
    d = df if keep is None else df[keep]
    taken, log, total = L.sim(L.to_trades(d))
    gp = sum(o["pnl"] for o in taken if o["pnl"] > 0); gl = sum(o["pnl"] for o in taken if o["pnl"] < 0)
    mp = sum(v[0] for v in log.values() if v[0] > 0); ml = sum(v[0] for v in log.values() if v[0] < 0)
    return dict(n=len(taken), w=sum(1 for o in taken if o["pnl"] > 0), l=sum(1 for o in taken if o["pnl"] < 0), gp=gp, gl=gl, net=gp + gl, mp=mp, ml=ml, mneg=sum(1 for v in log.values() if v[0] < 0), total=total, removed=len(df) - len(d))


def main():
    df = L.load()
    b = figures(df)
    f = lambda v: format(round(v), ",") + "원"
    s = lambda v: format(round(v), "+,") + "원"
    print("기준(필터 없음): 진입 %d건 (이익 %d건 / 손실 %d건), 이익 거래 합 %s, 손실 거래 합 %s, 순수익 %s, 이익 난 달 합 %s, 손실 난 달 합 %s (%d개월), 최종 총자산 %s" % (b["n"], b["w"], b["l"], s(b["gp"]), s(b["gl"]), s(b["net"]), s(b["mp"]), s(b["ml"]), b["mneg"], f(b["total"])))
    print("\n| 필터 | 진입 | 이익 거래 합 | 이익 감소 | 손실 거래 합 | 손실 감소 | 순수익 | 순수익 변화 | 이익 난 달 합 | 손실 난 달 합 | 손실 난 달 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    print("| 필터 없음 | %d건 | %s | - | %s | - | %s | - | %s | %s | %d개월 |" % (b["n"], s(b["gp"]), s(b["gl"]), s(b["net"]), s(b["mp"]), s(b["ml"]), b["mneg"]))
    for name, (feat, q, op) in (("고립 신호 제외 (롱 3개 이하, 숏 1개)", ("cluster", 10, "<=")), ("2일 RSI 상위 20% 제외", ("rsi2", 80, ">=")), ("시장 폭 좁은 날 제외 (롱 12개 이하, 숏 8개 이하)", ("breadth", 20, "<="))):
        keep, cuts = L2.mask(df, feat, q, op)
        x = figures(df, keep)
        print("| %s | %d건 | %s | %s | %s | %s | %s | %s | %s | %s | %d개월 |" % (name, x["n"], s(x["gp"]), s(x["gp"] - b["gp"]), s(x["gl"]), s(x["gl"] - b["gl"]), s(x["net"]), s(x["net"] - b["net"]), s(x["mp"]), s(x["ml"]), x["mneg"]))
        rem = df[[not k for k in keep]]
        print("   (제외된 신호 %d건: 신호 수익률 합 %+.1f%%p, 이익 신호 %d건 %+.1f%%p, 손실 신호 %d건 %+.1f%%p, 큰 손실(-6%% 이하) %d건)" % (len(rem), rem["r"].sum(), (rem["r"] > 0).sum(), rem.loc[rem["r"] > 0, "r"].sum(), (rem["r"] <= 0).sum(), rem.loc[rem["r"] <= 0, "r"].sum(), (rem["r"] <= -6).sum()))


if __name__ == "__main__":
    main()
