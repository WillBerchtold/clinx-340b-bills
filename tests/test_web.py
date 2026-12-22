"""Tests for tools/web.py, through the real fetch tools, against a small server on this machine.

The server answers each request from a plan: drop the connection, cut the file short, answer with a
status code, or send the file. Nothing outside this machine is asked for anything.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import fetch_federal  # noqa: E402
import fetch_notices  # noqa: E402
import fetch_state_texts  # noqa: E402
import web  # noqa: E402

LIST = json.dumps({"total_pages": 1, "results": []}).encode()


class Plan(BaseHTTPRequestHandler):
    """Answer each request with the next step of the server's plan; when the plan runs out, send the file."""

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/robots.txt":  # this server has none; tests/test_robots.py tests what one does
            self.send_error(404)
            return
        self.server.asked.append((self.path, dict(self.headers)))
        step = self.server.plan.pop(0) if self.server.plan else "ok"
        if step == "drop":
            self.close_connection = True
            return
        if step == "short":
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            self.wfile.write(b"only part of it")
            self.close_connection = True
            return
        if step == "ok" and "If-Modified-Since" in self.headers:
            step = 304
        if step == "ok":
            self.send_response(200)
            self.send_header("Content-Length", str(len(LIST)))
            self.send_header("Last-Modified", "Tue, 01 Dec 2026 12:00:00 GMT")
            self.end_headers()
            self.wfile.write(LIST)
            return
        self.send_response(step)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args) -> None:
        pass


class LocalServer(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Plan)
        self.server.plan, self.server.asked = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.scratch = tempfile.TemporaryDirectory()
        self.out = Path(self.scratch.name)
        self.saved = (web.WAITS, fetch_notices.API, fetch_notices.PAUSE, fetch_federal.BULK, fetch_federal.PAUSE)
        web.WAITS = (0.05, 0.05)
        fetch_notices.API, fetch_notices.PAUSE = f"{self.base}/api/v1/documents.json", 0
        fetch_federal.BULK, fetch_federal.PAUSE = f"{self.base}/bulkdata", 0
        # Which files are asked for follows from the day, so the day is fixed: only the 119th Congress is there.
        day = mock.patch.object(fetch_federal, "eastern_today", lambda: "2026-12-22")
        day.start()
        self.addCleanup(day.stop)

    def tearDown(self) -> None:
        web.WAITS, fetch_notices.API, fetch_notices.PAUSE, fetch_federal.BULK, fetch_federal.PAUSE = self.saved
        self.server.shutdown()
        self.server.server_close()
        self.scratch.cleanup()

    def run_tool(self, tool, *args: str) -> str:
        printed = io.StringIO()
        old = sys.argv
        sys.argv = ["tool", *args]
        try:
            with contextlib.redirect_stdout(printed):
                tool.main()
        finally:
            sys.argv = old
        return printed.getvalue()


class Retries(LocalServer):
    def test_notices_recover_from_a_dropped_connection_and_502(self) -> None:
        self.server.plan = ["drop", 502]
        said = self.run_tool(fetch_notices, str(self.out), "2025-01-01")
        self.assertEqual(len(self.server.asked), 4)  # first list: dropped, 502, then whole; second list: whole
        self.assertIn("0 documents published since 2025-01-01", said)
        self.assertEqual(json.loads((self.out / "list1-page1.json").read_text()), {"total_pages": 1, "results": []})
        self.assertEqual(list(self.out.glob("*.part")), [])

    def test_a_refusal_is_asked_exactly_once(self) -> None:
        self.server.plan = [403]
        with self.assertRaises(SystemExit) as stop:
            self.run_tool(fetch_notices, str(self.out), "2025-01-01")
        self.assertIn("answered 403", str(stop.exception))
        self.assertEqual(len(self.server.asked), 1)

    def test_too_many_requests_is_asked_exactly_once(self) -> None:
        self.server.plan = [429]
        self.assertEqual(web.get(f"{self.base}/x", self.out / "x")[0], 429)
        self.assertEqual(len(self.server.asked), 1)

    def test_three_tries_at_most_and_no_partial_file(self) -> None:
        self.server.plan = ["short", "short", "short"]
        status, words = web.get(f"{self.base}/x", self.out / "x")
        self.assertEqual(status, 0)
        self.assertIn("curl: (18)", words)
        self.assertEqual(len(self.server.asked), 3)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [])

    def test_a_failed_try_leaves_the_old_copy_whole(self) -> None:
        (self.out / "x").write_text("yesterday")
        self.server.plan = [503, 503, 503]
        self.assertEqual(web.get(f"{self.base}/x", self.out / "x")[0], 503)
        self.assertEqual((self.out / "x").read_text(), "yesterday")

    def test_federal_cut_short_then_whole_then_unchanged(self) -> None:
        self.server.plan = ["short", 502]
        said = self.run_tool(fetch_federal, str(self.out))
        self.assertIn("fetched BILLSTATUS-119-hr.zip", said)
        self.assertEqual(said.count("fetched "), 12)
        self.assertEqual(len(self.server.asked), 14)
        again = self.run_tool(fetch_federal, str(self.out))
        self.assertEqual(again.count("unchanged "), 12)
        self.assertIn("If-Modified-Since", self.server.asked[-1][1])
        self.assertEqual(list(self.out.glob("*.part")), [])

    def test_federal_stops_on_a_missing_file(self) -> None:
        self.server.plan = [404]
        with self.assertRaises(SystemExit) as stop:
            self.run_tool(fetch_federal, str(self.out))
        self.assertIn("answered 404", str(stop.exception))
        self.assertEqual(len(self.server.asked), 1)


