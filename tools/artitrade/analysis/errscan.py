"""Group every error-like row of an export into kinds (owner 2026-12-11: "common errors across all strategies").
Reads (read-only): stock/ARTITRADE_D.sqlite3 issues, coin MA wallet issues, GMO research gmo_issues,
stock/runtime_errors.jsonl, AT_CLOSE research_api_events (ok=0).
Usage: ARTITRADE_LEDGER_ROOT=<restored export> python3 errscan.py [out.json]
"""
import os, re, sys, json, sqlite3, datetime as dt, collections

ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger")
NORM = [(re.compile(r"\b\d{6}\b"), "<code>"), (re.compile(r"KRW-[A-Z0-9]+"), "KRW-<c>"),
        (re.compile(r"0x[0-9a-f]+"), "<hex>"), (re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d[^ ,;)]*"), "<ts>"),
        (re.compile(r"\d+(\.\d+)?"), "N")]


def norm(s, n=110):
    s = str(s or "")
    for rx, rep in NORM:
        s = rx.sub(rep, s)
    return re.sub(r"\s+", " ", s)[:n]


def parse(t):
    try:
        x = dt.datetime.fromisoformat(str(t))
        return x.timestamp() if x.tzinfo else x.replace(tzinfo=dt.timezone(dt.timedelta(hours=9))).timestamp()
    except Exception:
        return None


def ro(f):
    return sqlite3.connect("file:" + os.path.join(ROOT, f) + "?mode=ro&immutable=1", uri=True)


def main(out=None):
    agg = collections.defaultdict(lambda: dict(n=0, first=None, last=None, days=set(), ctx=collections.Counter(), sev=collections.Counter(), srcmax={}))
    srcmax = {}

    def add(src, key, ts, ctx, sev, weight=1):
        t = parse(ts)
        if t is None:
            return
        a = agg[(src, key)]
        a["n"] += weight
        a["first"] = t if a["first"] is None else min(a["first"], t)
        a["last"] = t if a["last"] is None else max(a["last"], t)
        a.setdefault("ts",[]).append((t,weight))
        a["days"].add(dt.datetime.fromtimestamp(t, dt.timezone(dt.timedelta(hours=9))).strftime("%m-%d"))
        a["ctx"][ctx] += weight
        a["sev"][sev] += weight
        srcmax[src] = max(srcmax.get(src, 0), t)

    d = ro("stock/ARTITRADE_D.sqlite3")
    for at, sev, code, msg in d.execute("select seen_at,severity,code,message from issues"):
        add("stock.issues", "%s | %s" % (code, norm(msg)), at, code, sev)
    c = ro("coin/ma_epoch_v067/upbit_paper.sqlite3")
    for at, sev, code, msg in c.execute("select at,severity,code,message from issues"):
        add("coin.issues", "%s | %s" % (code, norm(msg)), at, code, sev)
    g = ro("stock/PROJECTGMO_V1.0_research.sqlite3")
    for at, cat, code, det in g.execute("select at,category,code,detail from gmo_issues"):
        add("gmo.issues", "%s | %s" % (cat, norm(det, 60)), at, cat, "GMO")
    for line in open(os.path.join(ROOT, "stock/runtime_errors.jsonl"), encoding="utf8", errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        tb = [x for x in (r.get("traceback") or "").strip().splitlines() if x.strip()]
        last = tb[-1] if tb else ""
        ctx = re.sub(r":.*", "", str(r.get("context")))
        add("stock.runtime_errors", "%s | %s" % (ctx, norm(last)), r.get("seen_at"), ctx, "EXC", int(r.get("occurrences") or 1))
    a = ro("stock/close/AT_CLOSE_PAPER.sqlite3")
    for ts_, op, det in a.execute("select ts,operation,detail from research_api_events where ok=0 or ok='0'"):
        add("stock.api_events", "%s | %s" % (op, norm(det, 60)), ts_, op, "API")
    rows = []
    for (src, key), v in agg.items():
        span = max(1, len(v["days"]))
        rows.append(dict(src=src, kind=key, n=v["n"], first=dt.datetime.fromtimestamp(v["first"], dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes"),
                         last=dt.datetime.fromtimestamp(v["last"], dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes"),
                         active_days=span, per_active_day=round(v["n"] / span, 1), sev=dict(v["sev"]), ctx_top=v["ctx"].most_common(3),
                         source_end=dt.datetime.fromtimestamp(srcmax[src], dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes"),
                         still_24h=(srcmax[src] - v["last"]) <= 86400,
                         n_24h=sum(w for t, w in v.get("ts", []) if t >= srcmax[src] - 86400)))
    rows.sort(key=lambda r: -r["n"])
    if out:
        json.dump(rows, open(out, "w"), ensure_ascii=False, indent=1)
    return rows


if __name__ == "__main__":
    for r in main(sys.argv[1] if len(sys.argv) > 1 else None)[:int(os.environ.get("TOP", "40"))]:
        print(r["n"], r["src"], "|", r["kind"][:95], "|", r["first"][5:], "->", r["last"][5:], "| d", r["active_days"], "| 24h", r["still_24h"], r["n_24h"], "|", r["sev"])
