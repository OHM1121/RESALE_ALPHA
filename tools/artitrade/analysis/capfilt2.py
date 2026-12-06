"""2026-12-06 (owner rule R26: a filter is effective only if the loss it removes is larger than the profit it removes; 'find filters that show an effect').
Entry-condition filters for candidates 1 + 4 (417 signals, Upbit line; features of capbigloss.py, 'age' and weekday excluded as calendar proxies, BTC distance made side-adjusted). A filter removes the signals with 'feature >= / <= the q-quantile (q = 10 .. 90 %) of its sleeve', applied to both sleeves, short only or long only.
Selection on the TRAIN years only (cuts from the training trades), at 8 .. 35 % of the pool removed; it must have net > 0 in EVERY training year (net = - sum of the removed returns = loss avoided - profit given up, in %p of position size); the best by training net is then tested on the following period. Walk-forward: train 2024 -> test 2025, train 2024-2025 -> test 2026. Null: outcomes shuffled among the trades (features kept), 300 draws, the same selection and test. Needs bigloss_df.pkl. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import pandas as pd

FEATS = ["ret1", "ret3", "ret7", "prior30", "rsi2", "volx", "rank", "closepos", "vol14", "breadth", "gap", "btc7", "cluster", "fund"]
QS = (10, 20, 30, 40, 50, 60, 70, 80, 90)
POOLS = ("both", "short", "long")


def load():
    df = pd.read_pickle("/tmp/claude-0/ana3y/bigloss_df.pkl")
    df["gap"] = np.where(df["side"] == "롱", df["btc_dist"], -df["btc_dist"])
    return df


def pool_mask(df, pool):
    if pool == "both":
        return np.ones(len(df), bool)
    return (df["side"] == ("숏" if pool == "short" else "롱")).values


def removal(df, f, op, cuts):
    x = df[f].values.astype(float); c = np.where(df["side"].values == "롱", cuts["롱"], cuts["숏"])
    with np.errstate(invalid="ignore"):
        m = (x >= c) if op == ">=" else (x <= c)
    return np.where(np.isnan(x) | np.isnan(c), False, m)


def candidates(train, years_required):
    out = []
    for pool in POOLS:
        pm = pool_mask(train, pool)
        if pm.sum() < 40:
            continue
        for f in FEATS:
            if train.loc[pm, f].notna().sum() < 30:
                continue
            cuts_q = {q: {s: (np.nanpercentile(train.loc[(train["side"] == s), f].values, q) if train.loc[(train["side"] == s), f].notna().sum() >= 10 else np.nan) for s in ("롱", "숏")} for q in QS}
            for q in QS:
                for op in (">=", "<="):
                    m = removal(train, f, op, cuts_q[q]) & pm
                    n = int(m.sum())
                    if n < 8 or n > 0.35 * pm.sum():
                        continue
                    r = train["r"].values; net = float(-r[m].sum())
                    if net <= 0:
                        continue
                    ok = all(float(-r[m & (train["year"].values == y)].sum()) > 0 for y in years_required)
                    if ok:
                        out.append(dict(pool=pool, f=f, q=q, op=op, cuts=cuts_q[q], removed=n, net=net))
    return out


def apply(df, spec):
    m = removal(df, spec["f"], spec["op"], spec["cuts"]) & pool_mask(df, spec["pool"])
    r = df["r"].values
    return dict(removed=int(m.sum()), net=float(-r[m].sum()), given=float(r[m & (r > 0)].sum()), avoided=float(-r[m & (r < 0)].sum()))


def run_walk(df, train_years, test_year):
    train = df[df["year"].isin(train_years)].reset_index(drop=True); test = df[df["year"] == test_year].reset_index(drop=True)
    req = train_years if len(train_years) > 1 else ()
    cands = candidates(train, req)
    if not cands:
        return None, [], 0
    cands.sort(key=lambda c: -c["net"])
    results = [(c, apply(test, c)) for c in cands]
    return cands[0], results, len(cands)


def main():
    df = load()
    for train_years, test_year in (((2024,), 2025), ((2024, 2025), 2026)):
        best, results, n = run_walk(df, train_years, test_year)
        print("\n=== 훈련 %s → 시험 %d ===" % ("+".join(str(y) for y in train_years), test_year))
        if not best:
            print("훈련 조건을 통과한 필터 없음"); continue
        pos = sum(1 for c, t in results if t["net"] > 0)
        print("훈련 통과 필터 %d개 중 시험에서도 손실 감소 > 이익 감소(순효과 +)인 필터 %d개 (%.0f%%), 순효과 중앙값 %+.1f%%p" % (n, pos, 100 * pos / n, np.median([t["net"] for c, t in results])))
        print("| 순위 | 대상 | 조건 | 훈련 제외 | 훈련 순효과 | 시험 제외 | 시험 이익 감소 | 시험 손실 감소 | 시험 순효과 |\n|---|---|---|---|---|---|---|---|---|")
        for i, (c, t) in enumerate(results[:8], 1):
            print("| %d | %s | %s %s %d%%분위 | %d건 | %+.1f%%p | %d건 | -%.1f%%p | +%.1f%%p | %+.1f%%p |" % (i, c["pool"], c["f"], c["op"], c["q"], c["removed"], c["net"], t["removed"], t["given"], t["avoided"], t["net"]))
        # null
        rng = np.random.default_rng(11); nulls = []
        for _ in range(300):
            d2 = df.copy(); d2["r"] = rng.permutation(d2["r"].values)
            b2, res2, n2 = run_walk(d2, train_years, test_year)
            nulls.append(res2[0][1]["net"] if res2 else 0.0)
        obs = results[0][1]["net"]
        print("섞은 결과 300번에서 '훈련 1등 필터'의 시험 순효과: 중앙값 %+.1f%%p, 95%% %+.1f%%p; 실제 %+.1f%%p 이상인 비율 %.1f%%" % (np.median(nulls), np.percentile(nulls, 95), obs, 100 * np.mean(np.array(nulls) >= obs)))



def consistent(df):
    """in-sample, cuts from the full sample: filters with net > 0 in EVERY year (2024, 2025, 2026), 8 .. 35 % of the pool removed."""
    out = []; yr = df["year"].values; r = df["r"].values
    for pool in POOLS:
        pm = pool_mask(df, pool)
        for f in FEATS:
            if df.loc[pm, f].notna().sum() < 30:
                continue
            for q in QS:
                cuts = {s: (np.nanpercentile(df.loc[df["side"] == s, f].values, q) if df.loc[df["side"] == s, f].notna().sum() >= 10 else np.nan) for s in ("롱", "숏")}
                for op in (">=", "<="):
                    m = removal(df, f, op, cuts) & pm; n = int(m.sum())
                    if n < 8 or n > 0.35 * pm.sum():
                        continue
                    nets = [float(-r[m & (yr == y)].sum()) for y in (2024, 2025, 2026)]
                    if all(v > 0 for v in nets):
                        out.append(dict(pool=pool, f=f, q=q, op=op, cuts=cuts, removed=n, nets=nets, net=sum(nets), given=float(r[m & (r > 0)].sum()), avoided=float(-r[m & (r < 0)].sum())))
    return sorted(out, key=lambda c: -c["net"])


def main2():
    df = load(); res = consistent(df)
    print("\n=== 2024·2025·2026 모두에서 손실 감소 > 이익 감소인 필터 (같은 데이터에서 고른 것, 신호 수익률 %%p 기준) ===\n개수 %d" % len(res))
    for c in res[:8]:
        print("  %s %s %s %d%%분위 (롱 %.2f / 숏 %.2f): 제외 %d건, 이익 감소 -%.1f%%p, 손실 감소 +%.1f%%p, 순효과 %+.1f%%p (연도별 %+.1f / %+.1f / %+.1f)" % (c["pool"], c["f"], c["op"], c["q"], c["cuts"]["롱"], c["cuts"]["숏"], c["removed"], c["given"], c["avoided"], c["net"], *c["nets"]))
    rng = np.random.default_rng(5); counts = []; bests = []
    for _ in range(200):
        d2 = df.copy(); d2["r"] = rng.permutation(d2["r"].values); rr = consistent(d2)
        counts.append(len(rr)); bests.append(rr[0]["net"] if rr else 0.0)
    print("결과를 섞은 200번: 세 해 모두 통과한 필터 수 중앙값 %d, 95%% %d, 최대 %d; 최고 순효과 중앙값 %+.1f%%p, 95%% %+.1f%%p; 실제 개수 %d 이상인 비율 %.1f%%, 실제 최고 %+.1f%%p 이상인 비율 %.1f%%" % (np.median(counts), np.percentile(counts, 95), max(counts), np.median(bests), np.percentile(bests, 95), len(res), 100 * np.mean(np.array(counts) >= len(res)), res[0]["net"] if res else 0, 100 * np.mean(np.array(bests) >= (res[0]["net"] if res else 0))))


if __name__ == "__main__":
    main2()