class Header(LocalServer):
    def test_the_header_goes_on_standard_input_not_the_command_line(self) -> None:
        seen = []
        real = subprocess.run

        def spy(command, **kwargs):
            seen.append(command)
            return real(command, **kwargs)

        web.subprocess.run = spy
        try:
            web.get(f"{self.base}/x", self.out / "x", header="X-API-KEY: not-a-real-key")
        finally:
            web.subprocess.run = real
        self.assertEqual(self.server.asked[0][1].get("X-API-KEY"), "not-a-real-key")
        self.assertFalse(any("not-a-real-key" in part for part in seen[0]))
        self.assertEqual(self.server.asked[0][1].get("User-Agent"), web.AGENT)


class Certificates(unittest.TestCase):
    def test_the_missing_certificate_is_given_for_its_own_site_and_checking_is_never_off(self) -> None:
        seen = []

        def spy(command, **_):
            seen.append(command)
            return subprocess.CompletedProcess(command, 60, "000", "curl: (60) SSL certificate problem\nMore details here: ...")

        with tempfile.TemporaryDirectory() as scratch, mock.patch.object(web.subprocess, "run", spy), mock.patch.object(web.time, "sleep"):
            for site in ("ftp.ilga.gov", "www.congress.gov"):
                self.assertEqual(web.get(f"https://{site}/a", Path(scratch) / "a"), (0, "curl: (60) SSL certificate problem"))
        given = {command[-1]: command for command in seen}
        illinois, other = given["https://ftp.ilga.gov/a"], given["https://www.congress.gov/a"]
        self.assertIn("BEGIN CERTIFICATE", Path(illinois[illinois.index("--cacert") + 1]).read_text())
        self.assertNotIn("--cacert", other)
        self.assertFalse({"-k", "--insecure"} & set(illinois + other))


class RefusedTexts(LocalServer):
    """A bill text a site refused is asked for again after ASK_AGAIN_AFTER days, never sooner within a run."""

    def bill(self, number: int, link: str) -> dict:
        return {"jurisdiction": {"id": "ocd-jurisdiction/country:us/state:ri/government", "classification": "state"}, "session": "2026",
                "identifier": f"H {number}", "actions": [], "versions": [{"note": "Introduced", "date": "2026-01-01", "links": [{"url": f"{self.base}/{link}", "media_type": "text/html"}]}]}

    def run_texts(self, index: dict, bills: list[dict]) -> dict:
        found, texts = self.out / "found", self.out / "texts"
        found.mkdir(exist_ok=True)
        texts.mkdir(exist_ok=True)
        (found / "phrase1-page001.json").write_text(json.dumps({"results": bills}))
        (texts / "index.json").write_text(json.dumps(index))
        old, fetch_state_texts.PAUSE = fetch_state_texts.PAUSE, 0
        try:
            self.run_tool(fetch_state_texts, str(found), str(texts))
        finally:
            fetch_state_texts.PAUSE = old
        return json.loads((texts / "index.json").read_text())

    def days_ago(self, days: int) -> str:
        return (date.fromisoformat(fetch_state_texts.eastern_today()) - timedelta(days=days)).isoformat()

    def test_a_recent_refusal_is_not_asked_again(self) -> None:
        index = {"ri-2026-h1": {"result": "site refused", "refused_on": self.days_ago(3), "tried": []}}
        after = self.run_texts(index, [self.bill(1, "one")])
        self.assertEqual(self.server.asked, [])
        self.assertEqual(after, index)

    def test_an_old_refusal_and_one_with_no_day_are_asked_again(self) -> None:
        index = {"ri-2026-h1": {"result": "site refused", "refused_on": self.days_ago(14), "tried": []}, "ri-2026-h2": {"result": "site refused", "tried": []}}
        after = self.run_texts(index, [self.bill(1, "one"), self.bill(2, "two")])
        self.assertEqual([path for path, _ in self.server.asked], ["/one", "/two"])
        self.assertEqual(after["ri-2026-h1"]["result"], "text could not be read")

    def test_a_host_that_refuses_is_not_asked_again_in_the_same_run(self) -> None:
        self.server.plan = [403]
        after = self.run_texts({}, [self.bill(1, "one"), self.bill(2, "two")])
        self.assertEqual(len(self.server.asked), 1)
        self.assertEqual({name: (entry["result"], entry["refused_on"]) for name, entry in after.items()}, {name: ("site refused", fetch_state_texts.eastern_today()) for name in ("ri-2026-h1", "ri-2026-h2")})

    def test_a_good_reading_is_kept_when_a_newer_version_is_refused(self) -> None:
        reading = {"result": "named", "url": f"{self.base}/old", "asked_newest": f"{self.base}/old", "mentions": 2, "quote": "340B", "tried": []}
        self.server.plan = [403]
        after = self.run_texts({"ri-2026-h1": dict(reading)}, [self.bill(1, "new")])
        self.assertEqual(len(self.server.asked), 1)
        self.assertEqual(after["ri-2026-h1"], reading | {"asked_newest": f"{self.base}/new"})


