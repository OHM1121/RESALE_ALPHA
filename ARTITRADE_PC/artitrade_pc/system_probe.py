"""BrokerApiProbe + the probe/diagnosis/receipt texts of the phone (apiSettings / autoProbeBroker / runBrokerProbe / brokerStatusText /
showKiwoomFeedDiagnosis / requestBrokerSellReceiptsV008 / brokerSellReceiptStatusText / brokerSellStatusForHolding).
Credential check only: Kiwoom = OAuth token request, Upbit = GET /v1/accounts with a signed JWT. Raw credentials and tokens are NEVER returned, stored or logged.
`http` is any object with post()/get() like `requests` (injected in tests). PAPER only: nothing here places or arms an order."""
import base64, hashlib, hmac, json, time, uuid
from . import edition, guard

PROBE_PREF = "broker_probe_v1"; SELLS_PREF = "artitrade_broker_sells_v008"; PROBE_EVERY_MS = 6 * 3600 * 1000

def _resp(r):
    code = int(getattr(r, "status_code", 0) or 0); raw = (getattr(r, "text", "") or "")
    if len(raw.encode("utf-8", "ignore")) > 262144: raise ValueError("broker response too large")
    try: o = {"array": json.loads(raw)} if raw.strip().startswith("[") else json.loads(raw)
    except ValueError: o = {"raw": raw[:500]}
    if not isinstance(o, dict): o = {"raw": raw[:500]}
    o["http_status"] = code; return o

def _requests():
    import requests; return requests

def kiwoom(secrets, http=None):
    out = {}
    try:
        k = secrets.get(); key, secret = k.get("kiwoom_key", ""), k.get("kiwoom_secret", "")
        if not key or not secret: return {"ok": False, "stage": "storage", "message": "키움 App Key/App Secret 저장값 없음"}
        r = _resp((http or _requests()).post("https://api.kiwoom.com/oauth2/token", json={"grant_type": "client_credentials", "appkey": key, "secretkey": secret},
                                              headers={"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json"}, timeout=(5, 7)))
        ok = r.get("http_status") == 200 and r.get("return_code", -1) == 0 and bool(r.get("token"))
        msg = "접근토큰 발급 정상" if ok else str(r.get("return_msg") or r.get("message") or r.get("raw") or "키움 인증 실패")
        ip = "ip" in msg.lower() or r.get("http_status") == 403
        return {"ok": ok, "stage": "oauth", "http_status": r.get("http_status", 0), "expires_dt": str(r.get("expires_dt", "")), "ip_hint": ip, "message": msg}
    except Exception as e:
        return {"ok": False, "stage": "network", "message": f"{type(e).__name__}: {e}"[:300]}

def _b64(raw): return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
def jwt(access, secret, nonce=None):
    h = _b64(b'{"alg":"HS512","typ":"JWT"}'); p = _b64(json.dumps({"access_key": access, "nonce": nonce or str(uuid.uuid4())}, separators=(",", ":")).encode("utf-8")); msg = h + "." + p
    return msg + "." + _b64(hmac.new(secret.encode("utf-8"), msg.encode("ascii"), hashlib.sha512).digest())

def upbit(secrets, http=None):
    try:
        k = secrets.get(); access, secret = k.get("upbit_access", ""), k.get("upbit_secret", "")
        if not access or not secret: return {"ok": False, "stage": "storage", "message": "업비트 Access/Secret 저장값 없음"}
        r = _resp((http or _requests()).get("https://api.upbit.com/v1/accounts", headers={"Authorization": "Bearer " + jwt(access, secret), "Accept": "application/json"}, timeout=(5, 7)))
        code = r.get("http_status", 0); ok = code == 200 and "array" in r; err = r.get("error") if isinstance(r.get("error"), dict) else {}
        name, msg = str(err.get("name", "")), str(err.get("message", ""))
        if not msg: msg = "인증 REST 정상 · Private WS 사용 가능 여부 확인 준비" if ok else str(r.get("raw") or "업비트 인증 실패")
        ip = "ip" in name.lower() or "ip" in msg.lower() or code == 403
        return {"ok": ok, "stage": "auth", "http_status": code, "error_name": name, "ip_hint": ip, "message": msg}
    except Exception as e:
        return {"ok": False, "stage": "network", "message": f"{type(e).__name__}: {e}"[:300]}

