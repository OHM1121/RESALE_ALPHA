"""2026-12-06 (owner: 'find a protection for candidate 6 when the bear market keeps falling', R26 / R27). Candidate 6 = long below the BTC 50-day line (RSI(2) < 10, >= 6 coins down >= 5 %, buy limit 8 % below the close, exit close > MA5 / day 10) in the 스와핑 account (rule C of capwdtrade.sim,
2,000,000 won, 30 % of every winning trade withdrawn, 1/5 of the account per entry, 2024-01 .. 2026-12-05). Pre-registered guards (all use information known at the signal close): streak of panic days, BTC distance below its 50-day line, BTC 5-day return, the coin's 7-day
return, the coin's age in the data, a cool-down after a candidate-6 loser, a hard stop, a shorter time exit. R26 per guard: profit given up (winners removed), loss avoided (losers removed), net in won, and the account re-run (slots freed)."""
import os, sys, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import capoverlay as O
T = O.T
f = lambda v: format(round(v), "+,")


def build(W, reg_unused=None):
    btc = W.coins["KRW-BTC"]; bd = {int(d): i for i, d in enumerate(btc["dd"])}
    return btc, bd


def signals(W, thr=10, B=6, lim=8, hold=10, stop=None, ex="ma5", through=0.4):
    btc, bd = build(W)
    out = []
    for m, p in W.coins.items():
        dd, o, h, l, c, cost = p["dd"], p["o"], p["h"], p["l"], p["c"], p["cost"]; n = len(dd)
        cnt = p["cnt"]
        ent = (p["rsi"] < thr) & ~np.isnan(p["rsi"]) & p["dn"] & (cnt >= B)
        free = 0
        for i in np.flatnonzero(ent):
            if i < 1 or i > n - 3 or i < free:
                continue
            j0 = i + 1
            if dd[j0] - dd[i] != 1:
                continue
            lp = c[i] * (1 - lim / 100)
            if l[j0] > lp * (1 - through / 100):
                continue
            e = min(lp, o[j0]); res = None; kind = "TIME"
            for j in range(j0, min(n, j0 + hold)):
                if stop is not None and l[j] <= e * (1 - stop / 100):
                    px = min(o[j], e * (1 - stop / 100)) if j > j0 else e * (1 - stop / 100)
                    res = (px, j); kind = "STOP"; break
                if j > j0 and p["ex"][ex][j - 1]:
                    res = (o[j], j); kind = "MA5"; break
            if res is None:
                j = min(n, j0 + hold) - 1; res = (c[j], j)
            px, j = res
            r = 100 * (px / e - 1) - cost - 0.1 - (0.2 if kind == "STOP" else 0.0)
            k = 0
            while i - k >= 0 and cnt[i - k] >= B and p["dn"][i - k]:
                k += 1
            bi = bd.get(int(dd[i])); b5 = bd.get(int(dd[i]) - 5)
            bdist = (btc["c"][bi] / btc["ma50"][bi] - 1) * 100 if bi is not None and btc["ma50"][bi] == btc["ma50"][bi] else None
            b5r = (btc["c"][bi] / btc["c"][b5] - 1) * 100 if bi is not None and b5 is not None else None
            out.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=r, m=m, side="LB", streak=k, bdist=bdist, b5r=b5r, r7=((c[i] / c[i - 7] - 1) * 100 if i >= 7 else 0.0), age=i, kind=kind))
            free = j + 1
    return [x for x in out if x["t0"] >= O.START]


def account(pair, extra):
    tr = sorted(pair + extra, key=lambda x: x["t0"])
    taken, log, total, pool, cash, ent, cl = T.sim(tr, "C", last=(2026, 12))
    neg = sum(1 for v in log.values() if v[0] < 0)
    peak = O.SEED; mdd = 0.0
    for k, v in log.items():
        w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    yr = collections.defaultdict(float)
    for o in taken:
        if o.get("side") == "LB": yr[T.ym(o["t1"])[0]] += o["pnl"]
    dec = sum(o["pnl"] for o in taken if o.get("side") == "LB" and T.ym(o["t1"]) == (2026, 12))
    return dict(total=total, neg=neg, mdd=mdd, yr=dict(yr), dec=dec, taken=taken, n=sum(1 for o in taken if o.get("side") == "LB"))


