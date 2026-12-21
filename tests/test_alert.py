"""Tests for the daily refresh's alert: the alert job's own script in refresh.yml, and tools/alert.sh,
run with a stand-in for the `gh` command that keeps its issues in a file.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOT = "app/github-actions"

# A stand-in for gh: just the four commands alert.sh uses, on issues kept in $ISSUES.
FAKE_GH = '''
import json, os, subprocess, sys
path = os.environ["ISSUES"]
state = json.load(open(path))
args = sys.argv[1:]
state["calls"].append(" ".join(args[:3]))
def value(flag):
    return args[args.index(flag) + 1]
def text():
    return open(value("--body-file")).read() if "--body-file" in args else value("--body")
if os.environ.get("GH_DOWN"):
    sys.exit("fake gh: GitHub did not answer")
if args[:2] == ["issue", "list"]:
    open_ones = [{"number": i["number"], "title": i["title"], "author": {"login": i["author"]}} for i in sorted(state["issues"], key=lambda i: -i["number"]) if i["state"] == "open"]
    print(subprocess.run(["jq", "-r", value("--jq")], input=json.dumps(open_ones), capture_output=True, text=True, check=True).stdout, end="")
elif args[:2] == ["issue", "create"]:
    number = max([i["number"] for i in state["issues"]], default=0) + 1
    state["issues"].append({"number": number, "title": value("--title"), "author": "%s", "state": "open", "comments": [text()]})
    print(f"https://github.com/example/repo/issues/{number}")
elif args[:2] == ["issue", "comment"]:
    next(i for i in state["issues"] if i["number"] == int(args[2]))["comments"].append(text())
elif args[:2] == ["issue", "close"]:
    next(i for i in state["issues"] if i["number"] == int(args[2]))["state"] = "closed"
else:
    sys.exit("fake gh: not known: " + " ".join(args))
json.dump(state, open(path, "w"))
''' % BOT


def alert_job_script() -> str:
    """Return the shell lines of the alert job's last step, as written in refresh.yml."""
    workflow = (ROOT / ".github" / "workflows" / "refresh.yml").read_text(encoding="utf-8")
    block = workflow.split("name: Open, add to, or close the alert", 1)[1].split("run: |\n", 1)[1]
    return textwrap.dedent(block)


class Alert(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory()
        bin_dir = Path(self.scratch.name) / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh.py").write_text(FAKE_GH, encoding="utf-8")
        (bin_dir / "gh").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{bin_dir / "gh.py"}" "$@"\n', encoding="utf-8")
        (bin_dir / "gh").chmod(0o755)
        self.issues = Path(self.scratch.name) / "issues.json"
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "ISSUES": str(self.issues), "GH_TOKEN": "none", "GH_REPO": "example/repo",
                    "RUNNER_TEMP": self.scratch.name, "RUN_URL": "https://github.com/example/repo/actions/runs/1"}

    def tearDown(self) -> None:
        self.scratch.cleanup()

    def start(self, issues: list[dict]) -> None:
        self.issues.write_text(json.dumps({"issues": issues, "calls": []}), encoding="utf-8")

    def run_job(self, key: str, refresh: str, record: str) -> str:
        done = subprocess.run(["sh", "-eu", "-c", alert_job_script()], cwd=ROOT, env=self.env | {"KEY": key, "REFRESH": refresh, "RECORD": record}, capture_output=True, text=True, check=True)
        return done.stdout

    def state(self) -> dict:
        return json.loads(self.issues.read_text(encoding="utf-8"))

    def test_fail_fail_pass_opens_one_alert_adds_to_it_and_closes_it(self) -> None:
        self.start([])
        self.run_job("success", "failure", "skipped")
        self.run_job("success", "cancelled", "skipped")  # a run that ran out of time
        self.assertEqual([(i["number"], i["title"], i["state"], len(i["comments"])) for i in self.state()["issues"]], [(1, "Daily refresh failed", "open", 2)])
        self.assertIn("refresh: cancelled", self.state()["issues"][0]["comments"][1])
        self.run_job("success", "success", "skipped")
        issue = self.state()["issues"][0]
        self.assertEqual((issue["state"], len(issue["comments"])), ("closed", 3))
        self.assertIn("passed", issue["comments"][2])
        self.assertEqual(self.state()["calls"], ["issue list --state", "issue create --title", "issue list --state", "issue comment 1", "issue list --state", "issue comment 1", "issue close 1"])

    def test_the_first_pass_closes_the_old_dated_issues_and_leaves_a_persons_own(self) -> None:
        old = [{"number": n, "title": f"Daily refresh failed on {day}", "author": BOT, "state": "open", "comments": []} for n, day in ((1, "2026-11-15"), (2, "2026-11-19"), (3, "2026-11-21"), (10, "2026-12-06"))]
        persons = {"number": 11, "title": "Daily refresh failed to list a bill", "author": "someone", "state": "open", "comments": []}
        self.start(old + [persons])
        self.run_job("success", "success", "success")
        after = {i["number"]: i["state"] for i in self.state()["issues"]}
        self.assertEqual(after, {1: "closed", 2: "closed", 3: "closed", 10: "closed", 11: "open"})

    def test_a_failure_adds_to_the_newest_old_issue_rather_than_opening_another(self) -> None:
        self.start([{"number": n, "title": f"Daily refresh failed on 2026-11-{n:02d}", "author": BOT, "state": "open", "comments": []} for n in (1, 2)])
        self.run_job("success", "success", "failure")
        self.assertEqual([len(i["comments"]) for i in self.state()["issues"]], [0, 1])

    def test_nothing_is_said_when_the_run_did_not_get_far_enough(self) -> None:
        self.start([{"number": 1, "title": "Daily refresh failed", "author": BOT, "state": "open", "comments": []}])
        self.run_job("success", "skipped", "skipped")
        self.assertEqual(self.state()["calls"], [])

    def test_close_with_nothing_open_says_so(self) -> None:
        self.start([])
        said = subprocess.run(["sh", "tools/alert.sh", "close", "Daily refresh failed", "passed"], cwd=ROOT, env=self.env, capture_output=True, text=True, check=True).stdout
        self.assertIn("nothing to close", said)

    def test_when_github_does_not_answer_nothing_is_opened_and_the_step_fails(self) -> None:
        self.start([{"number": 7, "title": "Daily refresh failed", "author": BOT, "state": "open", "comments": []}])
        self.env["GH_DOWN"] = "1"
        for refresh in ("failure", "success"):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_job("success", refresh, "success")
        self.assertEqual([(i["number"], i["state"]) for i in self.state()["issues"]], [(7, "open")])


if __name__ == "__main__":
    unittest.main()
