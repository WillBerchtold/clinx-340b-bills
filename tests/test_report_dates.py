"""The hand-kept report days: each row stands on the last day the law's own words leave in time.

    python3 -I -m unittest discover -s tests
"""
import csv
import importlib.util
import re
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("events_tool", ROOT / "tools" / "events.py")
events = importlib.util.module_from_spec(spec)
spec.loader.exec_module(events)

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
DAY = re.compile(rf"(?P<before>(?<!or )[Bb]efore )?(?P<month>{'|'.join(MONTHS)}) (?P<day>\d{{1,2}})")


def read() -> list[dict[str, str]]:
    with events.REPORT_DATES.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class ReportDates(unittest.TestCase):
    def test_a_report_due_before_a_day_stands_on_the_day_before_it(self) -> None:
        checked = 0
        for row in read():
            found = DAY.search(row["official_words"])
            if not found or not found["before"]:
                continue
            due = date.fromisoformat(row["day"])
            named = date(due.year, MONTHS.index(found["month"]) + 1, int(found["day"]))
            self.assertEqual(due, named - timedelta(days=1), row["event_id"])
            self.assertIn(f"The law says before {found['month']} {found['day']}, so this is the last day", row["what"])
            checked += 1
        self.assertGreaterEqual(checked, 4)  # Idaho and Indiana, the filers' report and the state's

    def test_every_other_day_is_one_the_words_name(self) -> None:
        for row in read():
            named = list(DAY.finditer(row["official_words"]))
            if not named or named[0]["before"]:
                continue
            due = date.fromisoformat(row["day"])
            days = {(MONTHS.index(m["month"]) + 1, int(m["day"])) for m in named}
            self.assertIn((due.month, due.day), days, row["event_id"])


if __name__ == "__main__":
    unittest.main()
