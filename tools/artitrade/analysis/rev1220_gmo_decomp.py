import runpy, sys, collections, pickle, json
sys.argv=[sys.argv[0], sys.argv[1], ".", "all"]
g=runpy.run_path("scripts/verify_b.py", run_name="lib")
pool,day,filt,summary,CFG,old=g["pool"],g["day"],g["filt"],g["summary"],g["CFG"],g["old_codes"]
import sqlite3
db=sqlite3.connect("file:"+sys.argv[1]+"/PROJECTGMO_V1.0_research.sqlite3?mode=ro",uri=True,timeout=30)
table=set(r[0] for r in db.execute("select distinct code from gmo_flow"))
pickle.dump(dict(pool=pool,day=day,table=table),open("pool_all.pkl","wb"),protocol=4)
sig=filt()
for tag,sub in (("same ranking, only codes the program collected",[s for s in sig if s["c"] in table]),("same ranking, only other codes",[s for s in sig if s["c"] not in table])):
    print("--",tag,"signals",len(sub))
    for n,c in CFG.items(): summary(f"  수급{n}",sub,c["K"],c["ex"],c["prio"])
