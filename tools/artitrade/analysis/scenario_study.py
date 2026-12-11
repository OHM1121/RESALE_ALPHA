"""2026-12-11 scenario study step 2. Input: entries.json from scenario_entries.py + 5m candles. Learns, on the FIRST two years, which post-entry states (checkpoint hour k, return so far, deepest drawdown so far)
are followed by a worse (or better) result than the app-like baseline continuation, and tests the resulting exit / extension rule on the LAST year (never seen while learning).
Baseline B0 (simplified app exits, UNVERIFIED vs the real engine): sell 30 % at the frame's first target, 35 % at the second, the rest on a trailing stop; hard stop -15 % (before the first target) / first target -1 % (after it);
hold limit = the app's hold hours (MA 30m 80 h, 60m 120 h, day 360 h; trend 100 / 192 / 360 h) sold at the close; fees 0.05 % per side, 0.1 % slippage on market-type exits (stop / trail / expiry), limit target sells without slippage.
Not modelled: the lookback-low-close stop of MA (UNVERIFIED), 15-second limit order fills, slots / cash limits, score gates. Usage: scenario_study.py <entries.json> <candle dir> <out json>"""
import csv, json, sys, os, bisect, random, statistics, datetime as dt
FIRST = {"30m": .03, "60m": .035, "day": .04}; SECOND = {"30m": .02, "60m": .025, "day": .03}
TRAIL = {"MA": {"30m": .03, "60m": .03, "day": .04}, "MT": {"30m": .04, "60m": .05, "day": .06}}
HOLD = {"MA": {"30m": 80, "60m": 120, "day": 360}, "MT": {"30m": 100, "60m": 192, "day": 360}}
FEE, SLIP, STOP = .0005, .001, .15
CHECK = (2, 6, 12, 24, 48)                       # checkpoint hours
RB = (-6, -3, -1, 0, 1, 3)                       # return-so-far bin edges (%)
DB = (-8, -5, -3, -1.5)                          # deepest-drawdown-so-far bin edges (%)
MIN_N, MARGIN = 30, 0.005
CUT = dt.datetime(2025, 12, 11, tzinfo=dt.timezone.utc).timestamp()


def load(path):
    t, h, l, c = [], [], [], []
    for r in csv.reader(open(path)):
        t.append(int(float(r[0]))); h.append(float(r[2])); l.append(float(r[3])); c.append(float(r[4]))
    z = sorted(zip(t, h, l, c)); return [x[0] for x in z], [x[1] for x in z], [x[2] for x in z], [x[3] for x in z]


def sim(H, L, C, i0, entry, frame, kind, hold_h, lb=None, T=None, M=None):
    """Baseline continuation from bar index i0 (first bar after the entry) with the position still at stage 0 at i0. Returns (net return of the whole position, exit bar index, stage reached)."""
    px = entry * (1 + FEE + 0.0005)              # cost basis: fee + half-tick slippage on the buy
    t1 = entry * (1 + FIRST[frame]); t2 = t1 * (1 + SECOND[frame]); tr = TRAIL[kind][frame]
    stage, rem, got, peak = 0, 1.0, 0.0, 0.0
    last = min(len(C) - 1, i0 + int(hold_h * 12))
    for i in range(i0, last + 1):
        h, l = H[i], L[i]
        if lb is not None and (T[i] + 300) % (M * 60) == 0 and C[i] < lb:     # NL1120 lookback-low-close stop: a COMPLETED frame bar closes below the fixed stop
            got += rem * C[i] * (1 - SLIP - FEE); return got / px - 1, i, stage
        if stage == 0:
            if l <= entry * (1 - STOP): got += rem * entry * (1 - STOP) * (1 - SLIP - FEE); rem = 0; return got / px - 1, i, 0
            if h >= t1: got += .30 * t1 * (1 - FEE); rem -= .30; stage = 1
        if stage == 1:
            if l <= t1 * .99 and not (stage == 1 and h >= t1 and i == i0 and False):
                got += rem * t1 * .99 * (1 - SLIP - FEE); rem = 0; return got / px - 1, i, 1
            if h >= t2: got += .35 * t2 * (1 - FEE); rem -= .35; stage = 2; peak = h
        elif stage == 2:
            peak = max(peak, h)
            if l <= peak * (1 - tr): got += rem * peak * (1 - tr) * (1 - SLIP - FEE); rem = 0; return got / px - 1, i, 2
    got += rem * C[last] * (1 - SLIP - FEE)
    return got / px - 1, last, stage