def main():
    ad, W, Pp, reg = O.ctx()
    pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
    sig = signals(W)
    print("BTC 일봉 시작", dt.datetime.fromtimestamp(int(W.coins["KRW-BTC"]["dd"][0]) * 86400, dt.timezone.utc).date(), "신호 거래", len(sig))
    base = account(pair, sig)
    solo = {id(o): o for o in base["taken"]}
    print("기준 A(규칙C): 최종 %s원, 손실월 %d, 최대하락 %.1f%%, 후보6 %d건, 연도별 %s, 2026-12 %s원" % (format(round(base["total"]), ","), base["neg"], 100 * base["mdd"], base["n"], {k: round(v) for k, v in sorted(base["yr"].items())}, f(base["dec"])))
    filt = collections.OrderedDict()
    filt["첫 패닉날만(연속 2일째부터 제외)"] = lambda x: x["streak"] >= 2
    filt["연속 3일째부터 제외"] = lambda x: x["streak"] >= 3
    for X in (10, 15, 20): filt["BTC가 50일선보다 %d%% 이상 아래면 제외" % X] = (lambda X: lambda x: x["bdist"] is not None and x["bdist"] <= -X)(X)
    for X in (8, 12): filt["BTC 5일 수익률 -%d%% 이하면 제외" % X] = (lambda X: lambda x: x["b5r"] is not None and x["b5r"] <= -X)(X)
    for X in (20, 30): filt["코인 7일 수익률 -%d%% 이하면 제외" % X] = (lambda X: lambda x: x["r7"] <= -X)(X)
    for X in (120, 250): filt["일봉 자료 %d일 미만(신규 상장)이면 제외" % X] = (lambda X: lambda x: x["age"] < X)(X)
    print("\n| 보호 규칙 | 제외 건수 | 놓친 이익(제외된 이긴 거래) | 피한 손실(제외된 진 거래) | 순효과(거래 단독 합) | 계좌 재계산 최종 | 기준 대비 | 손실월 | 최대하락 | 2026-12 후보6 | 연도별 후보6 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    res = []
    for name, rule in filt.items():
        keep = [x for x in sig if not rule(x)]; rem = [x for x in sig if rule(x)]
        a = account(pair, keep)
        # R26 on the removed trades as they were sized in the unfiltered account
        rem_ids = {(x["t0"], x["m"]) for x in rem}
        rt = [o for o in base["taken"] if o.get("side") == "LB" and (o["t0"], o["m"]) in rem_ids]
        gu = sum(o["pnl"] for o in rt if o["pnl"] > 0); la = -sum(o["pnl"] for o in rt if o["pnl"] < 0)
        print("| %s | %d건(계좌 %d건) | %s원 | %s원 | %s원 | %s원 | %s원 | %d | %.1f%% | %s원 | %s |" % (name, len(rem), len(rt), format(round(gu), ","), format(round(la), ","), f(la - gu), format(round(a["total"]), ","), f(a["total"] - base["total"]), a["neg"], 100 * a["mdd"], f(a["dec"]), " / ".join("%d %s" % (y, f(v)) for y, v in sorted(a["yr"].items()))))
    # stops and shorter time exit
    for stop in (10, 15, 20, 25):
        s2 = signals(W, stop=stop); a = account(pair, s2); nstop = sum(1 for x in s2 if x["kind"] == "STOP")
        print("| 손절 -%d%% (지정가 체결가 기준, 비용 +0.2%%) | 손절 %d건 | | | | %s원 | %s원 | %d | %.1f%% | %s원 | %s |" % (stop, nstop, format(round(a["total"]), ","), f(a["total"] - base["total"]), a["neg"], 100 * a["mdd"], f(a["dec"]), " / ".join("%d %s" % (y, f(v)) for y, v in sorted(a["yr"].items()))))
    for hold in (3, 5, 7):
        s2 = signals(W, hold=hold); a = account(pair, s2)
        print("| 최대 보유 %d일 | | | | | %s원 | %s원 | %d | %.1f%% | %s원 | %s |" % (hold, format(round(a["total"]), ","), f(a["total"] - base["total"]), a["neg"], 100 * a["mdd"], f(a["dec"]), " / ".join("%d %s" % (y, f(v)) for y, v in sorted(a["yr"].items()))))
    # december trades
    print("\n2026-12 후보6 거래:")
    for o in sorted(base["taken"], key=lambda o: o["t0"]):
        if o.get("side") == "LB" and T.ym(o["t1"]) == (2026, 12):
            x = [s for s in sig if s["t0"] == o["t0"] and s["m"] == o["m"]][0]
            print("  ", o["m"], dt.datetime.fromtimestamp(o["t0"], dt.timezone.utc).date(), "→", dt.datetime.fromtimestamp(o["t1"], dt.timezone.utc).date(), "%+.1f%%" % x["r"], "연속", x["streak"], "일, BTC선대비 %+.1f%%, BTC5일 %+.1f%%, 코인7일 %+.1f%%, 자료 %d일, %s" % (x["bdist"], x["b5r"], x["r7"], x["age"], x["kind"]))


if __name__ == "__main__":
    main()