def probe_all(secrets, http=None, now_ms=None):
    return {"kiwoom": kiwoom(secrets, http), "upbit": upbit(secrets, http), "checked_at": int(now_ms if now_ms is not None else time.time() * 1000)}

# ---- probe result store (SharedPreferences broker_probe_v1)
def probe_prefs(): return guard.Prefs(PROBE_PREF)
def stored_result():
    try: return json.loads(probe_prefs().get("result", "{}") or "{}")
    except ValueError: return {}
def store_result(result, now_ms=None):
    probe_prefs().put(result=json.dumps(result, ensure_ascii=False), checked_at=int(now_ms if now_ms is not None else time.time() * 1000))
def clear_result(): probe_prefs().clear()

def auto_probe_due(secrets, now_ms=None):
    """autoProbeBroker: only with a saved key, and at most every 6 hours."""
    if not (secrets.has_kiwoom() or secrets.has_upbit()): return False
    last = int(probe_prefs().get("checked_at", 0) or 0); return int(now_ms if now_ms is not None else time.time() * 1000) - last >= PROBE_EVERY_MS

def run_probe(which, secrets, http=None, now_ms=None):
    """runBrokerProbe for one broker ('kiwoom' | 'upbit'): merges into the stored result and returns (one, merged)."""
    one = kiwoom(secrets, http) if which == "kiwoom" else upbit(secrets, http); merged = stored_result(); merged[which] = one
    merged["checked_at"] = int(now_ms if now_ms is not None else time.time() * 1000); store_result(merged, merged["checked_at"]); return one, merged

def probe_message(which, one):
    """The dialog text of runBrokerProbe."""
    name = "키움" if which == "kiwoom" else "업비트"; msg = "인증 정상" if one.get("ok") else str(one.get("message") or "인증 실패")
    if one.get("ip_hint"): msg += "\n허용 IP 불일치 응답"
    if one.get("error_name"): msg += "\n오류코드: " + str(one["error_name"])
    return name + " API 인증 검사", msg

def probe_line(which, one):
    """One-line text for the settings card. probe_message() returns a (title, text) TUPLE for the dialog; joining those tuples raised TypeError in SystemCard.refresh (error history 2026-12-16)."""
    title, msg = probe_message(which, one)
    return title.split(" ")[0] + " · " + " · ".join(str(msg).splitlines())

def live_links_text(rec, now=None):
    """실전: what the order handler saw when it last read each real account. Asking Kiwoom for a token here would end the one the orders and quotes use."""
    links, now, out = (rec or {}).get("live_links"), now or time.time(), []
    if not isinstance(links, dict): return "엔진이 켜진 뒤 표시됩니다"
    for name, x in links.items():
        if name.startswith("키움") and not edition.LIVE_STOCK: out.append(name + " · 꺼 둠")
        elif not x.get("key"): out.append(name + " · 키 미저장")
        elif not x.get("at"): out.append(name + " · 첫 확인 대기")
        elif not x.get("ok"): out.append(f"{name} · 실패: {x.get('why')}")
        else: out.append(f"{name} · 계좌 읽기 정상 · 주문 가능 {x.get('cash') or 0:,.{2 if x.get('unit') == 'USDT' else 0}f}{x.get('unit')} · {max(0, int(now - x['at']))}초 전")
    return "\n".join(out)

LINK_NAMES = {"upbit": "업비트", "kiwoom": "키움", "bybit": "바이비트"}
def account_state(rec, which, quotes):
    """실전: a light is green only when the owner's account was read AND its quotes come; public quotes need no key, so they alone must not look like a connected account (owner 2027-01-02)."""
    if which not in LINK_NAMES: return quotes
    if which == "kiwoom" and not edition.LIVE_STOCK: return "off"
    links = (rec or {}).get("live_links"); x = links.get(LINK_NAMES[which]) if isinstance(links, dict) else None
    if not isinstance(x, dict): return "unk"
    if not x.get("key"): return "nokey"
    if not x.get("at"): return "check"
    return quotes if x.get("ok") else "denied"

