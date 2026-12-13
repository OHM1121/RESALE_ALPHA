src=open('filler_pre_r35.py').read().split("f=make2()")[0]
exec(src)
import json
S=json.load(open('swap_long_stream2.json'))
f=make2()
def run(cap,size,**kw):
    res=[]
    for y in YRS:
        fy=[x for x in f if dt.datetime.fromtimestamp(x[0],dt.timezone.utc).year==int(y)]
        sy=[(a,b,n,'P',m) for m,a,b,k,n in S if dt.datetime.fromtimestamp(a,dt.timezone.utc).year==int(y)]
        r0=combined2(sy,size=size,cap=cap,allow_pre=False)
        r1=combined2(sy+fy,size=size,cap=cap,**kw)
        res.append((y,r0[0],r1[0],r1[3].get('F',0),r1[2].get('P',0)-r0[2].get('P',0),r1[4]))
    return res
for cap in (5,4):
    for size in (400000,):
        for pol,allow in (("none",False),("oldest",True),("worst",True)):
            o=run(cap,size,policy=pol if allow else "oldest",allow_pre=allow)
            print("칸",cap,"건당",size,"양보",pol,"합계 증가",sum(r[2]-r[1] for r in o),[(r[0],"스와핑 롱만",r[1],"채움 포함",r[2],"증가",r[2]-r[1],"채움 손익",r[3],"스와핑 롱 추가로 막힘",r[4],"양보",r[5]) for r in o],flush=True)
