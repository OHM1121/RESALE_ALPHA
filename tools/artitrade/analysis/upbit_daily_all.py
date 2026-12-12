"""2026-12-11: daily bars of EVERY KRW market on Upbit (wider sample for the cheap-market study). Resumable json cache. Usage: upbit_daily_all.py <out json>"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cheap_study as cs


def main():
    out = sys.argv[1]; d = json.load(open(out)) if os.path.exists(out) else {}
    ms = [m["market"] for m in json.loads(cs.get("https://api.upbit.com/v1/market/all?isDetails=false")) if m["market"].startswith("KRW-")] if isinstance(cs.get("https://api.upbit.com/v1/market/all?isDetails=false"), (str, bytes)) else [m["market"] for m in cs.get("https://api.upbit.com/v1/market/all?isDetails=false") if m["market"].startswith("KRW-")]
    for k, m in enumerate(ms):
        if m in d: continue
        try: d[m] = cs.daily(m)
        except Exception as e: print("fail", m, e); continue
        if k % 10 == 0: json.dump(d, open(out, "w")); print(k, len(ms), m, len(d[m]), flush=True)
    json.dump(d, open(out, "w")); print("done", len(d))


if __name__ == "__main__": main()