# ---- credential storage status (BrokerSecretStore.status) and the one-line broker status (brokerStatusText)
def _masked(v): return "" if not v else ("****" if len(v) <= 4 else "••••" + v[-4:])
def storage_status(secrets):
    g = secrets.get(); kk, ks, ua, us = g["kiwoom_key"], g["kiwoom_secret"], g["upbit_access"], g["upbit_secret"]
    return {"kiwoom_saved": bool(kk and ks), "upbit_saved": bool(ua and us), "kiwoom_encrypted_present": bool(kk or ks), "upbit_encrypted_present": bool(ua or us),
            "kiwoom_decrypt_ok": True, "upbit_decrypt_ok": True, "kiwoom_key_masked": _masked(kk), "upbit_access_masked": _masked(ua), "kiwoom_key_len": len(kk), "upbit_access_len": len(ua)}

def broker_status_text(which, storage, probe):
    k = which == "kiwoom"; name = "키움" if k else "업비트"; saved = bool((storage or {}).get("kiwoom_saved" if k else "upbit_saved")); masked = str((storage or {}).get("kiwoom_key_masked" if k else "upbit_access_masked") or "")
    enc = bool((storage or {}).get("kiwoom_encrypted_present" if k else "upbit_encrypted_present")); dec = (storage or {}).get("kiwoom_decrypt_ok" if k else "upbit_decrypt_ok", True)
    p = (probe or {}).get(which)
    if enc and not dec: return name + " · 암호화값 존재 · 복호화 실패 · 키 재등록 필요"
    if not saved: return name + " · 키 미저장"
    if not isinstance(p, dict): return f"{name} · {masked} · 저장됨 · 인증검사 필요"
    if p.get("ok"): return f"{name} · {masked} · 인증 정상"
    msg = str(p.get("message") or "인증 실패") + (" · 허용 IP 확인" if p.get("ip_hint") else ""); return f"{name} · {masked} · {msg}"

