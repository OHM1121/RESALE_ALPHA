"""0.3.38: GEM news directives are Google Docs; the engine reads them through the Drive API (read-only) into a local mirror the loader scans.
No network here: Drive and the token endpoint are replaced by fakes; the loopback sign-in is driven by a fake browser that follows the redirect."""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request

import news_directive_loader as loader
import news_gdoc_reader_v0338 as gd
import news_runner_v0333 as runner

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 21, 7, 50, tzinfo=KST)
NAME = "20261221_001_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서"
DOC_TEXT = (
    "[GEM 데일리 뉴스매매 지시서]\n근거: 예시 문장입니다.\n\n"
    "{\u201cschema_version\u201d:1,\u201cdirective_id\u201d:\u201c20261221_001\u201d,\u201cdate\u201d:\u201c2026-12-21\u201d,\u201ctier\u201d:\u201cDAILY\u201d,"
    "\u201cdecision\u201d:\u201cTRADE\u201d,\u201corders\u201d:[{\u201ccode\u201d:\u201c005930\u201d,\u201cside\u201d:\u201cBUY\u201d,\u201climit_price\u201d:61000,"
    "\u201cbudget_krw\u201d:400000,\u201cstop_loss_price\u201d:58000}]}\n")


class FakeDrive:
    def __init__(self, files, text=DOC_TEXT):
        self.files, self.text, self.calls = files, text, []

    def __call__(self, url, token, timeout=20):
        self.calls.append(url)
        assert token == "TOK"
        if "/export?" in url:
            return self.text.encode("utf-8")
        return json.dumps({"files": self.files}).encode("utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.secrets = self.root / "secrets"
        self.secrets.mkdir()
        self.news = self.root / "news"
        self.news.mkdir()
        gd._STATE.update(status="IDLE", detail="", listed=0, exported=0, skipped_same=0, errors=0, last_sync="", login="")

    def client(self):
        (self.secrets / gd.CLIENT_FILE).write_text(json.dumps({"installed": {"client_id": "cid", "client_secret": "csec"}}), encoding="utf-8")


class Extract(Base):
    def test_curly_quoted_json_in_prose(self):
        obj = gd.extract_json(DOC_TEXT)
        self.assertEqual(obj["directive_id"], "20261221_001")
        self.assertEqual(obj["orders"][0]["limit_price"], 61000)

    def test_fenced_block(self):
        self.assertEqual(gd.extract_json('글\n```json\n{"decision":"NO_TRADE","tier":"DAILY"}\n```\n')["decision"], "NO_TRADE")

    def test_no_json(self):
        self.assertIsNone(gd.extract_json("tier: 데일리\ndecision: NO_TRADE\n"))

    def test_name_rule(self):
        self.assertTrue(gd.NAME_RE.match(NAME))
        self.assertFalse(gd.NAME_RE.match("20261221_001_FROM-GEM_TO-CC_PENDING_데일리_뉴스매매_지시서"))
        self.assertFalse(gd.NAME_RE.match("20261221_001_FROM-GEM_TO-AG_PENDING_오류이력_수정지시서"))


class Sync(Base):
    def test_mirror_is_written_once_and_the_loader_accepts_it(self):
        drive = FakeDrive([{"id": "d1", "name": NAME, "modifiedTime": "2026-12-20T22:10:00Z"},
                           {"id": "d2", "name": "20261221_002_FROM-GEM_TO-AG_PENDING_오류이력_수정지시서", "modifiedTime": "2026-12-20T22:11:00Z"}])
        m = gd.sync(self.news, NOW, folder=self.secrets, get=drive, token="TOK")
        files = sorted(p.name for p in m.iterdir() if not p.name.startswith("_"))
        self.assertEqual(files, [NAME + ".json"])
        res = loader.load_file(m / (NAME + ".json"))
        self.assertEqual(res.status, loader.NEW, res.errors)
        self.assertEqual(gd.status()["status"], "CONNECTED")
        exports = len([c for c in drive.calls if "/export?" in c])
        gd.sync(self.news, NOW, folder=self.secrets, get=drive, token="TOK")
        self.assertEqual(len([c for c in drive.calls if "/export?" in c]), exports)     # unchanged document is not exported again
        q = urllib.parse.parse_qs(urllib.parse.urlparse(drive.calls[0]).query)["q"][0]
        self.assertIn("mimeType='application/vnd.google-apps.document'", q)
        self.assertIn("name contains '뉴스매매'", q)

    def test_document_without_json_becomes_md(self):
        drive = FakeDrive([{"id": "d1", "name": NAME, "modifiedTime": "t1"}], text="tier: 데일리\ndecision: NO_TRADE\nno_trade_reason: 호재 없음\n")
        m = gd.sync(self.news, NOW, folder=self.secrets, get=drive, token="TOK")
        self.assertTrue((m / (NAME + ".md")).is_file())
        self.assertEqual(loader.load_file(m / (NAME + ".md")).status, loader.NO_TRADE)

    def test_not_connected_does_nothing(self):
        self.assertIsNone(gd.sync(self.news, NOW, folder=self.secrets, get=FakeDrive([])))
        self.assertFalse(gd.mirror_dir(self.news).exists())
        self.assertEqual(gd.status()["status"], "NOT_CONNECTED")


class Token(Base):
    def test_refresh_and_reuse(self):
        self.client()
        gd.save_token({"refresh_token": "R", "access_token": "", "expires_at": 0}, self.secrets)
        posts = []

        def post(url, data, timeout=20):
            posts.append((url, data))
            return {"access_token": "A1", "expires_in": 3600}
        self.assertEqual(gd.access_token(self.secrets, now=1000.0, post=post), "A1")
        self.assertEqual(posts[0][1]["grant_type"], "refresh_token")
        self.assertEqual(gd.access_token(self.secrets, now=1100.0, post=post), "A1")
        self.assertEqual(len(posts), 1)
        self.assertEqual(json.loads((self.secrets / gd.TOKEN_FILE).read_text())["refresh_token"], "R")

    def test_no_client_no_token(self):
        self.assertIsNone(gd.access_token(self.secrets))

    def test_loopback_login_stores_the_refresh_token(self):
        self.client()

        def browser(url):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(q["scope"][0], gd.SCOPE)
            self.assertEqual(q["code_challenge_method"][0], "S256")
            back = q["redirect_uri"][0] + "/?" + urllib.parse.urlencode({"code": "C1", "state": q["state"][0]})
            threading.Thread(target=lambda: urllib.request.urlopen(back, timeout=10).read(), daemon=True).start()

        def post(url, data, timeout=20):
            self.assertEqual(data["code"], "C1")
            self.assertTrue(data["code_verifier"])
            return {"refresh_token": "R2", "access_token": "A2", "expires_in": 3600}
        self.assertTrue(gd.login(self.secrets, open_browser=browser, wait_s=20, post=post))
        self.assertEqual(gd.load_token(self.secrets)["refresh_token"], "R2")
        self.assertEqual(gd.status()["status"], "CONNECTED")

    def test_login_without_client_file(self):
        self.assertFalse(gd.login(self.secrets, open_browser=lambda u: self.fail("no browser without a client file")))
        self.assertEqual(gd.status()["status"], "NO_CLIENT_FILE")


class Runner(unittest.TestCase):
    def test_runner_scans_the_mirror_before_the_channel_folder(self):
        src = pathlib.Path(runner.__file__).read_text(encoding="utf-8")
        body = src.split("def run_once(", 1)[1].split("if not in_quote_session(now):", 1)[0]
        self.assertLess(body.index("gdoc.sync("), body.index("loader.scan_folder(mirror"))
        self.assertLess(body.index("loader.scan_folder(mirror"), body.index("loader.scan_folder(folder"))
        self.assertIn("drive_status", runner.stats())


if __name__ == "__main__":
    unittest.main()
