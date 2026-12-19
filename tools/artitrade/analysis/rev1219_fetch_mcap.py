"""Market value now (public Naver mobile API) -> shares = market value / last close, for every code with KRX daily prices."""
import json, sys, time, urllib.request, pathlib, re
Y = pathlib.Path(sys.argv[1]); out = {}
for p in sorted(Y.glob("[0-9]*.json")):
    c = p.stem
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://m.stock.naver.com/api/stock/{c}/integration", headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as r:
            d = json.loads(r.read().decode("utf-8"))
        mv = next((x["value"] for x in d.get("totalInfos", []) if x.get("code") == "marketValue"), "")
        last = float(next((x["value"] for x in d.get("totalInfos", []) if x.get("code") == "lastClosePrice"), "0").replace(",", ""))
        jo = re.search(r"([\d,]+)조", mv); ek = re.search(r"([\d,]+)억", mv)
        won = (int(jo.group(1).replace(",", "")) * 10**12 if jo else 0) + (int(ek.group(1).replace(",", "")) * 10**8 if ek else 0)
        if won and last: out[c] = won / last
    except Exception: pass
    time.sleep(0.12)
(Y / "shares.json").write_text(json.dumps(out)); print("shares", len(out))