def feed_diagnosis_text(snapshot, probe, storage, now_ms=None):
    """showKiwoomFeedDiagnosis (MSERVER line dropped: no phone-to-PC server on the PC)."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000); s = snapshot or {}; stock, feed = s.get("stock"), s.get("stock_feed")
    stages = (feed or {}).get("preload") if isinstance(feed, dict) else None; transport = (feed or {}).get("transport") if isinstance(feed, dict) else None
    oauth = (probe or {}).get("kiwoom"); live = s.get("live_enabled") or {}
    last = int((feed or {}).get("last_frame_ms", 0) or 0) if isinstance(feed, dict) else 0
    age = "유효 체결 미수신" if last <= 0 else f"{max(0, (now_ms - last) // 1000)}초 전"; order_mode = "확인 불가" if not live else ("설정상 ON" if live.get("stock") else "설정상 OFF")
    credential = "키 저장됨" if (storage or {}).get("kiwoom_saved") else "키 미등록 / 복호화 실패"
    oauth_state = "인증검사 미실시" if not isinstance(oauth, dict) else ("REST 토큰 발급 성공" if oauth.get("ok") else "REST 인증 실패 · " + str(oauth.get("message") or "응답 없음"))
    f = feed if isinstance(feed, dict) else {}; g = lambda k, d=0: f.get(k, d)
    msg = (f"API 키: {credential}\n인증: {oauth_state}\n전략 상태: {(stock or {}).get('status', '확인 중') if isinstance(stock, dict) else '전략엔진 준비'}"
           f"\n진행 단계: {f.get('stage', '없음') if f else '기록 없음'}\n상세: {f.get('detail', '') if f else ''}"
           f"\nWebSocket: {(transport or {}).get('state', '정보 없음') if isinstance(transport, dict) else '정보 없음'}" + ((" · " + str(transport.get("reason", ""))) if isinstance(transport, dict) else "") +
           f"\n구독 요청: {g('subscribed')}종목\n마지막 확인 체결: {age}\nWS 세션: {'구독 확인' if f.get('ws_session_confirmed') else '미확인'}"
           f"\n0B 처리 대기: {g('receive_queue_depth')}개 / 최대 {g('receive_queue_high_water')}개\n수신 처리: {g('receive_packets_processed')}건 · 만료/폐기 {g('receive_frames_discarded')}건"
           f"\n큐 초과: {g('receive_queue_overflows')}회 · 최대 처리 지연 {g('receive_max_lag_ms')}ms" + ("" if edition.LIVE else f"\n실주문 모드(주식): {order_mode}"))
    if isinstance(stages, dict): msg += f"\n사전 로딩: {stages.get('stage', '')}" + (" · 실패" if stages.get("failed") else "") + f" · {stages.get('detail', '')}"
    return msg

# ---- read-only broker sell receipts (checkBrokerSellReceipts / brokerSellReceiptStatusText / brokerSellStatusForHolding)
def read_broker_sells(bridge, now_ms=None):
    """Explicit user request only: the account's Kiwoom outstanding sells, NEVER an order. The result is kept like the service did (prefs receipt + checked_at)."""
    try:
        result = bridge._call("broker_sells_v008") if bridge is not None else {"ok": False, "error": "ENGINE_NOT_STARTED", "orders": []}
        if result.get("error") == "ENGINE_NOT_READY": result = {"ok": False, "error": "ENGINE_NOT_STARTED", "orders": []}
    except Exception as e:
        result = {"ok": False, "orders": [], "error": "BROKER_READ_ONLY_ERROR_" + type(e).__name__}
    guard.Prefs(SELLS_PREF).put(receipt=json.dumps(result, ensure_ascii=False), checked_at=int(now_ms if now_ms is not None else time.time() * 1000)); return result
def stored_sells():
    try: return json.loads(guard.Prefs(SELLS_PREF).get("receipt", "{}") or "{}")
    except ValueError: return {}

def sell_receipt_status_text(data):
    if edition.LIVE:
        if not data: return "키움 미체결 매도를 아직 조회하지 않았습니다."
        if not data.get("ok"): return "키움 미체결 매도 조회 실패: " + str(data.get("error") or "조회 미실행")
        return f"키움 미체결 매도 {len(data.get('orders') or [])}건" + (" 이상" if data.get("has_more") else "") + f" · 조회 {data.get('verified_at', '')}"
    if not data: return "1·2차 실제 브로커 사전매도: 앱 PAPER 전용 · 등록 확인 불가\n키움 실제 계좌 미체결 조회 이력 없음"
    if not data.get("ok"): return "1·2차 실제 브로커 사전매도: 등록 확인 불가\n조회 상태: " + str(data.get("error") or "조회 미실행")
    n = len(data.get("orders") or []); suffix = " · 연속조회 미완료" if data.get("has_more") else ""
    return f"키움 실제 미체결 매도 {n}건{suffix} · 조회 {data.get('verified_at', '')}\n1·2차 매도단계와 브로커 주문번호의 직접 연계는 미확인"

def sell_status_for_holding(data, row):
    if not data or not data.get("ok"): return "1·2차 실브로커 지정가: 접수 미확인 · 읽기 전용 조회 필요"
    code = str(row.get("code") or row.get("market") or "").replace("A", "").strip(); count, ids = 0, []
    for x in data.get("orders") or []:
        if isinstance(x, dict) and code == str(x.get("code", "")):
            count += 1
            if count <= 2: ids.append(str(x.get("broker_order_id", "")))
    if count > 0: return f"키움 실제 미체결 매도 {count}건 (주문 {', '.join(ids)}) · 1·2차 단계연계 미확인"
    if data.get("has_more"): return "1·2차 실브로커 지정가: 연속조회 미완료 · 미등록 단정 불가"
    return "키움 실제 미체결 매도 0건 · 1·2차 사전등록 증빙 없음"
