"""0.3.33: news trading (뉴스매매) directive loader - file name check, schema validation, NO_TRADE, and the idempotency key.

GEM writes one directive per tier and day into `01_OPEN/CH_GEM_AG`, named
`YYYYMMDD_NNN_FROM-GEM_TO-AG_PENDING_<데일리|주간|월간>_뉴스매매_지시서.(json|md)`. This module only READS such a file and answers one of:
NEW (valid, never seen), NO_TRADE (valid "do nothing today"), DUPLICATE (same directive already handled), CONFLICT (same directive id,
different content - blocked, a human decides), INVALID (schema / value error, every error listed), UNREADABLE (e.g. a .gdoc pointer).

It never places an order and never decides a risk limit (that is `news_risk_guard`). PAPER only. Nothing here touches a vendor store,
a wallet or another strategy's ledger. The only file it writes is its own table `news_directive_seen` in the news SQLite file.

UNVERIFIED: no real GEM directive sample existed when this was written (the channel only holds .gdoc pointers). The accepted shapes are
(1) a JSON object, (2) a Markdown file with one fenced ```json block, (3) a Markdown / text file with `key: value` header lines (enough for
NO_TRADE). Field names are listed in SCHEMA_DOC; unknown fields are kept in `extra` and never act.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

VERSION = "NEWS_DIRECTIVE_LOADER_V0333"
KST = dt.timezone(dt.timedelta(hours=9))
TIERS = ("DAILY", "WEEKLY", "MONTHLY")
TIER_LABEL = {"DAILY": "데일리", "WEEKLY": "주간", "MONTHLY": "월간"}
TIER_ALIAS = {"DAILY": "DAILY", "D": "DAILY", "데일리": "DAILY", "일간": "DAILY", "일일": "DAILY",
              "WEEKLY": "WEEKLY", "W": "WEEKLY", "주간": "WEEKLY", "주": "WEEKLY",
              "MONTHLY": "MONTHLY", "M": "MONTHLY", "월간": "MONTHLY", "월": "MONTHLY"}
TAG_ROOT = "뉴스매매"
SCHEMA_VERSION = 1
SCHEMA_VERSIONS = (1, 2)
MIXED = "MIXED"                                          # schema 2: every order carries its own tier in `track`
ACTIONS = ("HOLD", "ADJUST_TARGETS", "PARTIAL_EXIT", "FORCE_EXIT")
# scenario keys of a schema 2 order / position update: name -> (lowest, highest)
SCENARIO_NUMBERS = {"tp1_exit_ratio": (0.0, 1.0), "trailing_pct": (0.1, 50.0), "atr_trailing_mult": (0.1, 10.0), "climax_turnover_ratio": (0.01, 10.0),
                    "upper_wick_drop_pct": (0.5, 30.0), "index_shock_exit_pct": (-30.0, -0.1), "dead_momentum_days": (1.0, 60.0), "dead_momentum_vol_ratio": (0.05, 2.0),
                    "flash_drop_pct": (0.1, 50.0), "flash_window_sec": (1.0, 3600.0), "leader_exit_pct": (0.1, 50.0), "time_stop_days": (0.0, 400.0)}
SCENARIO_FLAGS = ("breakeven_after_tp1", "exit_below_ma5")
UPDATE_ORDER_KEYS = ("tp1_price", "chart_levels", "scenarios", "track")
SCHEMA_DOC = {
    "directive": ["date (YYYY-MM-DD)", "tier (DAILY|WEEKLY|MONTHLY or 데일리|주간|월간)", "decision (TRADE|NO_TRADE)", "no_trade_reason", "directive_id (optional)", "orders[]", "schema_version (optional)"],
    "order": ["code (6 chars)", "name", "side (BUY)", "limit_price (won, > 0)", "qty or budget_krw", "stop_loss_price or stop_loss_pct", "prev_close", "take_profit_pct",
              "trailing_pct", "flash_drop_pct", "flash_window_sec", "time_stop_at (ISO) or time_stop_days", "leader_code", "leader_exit_pct", "valid_until (ISO)", "reason",
              "min_trading_value_krw (won traded today, entry waits below it)", "max_entry_gap_pct (default DAILY 12 / WEEKLY 15, hard cap 20)"],
}
FILE_RE = re.compile(r"^(?P<date>\d{8})_(?P<seq>\d{3,4})_FROM-(?P<src>[A-Z]+)_TO-(?P<dst>[A-Z]+)(?:_(?P<status>PENDING|URGENT))?_(?P<topic>.+)\.(?P<ext>json|md|txt|gdoc)$", re.I)
CODE_RE = re.compile(r"^[0-9]{4}[0-9A-Z]{2}$")
_LOCK = threading.Lock()

NEW, NO_TRADE, DUPLICATE, CONFLICT, INVALID, UNREADABLE = "NEW", "NO_TRADE", "DUPLICATE", "CONFLICT", "INVALID", "UNREADABLE"


def normalize_tier(v):
    return TIER_ALIAS.get(str(v or "").strip().upper()) or TIER_ALIAS.get(str(v or "").strip())


def tier_tag(tier):
    """`뉴스매매 > 데일리` - the tag every order, position, pending row and fill of this strategy carries."""
    return f"{TAG_ROOT} > {TIER_LABEL.get(tier, str(tier))}"


def parse_filename(name):
    m = FILE_RE.match(Path(str(name)).name)
    if not m:
        return None
    d = m.groupdict()
    d["status"] = (d.get("status") or "").upper()
    d["ext"] = d["ext"].lower()
    d["directive_id"] = f"{d['date']}_{d['seq']}"
    topic = d["topic"]
    d["tier_from_name"] = next((TIER_ALIAS[k] for k in ("데일리", "주간", "월간") if k in topic), None)
    d["is_news_directive"] = d["src"] == "GEM" and d["dst"] == "AG" and TAG_ROOT in topic and "지시서" in topic
    return d


@dataclass
class Order:
    code: str
    name: str = ""
    side: str = "BUY"
    limit_price: int = 0
    qty: int = 0
    budget_krw: int = 0
    stop_loss_price: int = 0
    stop_loss_pct: float = 0.0
    prev_close: int = 0
    take_profit_pct: float = 0.0
    trailing_pct: float = 0.0
    flash_drop_pct: float = 0.0
    flash_window_sec: int = 0
    time_stop_at: str = ""
    time_stop_days: float = -1.0
    leader_code: str = ""
    leader_exit_pct: float = 0.0
    valid_until: str = ""
    reason: str = ""
    min_trading_value_krw: int = 0
    max_entry_gap_pct: float = 0.0
    priority: int = 0                   # 1 = first choice; 0 = not stated (the bridge then uses the place in the list)
    extra: dict = field(default_factory=dict)
    tier: str = ""                      # schema 2: DAILY | WEEKLY | MONTHLY of this order (`track`)
    tp1_price: int = 0                  # schema 2: first target price; 0 = entry + take_profit_pct
    scenarios: dict = field(default_factory=dict)
    chart_levels: dict = field(default_factory=dict)

    def to_dict(self):
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    def hash_dict(self):
        """Schema 2 fields are left out while empty, so a schema 1 directive keeps the hash it had before (no false CONFLICT after an upgrade)."""
        d = self.to_dict()
        for k in ("tier", "tp1_price", "scenarios", "chart_levels"):
            if not d[k]:
                del d[k]
        return d


@dataclass
class Directive:
    directive_id: str
    date: str
    tier: str
    decision: str                       # TRADE | NO_TRADE
    no_trade_reason: str = ""
    orders: list = field(default_factory=list)
    content_hash: str = ""
    idem_key: str = ""
    source_name: str = ""
    extra: dict = field(default_factory=dict)
    schema: int = 1
    position_updates: list = field(default_factory=list)
    market_guard: dict = field(default_factory=dict)
    cancel_pending: bool = False

    @property
    def tag(self):
        return tier_tag(self.tier)


@dataclass
class LoadResult:
    status: str                         # NEW | NO_TRADE | DUPLICATE | CONFLICT | INVALID | UNREADABLE
    directive: Directive | None = None
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    source_name: str = ""

    @property
    def tradable(self):
        return self.status == NEW and self.directive is not None and self.directive.decision == "TRADE" and bool(self.directive.orders)


# ---------------------------------------------------------------- reading
def _header_pairs(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]?\s*([A-Za-z_][A-Za-z0-9_]*|[가-힣_ ]{2,20})\s*[:=：]\s*(.+?)\s*$", line)
        if m and m.group(1).strip().lower() not in out:
            out[m.group(1).strip().lower()] = m.group(2).strip().strip("`")
    return out


_HEADER_ALIAS = {"결정": "decision", "판단": "decision", "구분": "tier", "계층": "tier", "날짜": "date", "일자": "date", "사유": "no_trade_reason", "지시서번호": "directive_id"}


def parse_text(text, ext):
    """-> (dict, error). JSON object, fenced ```json block, or `key: value` header lines."""
    text = (text or "").lstrip("﻿")
    if not text.strip():
        return None, "EMPTY_FILE"
    ext = (ext or "").lower().lstrip(".")
    if ext == "json" or text.lstrip().startswith("{"):
        try:
            obj = json.loads(text)
        except ValueError as exc:
            if ext == "json":
                return None, f"JSON_PARSE_ERROR: {str(exc)[:80]}"
            obj = None
        if isinstance(obj, dict):
            return obj, ""
        if ext == "json":
            return None, "JSON_NOT_AN_OBJECT"
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj, ""
        except ValueError as exc:
            return None, f"FENCED_JSON_PARSE_ERROR: {str(exc)[:80]}"
    pairs = _header_pairs(text)
    pairs = {_HEADER_ALIAS.get(k, k): v for k, v in pairs.items()}
    if pairs.get("decision") or pairs.get("tier") or pairs.get("date"):
        return {k: v for k, v in pairs.items()}, ""
    return None, "NO_STRUCTURED_CONTENT"


# ---------------------------------------------------------------- validation
def _int(v, name, errs, minimum=0, required=False):
    if v in (None, ""):
        if required:
            errs.append(f"{name}: required")
        return 0
    try:
        f = float(str(v).replace(",", "").replace("원", "").strip())
    except ValueError:
        errs.append(f"{name}: not a number ({str(v)[:20]})")
        return 0
    if f != f or f in (float("inf"), float("-inf")) or f != int(f):
        errs.append(f"{name}: must be a whole number ({str(v)[:20]})")
        return 0
    if int(f) < minimum:
        errs.append(f"{name}: below {minimum}")
        return 0
    return int(f)


def _pct(v, name, errs, hi=100.0):
    if v in (None, ""):
        return 0.0
    try:
        f = float(str(v).replace("%", "").strip())
    except ValueError:
        errs.append(f"{name}: not a number ({str(v)[:20]})")
        return 0.0
    if f != f or f < 0 or f > hi:
        errs.append(f"{name}: out of range 0..{hi:g}")
        return 0.0
    return f


def _iso(v, name, errs):
    if v in (None, ""):
        return ""
    try:
        t = dt.datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        errs.append(f"{name}: not an ISO time ({str(v)[:25]})")
        return ""
    if not t.tzinfo:
        t = t.replace(tzinfo=KST)
    return t.astimezone(KST).isoformat(timespec="seconds")


def _priority(raw):
    """priority / rank field, else 'N순위' in the reason; a '조건부' line without a number is never a first or second choice (99)."""
    for k in ("priority", "rank"):
        v = str(raw.get(k) or "").strip()
        if v.isdigit() and int(v) >= 1:
            return int(v)
    text = str(raw.get("reason") or "")
    m = re.search(r"(\d+)\s*순위", text)
    if m:
        return int(m.group(1))
    return 99 if "조건부" in text else 0


def scenarios_of(raw, tag, errs, warns):
    """The known scenario keys of one dict, checked. `hard_breakeven_after_tp1` is an engine rule and cannot be switched off."""
    out = {}
    if raw in (None, ""):
        return out
    if not isinstance(raw, dict):
        errs.append(f"{tag}: not an object")
        return out
    for k, v in raw.items():
        if k in SCENARIO_NUMBERS:
            if v in (None, ""):
                continue
            lo, hi = SCENARIO_NUMBERS[k]
            try:
                f = float(str(v).replace("%", "").strip())
            except ValueError:
                errs.append(f"{tag}.{k}: not a number")
                continue
            if k == "upper_wick_drop_pct":
                f = abs(f)
            if f != f or f < lo or f > hi:
                errs.append(f"{tag}.{k}: out of range {lo:g}..{hi:g}")
                continue
            out[k] = f
        elif k in SCENARIO_FLAGS:
            out[k] = v is True or str(v).strip().lower() == "true"
        elif k == "leader_code":
            code = str(v or "").strip().upper()
            if code and not CODE_RE.match(code):
                errs.append(f"{tag}.leader_code: not a 6-character KRX code")
            elif code:
                out[k] = code
        elif k == "hard_breakeven_after_tp1":
            if v is False or str(v).strip().lower() == "false":
                warns.append(f"{tag}.hard_breakeven_after_tp1 cannot be switched off (engine rule)")
        else:
            warns.append(f"{tag}.{k}: unknown key, not used")
    return out


def levels_of(raw):
    """chart_levels as written; resistance_levels / round_figures reduced to positive whole numbers."""
    if not isinstance(raw, dict):
        return {}
    out = dict(raw)
    for k in ("resistance_levels", "round_figures"):
        if k in out:
            vals = out[k] if isinstance(out[k], list) else []
            out[k] = [int(x) for x in vals if isinstance(x, (int, float)) and x > 0]
    return out


def validate_order(raw, idx, warns=None, schema=1):
    errs = []
    warns = [] if warns is None else warns
    tag = f"orders[{idx}]"
    if not isinstance(raw, dict):
        return None, [f"{tag}: not an object"]
    code = str(raw.get("code") or raw.get("symbol") or "").strip().upper()
    if code.startswith("A") and len(code) == 7:
        code = code[1:]
    if not CODE_RE.match(code):
        errs.append(f"{tag}.code: not a 6-character KRX code ({code[:12] or 'empty'})")
    side = str(raw.get("side") or "BUY").strip().upper()
    if side in ("매수",):
        side = "BUY"
    if side != "BUY":
        errs.append(f"{tag}.side: only BUY is accepted from a directive ({side[:8]}); exits belong to the exit engine")
    limit = _int(raw.get("limit_price", raw.get("price")), f"{tag}.limit_price", errs, minimum=1, required=True)
    qty = _int(raw.get("qty", raw.get("quantity")), f"{tag}.qty", errs, minimum=1)
    budget = _int(raw.get("budget_krw", raw.get("budget")), f"{tag}.budget_krw", errs, minimum=1)
    if not qty and not budget and not any(e.startswith(f"{tag}.qty") or e.startswith(f"{tag}.budget") for e in errs):
        errs.append(f"{tag}: qty or budget_krw is required")
    stop_p = _int(raw.get("stop_loss_price"), f"{tag}.stop_loss_price", errs, minimum=1)
    stop_pct = _pct(raw.get("stop_loss_pct"), f"{tag}.stop_loss_pct", errs, hi=50.0)
    if not stop_p and not stop_pct:
        errs.append(f"{tag}: stop_loss_price or stop_loss_pct is required (the loss limit cannot be checked without it)")
    if stop_p and limit and stop_p >= limit:
        errs.append(f"{tag}.stop_loss_price: must be below limit_price")
    tsd = raw.get("time_stop_days")
    tsd_f = -1.0
    if tsd not in (None, ""):
        try:
            tsd_f = float(tsd)
            if tsd_f < 0 or tsd_f > 400:
                errs.append(f"{tag}.time_stop_days: out of range 0..400")
                tsd_f = -1.0
        except ValueError:
            errs.append(f"{tag}.time_stop_days: not a number")
    known = {"code", "symbol", "name", "side", "limit_price", "price", "qty", "quantity", "budget_krw", "budget", "stop_loss_price", "stop_loss_pct", "prev_close",
             "take_profit_pct", "trailing_pct", "flash_drop_pct", "flash_window_sec", "time_stop_at", "time_stop_days", "leader_code", "leader_exit_pct", "valid_until", "reason",
             "min_trading_value_krw", "max_entry_gap_pct", "priority", "rank"}
    if schema >= 2:
        known |= set(UPDATE_ORDER_KEYS)
        levels = levels_of(raw.get("chart_levels"))
        scen = scenarios_of(raw.get("scenarios"), f"{tag}.scenarios", errs, warns)
        tp1 = _int(raw.get("tp1_price", levels.get("tp1_price")), f"{tag}.tp1_price", errs, minimum=1)
        if tp1 and limit and tp1 <= limit:
            errs.append(f"{tag}.tp1_price: must be above limit_price")
        raw = dict(raw)
        for k in ("trailing_pct", "flash_drop_pct", "flash_window_sec", "leader_code", "leader_exit_pct", "time_stop_days"):
            if raw.get(k) in (None, "") and scen.get(k) not in (None, ""):
                raw[k] = int(scen[k]) if k == "flash_window_sec" else scen[k]
        tsd = raw.get("time_stop_days")
        if tsd not in (None, "") and tsd_f < 0:
            tsd_f = float(tsd)
    leader = str(raw.get("leader_code") or "").strip().upper()
    if leader and not CODE_RE.match(leader):
        errs.append(f"{tag}.leader_code: not a 6-character KRX code")
    if errs:
        return None, errs
    o = Order(code=code, name=str(raw.get("name") or "")[:40], side=side, limit_price=limit, qty=qty, budget_krw=budget, stop_loss_price=stop_p, stop_loss_pct=stop_pct,
              prev_close=_int(raw.get("prev_close"), f"{tag}.prev_close", errs, minimum=1), take_profit_pct=_pct(raw.get("take_profit_pct"), f"{tag}.take_profit_pct", errs, hi=100.0),
              trailing_pct=_pct(raw.get("trailing_pct"), f"{tag}.trailing_pct", errs, hi=50.0), flash_drop_pct=_pct(raw.get("flash_drop_pct"), f"{tag}.flash_drop_pct", errs, hi=50.0),
              flash_window_sec=_int(raw.get("flash_window_sec"), f"{tag}.flash_window_sec", errs, minimum=1), time_stop_at=_iso(raw.get("time_stop_at"), f"{tag}.time_stop_at", errs),
              time_stop_days=tsd_f, leader_code=leader, leader_exit_pct=_pct(raw.get("leader_exit_pct"), f"{tag}.leader_exit_pct", errs, hi=50.0),
              valid_until=_iso(raw.get("valid_until"), f"{tag}.valid_until", errs), reason=str(raw.get("reason") or "")[:600], priority=_priority(raw),
              min_trading_value_krw=_int(raw.get("min_trading_value_krw"), f"{tag}.min_trading_value_krw", errs, minimum=1),
              max_entry_gap_pct=_pct(raw.get("max_entry_gap_pct"), f"{tag}.max_entry_gap_pct", errs, hi=30.0),
              extra={k: v for k, v in raw.items() if k not in known})
    if errs:
        return None, errs
    if schema >= 2:
        o.tier = normalize_tier(raw.get("track")) or ""
        if raw.get("track") not in (None, "") and not o.tier:
            return None, [f"{tag}.track: must be DAILY / WEEKLY / MONTHLY"]
        o.tp1_price, o.scenarios, o.chart_levels = tp1, scen, levels
    return o, []


def validate_update(raw, idx, warns):
    """One position_updates[] item -> dict. A broken item carries `error` and is only logged: it never blocks the rest of the directive."""
    tag = f"position_updates[{idx}]"
    if not isinstance(raw, dict):
        return {"code": "", "action": "", "error": f"{tag}: not an object"}
    code = str(raw.get("code") or raw.get("symbol") or "").strip().upper()
    if code.startswith("A") and len(code) == 7:
        code = code[1:]
    action = str(raw.get("action") or "").strip().upper()
    u = {"code": code, "action": action, "name": str(raw.get("name") or "")[:40], "reason": str(raw.get("reason") or "")[:600], "error": ""}
    errs = []
    if not CODE_RE.match(code):
        errs.append(f"{tag}.code: not a 6-character KRX code")
    if action not in ACTIONS:
        errs.append(f"{tag}.action: must be one of {', '.join(ACTIONS)}")
    for k in ("tp1_price", "stop_loss_price"):
        v = raw.get(k)
        u[k] = 0 if v in (None, "") else _int(v, f"{tag}.{k}", errs, minimum=1)
    ratio = raw.get("exit_ratio")
    u["exit_ratio"] = 0.0
    if ratio not in (None, ""):
        try:
            u["exit_ratio"] = float(ratio)
        except (TypeError, ValueError):
            errs.append(f"{tag}.exit_ratio: not a number")
        if not 0.0 < u["exit_ratio"] <= 1.0:
            errs.append(f"{tag}.exit_ratio: out of range 0..1")
    if action == "PARTIAL_EXIT" and not u["exit_ratio"]:
        errs.append(f"{tag}.exit_ratio: required for PARTIAL_EXIT")
    u["scenarios_override"] = scenarios_of(raw.get("scenarios_override"), f"{tag}.scenarios_override", errs, warns)
    levels = levels_of(raw.get("chart_levels"))
    if levels.get("resistance_levels"):
        u["scenarios_override"]["resistance_levels"] = levels["resistance_levels"]
    u["error"] = "; ".join(errs)
    return u


def canonical_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def validate(raw, source_name=""):
    """Schema check of a parsed object. Returns LoadResult with status NEW / NO_TRADE / INVALID (store checks come later)."""
    errs, warns = [], []
    if not isinstance(raw, dict):
        return LoadResult(INVALID, errors=["directive is not an object"], source_name=source_name)
    meta = parse_filename(source_name) if source_name else None
    sv = raw.get("schema_version")
    schema = SCHEMA_VERSION
    if sv not in (None, ""):
        if str(sv) in [str(v) for v in SCHEMA_VERSIONS]:
            schema = int(str(sv))
        else:
            errs.append(f"schema_version: {sv} is not supported (expected {' or '.join(str(v) for v in SCHEMA_VERSIONS)})")
    tier = normalize_tier(raw.get("tier") or raw.get("계층"))
    if schema >= 2 and str(raw.get("tier") or "").strip().upper() in (MIXED, "혼합"):
        tier = MIXED
    if tier is None and meta and meta.get("tier_from_name"):
        tier = meta["tier_from_name"]
        warns.append("tier taken from the file name")
    elif tier and tier != MIXED and meta and meta.get("tier_from_name") and tier != meta["tier_from_name"]:
        errs.append(f"tier: {tier} in the content, {meta['tier_from_name']} in the file name")
    if tier is None:
        errs.append("tier: must be DAILY / WEEKLY / MONTHLY (데일리 / 주간 / 월간)")
    date_s = str(raw.get("date") or raw.get("일자") or "").strip()
    if not date_s and meta:
        date_s = f"{meta['date'][:4]}-{meta['date'][4:6]}-{meta['date'][6:]}"
        warns.append("date taken from the file name")
    try:
        dt.date.fromisoformat(date_s)
    except ValueError:
        errs.append(f"date: not YYYY-MM-DD ({date_s[:12] or 'empty'})")
    decision = str(raw.get("decision") or "").strip().upper().replace(" ", "_").replace("-", "_")
    if decision in ("NOTRADE", "NO_TRADE", "무거래", "관망", "매매없음"):
        decision = "NO_TRADE"
    if raw.get("no_trade") is True and not decision:
        decision = "NO_TRADE"
    updates = []
    if schema >= 2:
        rawu = raw.get("position_updates")
        if rawu not in (None, "") and not isinstance(rawu, list):
            errs.append("position_updates: not a list")
        updates = [validate_update(u, i, warns) for i, u in enumerate(rawu)] if isinstance(rawu, list) else []
        warns += [u["error"] for u in updates if u["error"]]
        if decision in ("HOLD", "UPDATE", "보유유지"):
            decision = "TRADE"
    if not decision:
        decision = "TRADE" if raw.get("orders") or updates else ""
    if decision not in ("TRADE", "NO_TRADE"):
        errs.append("decision: must be TRADE or NO_TRADE")
    directive_id = str(raw.get("directive_id") or (meta or {}).get("directive_id") or "").strip()
    if not directive_id:
        errs.append("directive_id: missing (no id field and the file name does not carry YYYYMMDD_NNN)")
    orders = []
    rawo = raw.get("orders")
    if decision == "TRADE":
        if schema >= 2 and updates and not rawo:
            rawo = []                                                        # position updates only
        elif not isinstance(rawo, list) or not rawo:
            errs.append("orders: a TRADE directive needs at least one order (say NO_TRADE to do nothing)")
        else:
            seen = set()
            for i, ro in enumerate(rawo):
                o, e = validate_order(ro, i, warns, schema)
                if o and schema >= 2 and not o.tier:
                    if tier == MIXED:
                        e = e + [f"orders[{i}].track: required in a MIXED directive"]
                        o = None
                errs += e
                if o:
                    if o.code in seen:
                        errs.append(f"orders[{i}].code: {o.code} appears twice in one directive")
                    seen.add(o.code)
                    orders.append(o)
    elif decision == "NO_TRADE" and rawo:
        warns.append("NO_TRADE directive carries orders - they are ignored")
    if errs:
        return LoadResult(INVALID, errors=errs, warnings=warns, source_name=source_name)
    body = {"date": date_s, "tier": tier, "decision": decision, "orders": [o.hash_dict() for o in orders] if decision == "TRADE" else []}
    cancel = schema >= 2 and raw.get("cancel_pending_orders") is True
    if schema >= 2:                                          # schema 2 is sent by time slot: the same words under a new id are a new instruction (a second NO_TRADE must
        body.update(position_updates=updates, cancel_pending_orders=cancel, directive_id=directive_id)      # cancel again); the bridge refuses a second buy of a filled order
    content_hash = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
    d = Directive(directive_id=directive_id, date=date_s, tier=tier, decision=decision, no_trade_reason=str(raw.get("no_trade_reason") or raw.get("reason") or "")[:200],
                  orders=orders if decision == "TRADE" else [], content_hash=content_hash,
                  idem_key=f"{directive_id}|{tier}|{content_hash[:16]}", source_name=Path(source_name).name if source_name else "",
                  schema=schema, position_updates=updates, cancel_pending=cancel,
                  market_guard=raw.get("market_guard") if schema >= 2 and isinstance(raw.get("market_guard"), dict) else {},
                  extra={k: v for k, v in raw.items() if k not in ("orders", "tier", "date", "decision", "directive_id", "schema_version", "no_trade_reason", "no_trade",
                                                                  "position_updates", "market_guard", "cancel_pending_orders")})
    return LoadResult(NO_TRADE if decision == "NO_TRADE" else NEW, directive=d, warnings=warns, source_name=source_name)


def load_file(path):
    """Read + validate one file (no store involved)."""
    p = Path(path)
    name = p.name
    meta = parse_filename(name)
    if meta and meta["ext"] == "gdoc":
        return LoadResult(UNREADABLE, errors=["Google Docs pointer (.gdoc): the body cannot be read locally - open it in Google Docs"], source_name=name)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return LoadResult(UNREADABLE, errors=[f"cannot read file: {type(exc).__name__}"], source_name=name)
    obj, err = parse_text(text, (meta or {}).get("ext") or p.suffix)
    if obj is None:
        return LoadResult(INVALID, errors=[err], source_name=name)
    return validate(obj, name)


# ---------------------------------------------------------------- idempotency
class DirectiveLedger:
    """`news_directive_seen`: one row per handled directive. INSERT OR IGNORE on the primary key makes a second execution impossible, also across restarts."""
    SCHEMA = """CREATE TABLE IF NOT EXISTS news_directive_seen(
      directive_id TEXT PRIMARY KEY, tier TEXT NOT NULL, content_hash TEXT NOT NULL, idem_key TEXT NOT NULL, decision TEXT NOT NULL, source_name TEXT NOT NULL DEFAULT '',
      first_seen_at TEXT NOT NULL, order_count INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'ACCEPTED')"""

    def __init__(self, db_path):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._cx() as cx:
            cx.execute(self.SCHEMA)

    @contextmanager
    def _cx(self):
        """One short connection per call, committed and CLOSED (an open handle would lock the file on Windows)."""
        cx = sqlite3.connect(self.db_path, timeout=10)
        try:
            cx.execute("PRAGMA journal_mode=WAL")
            with cx:
                yield cx
        finally:
            cx.close()

    def check(self, d: Directive):
        """-> NEW | DUPLICATE | CONFLICT (read only)."""
        with self._cx() as cx:
            row = cx.execute("SELECT content_hash FROM news_directive_seen WHERE directive_id=?", (d.directive_id,)).fetchone()
            if row is None:
                same = cx.execute("SELECT directive_id FROM news_directive_seen WHERE content_hash=?", (d.content_hash,)).fetchone()
                return DUPLICATE if same else NEW
        return DUPLICATE if row[0] == d.content_hash else CONFLICT

    def register(self, d: Directive, state="ACCEPTED"):
        """Atomic claim. True only for the first caller of this directive id (and content)."""
        with _LOCK:
            if self.check(d) != NEW:
                return False
            now = dt.datetime.now(KST).isoformat(timespec="seconds")
            with self._cx() as cx:
                cur = cx.execute("INSERT OR IGNORE INTO news_directive_seen(directive_id,tier,content_hash,idem_key,decision,source_name,first_seen_at,order_count,state) VALUES(?,?,?,?,?,?,?,?,?)",
                                 (d.directive_id, d.tier, d.content_hash, d.idem_key, d.decision, d.source_name, now, len(d.orders), state))
                return cur.rowcount == 1

    def set_state(self, directive_id, state):
        with self._cx() as cx:
            cx.execute("UPDATE news_directive_seen SET state=? WHERE directive_id=?", (state, directive_id))

    def seen_ids(self):
        with self._cx() as cx:
            return [r[0] for r in cx.execute("SELECT directive_id FROM news_directive_seen ORDER BY directive_id")]


def accept(result: LoadResult, ledger: DirectiveLedger):
    """Idempotent gate: turns NEW / NO_TRADE into DUPLICATE or CONFLICT when the directive was already handled, and claims it otherwise.
    The caller may enqueue orders ONLY when the returned status is NEW (and `tradable`)."""
    if result.directive is None or result.status not in (NEW, NO_TRADE):
        return result
    d = result.directive
    verdict = ledger.check(d)
    if verdict == CONFLICT:
        result.status = CONFLICT
        result.errors.append(f"directive {d.directive_id} was already handled with different content - blocked until a person decides")
        return result
    if verdict == DUPLICATE:
        result.status = DUPLICATE
        return result
    if not ledger.register(d, state="NO_TRADE" if d.decision == "NO_TRADE" else "ACCEPTED"):
        result.status = DUPLICATE                   # lost the race to another caller
    return result


def scan_folder(folder, ledger: DirectiveLedger, today=None):
    """Load every news directive file of the channel folder once. Non-directive files are skipped silently; a .gdoc is reported UNREADABLE.
    Results are sorted by file name (date, number) so an earlier directive is always handled first."""
    out = []
    root = Path(folder)
    if not root.is_dir():
        return out
    for p in sorted(root.iterdir(), key=lambda x: x.name, reverse=True):     # newest number first: a re-issue with the same orders is the one that counts (GEM #004)
        meta = parse_filename(p.name)
        if not meta or not meta["is_news_directive"]:
            continue
        res = load_file(p)
        if today and res.directive and res.directive.date != today.isoformat():
            res.warnings.append(f"directive date {res.directive.date} is not today ({today.isoformat()})")
        out.append(accept(res, ledger))
    return out[::-1]
