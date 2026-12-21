"""0.3.38 (owner 2026-12-19): the news engine reads GEM's news directives straight from Google Docs (read-only), so no relay is needed.

Why: GEM can only save Google Docs. On the PC a Google Doc is a `.gdoc` pointer whose body cannot be read from the disk, so every GEM directive
ended as UNREADABLE. This module asks the Google Drive API (scope drive.readonly) for the news directive documents, exports each as plain text
and writes the directive into a LOCAL mirror folder (`stock/news/gdoc_mirror`), which news_runner scans with the same loader as the channel
folder. Nothing is written to Google Drive, no file is changed or shared there, and no order is placed here.

Login (once): the owner puts the OAuth client file of a Google Cloud "Desktop app" client at
`%APPDATA%\\ARTITRADE\\secrets\\google_oauth_client.json` (folder override: ARTITRADE_SECRETS_DIR). On the next engine start the default browser
opens Google's own sign-in page (loopback redirect to 127.0.0.1, PKCE); the password is typed only there. The refresh token is kept in
`google_drive_token.json` in the same local folder - never in the repository, the ledgers or a log. Without the client file the module stays
idle and says so (status NO_CLIENT_FILE); the channel folder scan is unchanged.

Document names follow the directive rule: `YYYYMMDD_NNN_FROM-GEM_TO-AG_<PENDING|URGENT>_<데일리|주간|월간>_뉴스매매_지시서`. The exported text may be
prose with one JSON object (fenced or not); the JSON object is extracted (curly quotes made straight) and written as `<name>.json`; a document
without one is written as `<name>.md` so the loader can still read `key: value` lines (NO_TRADE) or report why it is invalid.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "NEWS_GDOC_READER_V0338"
SCOPE = "https://www.googleapis.com/auth/drive.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
FILES_URL = "https://www.googleapis.com/drive/v3/files"
DOC_MIME = "application/vnd.google-apps.document"
LOOKBACK_DAYS = 8
LOGIN_WAIT_S = 300
CLIENT_FILE = "google_oauth_client.json"
TOKEN_FILE = "google_drive_token.json"
NAME_RE = re.compile(r"^\d{8}_\d{3,4}_FROM-GEM_TO-AG(?:_(?:PENDING|URGENT))?_.*뉴스매매.*지시서.*$", re.I)

_STATE = {"status": "IDLE", "detail": "", "listed": 0, "exported": 0, "skipped_same": 0, "errors": 0, "last_sync": "", "login": ""}
_LOCK = threading.Lock()


def secrets_dir():
    base = os.environ.get("ARTITRADE_SECRETS_DIR")
    if base:
        return Path(base)
    return Path(os.environ.get("APPDATA") or Path.home()) / "ARTITRADE" / "secrets"


def mirror_dir(news_root):
    return Path(news_root) / "gdoc_mirror"


def status():
    return dict(_STATE)


def _set(status, detail=""):
    _STATE["status"], _STATE["detail"] = status, str(detail)[:160]


# ---------------------------------------------------------------- credentials
def load_client(folder=None):
    p = Path(folder or secrets_dir()) / CLIENT_FILE
    if not p.is_file():
        return None
    try:
        raw = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    c = raw.get("installed") or raw.get("web") or raw
    if not c.get("client_id") or not c.get("client_secret"):
        return None
    return {"client_id": c["client_id"], "client_secret": c["client_secret"]}


def _token_path(folder=None):
    return Path(folder or secrets_dir()) / TOKEN_FILE


def load_token(folder=None):
    p = _token_path(folder)
    if not p.is_file():
        return None
    try:
        t = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return t if t.get("refresh_token") else None


def save_token(token, folder=None):
    p = _token_path(folder)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(token), encoding="utf-8")
    tmp.replace(p)


def _post_form(url, data, timeout=20):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def access_token(folder=None, now=None, post=_post_form):
    """A valid access token, refreshed with the stored refresh token when it is within 60 s of expiry. None when not logged in."""
    client, tok = load_client(folder), load_token(folder)
    if not client or not tok:
        return None
    now = now or time.time()
    if tok.get("access_token") and float(tok.get("expires_at") or 0) - 60 > now:
        return tok["access_token"]
    got = post(TOKEN_URL, {"client_id": client["client_id"], "client_secret": client["client_secret"],
                           "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})
    tok["access_token"] = got["access_token"]
    tok["expires_at"] = now + float(got.get("expires_in") or 3600)
    save_token(tok, folder)
    return tok["access_token"]


def login_url(client_id, redirect_uri, challenge, state):
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE, "access_type": "offline",
         "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256", "state": state}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def pkce_pair():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def login(folder=None, open_browser=None, wait_s=LOGIN_WAIT_S, post=_post_form):
    """Interactive sign-in on Google's own page through a one-shot loopback listener. Returns True when a refresh token was stored."""
    import http.server
    import webbrowser
    client = load_client(folder)
    if not client:
        _set("NO_CLIENT_FILE", str(Path(folder or secrets_dir()) / CLIENT_FILE))
        return False
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                   # noqa: N802 (http.server API)
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state:
                got["code"] = q.get("code", [""])[0]
                got["error"] = q.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "ARTITRADE: 구글 드라이브 읽기 연결이 끝났습니다. 이 창을 닫아도 됩니다." if got.get("code") else "ARTITRADE: 연결되지 않았습니다."
            self.wfile.write(("<html><body><p>" + msg + "</p></body></html>").encode("utf-8"))

        def log_message(self, *a):
            return

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    srv.timeout = 2
    redirect = f"http://127.0.0.1:{srv.server_address[1]}"
    _set("LOGIN_WAITING", "browser opened")
    (open_browser or webbrowser.open)(login_url(client["client_id"], redirect, challenge, state))
    end = time.monotonic() + wait_s
    try:
        while not got and time.monotonic() < end:
            srv.handle_request()
    finally:
        srv.server_close()
    if not got.get("code"):
        _set("LOGIN_NOT_DONE", got.get("error") or "timeout")
        return False
    tok = post(TOKEN_URL, {"client_id": client["client_id"], "client_secret": client["client_secret"], "code": got["code"],
                           "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect})
    if not tok.get("refresh_token"):
        _set("LOGIN_NO_REFRESH_TOKEN", "")
        return False
    save_token({"refresh_token": tok["refresh_token"], "access_token": tok.get("access_token", ""),
                "expires_at": time.time() + float(tok.get("expires_in") or 3600), "scope": tok.get("scope", SCOPE)}, folder)
    _set("CONNECTED", "login done")
    return True


def ensure_login_async(folder=None):
    """At engine start: with a client file and no token, open the sign-in page once (background thread)."""
    with _LOCK:
        if _STATE["login"]:
            return
        if not load_client(folder):
            _STATE["login"] = "no client"
            _set("NO_CLIENT_FILE", str(Path(folder or secrets_dir()) / CLIENT_FILE))
            return
        if load_token(folder):
            _STATE["login"] = "token present"
            return
        _STATE["login"] = "started"

    def work():
        try:
            login(folder)
        except Exception as exc:                            # noqa: BLE001 - a status line, never a crash
            _set("LOGIN_ERROR", type(exc).__name__ + ":" + str(exc)[:80])
    threading.Thread(target=work, name="ARTITRADE_V0338_GDRIVE_LOGIN", daemon=True).start()


# ---------------------------------------------------------------- reading
def _get(url, token, timeout=20):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def list_directives(token, now, get=_get):
    since = (now - dt.timedelta(days=LOOKBACK_DAYS)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = (f"mimeType='{DOC_MIME}' and trashed=false and name contains 'FROM-GEM_TO-AG' and name contains '뉴스매매' "
         f"and name contains '지시서' and modifiedTime > '{since}'")
    url = FILES_URL + "?" + urllib.parse.urlencode({"q": q, "fields": "files(id,name,modifiedTime)", "pageSize": 100, "orderBy": "name"})
    files = json.loads(get(url, token).decode("utf-8")).get("files") or []
    return [f for f in files if NAME_RE.match(f.get("name") or "")]


def export_text(token, file_id, get=_get):
    url = f"{FILES_URL}/{urllib.parse.quote(file_id)}/export?" + urllib.parse.urlencode({"mimeType": "text/plain"})
    return get(url, token).decode("utf-8-sig", errors="replace")


_QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2018": "'", "\u2019": "'", "\u00a0": " ", "\u200b": ""})


def extract_json(text):
    """The directive JSON object in an exported document: a fenced block first, else the last balanced {...} that parses and looks like a directive."""
    t = (text or "").translate(_QUOTES)
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", t, re.S)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except ValueError:
            pass
    best = None
    starts = [i for i, ch in enumerate(t) if ch == "{"]
    for s in starts:
        depth, in_str, esc = 0, False, False
        for j in range(s, len(t)):
            ch = t[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(t[s:j + 1])
                    except ValueError:
                        obj = None
                    if isinstance(obj, dict) and ("decision" in obj or "orders" in obj or "tier" in obj or "position_updates" in obj):
                        if best is None or j + 1 - s > best[0]:
                            best = (j + 1 - s, obj)
                    break
    return best[1] if best else None


def _safe_name(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip()[:180]


def sync(news_root, now=None, folder=None, get=_get, token=None):
    """Mirror today's (and the last LOOKBACK_DAYS days') GEM news directive documents into `news_root/gdoc_mirror`.
    Returns the mirror folder (always, so a scan of earlier mirrored files still happens), or None when the engine is not connected."""
    now = now or dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    mdir = mirror_dir(news_root)
    try:
        token = token or access_token(folder)
    except Exception as exc:                                # noqa: BLE001
        _STATE["errors"] += 1
        _set("TOKEN_ERROR", type(exc).__name__ + ":" + str(exc)[:80])
        return mdir if mdir.is_dir() else None
    if not token:
        if _STATE["status"] in ("IDLE", "CONNECTED"):
            _set("NOT_CONNECTED", "no client file or no login yet")
        return mdir if mdir.is_dir() else None
    mdir.mkdir(parents=True, exist_ok=True)
    index_p = mdir / "_index.json"
    try:
        index = json.loads(index_p.read_text(encoding="utf-8")) if index_p.is_file() else {}
    except (OSError, ValueError):
        index = {}
    try:
        files = list_directives(token, now, get=get)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        _STATE["errors"] += 1
        _set("LIST_ERROR", type(exc).__name__ + ":" + str(exc)[:80])
        return mdir
    _STATE["listed"] = len(files)
    for f in files:
        key = f["id"]
        if index.get(key, {}).get("modifiedTime") == f.get("modifiedTime"):
            _STATE["skipped_same"] += 1
            continue
        try:
            text = export_text(token, key, get=get)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            _STATE["errors"] += 1
            _set("EXPORT_ERROR", f"{f.get('name', '')[:60]} {type(exc).__name__}")
            continue
        obj = extract_json(text)
        base = _safe_name(f["name"])
        for old in (mdir / (base + ".json"), mdir / (base + ".md")):
            if old.exists():
                old.unlink()
        out = mdir / (base + (".json" if obj is not None else ".md"))
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) if obj is not None else text.translate(_QUOTES), encoding="utf-8")
        tmp.replace(out)
        index[key] = {"name": f["name"], "modifiedTime": f.get("modifiedTime"), "file": out.name, "json": obj is not None}
        _STATE["exported"] += 1
    tmp = index_p.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(index_p)
    _STATE["last_sync"] = now.isoformat(timespec="seconds")
    _set("CONNECTED", f"listed {len(files)}")
    return mdir
