import os,sys,io,json,time,zipfile,csv,urllib.request,datetime as dt
from concurrent.futures import ThreadPoolExecutor
BASE="https://data.binance.vision/data/futures/um/%s/%s/%s"
OUT="perp1d"
def get(u):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u),timeout=30).read()
        except Exception as e:
            if "404" in str(e): return None
            time.sleep(1+k)
    return None
def rows_of(b):
    z=zipfile.ZipFile(io.BytesIO(b)); return list(csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))))
def months():
    y,m=2024,1; out=[]
    while (y,m)<=(2026,11):
        out.append("%d-%02d"%(y,m)); m+=1
        if m==13: y+=1;m=1
    return out
def job(coin):
    f=os.path.join(OUT,coin+".json")
    if os.path.exists(f): return coin,"have"
    for sym in (coin+"USDT","1000"+coin+"USDT"):
        k=[];fund=[];ok=False
        for mo in months():
            b=get(BASE%("monthly/klines",sym+"/1d","%s-1d-%s.zip"%(sym,mo)))
            if b is None: continue
            ok=True
            for r in rows_of(b):
                if r and r[0].isdigit(): k.append([int(r[0])//1000,float(r[1]),float(r[2]),float(r[3]),float(r[4]),float(r[7])])
            fb=get(BASE%("monthly/fundingRate",sym,"%s-fundingRate-%s.zip"%(sym,mo)))
            if fb:
                for r in rows_of(fb):
                    if r and r[0].isdigit(): fund.append([int(r[0])//1000,float(r[2])])
        if ok:
            for d in range(1,12):
                day="2026-12-%02d"%d
                b=get(BASE%("daily/klines",sym+"/1d","%s-1d-%s.zip"%(sym,day)))
                if b:
                    for r in rows_of(b):
                        if r and r[0].isdigit(): k.append([int(r[0])//1000,float(r[1]),float(r[2]),float(r[3]),float(r[4]),float(r[7])])
            json.dump({"symbol":sym,"rows":k,"fund":fund},open(f,"w")); return coin,"%s %d"%(sym,len(k))
    return coin,"no perp"
if __name__=="__main__":
    coins=sys.argv[1].split(",")
    with ThreadPoolExecutor(8) as ex:
        for c,s in ex.map(job,coins): print(c,s,flush=True)
    print("DONE")
