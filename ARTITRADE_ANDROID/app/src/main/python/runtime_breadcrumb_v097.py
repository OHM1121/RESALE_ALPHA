"""0.9.7: crash / restart breadcrumbs (evidence only, no behaviour change).

Owner: the app intermittently closes. The 11-30 export shows a self-restart after a 265 s hang and RSS near 1 GB, but
nothing tells an abrupt process death (OOM kill / OS) from an orderly exit. A daemon thread writes, every 15 s, one small
record (UTC time, RSS MB, thread count, open fds) into `runtime_breadcrumb_v097.json` under the ledger root (ring of 240 =
1 h) and an atexit hook marks CLEAN_EXIT. On the next start the previous file is rotated to `.prev.json` and a
`previous_run` summary (last record age, clean or not, peak RSS, last threads) is kept in the new file, so the next export
proves "killed while RSS was X" vs "exited cleanly". No network, no SQLite, one tiny file write.
"""
from __future__ import annotations
import atexit
import json
import os
import threading
import time
from pathlib import Path

_STARTED=False
INTERVAL_SEC=15.0
RING=240
NAME="runtime_breadcrumb_v097.json"


def sample():
    rss=None;threads=None;fds=None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):rss=round(int(line.split()[1])/1024.0,1)
            elif line.startswith("Threads:"):threads=int(line.split()[1])
    except Exception:pass
    try:fds=len(os.listdir("/proc/self/fd"))
    except Exception:pass
    return {"t":round(time.time(),1),"rss_mb":rss,"threads":threads,"fds":fds}


def summarize_previous(path):
    try:
        data=json.loads(Path(path).read_text(encoding="utf-8"))
        ring=data.get("ring") or []
        if not ring:return None
        last=ring[-1]
        return {"last_t":last.get("t"),"clean_exit":bool(data.get("clean_exit")),
                "peak_rss_mb":max((r.get("rss_mb") or 0) for r in ring),
                "last_rss_mb":last.get("rss_mb"),"last_threads":last.get("threads"),
                "last_fds":last.get("fds"),"samples":len(ring)}
    except Exception:
        return None


def _write(path,data):
    tmp=str(path)+".tmp"
    Path(tmp).write_text(json.dumps(data),encoding="utf-8")
    os.replace(tmp,path)


def start(root,interval=INTERVAL_SEC):
    """Start once per process; safe to call repeatedly."""
    global _STARTED
    if _STARTED:return False
    _STARTED=True
    path=Path(root)/NAME
    try:path.parent.mkdir(parents=True,exist_ok=True)
    except Exception:return False
    previous=summarize_previous(path)
    state={"started_t":round(time.time(),1),"pid":os.getpid(),"clean_exit":False,
           "previous_run":previous,"ring":[]}
    lock=threading.Lock()

    def flush():
        with lock:
            try:_write(path,state)
            except Exception:pass

    def loop():
        while True:
            state["ring"].append(sample())
            del state["ring"][:-RING]
            flush()
            time.sleep(interval)

    def clean():
        state["clean_exit"]=True
        flush()
    atexit.register(clean)
    threading.Thread(target=loop,name="breadcrumb-v097",daemon=True).start()
    return True
