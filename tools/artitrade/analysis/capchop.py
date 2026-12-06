"""2026-12-06 (owner: 'yes'): candidate 3 with a 'no new start while BTC chops around its 50-day average' rule: a new anchor starts only if BTC crossed its 50-day average fewer than K times (up or down, hourly closes) in the last L days.
Everything else as candidate 3 (25 coins, 5 tranches, 8 % spacing, +8 % take over the average cost, everything sold when BTC closes below its 50-day average). Seed 2,000,000 won. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capgrid as G
SEED = 2000000


def main():
    G.init()
    n = 18500
    ts = [r[0] for r in G.COINS["KRW-BTC"]]
    g = G.GATE["BTC>50d"]
    cross = np.zeros(n, int); cross[1:] = (g[1:] != g[:-1]).astype(int)
    cs = np.cumsum(cross)
    idx = lambda y, m: int(np.searchsorted(ts, int(dt.datetime(y, m, 1, tzinfo=dt.timezone.utc).timestamp())))
    a25, b25, a26, b26 = idx(2025, 1), idx(2026, 1) - 1, idx(2026, 1), min(idx(2026, 12) - 1, n - 1)
    print("| 규칙 | 2년 전체 | 2025년 | 2026년(11월까지) | 시작한 사이클 | 최대 평가손실 |")
    print("|---|---|---|---|---|---|")
    for L, K in ((0, 0), (3, 2), (7, 2), (7, 3), (14, 2), (14, 3), (14, 4), (30, 3), (30, 5)):
        if L == 0:
            gate = g
        else:
            w = L * 24
            recent = np.zeros(n, int); recent[w:] = cs[w:] - cs[:-w]
            gate = g & (recent < K)
        G.GATE["x"] = gate
        tot = None; starts = 0
        for m, rows in G.COINS.items():
            eq, _ = G.sim_coin(rows, G.E.coin_cost(m, -1.0) / 200.0, 5, 8, 8, "avg", gate, None, G.XFLAT["BTC<50d"])
            tot = eq if tot is None else tot + eq
        port = tot / len(G.COINS); pk = np.maximum.accumulate(port)
        starts = int((gate[1:] & ~gate[:-1]).sum())
        lab = "없음(지금)" if L == 0 else "최근 %d일 안에 50일선을 %d번 이상 넘나들면 시작 안 함" % (L, K)
        print("| %s | %s원 | %s원 | %s원 | 시작 가능 전환 %d회 | %.1f%% |" % (lab, format(round((port[-1] - 1) * SEED), "+,"), format(round((port[b25] - port[a25]) * SEED), "+,"), format(round((port[b26] - port[a26]) * SEED), "+,"), starts, 100 * float(((port - pk) / pk).min())))


if __name__ == "__main__":
    main()
