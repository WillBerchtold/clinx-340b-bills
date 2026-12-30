"""Tests for the days sessions end: the days read on official pages replace the finder's, in the
bills table and on the calendar, and a session that is over without one is named for a check.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from events import session_rows  # noqa: E402
from session_ends import apply_ends, checked, read_ends, to_check  # noqa: E402

MA = {"jurisdiction": "MA", "session": "194th Legislature (2025-2026)", "ends": "2027-01-05", "basis": "Sits until then", "source_url": "https://malegislature.gov/x", "read_on": "2026-12-29"}


def bill(place: str, session: str, end: str) -> dict[str, str]:
    return {"jurisdiction": place, "session": session, "session_end": end}


class SessionEnds(unittest.TestCase):
    def test_the_official_day_replaces_the_finders(self) -> None:
        bills = [bill("MA", MA["session"], "2026-07-31"), bill("PA", "2025-2026 Regular Session", "2026-11-30")]
        apply_ends(bills, checked([MA]))
        self.assertEqual([b["session_end"] for b in bills], ["2027-01-05", "2026-11-30"])

    def test_a_bad_row_stops_the_build(self) -> None:
        for change in ({"ends": "5 January 2027"}, {"basis": ""}, {"source_url": "malegislature.gov"}):
            with self.assertRaises(SystemExit):
                checked([MA | change])
        with self.assertRaises(SystemExit):
            checked([MA, MA])

    def test_the_calendar_gives_the_official_day_and_page(self) -> None:
        session = {"identifier": "194th", "name": MA["session"], "start_date": "2025-01-01", "end_date": "2026-07-31"}
        starts, ends = session_rows("MA", "https://malegislature.gov", session, checked([MA]))
        self.assertEqual((starts["event_id"], starts["day"], starts["source"]), ("ma-starts-194th", "2025-01-01", "Open States' list of sessions"))
        self.assertEqual((ends["event_id"], ends["day"], ends["link"]), ("ma-ends-194th", "2027-01-05", MA["source_url"]))
        self.assertEqual(session_rows("MA", "", session, {})[1]["day"], "2026-07-31")

    def test_a_session_over_by_the_finders_word_alone_is_named(self) -> None:
        bills = [bill("MA", MA["session"], "2026-07-31"), bill("PA", "2025-2026 Regular Session", "2026-11-30"), bill("US", "119th Congress", "2026-01-03"), bill("OH", "136th", "2027-01-31")]
        self.assertEqual(to_check(bills, checked([MA]), "2026-12-29"), ["PA 2025-2026 Regular Session: Open States says it ended on 2026-11-30"])

    def test_the_file_names_sessions_of_the_table_and_the_table_carries_its_days(self) -> None:
        with (ROOT / "data" / "bills.csv").open(newline="", encoding="utf-8") as handle:
            days = {(b["jurisdiction"], b["session"]): b["session_end"] for b in csv.DictReader(handle)}
        for key, row in read_ends().items():
            self.assertEqual(days.get(key), row["ends"], key)


if __name__ == "__main__":
    unittest.main()
