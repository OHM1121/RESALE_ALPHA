"""Inverse (short) test of the coin entries - owner question 2026-12-04. Run with ARTITRADE_LEDGER_ROOT / ARTITRADE_ANALYSIS_WORK set; needs candles/ (fetch.py) and hour/ (60-minute candles of every traded market + KRW-BTC, 2026-11-17..12-04, public Upbit API).
Three parts: A same exits mirrored, B forward drift after entry vs the same coins at any hour, C by day clusters and by BTC regime. Each part is a separate section below (copied from the study run)."""

# ===== A + B1 =====
import os,sys,json,statistics,random,collections,bisect
sys.path.insert(0,'/home/user/RESALE_ALPHA/tools/artitrade/analysis')
os.environ['ARTITRADE_LEDGER_ROOT']='/tmp/claude-0/err1204/restored';os.environ['ARTITRADE_ANALYSIS_WORK']='/tmp/claude-0/ana'
import load
FEE=0.05  # percent per side
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
def grp(p):
    s=p['src']; 
    return {'coin_ma':'MA','coin_ref':'기준봉','coin_trend':'마켓트렌드'}[s]
# A: same exits, direction flipped
print('A. 같은 시점에 반대로 (실제 매도 가격 그대로 뒤집기)')
rows=collections.defaultdict(list)
for p in P:
    q=sum(x[2] for x in p['sells']) or 1
    exitp=sum(x[1]*x[2] for x in p['sells'])/q
    g=(exitp/p['entry']-1)*100
    rows[grp(p)].append((p['ret'],-g-2*FEE,g,p['entry_t']))
    rows['전체'].append((p['ret'],-g-2*FEE,g,p['entry_t']))
