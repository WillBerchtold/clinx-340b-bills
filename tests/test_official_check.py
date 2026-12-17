"""Tests for tools/official_check.py and the shell steps of .github/workflows/official-check.yml.

The pages in tests/pages/ are the plain words of real state pages, cut down to the part naming the
bill and its list of actions. Nothing here asks any site for anything; the `gh` command is a stand-in.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "tests" / "pages"
sys.path.insert(0, str(ROOT / "tools"))
import official_check as check  # noqa: E402

TODAY = "2026-12-17"
FIELDS = ["bill_id", "jurisdiction", "bill", "introduced_date", "stage", "stage_date", "latest_action_date", "latest_action", "bill_url", "retrieved", "session"]
# The rows as the table had them when the pages were saved.
ROWS = {
    "fl-2025-hb1527": ["FL", "HB 1527", "2025-02-28", "Did not pass", "2025-06-16", "2025-06-16", "Died in Health Care Facilities & Systems Subcommittee",
                       "https://flsenate.gov/Session/Bill/2025/1527/ByCategory", "2026-12-16"],
    "mn-20252026-hf4466": ["MN", "HF 4466", "2026-03-18", "Reported by committee", "2026-04-20", "2026-05-05", "HF indefinitely postponed",
                           "https://www.revisor.mn.gov/bills/94/2026/0/HF/4466?body=House", "2026-12-16"],
    "wv-2025-hb2831": ["WV", "HB 2831", "2025-02-24", "Introduced", "2025-02-24", "2025-02-24", "To House Health and Human Resources",
                       "https://www.wvlegislature.gov/Bill_Status/Bills_history.cfm?input=2831&year=2025&sessiontype=RS&btype=bill", "2026-12-16"],
    "ks-20252026-hb2434": ["KS", "HB 2434", "2026-01-12", "Did not pass", "2026-04-10", "2026-04-10", "Died in Senate Committee",
                           "https://www.kslegislature.gov/b2025_26/bills/HB2434/", "2026-12-16"],
    "ks-20252026-hb2513": ["KS", "HB 2513", "2026-01-22", "Became law", "2026-04-09", "2026-04-10", "Motion to override line item veto prevailed; Line item veto 88(k), 88(m) overridden; Yea 87, Nay 36, Absent 2",
                           "https://www.kslegislature.gov/b2025_26/bills/HB2513/", "2026-12-16"],
    "il-104th-hb2371": ["IL", "HB 2371", "2025-01-31", "Became law", "2026-08-07", "2026-08-07", "Public Act . . . . . . . . . 104-0758",
                        "https://ilga.gov/Legislation/BillStatus?DocNum=2371&GAID=18&DocTypeID=HB&LegId=160084&SessionID=114", "2026-12-16",
                        "104th Regular Session"],
}


def row(bill_id: str, **change: str) -> dict:
    return dict.fromkeys(FIELDS, "") | dict(zip(FIELDS, [bill_id, *ROWS[bill_id]])) | change


def page(bill_id: str) -> str:
    return check.words((PAGES / f"{bill_id}.txt").read_text(encoding="utf-8"))


def judge(bill_id: str, text: str | None = None, **change: str) -> tuple[str, str]:
    return check.judge(row(bill_id, **change), text or page(bill_id), dt.date.fromisoformat(TODAY), False)


class Reading(unittest.TestCase):
    def test_agrees(self) -> None:
        self.assertEqual(judge("fl-2025-hb1527")[0], "agrees")
        self.assertEqual(judge("wv-2025-hb2831")[0], "agrees")  # words before the date, two-figure years

    def test_a_planted_wrong_stage_differs(self) -> None:
        verdict, said = judge("fl-2025-hb1527", stage="Reported by committee")
        self.assertEqual(verdict, "differs")
        self.assertIn('says the bill ended ("Died")', said)
        self.assertIn('the table\'s stage is "Reported by committee"', said)

    def test_a_planted_wrong_date_differs(self) -> None:
        verdict, said = judge("fl-2025-hb1527", latest_action_date="2025-05-03")
        self.assertEqual(verdict, "differs")
        self.assertIn("the page's newest action (2025-06-16)", said)
        verdict, said = judge("fl-2025-hb1527", latest_action_date="2025-07-01")
        self.assertIn("the table's latest action is later: 2025-07-01", said)
        verdict, said = judge("fl-2025-hb1527", introduced_date="2025-03-01")
        self.assertIn("introduced date 2025-03-01 is not among the page's action dates", said)

    def test_a_newer_action_a_few_days_old_is_normal_lag(self) -> None:
        self.assertEqual(judge("fl-2025-hb1527", latest_action_date="2025-05-03", retrieved="2025-06-17")[0], "agrees")
        # The page's newest action ("Died", 6/16) is inside the lag, so it is not held against the stage:
        # the action the table should already hold (3/5, a referral) is judged instead.
        self.assertEqual(judge("fl-2025-hb1527", stage="Introduced", stage_date="2025-02-28", latest_action_date="2025-03-05",
                               retrieved="2025-06-18"), ("agrees", "newest action 2025-03-05 as in the table"))
        self.assertEqual(judge("fl-2025-hb1527", stage="Introduced", stage_date="2025-02-28", latest_action_date="2025-03-05")[0], "differs")

    def test_a_planted_became_law_or_vetoed_with_no_such_action_differs(self) -> None:
        for bill_id, stage in (("fl-2025-hb1527", "Became law"), ("wv-2025-hb2831", "Became law"), ("wv-2025-hb2831", "Vetoed")):
            verdict, said = judge(bill_id, stage=stage)
            self.assertEqual(verdict, "differs", bill_id)
            self.assertIn(f'the table\'s stage is "{stage}" but no action on the page says so', said)

    def test_kansas_status_only(self) -> None:
        self.assertEqual(judge("ks-20252026-hb2434"), ("agrees", 'the page\'s status "Died" fits the stage (dates not checked)'))
        self.assertEqual(judge("ks-20252026-hb2513")[0], "agrees")  # "Veto overridden by House": became law
        self.assertEqual(judge("ks-20252026-hb2434", stage="Reported by committee")[0], "differs")
        verdict, said = judge("ks-20252026-hb2513", stage="Vetoed")
        self.assertEqual(verdict, "differs")
        self.assertIn('status reads "Veto overridden by House"', said)
        live = page("ks-20252026-hb2434").replace("cancel Died", "schedule In Committee")
        self.assertEqual(judge("ks-20252026-hb2434", live)[0], "could not tell")  # never seen live: no claim
        self.assertEqual(judge("ks-20252026-hb2434", live, stage="Introduced")[0], "agrees")

    def test_minnesota_indefinitely_postponed_but_shown_reported_by_committee(self) -> None:
        verdict, said = judge("mn-20252026-hf4466")
        self.assertEqual(verdict, "differs")
        self.assertIn("HF indefinitely postponed", said)
        self.assertEqual(judge("mn-20252026-hf4466", stage="Did not pass", stage_date="2026-05-05")[0], "agrees")

    def test_illinois_is_read_from_its_public_file_repository(self) -> None:
        law = row("il-104th-hb2371")
        folder = "https://ftp.ilga.gov/Legislation/104/BillStatus/HTML/"
        self.assertEqual(check.address(law), folder + "10400HB2371.html")
        self.assertEqual(check.address(law | {"bill": "SB 66"}), folder + "10400SB0066.html")
        self.assertEqual(check.host(law), "ftp.ilga.gov")
        self.assertEqual(check.address(law | {"session": "104th Special Session"}), law["bill_url"])  # its file names are not known
        other = row("fl-2025-hb1527")
        self.assertEqual(check.address(other), other["bill_url"])
        self.assertEqual(judge("il-104th-hb2371")[0], "agrees")
        verdict, why = judge("il-104th-hb2371", stage="Introduced", stage_date="2025-01-31")
        self.assertEqual(verdict, "differs")
        self.assertIn("became law", why)
        self.assertEqual(judge("il-104th-hb2371", introduced_date="2025-01-30")[0], "differs")

    def test_a_site_that_asks_for_ten_seconds_gets_them_before_the_first_page_too(self) -> None:
        asked, clock = [], [100.0]

        def get(url: str, saved: Path, **_: object) -> tuple[int, str]:
            asked.append((url, clock[0]))
            saved.write_text("User-agent: *\nDisallow: /admin\n\nUser-agent: *\nCrawl-delay: 10\n" if url.endswith("robots.txt") else "a page", encoding="utf-8")
            return 200, ""

        def sleep(seconds: float) -> None:
            clock[0] += seconds

        with tempfile.TemporaryDirectory() as scratch, mock.patch.object(check.web, "get", get), \
                mock.patch.object(check.time, "sleep", sleep), mock.patch.object(check.time, "monotonic", lambda: clock[0]):
            site = check.Site(Path(scratch))
            for bill in ("HB 2371", "SB 66"):
                self.assertEqual(site.fetch(row("il-104th-hb2371", bill=bill)), ("a page", ""))
        self.assertEqual([url.rsplit("/", 1)[1] for url, _ in asked], ["robots.txt", "10400HB2371.html", "10400SB0066.html"])
        self.assertEqual([when for _, when in asked], [100.0, 110.0, 120.0])

    def test_the_report_tells_a_refusal_from_no_answer(self) -> None:
        for answer, words in (((403, "answered 403"), "refused this reader (403)"), ((0, "timed out"), "did not answer (timed out)")):
            with tempfile.TemporaryDirectory() as scratch, mock.patch.object(check.web, "get", return_value=answer) as get:
                site = check.Site(Path(scratch))
                for _ in range(2):
                    self.assertEqual(site.fetch(row("il-104th-hb2371")), (None, "ftp.ilga.gov " + words))
                self.assertEqual(get.call_count, 1)  # the site's other bills are not asked for

    def test_a_page_for_another_bill_cannot_be_told(self) -> None:
        self.assertEqual(judge("fl-2025-hb1527", page("mn-20252026-hf4466")), ("could not tell", "the page does not show HB 1527"))
        self.assertEqual(judge("fl-2025-hb1527", "House Bill 1527 and nothing else")[0], "could not tell")

    def test_robots_rules_with_wildcards_are_applied(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            robots = Path(scratch) / "robots.txt"
            robots.write_text("User-agent: gsa-crawler\nDisallow: /*.pdf$\n\nUser-agent: *\nDisallow: /*.axd$\nDisallow: /*?\n", encoding="utf-8")
            rules, wait = check.for_every_robot(robots)
        import re
        self.assertTrue(any(re.match(w, "/BillContent.aspx?bill=HB781") for w in rules))
        self.assertFalse(any(re.match(w, "/BillContent.aspx") or re.match(w, "/a.pdf") for w in rules))
        self.assertEqual(wait, 0)

    def test_every_bill_read_comes_round_within_the_stated_days(self) -> None:
        # Made-up rows, as many to a site as the table held in December 2026: the daily refresh runs these
        # tests, and a table that grows must not stop it.
        many = {"www.revisor.mn.gov": 17, "ftp.ilga.gov": 16, "malegislature.gov": 15, "flsenate.gov": 9}
        rows = [{"bill_id": f"{name}-{n}", "bill_url": f"https://{name}/{n}"} for name in check.HOSTS for n in range(many.get(name, 4))]
        every = {r["bill_id"] for r in rows}
        self.assertGreater(len(every), check.DAILY)
        for first in range(60):
            seen = set()
            for k in range(check.ROUND):
                day = check.sample(rows, dt.date(2026, 12, 1) + dt.timedelta(days=first + k))
                hosts = [check.host(r) for r in day]
                self.assertLessEqual(len(day), check.DAILY)
                self.assertLessEqual(max(hosts.count(h) for h in hosts), check.PER_HOST)
                seen |= {r["bill_id"] for r in day}
            self.assertEqual(seen, every, f"from day {first}")


class Scratch(unittest.TestCase):
    """A scratch folder, a small table in it, and the script run on the saved pages as the workflow runs it."""

    def setUp(self) -> None:
        self.scratch = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.scratch)

    def table(self, *rows: dict) -> Path:
        path = self.scratch / "bills.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, FIELDS, extrasaction="ignore", restval="")
            w.writeheader()
            w.writerows(rows)
        return path

    def run_check(self, table: Path, *more: str, pages: Path = PAGES) -> tuple[int, str]:
        report = self.scratch / "report.md"
        done = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "official_check.py"), "--table", str(table), "--offline",
                               "--pages", str(pages), "--today", TODAY, "--report", str(report), *more], capture_output=True, text=True)
        self.assertEqual(done.stderr, "")  # a crash is never taken for a difference
        self.assertIn(done.returncode, (0, 1, 2))
        self.assertEqual(done.stdout, report.read_text(encoding="utf-8"))
        return done.returncode, done.stdout


class Run(Scratch):
    def test_agreement_exits_0_and_a_difference_exits_1(self) -> None:
        code, said = self.run_check(self.table(row("fl-2025-hb1527"), row("wv-2025-hb2831")))
        self.assertEqual(code, 0, said)
        self.assertIn("Counts: 2 agree, 0 differ, 0 could not tell", said)
        code, said = self.run_check(self.table(row("fl-2025-hb1527"), row("wv-2025-hb2831"), row("mn-20252026-hf4466")))
        self.assertEqual(code, 1)
        self.assertRegex(said, r"(?m)^- mn-20252026-hf4466: the page's newest action \(2026-05-05\)")

    def test_bills_carried_from_the_alert_are_checked_and_stay_open_until_confirmed(self) -> None:
        alert = self.scratch / "alert.md"
        alert.write_text("Differences:\n\n- mn-20252026-hf4466: ...\n- xx-1-hb1: not in the table\n* wv-2025-hb2831: could not tell\n", encoding="utf-8")
        table = self.table(row("fl-2025-hb1527"), row("wv-2025-hb2831"), row("mn-20252026-hf4466", stage="Did not pass", stage_date="2026-05-05"))
        self.assertEqual(self.run_check(table, "--also", str(alert))[0], 0)  # the table was put right
        empty = self.scratch / "empty"
        empty.mkdir()
        shutil.copy(PAGES / "fl-2025-hb1527.txt", empty)
        shutil.copy(PAGES / "wv-2025-hb2831.txt", empty)
        code, said = self.run_check(table, "--also", str(alert), pages=empty)  # its page could not be read this time
        self.assertEqual(code, 1)
        self.assertRegex(said, r"(?m)^- mn-20252026-hf4466: not yet confirmed")
        self.assertNotIn("xx-1-hb1", said)
        self.assertNotRegex(said, r"(?m)^- (fl|wv)-")

    def test_too_few_readable_exits_2(self) -> None:
        empty = self.scratch / "empty"
        empty.mkdir()
        shutil.copy(PAGES / "fl-2025-hb1527.txt", empty)
        code, said = self.run_check(self.table(row("fl-2025-hb1527"), row("wv-2025-hb2831"), row("mn-20252026-hf4466")), pages=empty)
        self.assertEqual(code, 2)
        self.assertIn("could not be done", said)
        self.assertIn("2 could not tell", said)


# A stand-in for gh: the commands the workflow and tools/alert.sh use, on issues kept in $ISSUES.
FAKE_GH = '''
import json, os, subprocess, sys
path, args = os.environ["ISSUES"], sys.argv[1:]
state = json.load(open(path))
def value(flag):
    return args[args.index(flag) + 1]
def text():
    return open(value("--body-file")).read() if "--body-file" in args else value("--body")
def jq(data):
    print(subprocess.run(["jq", "-r", value("--jq")], input=json.dumps(data), capture_output=True, text=True, check=True).stdout, end="")
def issue(number):
    return next(i for i in state["issues"] if i["number"] == int(number))
if args[:2] == ["issue", "list"]:
    jq([{"number": i["number"], "title": i["title"], "author": {"login": i["author"]}} for i in state["issues"] if i["state"] == "open"])
elif args[:2] == ["issue", "view"]:
    i = issue(args[2])
    jq({"author": {"login": i["author"]}, "body": i["body"], "comments": [{"author": {"login": a}, "body": b} for a, b in i["comments"]]})
elif args[:2] == ["issue", "create"]:
    state["issues"].append({"number": len(state["issues"]) + 1, "title": value("--title"), "author": "app/github-actions", "state": "open", "body": text(), "comments": []})
elif args[:2] == ["issue", "comment"]:
    issue(args[2])["comments"].append(["github-actions", text()])
elif args[:2] == ["issue", "close"]:
    issue(args[2])["state"] = "closed"
else:
    sys.exit("fake gh: not known: " + " ".join(args))
json.dump(state, open(path, "w"))
'''


def step(name: str) -> str:
    """The shell lines of one step of official-check.yml."""
    block = (ROOT / ".github" / "workflows" / "official-check.yml").read_text(encoding="utf-8").split(f"- name: {name}\n", 1)[1]
    lines = block.split("run: |\n", 1)[1].splitlines()
    return textwrap.dedent("\n".join(lines[:next((k for k, s in enumerate(lines) if s.strip() and not s.startswith(" " * 10)), len(lines))]))


def step_env(name: str) -> dict:
    """The folded (>-) values a step of official-check.yml sets in its env, such as its jq programs."""
    block = (ROOT / ".github" / "workflows" / "official-check.yml").read_text(encoding="utf-8").split(f"- name: {name}\n", 1)[1].split("run: |", 1)[0]
    env: dict[str, list[str]] = {}
    key = None
    for line in block.splitlines():
        if line.startswith(" " * 12) and key:
            env[key].append(line.strip())
        else:
            key = line.split(":")[0].strip() if line.endswith(": >-") else None
            if key:
                env[key] = []
    return {k: " ".join(v) for k, v in env.items()}


class Workflow(Scratch):
    """Three days end to end: a difference opens the alert, the same one the next day adds to it, agreement closes it."""

    def setUp(self) -> None:
        super().setUp()
        (self.scratch / "bin").mkdir()
        (self.scratch / "bin" / "gh.py").write_text(FAKE_GH, encoding="utf-8")
        (self.scratch / "bin" / "gh").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{self.scratch / "bin" / "gh.py"}" "$@"\n', encoding="utf-8")
        (self.scratch / "bin" / "gh").chmod(0o755)
        (self.scratch / "tools").mkdir()
        shutil.copy(ROOT / "tools" / "alert.sh", self.scratch / "tools")
        self.issues = self.scratch / "issues.json"
        self.issues.write_text(json.dumps({"issues": []}), encoding="utf-8")
        self.env = {**os.environ, "PATH": f"{self.scratch / 'bin'}:{os.environ['PATH']}", "ISSUES": str(self.issues), "GH_TOKEN": "none",
                    "GH_REPO": "example/repo", "RUNNER_TEMP": str(self.scratch), "TITLE": "Official records differ from the table",
                    "RUN_URL": "https://github.com/example/repo/actions/runs/1"}

    def day(self, table: Path, crash: bool = False) -> int:
        shutil.rmtree(self.scratch / "raw", ignore_errors=True)
        name = "Read the open alert's list"
        subprocess.run(["bash", "-eo", "pipefail", "-c", step(name)], cwd=self.scratch, env=self.env | step_env(name), check=True, capture_output=True)
        code = -1
        if not crash:
            code, _ = self.run_check(table, "--also", str(self.scratch / "raw" / "alert.md"))
            shutil.copy(self.scratch / "report.md", self.scratch / "raw" / "official-check.md")
        env = self.env | {"CODE": "" if crash else str(code), "CHECK": "failure" if crash or code else "success"}
        subprocess.run(["bash", "-eo", "pipefail", "-c", step("Open, add to, or close the alert")], cwd=self.scratch, env=env, check=True, capture_output=True)
        return code

    def issue(self) -> dict:
        issues = json.loads(self.issues.read_text(encoding="utf-8"))["issues"]
        self.assertEqual(len(issues), 1)
        return issues[0]

    def test_difference_opens_the_same_next_day_adds_agreement_closes(self) -> None:
        wrong = self.table(row("fl-2025-hb1527"), row("mn-20252026-hf4466"))
        self.assertEqual(self.day(wrong), 1)
        self.assertRegex(self.issue()["body"], r"(?m)^- mn-20252026-hf4466: ")
        # Someone else's comment is never read as the list.
        state = json.loads(self.issues.read_text(encoding="utf-8"))
        state["issues"][0]["comments"].append(["someone", "- fl-2025-hb1527: planted\n"])
        self.issues.write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual(self.day(wrong), 1)
        self.assertEqual(self.issue()["state"], "open")
        self.assertEqual(len(self.issue()["comments"]), 2)
        self.assertEqual((self.scratch / "raw" / "alert.md").read_text(encoding="utf-8").count("\n- "), 1)
        self.day(wrong, crash=True)
        self.assertIn("did not run to the end", self.issue()["comments"][-1][1])
        # The table put right: the list is still read from the last post that held one, past the "did not run" comment.
        right = self.table(row("fl-2025-hb1527"), row("mn-20252026-hf4466", stage="Did not pass", stage_date="2026-05-05"))
        self.assertEqual(self.day(right), 0)
        self.assertRegex((self.scratch / "raw" / "alert.md").read_text(encoding="utf-8"), r"(?m)^- mn-20252026-hf4466: ")
        self.assertEqual(self.issue()["state"], "closed")
        self.assertIn("agrees with its state's page", self.issue()["comments"][-1][1])


if __name__ == "__main__":
    unittest.main()
