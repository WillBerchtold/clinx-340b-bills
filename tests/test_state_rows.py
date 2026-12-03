"""Tests for how state bills become rows: carried-over bills, vetoes overridden, things that are not
bills, how far a bill that died had got, and bills asked for by number.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build import apply_outcomes, check_outcomes_code  # noqa: E402
from state import carried_over, stage_of  # noqa: E402


def rows_of(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def step(day: str, kinds: list[str], chamber: str, words: str = "") -> dict:
    return {"date": day, "classification": kinds, "organization": {"classification": chamber, "name": {"lower": "House", "upper": "Senate"}.get(chamber, "Legislature")}, "description": words}


class VetoOverridden(unittest.TestCase):
    def test_both_chambers_override_makes_law(self) -> None:
        bill = {"actions": [
            step("2025-02-03", ["introduction"], "lower"),
            step("2025-03-10", ["passage"], "lower"),
            step("2025-04-20", ["passage"], "upper"),
            step("2025-05-12", ["executive-receipt"], "lower"),
            step("2025-05-19", ["executive-veto"], "lower"),
            step("2025-05-29", ["veto-override-passage"], "lower"),
            step("2025-05-30", ["veto-override-passage"], "upper"),
        ]}
        self.assertEqual(stage_of(bill)[:2], ("Became law", "2025-05-30"))

    def test_one_chamber_override_is_not_law(self) -> None:
        bill = {"actions": [
            step("2025-02-03", ["introduction"], "lower"),
            step("2025-05-12", ["executive-receipt"], "lower"),
            step("2025-05-19", ["executive-veto"], "lower"),
            step("2025-05-29", ["veto-override-passage"], "lower"),
        ]}
        self.assertNotEqual(stage_of(bill)[0], "Became law")

    def test_one_house_legislature_override_makes_law(self) -> None:
        bill = {"actions": [step("2025-02-03", ["introduction"], "legislature"), step("2025-05-19", ["executive-veto"], "legislature"), step("2025-05-29", ["veto-override-passage"], "legislature")]}
        self.assertEqual(stage_of(bill)[:2], ("Became law", "2025-05-29"))


class CarriedOver(unittest.TestCase):
    def row(self, name: str, bill: str = "SB 1", title: str = "RELATING TO PHARMACISTS.") -> dict[str, str]:
        return {"bill_id": name, "jurisdiction": "HI", "bill": bill, "title": title}

    def test_fuller_record_kept(self) -> None:
        rows = [self.row("hi-2025-sb1"), self.row("hi-2026-sb1")]
        steps = {"hi-2025-sb1": ["2025-01-21", "2025-02-01"], "hi-2026-sb1": ["2025-01-21", "2025-02-01", "2025-12-08"]}
        kept, left = carried_over(rows, steps)
        self.assertEqual([r["bill_id"] for r in kept], ["hi-2026-sb1"])
        self.assertEqual(left, {"hi-2025-sb1": "hi-2026-sb1"})

    def test_tie_keeps_session_it_was_filed_in(self) -> None:
        rows = [self.row("ok-2025-hb2"), self.row("ok-2026-hb2")]
        steps = {"ok-2025-hb2": ["2025-02-03", "2025-05-29"], "ok-2026-hb2": ["2025-02-03", "2025-05-29"]}
        kept, left = carried_over(rows, steps)
        self.assertEqual([r["bill_id"] for r in kept], ["ok-2025-hb2"])

    def test_same_number_new_bill_is_not_merged(self) -> None:
        # A different bill that reuses a number in the next session starts on a later day.
        rows = [self.row("hi-2025-sb1"), self.row("hi-2026-sb1")]
        steps = {"hi-2025-sb1": ["2025-01-21"], "hi-2026-sb1": ["2026-01-21"]}
        kept, left = carried_over(rows, steps)
        self.assertEqual(len(kept), 2)
        self.assertEqual(left, {})

    def test_other_title_is_not_merged(self) -> None:
        rows = [self.row("hi-2025-sb1"), self.row("hi-2026-sb1", title="RELATING TO TAXES.")]
        steps = {"hi-2025-sb1": ["2025-01-21"], "hi-2026-sb1": ["2025-01-21"]}
        self.assertEqual(len(carried_over(rows, steps)[0]), 2)


class Outcomes(unittest.TestCase):
    def test_build_self_check(self) -> None:
        check_outcomes_code()

    def test_reached_must_be_a_stage_before_the_end(self) -> None:
        bills = [{"bill_id": "x-1", "stage": "Passed the legislature", "stage_date": "2025-05-06", "law": ""}]
        row = {"bill_id": "x-1", "outcome": "Did not pass", "day": "2025-05-07", "official_words": "Status: Lost", "reached": "Did not pass", "reached_words": "x", "source_url": "https://example.org/x", "read_on": "2026-12-03"}
        self.assertTrue(apply_outcomes(bills, [row]))


class TheTables(unittest.TestCase):
    """What the committed tables must hold after the fixes."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.state = rows_of(ROOT / "state-bills.csv")
        cls.bills = {b["bill_id"]: b for b in json.loads((ROOT / "data" / "340b-bills.json").read_text(encoding="utf-8"))["bills"]}

    def test_each_bill_listed_once(self) -> None:
        seen: dict[tuple[str, str, str], str] = {}
        for row in self.state:
            key = (row["jurisdiction"], row["bill"], row["title"])
            self.assertNotIn(key, seen, f"{row['bill_id']} and {seen.get(key)} are the same bill")
            seen[key] = row["bill_id"]

    def test_not_bills_left_out(self) -> None:
        listed = {r["bill_id"] for r in self.state}
        for row in rows_of(ROOT / "not-bills.csv"):
            self.assertNotIn(row["bill_id"], listed)
        for name in ("ny-20252026-k718", "ny-20252026-r1722", "il-104th-hr158", "la-2026-hr368", "ma-194th-s3103", "ma-194th-s3140", "nv-83-bdr52511", "mt-2027-lc472", "ma-194th-hd1139"):
            self.assertNotIn(name, self.bills)

    def test_oklahoma_hb2048_is_law(self) -> None:
        bill = self.bills["ok-2025-hb2048"]
        self.assertEqual((bill["stage"], bill["stage_date"]), ("Became law", "2025-05-29"))
        self.assertNotIn("ok-2026-hb2048", self.bills)

    def test_colorado_sb25_124_passed_both_chambers_before_it_died(self) -> None:
        bill = self.bills["co-2025a-sb25124"]
        self.assertEqual((bill["stage"], bill["stage_reached"]), ("Did not pass", "Passed both chambers"))

    def test_stage_reached_is_the_stage_unless_an_outcome_says_otherwise(self) -> None:
        ended = {r["bill_id"] for r in rows_of(ROOT / "read" / "outcomes.csv")}
        for name, bill in self.bills.items():
            if name not in ended:
                self.assertEqual(bill["stage_reached"], bill["stage"], name)

    def test_known_bills_listed(self) -> None:
        for row in rows_of(ROOT / "known-bills.csv"):
            match = [b for b in self.state if b["jurisdiction"] == row["jurisdiction"] and b["bill"] == row["bill"] and b["session"]]
            self.assertTrue(match, f"{row['jurisdiction']} {row['bill']} is in known-bills.csv but not listed")
        for name in ("in-2025-sb118", "or-2025r1-hb3409", "va-2026-sb278", "va-2026s1-hb30"):
            self.assertEqual(self.bills[name]["stage"], "Became law", name)


if __name__ == "__main__":
    unittest.main()
