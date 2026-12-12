"""Scoped, verifiable, read-only research bundle split into independently valid ZIPs.

The original EXE/phone SQLite files are snapshotted with SQLite backup, so
WAL rows are included and neither orders nor live databases are modified.
Each ZIP part is <=500,000,000 bytes (default). Large originals are stored as
lossless binary fragments with a repeated index for PC reassembly.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from android_ledger_backup import (
    MAX_EXPANDED, MAX_FILES, MIN_FREE, _candidate, _copy_checked,
    _db_snapshot, snapshot_any, _reports_from_json, _sha256, _source_catalog
)

SCHEMA="ARTITRADE_RESEARCH_BUNDLE_V1"
DEFAULT_PART_BYTES=29_000_000  # owner rule 2026-11-20: the analysis tool accepts <30 MB per file
MAX_LEGACY_ALLOWED_PART_BYTES=500_000_000  # old archive test/compatibility cap
ANALYSIS_SIDECAR_MAX_BYTES=2_000_000
# bundle_kind -> file-name tag. "ledger" is the menu "전체 원장 백업" and "ai" is the
# AI deep-evidence export; both used to be ONE ZIP of the whole ledger (owner rule
# 2026-11-20: no exported file may reach 30 MB, so they are split like research).
# 1.4.9 (owner 2026-12-11: "why so many parts; what was already fixed must not be exported
# again"): an ERROR export is evidence for errors, not a copy of the research data. These
# bulk research databases are left out of it (they stay in the research / ledger / AI
# exports, which are unchanged) and the index lists each one with its size so nothing
# disappears silently. Append-only error logs carry only the rows after the previous
# export (minus a safety overlap); the first export, or full_history=True, carries all.
ERROR_EXPORT_BULK_SKIP={
    "stock/ANDROID_RESEARCH_OBSERVATIONS.sqlite3":"market observation research data",
    "stock/all_venue_bars_v0440.sqlite3":"venue minute bars research data",
    "POST_EXIT_HIGH_V053.sqlite3":"post-exit high research data",
    "spread_blackbox_v0104.sqlite3":"spread black-box research data",
    "market_trend_v043.sqlite3":"market-trend research data",
    "coin/bottom/bottom_record.sqlite3":"market-low record (research only, in the research / ledger exports)",
}
ERROR_EXPORT_INCREMENTAL_JSONL={"stock/runtime_errors.jsonl":"seen_at"}
ERROR_EXPORT_MARKER="error_export_marker_v148.json"
ERROR_EXPORT_OVERLAP_SECONDS=6*3600


def _keep_scope_market_rows(target, scope):
    """1.4.9 (owner 2026-12-11: the stock error button must hold stock data only, the coin button coin data only, the all button everything).
    The shared root databases (market_research, market_trend, execution_decisions, execution_entry_plans) hold both markets in ONE file. In the staged COPY
    (never the original) every row whose `market` is the OTHER market is deleted; rows with any other value stay. cohort_positions has no market column:
    it follows its segment. Returns the new row counts."""
    import sqlite3
    from contextlib import closing
    other = "coin" if scope == "stock" else "stock"
    with closing(sqlite3.connect(str(target), timeout=5)) as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for name in names:
            q = '"' + name.replace('"', '""') + '"'
            cols = [r[1] for r in db.execute("PRAGMA table_info(" + q + ")")]
            if "market" in cols:
                db.execute("DELETE FROM " + q + " WHERE market=?", (other,))
        if "cohort_positions" in names and "cohort_segments" in names:
            db.execute("DELETE FROM cohort_positions WHERE segment_id NOT IN (SELECT id FROM cohort_segments)")
        db.commit()
        db.execute("VACUUM")
        return {n: int(db.execute('SELECT COUNT(*) FROM "' + n.replace('"', '""') + '"').fetchone()[0]) for n in names}


def _marker_path(root):
    """Next to the ledger folder, never inside it: the exporter does not add files to the ledger."""
    return Path(root).resolve().parent/ERROR_EXPORT_MARKER


def _read_markers(root):
    try:
        data=json.loads(_marker_path(root).read_text("utf8"))
        scopes=data.get("scopes")
        return scopes if isinstance(scopes,dict) else {}
    except (OSError,ValueError,AttributeError,TypeError):
        return {}


def _error_export_cutoff(root,scope="all"):
    """ISO cutoff of the previous successful error export OF THIS BUTTON (stock / coin / all), or None (= send everything).
    1.4.9: one marker per button, so the stock export does not hide rows from the all-button export (owner 2026-12-11: errors that still occur stay errors)."""
    try:
        epoch=float(_read_markers(root)[scope]["last_export_epoch_ms"])/1000.0
    except (KeyError,ValueError,TypeError):
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S",
                         time.localtime(epoch-ERROR_EXPORT_OVERLAP_SECONDS))


def _write_error_export_marker(root,epoch_ms,part_count,scope="all"):
    try:
        scopes=_read_markers(root)
        scopes[scope]={"last_export_epoch_ms":int(epoch_ms),"part_count":int(part_count)}
        tmp=_marker_path(root).with_name(ERROR_EXPORT_MARKER+".tmp")
        tmp.write_text(json.dumps({"scopes":scopes}),encoding="utf8")
        os.replace(tmp,_marker_path(root))
    except OSError:
        pass


def _copy_jsonl_since(source,target,key,cutoff,check_cancel=None):
    """Copy only rows whose `key` timestamp is >= cutoff (rows without one are kept).

    Returns (kept, dropped). The source file is only read.
    """
    target.parent.mkdir(parents=True,exist_ok=True)
    kept=dropped=0
    with source.open("r",encoding="utf8",errors="replace") as src, \
            target.open("w",encoding="utf8",newline="\n") as out:
        for line in src:
            if check_cancel and (kept+dropped)%2000==0:check_cancel()
            text=line.strip()
            if not text:continue
            try:
                stamp=str(json.loads(text).get(key) or "")
            except (ValueError,AttributeError):
                stamp=""
            if stamp and stamp[:19]<cutoff:
                dropped+=1
                continue
            out.write(text+"\n")
            kept+=1
    return kept,dropped


KIND_TAGS={"research":"_RESEARCH_","errors":"_ERROR_HISTORY_",
           "ledger":"_LEDGER_BACKUP_","ai":"_AI_DEEP_"}

RESTORE_PARTS_PY = "#!/usr/bin/env python3\n\"\"\"Reassemble only this ARTITRADE export bundle; original ZIPs stay read-only.\n\nUsage: python restore_parts.py FIRST_PART.zip DESTINATION_FOLDER\nStandard-library only; no broker login, network or order execution.\n\"\"\"\nimport hashlib\nimport json\nimport os\nfrom pathlib import Path\nimport sys\nimport zipfile\n\nCHUNK = 1024 * 1024\n\ndef recover(first, output):\n    first = Path(first).expanduser().resolve()\n    output = Path(output).expanduser().resolve()\n    with zipfile.ZipFile(first) as z:\n        index = json.loads(z.read(\"analysis/bundle_index.json\"))\n    number = int(index[\"part_count\"])\n    if number < 1 or number > 999:\n        raise ValueError(\"Invalid bundle part count\")\n    if \"_PART_\" not in first.name:\n        raise ValueError(\"Select a PART_001_OF_... ZIP\")\n    prefix = first.name.rsplit(\"_PART_\", 1)[0]\n    parts = [\n        first.with_name(\"%s_PART_%03d_OF_%03d.zip\" % (prefix, i, number))\n        for i in range(1, number + 1)\n    ]\n    if first.name != parts[0].name:\n        raise ValueError(\"Select the first ZIP part\")\n    encoded = json.dumps(index, sort_keys=True, ensure_ascii=False)\n    for item in parts:\n        with zipfile.ZipFile(item) as z:\n            other = json.loads(z.read(\"analysis/bundle_index.json\"))\n            if json.dumps(other, sort_keys=True, ensure_ascii=False) != encoded:\n                raise ValueError(\"Wrong part or mismatched index: \" + item.name)\n            bad = z.testzip()\n            if bad is not None:\n                raise ValueError(\"ZIP CRC error: \" + bad)\n    output.mkdir(parents=True, exist_ok=True)\n    root = str(output)\n    recovered = 0\n    for rel, row in {\n        **index.get(\"sources\", {}), **index.get(\"reports\", {})\n    }.items():\n        name = Path(rel)\n        if name.is_absolute() or not rel or \"..\" in name.parts:\n            raise ValueError(\"Unsafe output path: \" + rel)\n        target = output.joinpath(*name.parts)\n        if os.path.commonpath([root, str(target.resolve())]) != root:\n            raise ValueError(\"Output escapes destination\")\n        target.parent.mkdir(parents=True, exist_ok=True)\n        expected_size = int(row[\"size\"])\n        fragments = sorted(row[\"fragments\"], key=lambda x: int(x[\"offset\"]))\n        copied = 0\n        digest = hashlib.sha256()\n        with target.open(\"wb\") as out:\n            for frag in fragments:\n                part = int(frag[\"part\"])\n                if part < 1 or part > len(parts) or int(frag[\"offset\"]) != copied:\n                    raise ValueError(\"Incomplete source fragments: \" + rel)\n                with zipfile.ZipFile(parts[part - 1]) as z:\n                    with z.open(frag[\"entry\"]) as stream:\n                        received = 0\n                        while True:\n                            data = stream.read(CHUNK)\n                            if not data:\n                                break\n                            out.write(data)\n                            digest.update(data)\n                            copied += len(data)\n                            received += len(data)\n                        if received != int(frag[\"size\"]):\n                            raise ValueError(\"Incorrect fragment size: \" + rel)\n        if copied != expected_size or digest.hexdigest() != row[\"sha256\"]:\n            target.unlink(missing_ok=True)\n            raise ValueError(\"Source SHA-256 mismatch: \" + rel)\n        recovered += 1\n    print(\"ARTITRADE_RESTORED_VERIFIED\", recovered, \"files\", output)\n\nif __name__ == \"__main__\":\n    if len(sys.argv) != 3:\n        raise SystemExit(\"Usage: python restore_parts.py PART_001_OF_NNN.zip DIR\")\n    recover(sys.argv[1], sys.argv[2])\n"


class ExportCancelled(RuntimeError):
    """An explicit user cancellation, never a failed broker trade."""
    pass


def _copy_piece(source: Path, offset: int, size: int, out, check_cancel=None) -> None:
    with source.open("rb") as stream:
        stream.seek(offset)
        left=size
        while left:
            if check_cancel:check_cancel()
            chunk=stream.read(min(left,1024*1024))
            if not chunk:
                raise IOError("Research source changed during snapshot staging")
            out.write(chunk)
            left-=len(chunk)


def _put_plan_item(pieces,capacity,used,record,size):
    """Allocate exact raw bytes; each independent ZIP reserves room for its index."""
    remaining=size
    next_part=len(pieces)-1
    if size<=capacity and used[next_part]+size>capacity:
        pieces.append([]);used.append(0);next_part+=1
    part_index=0
    while remaining>0 or (size==0 and part_index==0):
        if used[next_part]>=capacity and remaining>0:
            pieces.append([]);used.append(0);next_part+=1
        count=min(remaining,capacity-used[next_part]) if remaining else 0
        if count<=0 and remaining>0:
            raise ValueError("Research ZIP part capacity exhausted")
        entry=(record["path"] if size<=capacity else
               f'fragments/{record["serial"]:05d}/{part_index:05d}.bin')
        segment={"part":next_part+1,"entry":entry,
                 "offset":size-remaining,"size":count}
        record["fragments"].append(segment)
        pieces[next_part].append((record["path"],segment))
        used[next_part]+=count
        remaining-=count
        part_index+=1
    return pieces,used



def _deflated_bytes(source: Path, offset: int, size: int,
                    check_cancel=None, stop_after=None) -> int:
    """Estimate exactly the same raw DEFLATE level as the final error ZIP.

    Streaming and cancellable: large coin WAL snapshots are never materialized
    in memory. The caller keeps a 4MB per-ZIP allowance for ZIP/index headers.
    """
    import zlib
    obj=zlib.compressobj(level=1,method=zlib.DEFLATED,wbits=-15)
    total=0
    with source.open("rb") as stream:
        stream.seek(offset)
        remaining=size
        while remaining:
            if check_cancel:check_cancel()
            data=stream.read(min(1024*1024,remaining))
            if not data:raise IOError("Snapshot changed during compression planning")
            remaining-=len(data)
            total+=len(obj.compress(data))
            if stop_after is not None and total>stop_after:
                return int(stop_after)+1
    if check_cancel:check_cancel()
    return total+len(obj.flush())


def _put_compressed_error_item(pieces,used,capacity,record,source,limit,check_cancel=None):
    """Pack independently decodable ZIP pieces by measured compressed bytes.

    This avoids splitting a 2GB highly-compressible database into unnecessary
    500MB RAW parts: only the actual resulting compressed part size matters.
    Each source fragment has the same lossless index schema as RESEARCH bundles.
    """
    size=record["size"]
    # An error ZIP is meant to be extractable with a normal ZIP tool. If a
    # whole SQLite (even 1GB raw) compresses into a SINGLE part, do not
    # artificially split it into fragments/00000/*.bin. The previous
    # 100MB-RAW slicing forced reassembly even for a one-part archive.
    # A bounded compressed-byte scan stops as soon as it exceeds one part.
    if size>0:
        full=_deflated_bytes(source,0,size,check_cancel,stop_after=capacity)
        if full<=capacity and (used[-1]==0 or used[-1]+full<=capacity):
            if used[-1] and used[-1]+full>capacity:
                pieces.append([]);used.append(0)
            fragment={"part":len(pieces),"entry":record["path"],
                "offset":0,"size":size}
            record["fragments"].append(fragment)
            pieces[-1].append((record["path"],fragment))
            used[-1]+=full
            return pieces,used
    raw_chunk=min(100_000_000,max(16_384,capacity//2))
    offset=0
    index=0
    while offset<size or (size==0 and index==0):
        amount=min(raw_chunk,size-offset) if size else 0
        predicted=_deflated_bytes(source,offset,amount,check_cancel)
        # Maximize the current ZIP before creating another. With fixed
        # 100MB raw chunks an incompressible 520MB source used to produce
        # a 400MB first ZIP and a tiny second ZIP, wasting 96MB of capacity.
        room=capacity-used[-1]
        if (predicted>room and used[-1]>0 and
            room>=max(8192,capacity//200) and amount>16_384):
            trial=min(amount-1,int(amount*room/max(1,predicted)*.997))
            for _ in range(6):
                if trial<16_384:break
                trial_size=_deflated_bytes(source,offset,trial,check_cancel)
                if trial_size<=room:
                    amount=trial
                    predicted=trial_size
                    break
                trial=int(trial*room/max(1,trial_size)*.995)
        # Header+descriptor+entry central-dir overhead is covered by reserve.
        if predicted>capacity:
            raise ValueError("Compressed fragment exceeds part capacity")
        if used[-1]+predicted>capacity:
            pieces.append([]);used.append(0)
        entry=(record["path"] if offset==0 and amount==size else
               f'fragments/{record["serial"]:05d}/{index:05d}.bin')
        fragment={"part":len(pieces),"entry":entry,"offset":offset,
                  "size":amount}
        record["fragments"].append(fragment)
        pieces[-1].append((record["path"],fragment))
        used[-1]+=predicted
        offset+=amount
        index+=1
    return pieces,used


def make_bundle(root_path, output_dir, scope, max_part_bytes=DEFAULT_PART_BYTES,
                progress_path=None, bundle_kind="research", native_errors_json=None,
                cancel_path=None, reports_json=None,
                full_history=False):
    progress=Path(progress_path).resolve() if progress_path else None
    cancel=Path(cancel_path).resolve() if cancel_path else None
    def check_cancel():
        if cancel is not None and cancel.is_file():
            raise ExportCancelled("ARTITRADE_ERROR_EXPORT_CANCELLED")
    def announce(pct,stage,done=0,total=0,detail=''):
        check_cancel()
        if progress is None:return
        try:
            tmp=progress.with_suffix(progress.suffix+'.tmp')
            tmp.write_text(json.dumps({'percent':int(pct),'stage':stage,
                'done':int(done),'total':int(total),
                'detail':str(detail)[:170],
                'updated_ms':int(time.time()*1000)},ensure_ascii=False),
                encoding='utf8')
            os.replace(tmp,progress)
        except (OSError,TypeError,ValueError):pass
    if bundle_kind not in KIND_TAGS:
        raise ValueError("Bundle kind must be research, errors, ledger or ai")
    extra_reports=_reports_from_json(reports_json) if reports_json is not None else {}
    announce(4,'오류원장 검사' if bundle_kind=="errors" else '연구원장 검사',
             detail='스냅샷 대상 조사')
    if scope not in ("stock","coin","all"):
        raise ValueError("Research scope must be stock, coin or all")
    max_part_bytes=int(max_part_bytes)
    if not 16_384<=max_part_bytes<=MAX_LEGACY_ALLOWED_PART_BYTES:
        raise ValueError("Research ZIP part size must be 16KB..500MB")
    root=Path(root_path).resolve()
    folder=Path(output_dir).resolve()
    if not root.is_dir() or not folder.is_dir():
        raise FileNotFoundError("Phone ledger or export cache missing")
    # Both market scopes retain their own AI journal plus full market-score
    # history, needed to reconstruct buy-to-sell interval averages.
    # The RSI20 coordinator journal is shared by both markets and contains
    # manual mode, stop-day blocks and real-vs-shadow signal decisions.
    shared_scores={"market_research_v033.sqlite3",
                   "market_trend_v043.sqlite3",
                   "execution_decisions_v074.sqlite3",
                   "execution_entry_plans_v107.sqlite3"}
    if scope in ("stock","all"):
        shared_scores.add("phone_buy_evidence_v035.sqlite3")
    originals=[]
    for source in root.rglob("*"):
        check_cancel()
        if ((_candidate(root,source) and (
                scope=="all" or source.relative_to(root).parts[0]==scope)) or
                (source.is_file() and source.parent==root and source.name in shared_scores)):
            originals.append(source)
    originals.sort(key=lambda p:p.relative_to(root).as_posix())
    skipped_bulk=[]
    if bundle_kind=="errors" and not full_history:
        kept=[]
        for p in originals:
            rel=p.relative_to(root).as_posix()
            reason=ERROR_EXPORT_BULK_SKIP.get(rel)
            if reason:
                skipped_bulk.append({"path":rel,"bytes":p.stat().st_size,"reason":reason,
                                     "where":"research / ledger export"})
            else:
                kept.append(p)
        originals=kept
    error_cutoff=(_error_export_cutoff(root,scope)
                  if bundle_kind=="errors" and not full_history else None)
    incremental_info={}
    if not originals:raise ValueError("No original research ledger files for "+scope)
    announce(8,'연구원장 검사',0,len(originals),'원본 '+str(len(originals))+'개')
    if len(originals)>MAX_FILES:raise ValueError("Too many original research files")
    total=sum(p.stat().st_size for p in originals)
    if total>MAX_EXPANDED:raise ValueError("Research source exceeds 16GiB safety cap")
    # All source snapshots must fit; DEFLATE output may occupy only a fraction
    # of raw SQLite bytes. The old 2x-raw preflight falsely rejected large
    # COIN/ALL exports even when their compressed archives fit on the phone.
    # Actual ZIP streaming still fails closed if available space runs out.
    if shutil.disk_usage(folder).free < total+MIN_FREE:
        raise OSError("EXPORT_SNAPSHOT_SPACE: need at least "+
                      str(total+MIN_FREE)+" free bytes for original snapshots")

    prefix=("ARTITRADE_"+scope.upper()+
            KIND_TAGS[bundle_kind]+
            time.strftime("%Y%m%d_%H%M%S")+"_"+uuid.uuid4().hex[:6])
    reserve=max(8192,min(4_000_000,max_part_bytes//20))
    capacity=max_part_bytes-reserve
    pieces=[[]]
    used=[0]
    all_records={}
    source_records={}
    report_records={}
    created=[]
    with tempfile.TemporaryDirectory(prefix="artitrade_research_stage_",dir=str(folder)) as temp:
        stage=Path(temp)
        staged=stage/"snapshots"
        staged.mkdir()
        for serial,original in enumerate(originals):
            check_cancel()
            rel=original.relative_to(root).as_posix()
            announce(10+int(45*serial/max(1,len(originals))),
                     '원본 SQLite/WAL 스냅샷',serial,len(originals),rel)
            target=staged/rel
            if original.suffix.lower() in (".sqlite3",".sqlite",".db"):
                # sqlite3.backup may need many WAL-safe page batches while the
                # exchange is writing. Show real copied pages, and surface
                # bounded BUSY/LOCKED failure instead of an infinite 18%.
                last_page_report=[0.0]
                def report_page(copied,pages,status):
                    moment=time.monotonic()
                    if moment-last_page_report[0]<.7 and copied<pages:return
                    last_page_report[0]=moment
                    percent=10+int(45*(serial+min(1.0,copied/max(1,pages)))/
                                   max(1,len(originals)))
                    announce(percent,"원본 SQLite/WAL 스냅샷",
                             serial,len(originals),
                             rel+" · "+str(copied)+"/"+str(pages)+
                             " 페이지 · SQLite 상태 "+str(status))
                tables,kind,warning=snapshot_any(original,target,check_cancel=check_cancel,
                                                 on_progress=report_page)
                if (bundle_kind=="errors" and scope in ("stock","coin") and kind=="sqlite"
                        and original.parent==root and original.name in shared_scores):
                    tables=_keep_scope_market_rows(target,scope)
            elif error_cutoff and rel in ERROR_EXPORT_INCREMENTAL_JSONL:
                kept_rows,dropped_rows=_copy_jsonl_since(
                    original,target,ERROR_EXPORT_INCREMENTAL_JSONL[rel],
                    error_cutoff,check_cancel)
                incremental_info[rel]={"since":error_cutoff,"rows_kept":kept_rows,
                                       "rows_already_exported":dropped_rows}
                tables=None
                kind="file"
                warning=""
            else:
                _copy_checked(original,target,check_cancel=check_cancel)
                tables=None
                kind="file"
                warning=""
            record={"path":rel,"serial":serial,"sha256":_sha256(target,check_cancel),
                    "size":target.stat().st_size,"kind":kind,
                    "tables":tables,"fragments":[]}
            if warning:record["warning"]=warning
            source_records[rel]=record
            all_records[rel]=record
        catalog=_source_catalog({"strategy_files":source_records})
        # Caller reports (AI deep evidence) first; the generated catalog and README
        # below take the same precedence they have in make_backup().
        reports=dict(extra_reports)
        reports.update({
            "analysis/source_table_catalog.json":json.dumps(
                catalog,ensure_ascii=False,indent=2).encode("utf8"),
            "analysis/README_ko.txt":(
                "ARTITRADE 통합 리서치 원장 — "+scope+"\n"
                "모든 원본 SQLite와 JSON을 백업 시점의 무손실 스냅샷으로 포함함.\n"
                "각 ZIP은 독립적으로 열 수 있음. fragments/ 항목은 원본의 일부이므로 "
                "같은 묶음의 모든 ZIP과 artitrade_research_restore.py로 결합할 것.\n"
                "analysis/bundle_index.json은 모든 조각의 원본경로, 순서, SHA256을 기록함.\n"
                "실제 체결과 가상관측은 각 원본 테이블에서 구분할 것.\n"
                "암호·API 키는 제외하며 원본 DB와 자동매매 엔진은 변경하지 않음.\n"
            ).encode("utf8")
        })
        if bundle_kind in ("ledger","ai"):
            reports["analysis/README_ko.txt"]=(
                "ARTITRADE "+("전체 원장 백업" if bundle_kind=="ledger" else "AI 정량자료")+
                " — "+scope+"\n"
                "모든 원본 SQLite와 JSON을 백업 시점의 무손실 스냅샷으로 포함함.\n"
                "ZIP 1개당 "+str(max_part_bytes)+"바이트 이하로 분할됨. 각 파트에 동일한 "
                "analysis/bundle_index.json이 들어 있음.\n"
                "복원: analysis/restore_parts.py FIRST_PART.zip OUTPUT_DIR "
                "(같은 묶음의 모든 PART 필요, 원본 SHA-256 검증).\n"
                "암호·API 키는 제외하며 원본 DB와 자동매매 엔진은 변경하지 않음.\n"
            ).encode("utf8")
        if bundle_kind=="errors":
            # Capture Java/Android system process-exit diagnoses in addition
            # to original source SQLite issues. Never expose saved API keys.
            if native_errors_json is not None:
                native=str(native_errors_json)
                if len(native)>250_000:
                    raise ValueError("Android error report exceeds safe bound")
                report=json.loads(native)
                if not isinstance(report,dict):
                    raise ValueError("Android error report must be an object")
                reports["analysis/error_history_summary.json"]=json.dumps(
                    report,ensure_ascii=False,indent=2).encode("utf8")
            try:
                # 0.9.7: process breadcrumbs (RSS / threads / clean-exit flag of this and the previous run), evidence only
                crumb=Path(root)/"runtime_breadcrumb_v097.json"
                if crumb.is_file() and crumb.stat().st_size<400_000:
                    reports["analysis/runtime_breadcrumb_v097.json"]=crumb.read_bytes()
            except Exception:
                pass
            reports["analysis/README_ko.txt"]=(
                "ARTITRADE 주식·코인 오류 원본 — "+scope+"\n"
                "오류화면은 표시하지 않지만 원본 SQLite/JSON/JSONL은 유지됨.\n"
                "각 ZIP은 독립적으로 열 수 있음. 원본 fragment 복원 시 모든 PART 필요.\n"
                "analysis/restore_parts.py FIRST_PART.zip OUTPUT_DIR 로 원본 무결성 복원.\n"
                "기본 ZIP 1개당 29,000,000바이트 이하. 각 파트에 동일한 bundle_index.json 포함.\n"
                "Android OS 종료 이유는 수집된 경우 error_history_summary.json에 포함.\n"
                "코인·주식 원본 계좌·주문·체결은 수정하지 않음.\n"
            ).encode("utf8")
        for name,blob in reports.items():
            path=staged/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(blob)
            record={"path":name,"serial":len(all_records),"sha256":_sha256(path),
                    "size":len(blob),"kind":"report","tables":None,"fragments":[]}
            report_records[name]=record
            all_records[name]=record
        announce(56,'분할 ZIP 구성',len(originals),len(originals),
                 '원본 SHA 및 분할계획 계산')
        for record in all_records.values():
            check_cancel()
            if bundle_kind in ("errors","research","ledger","ai"):
                # Plan by real level-1 compressed bytes, not uncompressed DB
                # page count. 300MB of compressed evidence must be ONE ZIP,
                # regardless of how many GB its live WAL snapshots occupy.
                # Cancellation is checked on each 1 MiB planning block.
                _put_compressed_error_item(pieces,used,capacity,record,
                                           staged/record["path"],max_part_bytes,
                                           check_cancel)
            else:
                _put_plan_item(pieces,capacity,used,record,record["size"])
        for record in all_records.values():
            record.pop("serial",None)
        index={"schema":SCHEMA,"scope":scope,"bundle_kind":bundle_kind,
               "created_at_epoch_ms":int(time.time()*1000),
               "part_count":len(pieces),"max_part_bytes":max_part_bytes,
               "sources":source_records,"reports":report_records,
               "all_original_rows_preserved":not skipped_bulk and not incremental_info,
               "skipped_bulk_sources":skipped_bulk,
               "incremental_since":incremental_info,
               "full_history":bool(full_history),
               "single_zip_is_not_sufficient_if_part_count_gt_1":len(pieces)>1}
        encoded=json.dumps(index,ensure_ascii=False,separators=(",",":")).encode("utf8")
        if len(encoded)>reserve-2048:
            raise ValueError("Research bundle index exceeds reserved part metadata space")
        results=[]
        try:
            for i,entries in enumerate(pieces,1):
                check_cancel()
                announce(60+int(25*(i-1)/max(1,len(pieces))),
                         '분할 ZIP 기록',i-1,len(pieces),
                         '파트 '+str(i)+'/'+str(len(pieces)))
                name=f"{prefix}_PART_{i:03d}_OF_{len(pieces):03d}.zip"
                intermediate=stage/name
                compression=zipfile.ZIP_DEFLATED
                with zipfile.ZipFile(intermediate,"w",compression=compression,
                                     compresslevel=1,
                                     allowZip64=True) as z:
                    z.writestr("analysis/bundle_index.json",encoded)
                    # Every ZIP has a no-dependency, read-only restorer.
                    # A plain ZIP extractor can open complete DB entries
                    # directly; multi-part originals require this tool.
                    z.writestr("analysis/restore_parts.py",
                        RESTORE_PARTS_PY.encode("utf8"),
                        compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
                    for rel,fragment in entries:
                        check_cancel()
                        with z.open(fragment["entry"],"w",force_zip64=True) as output:
                            _copy_piece(staged/rel,fragment["offset"],
                                        fragment["size"],output,check_cancel)
                size=intermediate.stat().st_size
                if size>max_part_bytes:
                    raise ValueError("EXPORT_ZIP_EXCEEDS_REQUESTED_PART_LIMIT: actual ZIP exceeded "+
                                     str(max_part_bytes)+" bytes; no partial export")
                with zipfile.ZipFile(intermediate,"r") as verify:
                    # testzip() blocks until a whole multi-hundred-MB ZIP is
                    # reread. Stream verification with per-MiB cancel checks.
                    for member in verify.infolist():
                        check_cancel()
                        with verify.open(member) as stream:
                            while True:
                                check_cancel()
                                if not stream.read(1024*1024):break
                results.append({"name":name,"path":str(folder/name),
                                "bytes":size,"sha256":_sha256(intermediate,check_cancel)})
            announce(88,'분할 ZIP 완료',len(results),len(results),'전체 파트 검증 후 저장')
            for item in results:
                check_cancel()
                os.replace(stage/item["name"],folder/item["name"])
                created.append(folder/item["name"])
        except Exception:
            for path in created:
                try:path.unlink()
                except OSError:pass
            raise
    # A small standalone JSON makes diagnostic metadata readable without
    # running ChatGPT's ZIP extraction/code tools. Full records remain inside
    # the independently verified ZIP files; no broker orders are touched.
    check_cancel()
    if bundle_kind=="errors" and not full_history:
        _write_error_export_marker(root,index["created_at_epoch_ms"],len(results),scope)
    compact_sources=[{
        "path":rel,"kind":row["kind"],"size":row["size"],
        "sha256":row["sha256"],"tables":row.get("tables") or {}
    } for rel,row in source_records.items()]
    native_summary=None
    if bundle_kind=="errors" and native_errors_json is not None:
        native_summary=json.loads(native_errors_json)
    sidecar={
        "schema":"ARTITRADE_ANALYSIS_READY_V101",
        "scope":scope,"bundle_kind":bundle_kind,
        "created_at_epoch_ms":index["created_at_epoch_ms"],
        "zip_part_count":len(results),"zip_max_part_bytes":max_part_bytes,
        "zip_parts":[{"name":x["name"],"bytes":x["bytes"],
                      "sha256":x["sha256"]} for x in results],
        "source_files":len(source_records),"source_bytes":total,
        "sources":compact_sources,
        "table_summary":catalog,
        "native_error_summary":native_summary,
        "readme":"Read this JSON without ZIP tools for initial diagnostics. "
                 "For complete source records and original fills, verify all "
                 "ZIP part hashes and run analysis/restore_parts.py in the "
                 "first ZIP. This metadata never proves execution fills.",
        "all_original_data_retained_in_zip":not skipped_bulk and not incremental_info,
        "skipped_bulk_sources":skipped_bulk,"incremental_since":incremental_info,
    }
    side_name=prefix+"_ANALYSIS_READY.json"
    side_data=json.dumps(sidecar,ensure_ascii=False,separators=(",",":")).encode("utf8")
    if len(side_data)>ANALYSIS_SIDECAR_MAX_BYTES:
        sidecar["table_summary"]={"note":"Full table catalog is in every ZIP"}
        sidecar["sources"]=[{"path":x["path"],"size":x["size"],
                             "sha256":x["sha256"]} for x in compact_sources]
        side_data=json.dumps(sidecar,ensure_ascii=False,separators=(",",":")).encode("utf8")
    if len(side_data)>ANALYSIS_SIDECAR_MAX_BYTES:
        raise ValueError("ANALYSIS_SIDECAR_TOO_LARGE")
    side_tmp=folder/(side_name+".tmp")
    side_target=folder/side_name
    try:
        side_tmp.write_bytes(side_data)
        if _sha256(side_tmp,check_cancel)!=hashlib.sha256(side_data).hexdigest():
            raise IOError("ANALYSIS_SIDECAR_VERIFICATION_FAILED")
        os.replace(side_tmp,side_target)
    finally:
        if side_tmp.exists():side_tmp.unlink()
    check_cancel()
    announce(92,'분할 ZIP 검증 완료',len(results),len(results),
             'Android 저장소 전송 준비')
    return json.dumps({"ok":True,"schema":SCHEMA,"scope":scope,"bundle_kind":bundle_kind,
        "parts":len(results),"files":results,
        "analysis_file":{"name":side_name,"bytes":len(side_data),
                         "sha256":hashlib.sha256(side_data).hexdigest()},
        "source_files":len(source_records),"source_bytes":total,
        "max_part_bytes":max_part_bytes},ensure_ascii=False)
