"""Shorter holding time (owner 2026-12-11, R32: real fills only, no reference-bar shadow samples).
1) coin MA 30m real fills (36): hold-time distribution, time-exit counterfactual T = 12/18/24/36/48/60 h
2) capital rotation: P&L per held day, position-days saved, entries blocked by POSITION_LIMIT / NO_CASH with a forward estimate
3) MarketTrend (11) by frame, T = 48 / 96 bars of the frame.
Usage: ARTITRADE_LEDGER_ROOT=<export> CACHE=<dir> python3 holdsim.py out.json
"""
import os, sys, json, time, random, sqlite3, urllib.request, urllib.parse, datetime as dt, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS
import rulesim as RS
ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger"); CS.ROOT = ROOT
FRAME_H = {"5m": 5 / 60, "30m": 0.5, "60m": 1.0, "day": 24.0}


def boot(d, n=5000, seed=4):
    r = random.Random(seed); k = len(d); s = sorted(sum(d[r.randrange(k)] for _ in range(k)) for _ in range(n)); return [round(s[int(.025 * n)]), round(s[int(.975 * n)])]


def prep(P):
    P = RS.prep(P)
    for p in P:
        p["mins"] = RS.minutes(p["market"], int(p["t0"]) - 60, int(p["t1"]) + 60)
        fs = next((CS.ts(e["at"]) for e in p["sells"] if p["target"] and float(e["price"]) >= p["target"] * 0.995), None)
        p["t_first_h"] = (fs - p["t0"]) / 3600 if fs else None
        p["hold_h"] = (p["t1"] - p["t0"]) / 3600
    return P


def timeexit(P, T):
    n = len(P); order = sorted(range(n), key=lambda i: P[i]["t0"]); rank = {i: k for k, i in enumerate(order)}; half = n // 2
    d = [0.0] * n; ch = []; whip = []; saved = 0.0
    for i, p in enumerate(P):
        if p["hold_h"] <= T or (p["t_first_h"] is not None and p["t_first_h"] < T):
            continue
        tt = p["t0"] + T * 3600
        px = next((m[3] for m in p["mins"] if m[0] >= tt), None)
        if px is None:
            continue
        dd = RS.cf_net(p, p["q0"], px * (1 - RS.SLIP)) - p["pnl"]
        d[i] = dd; ch.append(i); saved += (p["hold_h"] - T) / 24
        if p["t_first_h"] is not None:
            whip.append(i)
    pos = sorted((d[i] for i in ch if d[i] > 0), reverse=True)
    return dict(T=T, n=n, changed=len(ch), avoided=round(sum(pos)), gave_up=round(-sum(d[i] for i in ch if d[i] < 0)), net=round(sum(d)),
                first_half=round(sum(d[i] for i in range(n) if rank[i] < half)), second_half=round(sum(d[i] for i in range(n) if rank[i] >= half)),
                boot95=boot(d) if n >= 5 else None, whipsaw_n=len(whip), whipsaw_loss=round(sum(d[i] for i in whip)),
                net_wo1=round(sum(d) - (pos[0] if pos else 0)), net_wo2=round(sum(d) - sum(pos[:2])), position_days_saved=round(saved, 1))


def dist(P):
    out = {}
    for name, S in (("all", P), ("profit", [p for p in P if p["pnl"] > 0]), ("loss", [p for p in P if p["pnl"] <= 0])):
        h = [p["hold_h"] for p in S]
        out[name] = dict(n=len(S), median=round(st.median(h), 1) if h else None, mean=round(st.mean(h), 1) if h else None, max=round(max(h), 1) if h else None)
    bins = [("<6h", 0, 6), ("6-12h", 6, 12), ("12-24h", 12, 24), ("24-48h", 24, 48), ("48-80h", 48, 80), ("80h", 80, 1e9)]
    out["bins"] = {b[0]: dict(n=sum(b[1] <= p["hold_h"] < b[2] for p in P), pnl=round(sum(p["pnl"] for p in P if b[1] <= p["hold_h"] < b[2]))) for b in bins}
    return out


