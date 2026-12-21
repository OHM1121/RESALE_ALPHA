"""Five-axis price plan for news trading (GEM #001, owner 2026-12-22). PURE functions: no file, network or ledger access, no order.

Axis 1 (catalyst) is GEM's input and is only consumed here. Axes 2-5 are measured from data that ends on the day BEFORE the order:
  2 foreign + institution buy average (net-buy days only)   3 anchor candle and VWAP since it   4 ATR(14)
  5 core zones: volume profile (POC / top 20 % bins), repeated swing highs / lows, anchor and moving-average confluence
`bars` is a list of (yyyymmdd, open, high, low, close, volume) in date order. `flows` is {yyyymmdd: foreign + institution net shares}.

Approximations, stated because daily bars are all there is here: traded value = close x volume; VWAP uses the typical price (h+l+c)/3; the volume of a
day is spread evenly between its low and high. NOT wired into order entry: the running bridge still trades the directive's own prices.
"""
from __future__ import annotations

import math

import news_risk_guard as G

VERSION = "NEWS_FIVE_AXIS_PRICER_V1"

CFG = {
    "atr_days": 14, "flow_days": 20, "anchor_days": 20, "anchor_ratio": 2.0, "anchor_value_krw": 30_000_000_000,
    "profile_days": 120, "profile_recent_days": 60, "profile_recent_weight": 2.0, "profile_bin": 0.0075, "hvn_share": 0.20,
    "pivot_k": 3, "same_level": 0.015, "min_score": 3, "zone_atr": 0.5, "stop_atr": 0.5, "min_stop_atr": 1.0,
    "support_depth": 0.80, "tp_under_resistance": 0.0175, "min_rr": 1.5, "min_confluence": 2,
    "min_catalyst_score": 60, "preempt_share": 0.55,
}


def atr(bars, days=14):
    if len(bars) < days + 1:
        return None
    ranges = [max(h - l, abs(h - pc), abs(l - pc)) for (_, _, h, l, _, _), pc in zip(bars[-days:], [b[4] for b in bars[-days - 1:-1]])]
    return sum(ranges) / len(ranges)


def rsi(closes, days=20):
    if len(closes) < days + 1:
        return None
    diffs = [b - a for a, b in zip(closes[-days - 1:-1], closes[-days:])]
    up, down = sum(d for d in diffs if d > 0), -sum(d for d in diffs if d < 0)
    return 100.0 if down == 0 else 100.0 - 100.0 / (1.0 + up / down)


