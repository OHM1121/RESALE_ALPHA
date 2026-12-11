"""BTCUSDT spot klines (Binance public archive data.binance.vision) -> one npy per interval in the work folder. No keys. Usage: btclows_fetch.py <work dir>"""
import io, sys, zipfile, urllib.request, numpy as np
from concurrent.futures import ThreadPoolExecutor
W = sys.argv[1]
def month(a):
    iv, y, m = a
    u = f"https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/{iv}/BTCUSDT-{iv}-{y}-{m:02d}.zip"
    try:
        z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(u, timeout=60).read()))
        rows = []
        for ln in z.read(z.namelist()[0]).decode().splitlines():
            p = ln.split(",")
            t = int(p[0]); t = t // 1000 if t > 10**14 else t          # 2025+ files carry microseconds
            rows.append((t // 1000, float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5])))
        return rows
    except Exception:
        return []
for iv, y0 in (("5m", 2023), ("1h", 2018)):
    jobs = [(iv, y, m) for y in range(y0, 2027) for m in range(1, 13) if (y, m) <= (2026, 11)]
    with ThreadPoolExecutor(12) as ex:
        out = [r for rows in ex.map(month, jobs) for r in rows]
    a = np.array(sorted(set(out)))
    np.save(f"{W}/BTC_{iv}.npy", a)
    print(iv, len(a), a[0, 0], a[-1, 0])