def blocked(P):
    m = CS.ro("coin/ma_epoch_v067/upbit_paper.sqlite3")
    mean_inv = st.mean(p["invested"] for p in P)
    rows = [dict(r) for r in m.execute("select at,code,message from issues where code='COIN_QUEUE_REJECT' and (message like '%POSITION_LIMIT%' or message like '%NO_CASH%')")]
    nc = [dict(r) for r in m.execute("select at,reason from candidate_decisions where reason like '%현금 부족%'")]
    res = dict(position_limit=sum('POSITION_LIMIT' in r["message"] for r in rows), no_cash_rows=len(nc), by_day={}, hours={})
    cand = []
    for r in m.execute("select d.candidate_id,d.at,d.tf,d.market,d.reason,c.limit_price,c.target,c.created_at from candidate_decisions d join candidates c on c.id=d.candidate_id where d.reason like '%POSITION_LIMIT%' or d.reason like '%동일 시간봉 보유종목%' or d.reason like '%현금 부족%'"):
        cand.append(dict(r))
        day = r["at"][:10]; res["by_day"][day] = res["by_day"].get(day, 0) + 1
        h = r["at"][11:13]; res["hours"][h] = res["hours"].get(h, 0) + 1
    res["candidates"] = len(cand)
    sim = []
    for c in cand:
        if c["tf"] != "30m":
            continue
        lim = float(c["limit_price"]); tg = float(c["target"]); t0 = CS.ts(c["at"])
        mins = RS.minutes(c["market"], int(t0) - 60, int(t0) + 48 * 3600)
        fill = next((i for i, x in enumerate(mins) if x[0] >= t0 and x[2] <= lim), None)
        if fill is None or mins[fill][0] > t0 + 2 * 3600:
            sim.append(dict(c=c["candidate_id"], market=c["market"], outcome="no fill in 2 h")); continue
        stop = lim * 0.85; out = "open at 48 h"; pct = (mins[-1][3] / lim - 1) * 100
        for x in mins[fill + 1:]:
            if x[2] <= stop:
                out, pct = "stop -15% first", -15.0; break
            if x[1] >= tg:
                out, pct = "first target first", (tg / lim - 1) * 100; break
        sim.append(dict(c=c["candidate_id"], market=c["market"], outcome=out, pct=round(pct, 2), est_won=round(mean_inv * pct / 100 - mean_inv * 0.002)))
    res["forward"] = sim; res["mean_invested"] = round(mean_inv)
    return res


def main(out):
    P = prep(CS.load()); MA = [p for p in P if p["strat"] == "MA" and p["tf"] == "30m"]; MT = [p for p in P if p["strat"] == "MT"]
    res = dict(ma_n=len(MA), ma_total=round(sum(p["pnl"] for p in MA)), ma_dist=dist(MA), ma_time=[timeexit(MA, T) for T in (12, 18, 24, 36, 48, 60)])
    res["ma_pnl_per_day"] = dict(mean=round(st.mean(p["pnl"] / (p["hold_h"] / 24) for p in MA)), median=round(st.median(p["pnl"] / (p["hold_h"] / 24) for p in MA)),
                                 total_position_days=round(sum(p["hold_h"] for p in MA) / 24, 1), pnl_per_position_day=round(sum(p["pnl"] for p in MA) / (sum(p["hold_h"] for p in MA) / 24)))
    res["mt"] = {}
    for tf in sorted({p["tf"] for p in MT}):
        S = [p for p in MT if p["tf"] == tf]
        res["mt"][tf] = dict(n=len(S), total=round(sum(p["pnl"] for p in S)), hold_median=round(st.median(p["hold_h"] for p in S), 1), hold_max=round(max(p["hold_h"] for p in S), 1),
                             t=[timeexit(S, bars * FRAME_H[tf]) | dict(bars=bars) for bars in (48, 96)])
    res["blocked"] = blocked(MA)
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1, default=str)
    return res


if __name__ == "__main__":
    r = main(sys.argv[1])
    print(json.dumps({k: r[k] for k in ("ma_n", "ma_total", "ma_dist", "ma_pnl_per_day")}, ensure_ascii=False))
    for x in r["ma_time"]:
        print(x)
    print(json.dumps(r["mt"], ensure_ascii=False)[:1500])
    b = r["blocked"]; print({k: b[k] for k in ("position_limit", "no_cash_rows", "by_day", "candidates", "mean_invested")}); print(len(b["forward"]), [ (f["market"], f["outcome"], f.get("est_won")) for f in b["forward"]][:40])