def flow_average(bars, flows, cfg=CFG):
    """(average price or None, flag). Weighted by the net bought shares of the days that net bought; None when the window as a whole net sold."""
    window = bars[-cfg["flow_days"]:]
    rows = [(b[4], flows[b[0]]) for b in window if flows and b[0] in flows]
    if len(rows) < max(5, len(window) // 2):
        return None, "NO_FLOW_DATA"
    if sum(q for _, q in rows) <= 0:
        return None, "NET_SELLING"
    bought = [(px, q) for px, q in rows if q > 0]
    total = sum(q for _, q in bought)
    return (sum(px * q for px, q in bought) / total, "OK") if total > 0 else (None, "NET_SELLING")


def anchor_candle(bars, cfg=CFG):
    """The up candle of the last `anchor_days` with the biggest traded value against its own 20-day average (2x, or 30 billion won)."""
    ratio_best, value_best = None, None
    for i in range(max(20, len(bars) - cfg["anchor_days"]), len(bars)):
        d, o, h, l, c, v = bars[i]
        if c <= o:
            continue
        value = c * v
        base = sum(b[4] * b[5] for b in bars[i - 20:i]) / 20.0
        ratio = value / base if base > 0 else 0.0
        cell = {"date": d, "open": o, "mid": (o + c) / 2.0, "close": c, "low": l, "value": value, "ratio": ratio}
        if ratio >= cfg["anchor_ratio"] and (ratio_best is None or ratio > ratio_best["ratio"]):
            ratio_best = cell
        if value >= cfg["anchor_value_krw"] and (value_best is None or value > value_best["value"]):
            value_best = cell
    return ratio_best or value_best


def vwap_since(bars, date):
    part = [b for b in bars if b[0] >= date]
    vol = sum(b[5] for b in part)
    return sum((b[2] + b[3] + b[4]) / 3.0 * b[5] for b in part) / vol if vol > 0 else None


def volume_profile(bars, cfg=CFG):
    """[(price, weighted volume, is top bin)] of log-price bins; the recent days weigh double."""
    part = bars[-cfg["profile_days"]:]
    step = math.log1p(cfg["profile_bin"])
    mass = {}
    for i, (_, _, h, l, _, v) in enumerate(part):
        if h <= 0 or l <= 0 or v <= 0:
            continue
        lo, hi = int(math.log(l) / step), int(math.log(h) / step)
        share = v * (cfg["profile_recent_weight"] if i >= len(part) - cfg["profile_recent_days"] else 1.0) / (hi - lo + 1)
        for k in range(lo, hi + 1):
            mass[k] = mass.get(k, 0.0) + share
    if not mass:
        return []
    cut = sorted(mass.values(), reverse=True)[max(0, int(len(mass) * cfg["hvn_share"]) - 1)]
    return [(math.exp((k + 0.5) * step), m, m >= cut) for k, m in sorted(mass.items())]


def swing_pivots(bars, cfg=CFG):
    """Confirmed swing highs / lows of the profile window (k bars on both sides, all of them inside `bars`)."""
    part, k = bars[-cfg["profile_days"]:], cfg["pivot_k"]
    out = []
    for i in range(k, len(part) - k):
        near = part[i - k:i + k + 1]
        if part[i][2] >= max(b[2] for b in near):
            out.append((part[i][2], "HIGH", part[i][0]))
        if part[i][3] <= min(b[3] for b in near):
            out.append((part[i][3], "LOW", part[i][0]))
    return out


def core_zones(bars, atr_value, anchor=None, cfg=CFG):
    """Zones with a confluence score >= 3: HVN / POC +2, repeated touches or a support <-> resistance flip +2, anchor or MA20 / MA60 +1."""
    if not bars or not atr_value:
        return []
    ref, tol = bars[-1][4], cfg["same_level"]
    profile, pivots = volume_profile(bars, cfg), swing_pivots(bars, cfg)
    tops = [(p, m) for p, m, top in profile if top]
    centers, run = [], []
    for p, m in tops:                                   # neighbouring top bins are one heavy area
        if run and p / run[-1][0] - 1 > cfg["profile_bin"] * 1.5:
            centers.append(sum(a * b for a, b in run) / sum(b for _, b in run))
            run = []
        run.append((p, m))
    if run:
        centers.append(sum(a * b for a, b in run) / sum(b for _, b in run))
    centers += [p for p, _, _ in pivots]
    closes = [b[4] for b in bars]
    extra = [sum(closes[-n:]) / n for n in (20, 60) if len(closes) >= n]
    if anchor:
        extra += [anchor["open"], anchor["mid"]]
    scored = []
    for c in centers:
        score, why = 0, []
        if any(abs(p / c - 1) <= tol for p, _ in tops):
            score += 2
            why.append("HVN")
        touched = [(p, kind) for p, kind, _ in pivots if abs(p / c - 1) <= tol]
        flip = {kind for _, kind in touched} == {"HIGH", "LOW"}
        if len(touched) >= 2:
            score += 2
            why.append("FLIP" if flip else f"TOUCH{len(touched)}")
        if any(abs(x / c - 1) <= tol for x in extra):
            score += 1
            why.append("ANCHOR_MA")
        if score >= cfg["min_score"]:
            scored.append((score, len(touched), c, why))
    zones = []
    half = cfg["zone_atr"] * atr_value
    for score, _, c, why in sorted(scored, reverse=True):
        if any(abs(c - z["center"]) <= max(tol * c, 2 * half) for z in zones):
            continue
        zones.append({"zone_low": c - half, "zone_high": c + half, "center": c, "score": score, "why": why, "role": "support" if c <= ref else "resistance"})
    return sorted(zones, key=lambda z: z["center"])


def catalyst_gate(catalyst, prev_close, current=None, cfg=CFG):
    """Reasons to refuse an entry on axis 1 (empty list = passes)."""
    cat = catalyst if isinstance(catalyst, dict) else {}
    out = []
    score = cat.get("score")
    if not isinstance(score, (int, float)) or score < cfg["min_catalyst_score"]:
        out.append("CATALYST_SCORE_BELOW_60")
    if cat.get("anti_thesis_checked") is not True:
        out.append("ANTI_THESIS_NOT_CHECKED")
    upside = cat.get("fair_upside_pct")
    if current and prev_close and isinstance(upside, (int, float)) and upside > 0 and (current / prev_close - 1) * 100 >= upside * cfg["preempt_share"]:
        out.append("ALREADY_PRICED_IN")
    return out


def _tick_down(price):
    return G.round_down_to_tick(price)


def price_plan(bars, flows=None, catalyst=None, require_catalyst=True, current=None, cfg=CFG):
    """limit_price / stop_loss_price / tp1_price with their basis, or status REJECTED with the reasons."""
    out = {"status": "REJECTED", "reasons": [], "warnings": [], "version": VERSION}
    if len(bars) < 60:
        out["reasons"].append("HISTORY_TOO_SHORT")
        return out
    prev_close = bars[-1][4]
    a = atr(bars, cfg["atr_days"])
    anchor = anchor_candle(bars, cfg)
    vwap = vwap_since(bars, anchor["date"]) if anchor else None
    flow_px, flow_flag = flow_average(bars, flows, cfg)
    if flow_flag != "OK":
        out["warnings"].append("FLOW_AVERAGE_" + flow_flag)
    zones = core_zones(bars, a, anchor, cfg)
    out.update({"prev_close": prev_close, "atr_14": a, "foreign_inst_avg_price": flow_px, "anchor_candle": anchor, "vwap": vwap, "core_zones": zones})
    if require_catalyst or catalyst:
        out["reasons"] += catalyst_gate(catalyst, prev_close, current, cfg)
    if not a or a <= 0:
        out["reasons"].append("NO_ATR")
        return out
    grade = str((catalyst or {}).get("grade") or "A").upper()
    supports = [z for z in zones if z["center"] <= prev_close and z["center"] >= prev_close * cfg["support_depth"]]
    picked = None
    for z in sorted(supports, key=lambda z: -z["center"])[:3]:
        inside = lambda x: x is not None and z["zone_low"] <= x <= z["zone_high"]
        have = ["CORE_ZONE"] + (["FLOW_AVG"] if inside(flow_px) else []) + (["ANCHOR_VWAP"] if inside(anchor["mid"] if anchor else None) or inside(vwap) else [])
        if len(have) >= cfg["min_confluence"]:
            picked = (z, have)
            break
    if not picked:
        out["reasons"].append("NO_SUPPORT_CONFLUENCE" if supports else "NO_SUPPORT_ZONE")
        return out
    zone, have = picked
    raw = zone["zone_high"] if grade == "S" else (zone["center"] - 0.25 * a if grade == "B" else (zone["center"] + zone["zone_high"]) / 2.0)
    limit = _tick_down(min(raw, prev_close))
    stop, stop_basis = zone["zone_low"] - cfg["stop_atr"] * a, [f"지지대 하단 {zone['zone_low']:,.0f}원 - {cfg['stop_atr']:g}xATR"]
    levels = [("기준봉 시가", anchor["open"]), ("기준봉 저가", anchor["low"])] if anchor else []
    if flow_px:
        levels.append(("수급 평단 - 0.5xATR", flow_px - 0.5 * a))
    near = [(n, x) for n, x in levels if stop - 0.5 * a <= x <= stop + 0.25 * a]
    if near:                                            # a structural level close by: the stop goes just under it
        name, level = min(near, key=lambda t: t[1])
        stop, _ = level - G.tick_size(level), stop_basis.append(f"{name} {level:,.0f}원 아래")
    if limit - stop < cfg["min_stop_atr"] * a:
        stop = limit - cfg["min_stop_atr"] * a
        stop_basis.append(f"최소 여유 {cfg['min_stop_atr']:g}xATR")
    stop = _tick_down(stop)
    targets = []
    above = [z for z in zones if z["zone_low"] > limit + 0.5 * a]
    if above:
        z = min(above, key=lambda z: z["zone_low"])
        targets.append((z["zone_low"] * (1 - cfg["tp_under_resistance"]), f"저항대 하단 {z['zone_low']:,.0f}원 -{cfg['tp_under_resistance'] * 100:g}%"))
    upside = (catalyst or {}).get("fair_upside_pct")
    if isinstance(upside, (int, float)) and upside > 0:
        targets.append((prev_close * (1 + upside / 100.0), f"재료 적정 상승률 +{upside:g}%"))
    if not targets:
        high = max(b[2] for b in bars[-cfg["profile_days"]:])
        if high > limit * 1.02:
            targets.append((high, f"{cfg['profile_days']}일 고점"))
    if not targets:
        out["reasons"].append("NO_TARGET")
        return out
    target, target_basis = min(targets)
    target = _tick_down(target)
    if stop <= 0 or stop >= limit or target <= limit:
        out["reasons"].append("PRICES_NOT_ORDERED")
        return out
    rr = (target - limit) / (limit - stop)
    out.update({"limit_price": limit, "stop_loss_price": stop, "tp1_price": target, "rr": rr, "support_zone": zone,
                "limit_price_basis": f"{grade}급: 지지대 {zone['zone_low']:,.0f}~{zone['zone_high']:,.0f}원 ({'+'.join(have)}, 점수 {zone['score']})",
                "stop_loss_basis": " / ".join(stop_basis), "tp1_price_basis": target_basis})
    if rr < cfg["min_rr"]:
        out["reasons"].append("RR_BELOW_1_5")
    if not out["reasons"]:
        out["status"] = "OK"
    return out


def mechanical_stop_warning(limit, stop, basis):
    """A stop between -4.5 % and -5.5 % of the limit with no stated structural basis looks mechanical."""
    if limit and stop and 4.5 <= (1 - stop / limit) * 100 <= 5.5 and not str(basis or "").strip():
        return "MECHANICAL_STOP_SUSPECTED"
    return None


def stop_gap_warning(limit, stop, fill, atr_value=None):
    """A fill under the limit that leaves less than 60 % of the intended room (or under 1xATR): mark for a position_updates[] review."""
    if not (limit and stop and fill) or fill >= limit:
        return None
    room = fill - stop
    if room < 0.6 * (limit - stop) or (atr_value and room < atr_value):
        return f"STOP_ROOM_SHRUNK: 체결 {fill:,}원, 손절 {stop:,}원 여유 {room:,}원 (의도 {limit - stop:,}원)"
    return None
