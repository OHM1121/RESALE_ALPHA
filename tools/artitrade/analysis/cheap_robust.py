import json,sys,os,numpy as np,random
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import cheap_wf as w, cheap_tune as ct, cheap_strategy as st
raw=json.load(open('daily_all.json')); data={m:r for m,r in raw.items() if len(r)>=500}
F={m:ct.features(r) for m,r in data.items()}
B=w.breadth(F,data)
for m,rows in data.items():
    F[m]['br']=np.array([B.get(r[0],(0,0))[0] if B.get(r[0],(0,0))[1]>=20 else np.nan for r in rows])
    F[m]['val']=np.array([r[6] for r in rows])
def rule(f,liq):
    s=(f['f1']>=.98).astype(int)+(f['f2']<=.65)+(f['f3']<=.6)+(f['f4']<=.1)+((f['f5v']>=4.0)&(f['f5r']<=30))
    m=(s>=3)&(f['d5']<=-.15)
    if liq: m=m&(f['val']>=liq)
    return m
def run(liq,slip,lo,hi,ex=(.05,.03,None,None)):
    st.SLIP=slip; w.st.SLIP=slip
    return w.sim2(data,F,lambda f:rule(f,liq),ex,lo,hi)
def show(tag,tr):
    s=st.stats(tr); 
    if not s: print(tag,None); return
    days=len({t['date'] for t in tr}); print(tag,"n",s['n'],"서로다른날",days,"net",s['net_won'],"mean%.2f"%s['mean_pct'],"win",s['win_pct'],"-top1",s['minus_top1'],"-top2",s['minus_top2'],"worst",s['worst_pct'],"open",s['open'])
for liq in (0,1e9,3e9):
  for slip in (0.001,0.005):
    print("== 거래대금>=%d원 슬리피지 %.1f%%"%(liq,slip*100))
    for lo,hi in (("2021-01-01","2022-01-01"),("2022-01-01","2023-01-01"),("2023-01-01","2024-01-01"),("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2027-01-01")):
        show(lo[:4],run(liq,slip,lo,hi))