def bucket(r, dd):
    return (sum(r * 100 > e for e in RB), sum(dd * 100 > e for e in DB))


def main():
    entries = json.load(open(sys.argv[1])); src = sys.argv[2]
    data = {}; rows = []
    for e in entries:
        m = e["market"]
        if m not in data: data[m] = load(os.path.join(src, "5m", m + ".csv"))
        t, H, L, C = data[m]
        i0 = bisect.bisect_left(t, e["entry_epoch"])
        if i0 >= len(t) - 12: continue
        kind, frame, entry = e["strategy"], e["frame"], e["entry"]
        hold = HOLD[kind][frame]
        if i0 + int(hold * 12) >= len(t): continue            # path not complete
        M = {"30m": 30, "60m": 60, "day": 1440}[frame]
        nb = {"MA": 50}.get(kind) or {"30m": 200, "60m": 90, "day": 90}[frame]
        w = nb * M // 5
        lb = None
        if i0 >= w:
            cand = min(L[i0 - w:i0])
            lb = cand if cand <= entry else None                         # a stop above the entry is ignored (IGNORED_ABOVE_ENTRY)
        base, bi, bst = sim(H, L, C, i0, entry, frame, kind, hold, lb, t, M)
        ext, ei, est = sim(H, L, C, i0, entry, frame, kind, hold * 2, lb, t, M) if (i0 + int(hold * 24) < len(t)) else (None, None, None)
        states = {}
        for k in CHECK:
            j = i0 + k * 12
            if j >= bi or j >= len(t): continue               # position already closed before the checkpoint
            if bst >= 1 and bi <= j: continue
            # stage at j: re-simulate cheaply: the first target was reached before j?
            if max(H[i0:j + 1]) >= entry * (1 + FIRST[frame]): continue   # only stage-0 positions are judged
            r = C[j] / entry - 1; dd = min(L[i0:j + 1]) / entry - 1
            states[k] = (r, dd, base)
        rows.append({"m": e["market"], "kind": kind, "frame": frame, "t": e["entry_epoch"], "entry": entry, "base": base, "ext": ext, "states": states, "i0": i0, "bi": bi})
    train = [r for r in rows if r["t"] < CUT]; test = [r for r in rows if r["t"] >= CUT]
    print("entries", len(rows), "train", len(train), "test", len(test))
    # learn: for checkpoint k and bucket b: mean(base_final - exit_now) over train
    tab = {}
    for r in train:
        for k, (rr, dd, fin) in r["states"].items():
            now = rr - FEE - SLIP
            tab.setdefault((k, bucket(rr, dd)), []).append(fin - now)
    rule = {key: (statistics.mean(v), len(v)) for key, v in tab.items() if len(v) >= MIN_N}
    exit_keys = {key for key, (mv, n) in rule.items() if mv < -MARGIN}
    print("learned buckets", len(rule), "exit buckets", len(exit_keys))

    def apply(r):
        """Scenario policy on one entry: exit at the first checkpoint whose bucket is an exit bucket (stage-0 only); else baseline."""
        for k in CHECK:
            if k in r["states"] and (k, bucket(r["states"][k][0], r["states"][k][1])) in exit_keys:
                rr = r["states"][k][0]
                return rr - FEE - SLIP - 0.0005 - FEE, k
        return r["base"], None
    def pnl(rs, fn):
        out = []
        for r in rs:
            v, k = fn(r); out.append((v, k))
        return out
    res = {}
    for name, rs in (("train", train), ("test", test)):
        both = [(r["base"], apply(r)) for r in rs]
        d = [b - a for a, (b, k) in both]
        changed = [x for x, (a, (b, k)) in zip(d, both) if k is not None]
        gain = sum(x for x in changed if x > 0); loss = sum(x for x in changed if x < 0)
        res[name] = {"n": len(rs), "changed": len(changed), "base_mean_pct": 100 * statistics.mean(a for a, _ in both) if rs else None,
                     "policy_mean_pct": 100 * statistics.mean(b for _, (b, k) in both) if rs else None,
                     "avoided_loss_won_per_200k": round(200000 * gain), "given_up_won_per_200k": round(-200000 * loss), "net_won_per_200k": round(200000 * (gain + loss))}
    # robustness on test: halves, best 1/2 changed excluded, day-block bootstrap
    tt = sorted(test, key=lambda r: r["t"])
    pairs = [(r["t"], apply(r)[0] - r["base"], apply(r)[1] is not None) for r in tt]
    half = len(pairs) // 2
    res["test_halves_won"] = [round(200000 * sum(d for _, d, c in pairs[:half] if c)), round(200000 * sum(d for _, d, c in pairs[half:] if c))]
    ch = sorted((d for _, d, c in pairs if c), reverse=True)
    res["test_net_without_best1"] = round(200000 * (sum(ch) - (ch[0] if ch else 0))); res["test_net_without_best2"] = round(200000 * (sum(ch) - sum(ch[:2])))
    days = {}
    for t0, d, c in pairs:
        days.setdefault(int(t0 // 86400), 0.0); days[int(t0 // 86400)] += d if c else 0.0
    keys = list(days); random.seed(1); boots = []
    for _ in range(2000):
        boots.append(200000 * sum(days[random.choice(keys)] for _ in keys))
    boots.sort(); res["test_bootstrap95_won"] = [round(boots[50]), round(boots[1949])] if boots else None
    res["test_independent_days_with_change"] = sum(1 for v in days.values() if abs(v) > 0)
    res["exit_buckets"] = {"%d|%s" % (k, b): [round(rule[(k, b)][0] * 100, 2), rule[(k, b)][1]] for (k, b) in sorted(exit_keys)}
    br = {}
    for name, rs in (("train", train), ("test", test)):
        for r in rs:
            key = "%s_%s_%s" % (name, r["kind"], r["frame"]); a = apply(r)
            d = br.setdefault(key, {"n": 0, "base": 0.0, "pol": 0.0, "changed": 0, "wins": 0})
            d["n"] += 1; d["base"] += r["base"]; d["pol"] += a[0]; d["changed"] += a[1] is not None; d["wins"] += r["base"] > 0
    res["by_group"] = {k: {"n": v["n"], "base_mean_pct": round(100 * v["base"] / v["n"], 3), "policy_mean_pct": round(100 * v["pol"] / v["n"], 3), "changed": v["changed"], "base_win_rate_pct": round(100 * v["wins"] / v["n"], 1)} for k, v in sorted(br.items())}
    # scenario catalogue: how the 72 h after the entry looked (rule-based types), train vs test
    cat = {}
    for name, rs in (("train", train), ("test", test)):
        for r in rs:
            t_, H_, L_, C_ = data[r["m"]]; i0 = r["i0"]; e = r["entry"]; j = min(i0 + 864, len(C_) - 1)
            mx = max(H_[i0:j + 1]) / e - 1; mn = min(L_[i0:j + 1]) / e - 1; end = C_[j] / e - 1
            if mn <= -.08:
                seg = L_[i0:j + 1]; k_ = seg.index(min(seg))
                typ = "S5 대폭 하락(-8% 이하)" + (" 후 매수가 복귀" if max(H_[i0 + k_:j + 1]) >= e else " 후 미복귀")
            elif mx >= .03 and mn > -.015: typ = "S1 눌림 거의 없이 +3% 도달"
            elif mx >= .03: typ = "S2 눌림(-1.5% 이상) 뒤 +3% 도달"
            elif end <= -.03: typ = "S4 완만 하락(-3% ~ -8%)"
            else: typ = "S3 횡보(+3% 미도달, -3% 이내)"
            d = cat.setdefault(name + "|" + typ, [0, 0.0]); d[0] += 1; d[1] += r["base"]
    res["scenarios"] = {k: {"n": v[0], "baseline_mean_pct": round(100 * v[1] / v[0], 3)} for k, v in sorted(cat.items())}
    json.dump(res, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ("train", "test", "test_halves_won", "test_net_without_best1", "test_net_without_best2", "test_bootstrap95_won", "test_independent_days_with_change")}, ensure_ascii=False))


if __name__ == "__main__": main()