for k,v in rows.items():
    n=len(v);lm=statistics.mean(x[0] for x in v);sm=statistics.mean(x[1] for x in v);gm=statistics.mean(x[2] for x in v)
    h=sorted(v,key=lambda x:x[3]);a,b=h[:n//2],h[n//2:]
    print(k,n,'롱 평균 %.2f%%'%lm,'| 가격변화(수수료前) %.2f%%'%gm,'| 숏 평균 %.2f%%'%sm,'| 숏 이긴비율 %.0f%%'%(100*sum(x[1]>0 for x in v)/n),'| 숏 전반/후반 %.2f/%.2f'%(statistics.mean(x[1] for x in a),statistics.mean(x[1] for x in b)))
# B: forward drift after entry vs unconditional drift of same coins
C={}
for p in P:
    f='candles/%s_%s.json'%(p['src'],p['id'])
    if os.path.exists(f): C[(p['src'],p['id'])]=json.load(open(f))
def fwd(c,t0,price0,h):
    # close of candle at t0+h
    ts=[x[0] for x in c]
    i=bisect.bisect_left(ts,int(t0+h)//60*60)
    if i>=len(c) or c[i][0]-int(t0+h)//60*60>120: return None
    return (c[i][4]/price0-1)*100
print('\nB. 진입 후 가격 이동 (평균, 수수료 前). 음수면 숏이 유리')
for h,name in ((300,'5분'),(900,'15분'),(3600,'1시간'),(4*3600,'4시간')):
    out=[]
    for k in ('MA','기준봉','마켓트렌드'):
        xs=[]
        for p in P:
            if grp(p)!=k or (p['src'],p['id']) not in C: continue
            r=fwd(C[(p['src'],p['id'])],p['entry_t'],p['entry'],h)
            if r is not None: xs.append(r)
        if xs: 
            m=statistics.mean(xs);sd=statistics.pstdev(xs)/len(xs)**.5
            out.append('%s n=%d %.2f%% (±%.2f)'%(k,len(xs),m,1.96*sd))
    print(name,' | '.join(out))
json.dump({'ok':1},open('flip_ok.json','w'))

# ===== B2 (edge vs baseline) =====
import os,sys,json,statistics,random,collections,bisect
sys.path.insert(0,'/home/user/RESALE_ALPHA/tools/artitrade/analysis')
os.environ['ARTITRADE_LEDGER_ROOT']='/tmp/claude-0/err1204/restored';os.environ['ARTITRADE_ANALYSIS_WORK']='/tmp/claude-0/ana'
import load
random.seed(7)
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
G={'coin_ma':'MA','coin_ref':'기준봉','coin_trend':'마켓트렌드'}
H={}
for p in P:
    m=p['symbol']
    if m not in H: H[m]=json.load(open('hour/%s.json'%m))
H['KRW-BTC']=json.load(open('hour/KRW-BTC.json'))
def base(m,h):
    c=H[m];t={x[0]:x[4] for x in c};out=[]
    for ts,_,_,_,cl in c:
        if ts>=1763424000 and (ts+h*3600) in t: out.append((t[ts+h*3600]/cl-1)*100)   # from 2026-11-18 00:00 UTC
    return statistics.mean(out) if out else None
def entry(m,t0,p0,h):
    c=H[m];t={x[0]:x[4] for x in c};k=int(t0+h*3600)//3600*3600
    return (t[k]/p0-1)*100 if k in t else None
print('시장 전체(BTC) 기간 평균 이동: 1h %.3f%% 4h %.3f%% 24h %.2f%%'%tuple(base('KRW-BTC',h) for h in (1,4,24)))
for h in (1,4,24):
    print('\n== 진입 후 %d시간 가격 이동 (롱 기준, 수수료 前). 음수=숏 유리'%h)
    for g in ('MA','기준봉','마켓트렌드','전체'):
        d=[];b=[];tt=[]
        for p in P:
            if g!='전체' and G[p['src']]!=g: continue
            e=entry(p['symbol'],p['entry_t'],p['entry'],h);bb=base(p['symbol'],h)
            if e is None or bb is None: continue
            d.append(e);b.append(bb);tt.append(p['entry_t'])
        n=len(d)
        if n<8: continue
        diff=[x-y for x,y in zip(d,b)]
        bs=sorted(statistics.mean(random.choices(diff,k=n)) for _ in range(2000))
        order=sorted(range(n),key=lambda i:tt[i]);a=[diff[i] for i in order[:n//2]];c=[diff[i] for i in order[n//2:]]
        print('%s n=%d | 진입 후 평균 %.2f%% | 같은 코인 아무 때나 사면 %.2f%% | 차이(진입 자리 효과) %.2f%% [%.2f ~ %.2f] | 전반/후반 %.2f/%.2f'%(g,n,statistics.mean(d),statistics.mean(b),statistics.mean(diff),bs[50],bs[1949],statistics.mean(a),statistics.mean(c)))

# ===== C =====
import os,sys,json,statistics,random,collections,datetime as dt
sys.path.insert(0,'/home/user/RESALE_ALPHA/tools/artitrade/analysis')
os.environ['ARTITRADE_LEDGER_ROOT']='/tmp/claude-0/err1204/restored';os.environ['ARTITRADE_ANALYSIS_WORK']='/tmp/claude-0/ana'
import load
random.seed(11)
FEE=0.05
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
G={'coin_ma':'MA','coin_ref':'기준봉','coin_trend':'마켓트렌드'}
KST=dt.timezone(dt.timedelta(hours=9))
def day(t): return dt.datetime.fromtimestamp(t,KST).date().isoformat()
for p in P:
    q=sum(x[2] for x in p['sells']) or 1
    ex=sum(x[1]*x[2] for x in p['sells'])/q
    p['g']=(ex/p['entry']-1)*100; p['short']=-p['g']-2*FEE; p['day']=day(p['entry_t'])
def cl(xs):
    # day-cluster bootstrap of the mean
    d=collections.defaultdict(list)
    for p in xs:d[p['day']].append(p['short'])
    keys=list(d);ms=[]
    for _ in range(2000):
        s=[];[s.extend(d[k]) for k in random.choices(keys,k=len(keys))];ms.append(statistics.mean(s))
    ms.sort();return ms[50],ms[1949],len(keys)
print('A. 같은 자리 진입 + 같은 청산 조건을 거울처럼 뒤집은 숏 (수수료 편도 0.05%, 왕복 0.1% 반영, 펀딩·슬리피지 제외)')
cells=collections.defaultdict(list)
for p in P:
    cells[(G[p['src']],p['tf'])].append(p); cells[(G[p['src']],'전체')].append(p); cells[('전체','')].append(p)
for k in sorted(cells):
    xs=cells[k]
    if len(xs)<10: continue
    lo,hi,nd=cl(xs)
    print(k,'n=%d'%len(xs),'롱 %.2f%%'%statistics.mean(p['ret'] for p in xs),'숏 %.2f%% [일 단위 묶음 구간 %.2f~%.2f, %d일]'%(statistics.mean(p['short'] for p in xs),lo,hi,nd))
# regime: BTC trailing 24h at entry
B=json.load(open('hour/KRW-BTC.json'));bt={x[0]:x[4] for x in B}
def btc24(t):
    k=int(t)//3600*3600
    return (bt[k]/bt[k-86400]-1)*100 if k in bt and k-86400 in bt else None
print('\n시장 상황별 (진입 직전 BTC 24시간 등락)')
for name,f in (('BTC 하락 중(<-1%)',lambda r:r<-1),('BTC 보합(-1~+1%)',lambda r:-1<=r<=1),('BTC 상승 중(>+1%)',lambda r:r>1)):
    for g in ('MA','기준봉','마켓트렌드'):
        xs=[p for p in P if G[p['src']]==g and btc24(p['entry_t']) is not None and f(btc24(p['entry_t']))]
        if len(xs)>=8: print(name,g,'n=%d'%len(xs),'롱 %.2f%%'%statistics.mean(p['ret'] for p in xs),'숏 %.2f%%'%statistics.mean(p['short'] for p in xs))
        elif xs: print(name,g,'n=%d (너무 적음)'%len(xs))
