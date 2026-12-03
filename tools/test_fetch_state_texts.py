"""Tests for how a fetched bill page is cut down to the bill's own words.

Run from the repository's top folder: python3 -m unittest discover -s tools -p "test_*.py"
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fetch_state_texts import bill_text  # noqa: E402

MN = "https://www.revisor.mn.gov/bills/94/2025/0/SF/2959/versions/0/"
MN_PAGE = (
    "SF 2959 Introduction - 94th Legislature (2025 - 2026) Skip to main content Skip to footer Minnesota Legislature "
    "Advanced Search Menu House Committees Jump to page/line # Line numbers 1.1 1.2 1.3 "
    "A bill for an act relating to drug manufacturers; extending a prohibition on manufacturers interfering with "
    "access to 340B drugs. Section 1. new text begin REPEALER. new text end new text begin Minnesota Statutes 2024, "
    "section 62J.96, subdivision 3, new text end deleted text begin is kept. deleted text end new text begin is repealed. "
    "new text end About the Legislature Historical Information Employment/Internships Contact a legislative librarian"
)
MN_BILL = (
    "A bill for an act relating to drug manufacturers; extending a prohibition on manufacturers interfering with "
    "access to 340B drugs. Section 1. REPEALER. Minnesota Statutes 2024, section 62J.96, subdivision 3, is kept. "
    "is repealed."
)


class BillText(unittest.TestCase):
    def test_minnesota_page_keeps_only_the_bill(self) -> None:
        self.assertEqual(bill_text(MN, MN_PAGE), MN_BILL)

    def test_reading_the_bill_again_changes_nothing(self) -> None:
        self.assertEqual(bill_text(MN, MN_BILL), MN_BILL)

    def test_minnesota_page_without_the_start_phrase_still_loses_its_footer(self) -> None:
        page = "A resolution memorializing Congress on 340B drugs. About the Legislature Historical Information Contact"
        self.assertEqual(bill_text(MN, page), "A resolution memorializing Congress on 340B drugs.")

    def test_new_york_page_starts_at_the_bill(self) -> None:
        url = "https://assembly.state.ny.us/leg/?bn=S1913"
        page = "Menu Summary Text: STATE OF NEW YORK 1913 2025-2026 Regular Sessions IN SENATE"
        self.assertEqual(bill_text(url, page), "STATE OF NEW YORK 1913 2025-2026 Regular Sessions IN SENATE")

    def test_other_states_are_left_as_read(self) -> None:
        words = "A bill for an act on 340B drugs. new text begin About the Legislature Historical Information here"
        self.assertEqual(bill_text("https://legislature.example.gov/bill/1", words), words)


if __name__ == "__main__":
    unittest.main()
