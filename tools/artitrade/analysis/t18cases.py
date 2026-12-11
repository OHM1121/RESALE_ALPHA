"""Which positions does a T-hour time exit hit, in what state, and what would they have done afterwards (owner 2026-12-11).
Usage: ARTITRADE_LEDGER_ROOT=<export> CACHE=<rulesim cache> python3 t18cases.py out.json [T=18] [since=12-06|all]
"""
import os, sys, json, statistics as st, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS, rulesim as RS, holdsim as HS
ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger"); CS.ROOT = ROOT; HS.ROOT = ROOT
KST = dt.timezone(dt.timedelta(hours=9))


def cases(T, since):
    P = [p for p in HS.prep(CS.load()) if p["strat"] == "MA" and p["tf"] == "30m" and (since is None or p["t0"] >= since)]
    out = []
    for p in P:
        if p["hold_h"] <= T or (p["t_first_h"] is not None and p["t_first_h"] < T):
            continue
        tt = p["t0"] + T * 3600
        m18 = next((m for m in p["mins"] if m[0] >= tt), None)
        if not m18:
            continue
        px = m18[3]; sell = px * (1 - RS.SLIP); cf = RS.cf_net(p, p["q0"], sell)
        pct = (px / p["entry"] - 1) * 100
        state = "loss (< -0.5 %)" if pct < -0.5 else ("near buy price (+-0.5 %)" if pct <= 0.5 else "profit zone (> +0.5 %), target not reached")
        after = [m for m in p["mins"] if tt < m[0] <= p["t1"]]
        ret = next((m for m in after if m[1] >= p["entry"]), None)
        ft = next((m for m in after if p["target"] and m[1] >= p["target"]), None)
        last = p["sells"][-1]
        out.append(dict(id=p["id"], market=p["market"], entry=p["entry"], px18=px, sell18=sell, pct18=pct, state=state, pnl18=cf, pnl18_pct=cf / p["invested"] * 100,
                        actual_reason=last["reason"], actual_price=float(last["price"]), actual_at=last["at"], actual_pnl=p["pnl"], actual_pct=p["pnl"] / p["invested"] * 100,
                        returned=bool(ret), ret_h=((ret[0] - tt) / 3600 if ret else None), first_target=bool(ft), ft_h=((ft[0] - tt) / 3600 if ft else None),
                        hi_after=max((m[1] for m in after), default=None), lo_after=min((m[2] for m in after), default=None), delta=cf - p["pnl"], first_target_real=p["t_first_h"] is not None))
    return out


def summarize(C):
    s = {}
    for name in ("loss (< -0.5 %)", "near buy price (+-0.5 %)", "profit zone (> +0.5 %), target not reached"):
        S = [c for c in C if c["state"] == name]
        R = [c for c in S if c["returned"]]
        s[name] = dict(n=len(S), returned=len(R), median_h=round(st.median(c["ret_h"] for c in R), 1) if R else None, first_target=sum(c["first_target"] for c in S),
                       gave_up=round(-sum(c["delta"] for c in S if c["delta"] < 0)), avoided=round(sum(c["delta"] for c in S if c["delta"] > 0)),
                       net=round(sum(c["delta"] for c in S)), blocked_rebound_net=round(sum(c["delta"] for c in R)),
                       returned_but_worse=sum(1 for c in R if c["actual_pnl"] < c["pnl18"]))
    return s


if __name__ == "__main__":
    T = float(sys.argv[2]) if len(sys.argv) > 2 else 18
    sn = sys.argv[3] if len(sys.argv) > 3 else "12-06"
    since = None if sn == "all" else dt.datetime.strptime("2026-" + sn, "%Y-%m-%d").replace(tzinfo=KST).timestamp()
    C = cases(T, since); res = dict(T=T, since=sn, n=len(C), cases=C, summary=summarize(C), net=round(sum(c["delta"] for c in C)))
    json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
    print(sn, "n", len(C), "net", res["net"]); print(json.dumps(res["summary"], ensure_ascii=False))
    for c in C:
        print(c["market"][4:], c["entry"], round(c["sell18"], 4), round(c["pct18"], 2), c["state"][:6], round(c["pnl18"]), "| actual", c["actual_reason"][-18:], c["actual_price"], c["actual_at"][5:16], round(c["actual_pnl"]), "| ret", c["returned"], c["ret_h"] and round(c["ret_h"], 1), "ft", c["first_target"], c["ft_h"] and round(c["ft_h"], 1), "| hi/lo", c["hi_after"], c["lo_after"], "delta", round(c["delta"]))