class IllinoisTexts(unittest.TestCase):
    """Illinois's texts are fetched from its public file repository; the link kept is the site's own."""

    LINK = "https://ilga.gov/Legislation/BillStatus/FullText?LegDocId=1&DocName={}&DocNum=1443&GAID=18&Print=1"

    def run_texts(self, scratch: Path, answers: dict, index: dict, *names: str) -> tuple[dict, list[str]]:
        bill = {"jurisdiction": {"id": "ocd-jurisdiction/country:us/state:il/government", "classification": "state"}, "session": "104th",
                "identifier": "HB 1443", "actions": [],
                "versions": [{"note": note, "links": [{"url": self.LINK.format(name), "media_type": "text/html"}]} for note, name in zip(("Introduced", "Engrossed"), names)]}
        (scratch / "phrase1-page001.json").write_text(json.dumps({"results": [bill]}))
        (scratch / "index.json").write_text(json.dumps(index))
        asked = []

        def get(url: str, saved: Path, **_: object) -> tuple[int, str]:
            if url.endswith("/robots.txt"):
                return 404, ""
            asked.append(url)
            code = answers.get(url.rsplit("/", 1)[1], 200)
            if code == 200:
                saved.write_text("<p>covered entity under the 340B program " * 20)
            return code, ""

        with mock.patch.object(fetch_state_texts.web, "get", get), mock.patch.object(sys, "argv", ["", str(scratch), str(scratch)]), \
                mock.patch.object(fetch_state_texts.time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            fetch_state_texts.main()
        return json.loads((scratch / "index.json").read_text())["il-104th-hb1443"], asked

    def test_addresses(self) -> None:
        folder = "https://ftp.ilga.gov/Legislation/104/"
        for name, path in (("10400HB1443eng", "HB/10400HB1443eng.htm"), ("10400SB1390sam001", "SB/10400SB1390sam001.htm"), ("10400HR0158", "HR/10400HR0158.htm")):
            self.assertEqual(fetch_state_texts.text_address(self.LINK.format(name)), folder + path)
        for other in ("https://example.gov/a%20b?DocName=10400HB1443", self.LINK.format("../../admin"), "https://ilga.gov/other"):
            self.assertEqual(fetch_state_texts.text_address(other), fetch_state_texts.web_address(other))

    def test_the_link_kept_is_the_site_s_own(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            entry, asked = self.run_texts(Path(scratch), {}, {}, "10400HB1443", "10400HB1443eng")
        self.assertEqual(asked, ["https://ftp.ilga.gov/Legislation/104/HB/10400HB1443eng.htm"])
        self.assertEqual((entry["result"], entry["url"]), ("named", self.LINK.format("10400HB1443eng")))

    def test_a_new_version_not_there_yet_is_asked_for_again(self) -> None:
        old = {"il-104th-hb1443": {"result": "named", "url": self.LINK.format("10400HB1443"), "asked_newest": self.LINK.format("10400HB1443"), "tried": []}}
        for answer in (404, 0):
            with self.subTest(answer), tempfile.TemporaryDirectory() as scratch:
                first, asked = self.run_texts(Path(scratch), {"10400HB1443eng.htm": answer}, old, "10400HB1443", "10400HB1443eng")
                self.assertEqual(first, old["il-104th-hb1443"] | {"asked_newest": ""})  # the reading held is kept as it was
                self.assertEqual(asked, ["https://ftp.ilga.gov/Legislation/104/HB/10400HB1443eng.htm"])
                second, asked = self.run_texts(Path(scratch), {}, {"il-104th-hb1443": first}, "10400HB1443", "10400HB1443eng")
                self.assertEqual((second["version"], len(asked)), ("Engrossed", 1))
                _, asked = self.run_texts(Path(scratch), {}, {"il-104th-hb1443": second}, "10400HB1443", "10400HB1443eng")
                self.assertEqual(asked, [])


if __name__ == "__main__":
    unittest.main()
