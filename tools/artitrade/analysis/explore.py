"""Wide, multiple-comparison-corrected feature screen on the candidate / shadow samples of an export (owner 2026-12-11).
Samples (all read-only): stock shadow trials (stock_shadow_trials + stock_shadow_fills), coin reference-bar shadow trials
(coin/base coin_shadow_trials), coin MA / MarketTrend real fills with fill_quote_v092. Features = values known at the entry only.
For every numeric feature: skip the lowest third / highest third / below the median / above the median ("filter") and report
R26 numbers (gave up / avoided / net change in won), halves, and a max-statistic permutation p (corrected for ALL hypotheses).
Usage: ARTITRADE_LEDGER_ROOT=<restored export> python3 explore.py out.json
"""
import os, sys, json, sqlite3, random, statistics as st, datetime as dt, collections

ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger")
KST = dt.timezone(dt.timedelta(hours=9))


def ro(f):
    c = sqlite3.connect("file:" + os.path.join(ROOT, f) + "?mode=ro&immutable=1", uri=True)
    c.row_factory = sqlite3.Row
    return c


def num(x):
    try:
        v = float(x)
        return v if v == v and abs(v) < 1e15 else None
    except (TypeError, ValueError):
        return None


def screen(rows, label, trials=4000, seed=11, min_group=15):
    """rows: dicts with pnl (won), t (epoch, for halves) and feats {name: value}."""
    rows = sorted(rows, key=lambda r: r["t"]); n = len(rows)
    if n < 40:
        return dict(label=label, n=n, note="too small (< 40)")
    names = sorted({k for r in rows for k, v in r["feats"].items() if num(v) is not None})
    pnl = [r["pnl"] for r in rows]; half = n // 2
    hyps = []
    for f in names:
        vals = [(i, num(r["feats"].get(f))) for i, r in enumerate(rows)]
        have = [(i, v) for i, v in vals if v is not None]
        if len(have) < max(40, int(.8 * n)) or len({v for i, v in have}) < 4:
            continue
        sv = sorted(v for i, v in have); lo, med, hi = sv[len(sv) // 3], sv[len(sv) // 2], sv[2 * len(sv) // 3]
        for name, pick in (("lowest third", lambda v: v <= lo), ("highest third", lambda v: v >= hi), ("below median", lambda v: v < med), ("above median", lambda v: v >= med)):
            idx = [i for i, v in have if pick(v)]
            if len(idx) >= min_group and len(idx) <= n - min_group:
                hyps.append((f, name, idx))
    if not hyps:
        return dict(label=label, n=n, note="no testable feature")
    def stat(idx, p):
        a = [p[i] for i in idx]; s = set(idx); b = [p[i] for i in range(len(p)) if i not in s]
        ma, mb = st.mean(a), st.mean(b); va = st.pvariance(a) / len(a); vb = st.pvariance(b) / len(b)
        return (ma - mb) / ((va + vb) ** .5 + 1e-9)
    obs = [stat(idx, pnl) for f, nm, idx in hyps]
    rnd = random.Random(seed); maxs = []; ge = [0] * len(hyps)
    for _ in range(trials):
        p = pnl[:]; rnd.shuffle(p)
        s = [abs(stat(idx, p)) for f, nm, idx in hyps]
        maxs.append(max(s))
        for k, v in enumerate(s):
            ge[k] += v >= abs(obs[k])
    out = []
    for k, (f, nm, idx) in enumerate(hyps):
        rem = set(idx)
        gave = sum(pnl[i] for i in idx if pnl[i] > 0); avoided = -sum(pnl[i] for i in idx if pnl[i] < 0)
        h1 = -sum(pnl[i] for i in idx if i < half); h2 = -sum(pnl[i] for i in idx if i >= half)
        corr = sum(m >= abs(obs[k]) for m in maxs) / trials
        out.append(dict(feature=f, skip=nm, removed=len(idx), gave_up=round(gave), avoided=round(avoided), net_change=round(avoided - gave),
                        first_half=round(h1), second_half=round(h2), same_sign=(h1 > 0) == (h2 > 0) and h1 != 0 and h2 != 0,
                        t=round(obs[k], 2), p_raw=round((ge[k] + 1) / (trials + 1), 4), p_corrected=round((corr * trials + 1) / (trials + 1), 4)))
    out.sort(key=lambda r: r["p_corrected"] if r["p_corrected"] != 1 else 1 + (1 - abs(r["t"]) / 10))
    out.sort(key=lambda r: (r["p_corrected"], -abs(r["t"])))
    return dict(label=label, n=n, total_pnl=round(sum(pnl)), features=len(names), hypotheses=len(hyps), top=out[:8],
                survivors=[o for o in out if o["p_corrected"] < 0.05 and o["same_sign"]])


def stock_shadow():
    d = ro("stock/ARTITRADE_D.sqlite3"); R = []
    snap = {r["signal_id"]: r for r in d.execute("select signal_id,seen_universe_rank,observed_market_regime,origin_11_score,diverse_11_score,candidate_features from candidate_snapshots")}
    for t in d.execute("select * from stock_shadow_trials where entry_ts!='' and entry_ts is not null"):
        fills = list(d.execute("select side,realized_net_krw from stock_shadow_fills where signal_id=?", (t["signal_id"],)))
        sells = [f for f in fills if f["side"] == "SELL"]
        if not sells:
            continue
        pnl = sum(num(f["realized_net_krw"]) or 0 for f in sells)
        feats = {}
        try:
            feats.update({k: v for k, v in json.loads(t["features_json"] or "{}").items() if num(v) is not None})
        except ValueError:
            pass
        s = snap.get(t["signal_id"])
        if s:
            feats["universe_rank"] = s["seen_universe_rank"]
        try:
            e = dt.datetime.strptime(str(t["entry_ts"])[:14], "%Y%m%d%H%M%S").replace(tzinfo=KST)
        except ValueError:
            continue
        feats["entry_hour"] = e.hour + e.minute / 60; feats["entry_weekday"] = e.weekday(); feats["tf_minutes"] = {"5m": 5, "30m": 30, "60m": 60, "day": 1440}.get(t["tf"], None)
        lp, tp = num(t["limit_price"]), num(t["target_price"])
        if lp and tp:
            feats["target_pct"] = (tp / lp - 1) * 100
        R.append(dict(pnl=pnl, t=e.timestamp(), feats=feats, tf=t["tf"]))
    return R


def coin_base_shadow():
    c = ro("coin/base/upbit_paper.sqlite3"); R = []
    for t in c.execute("select * from coin_shadow_trials where estimated_total_pnl_krw is not null and estimated_total_pnl_krw!='None' and estimated_total_pnl_krw!=''"):
        pnl = num(t["estimated_total_pnl_krw"])
        if pnl is None:
            continue
        try:
            feats = {k: v for k, v in json.loads(t["features_json"] or "{}").items() if num(v) is not None}
            e = dt.datetime.fromisoformat(t["entry_at"] or t["qualified_at"]); feats["entry_hour"] = e.hour + e.minute / 60; feats["entry_weekday"] = e.weekday()
        except ValueError:
            continue
        feats["tf_minutes"] = {"5m": 5, "30m": 30, "60m": 60, "day": 1440}.get(t["tf"], None)
        R.append(dict(pnl=pnl, t=e.timestamp(), feats=feats, tf=t["tf"]))
    return R


def coin_real():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import coinstops as CS
    CS.ROOT = ROOT
    P = CS.load(); R = []
    q = {}
    for f in ("coin/ma_epoch_v067/upbit_paper.sqlite3",):
        for r in ro(f).execute("select position_id,spread_pct,bid_qty,ask_qty,fill_vs_mid_pct,book_age_ms,market_score,score_age_s from fill_quote_v092 where side='BUY'"):
            q[("MA", str(r["position_id"]))] = dict(r)
    for r in ro("coin/trend/market_trend_wallet_v054.sqlite3").execute("select position_id,spread_pct,bid_qty,ask_qty,fill_vs_mid_pct,book_age_ms,market_score,score_age_s from fill_quote_v092 where side='BUY'"):
        q[("MT", str(r["position_id"]))] = dict(r)
    for p in P:
        feats = {"market_score": p["score"], "entry_hour": dt.datetime.fromtimestamp(p["t0"], KST).hour, "entry_weekday": dt.datetime.fromtimestamp(p["t0"], KST).weekday(),
                 "target_pct": (p["target"] / p["entry"] - 1) * 100 if p["target"] else None}
        for k, v in (q.get((p["strat"], str(p["id"]))) or {}).items():
            if k != "position_id":
                feats[k] = v
        bq, aq = num(feats.get("bid_qty")), num(feats.get("ask_qty"))
        feats["bid_ask_qty_ratio"] = (bq / aq) if (bq is not None and aq) else None
        R.append(dict(pnl=p["pnl"], t=p["t0"], feats=feats, tf=p["tf"]))
    return R


if __name__ == "__main__":
    res = [screen(stock_shadow(), "stock shadow trials (stock_shadow_trials + fills)"), screen(coin_base_shadow(), "coin reference-bar shadow trials"), screen(coin_real(), "coin MA + MarketTrend real fills (+ fill_quote)")]
    json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
    for r in res:
        print(r["label"], "n", r["n"], r.get("note", ""), "features", r.get("features"), "hypotheses", r.get("hypotheses"), "survivors", len(r.get("survivors", [])))
        for t in r.get("top", [])[:5]:
            print("   ", t["feature"], "|", t["skip"], "| removed", t["removed"], "| net", t["net_change"], "| halves", t["first_half"], t["second_half"], "| p", t["p_raw"], "corr", t["p_corrected"])
