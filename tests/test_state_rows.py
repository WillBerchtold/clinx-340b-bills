"""Tests for how state bills become rows: carried-over bills, vetoes overridden, things that are not
bills, how far a bill that died had got, and bills asked for by number.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build import apply_outcomes, check_outcomes_code  # noqa: E402
from fetch_state_texts import governor_day, local_day, state_bills  # noqa: E402
from state import carried_over, introduced_on, plain_spaces, stage_of  # noqa: E402


def rows_of(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def step(day: str, kinds: list[str], chamber: str, words: str = "") -> dict:
    return {"date": day, "classification": kinds, "organization": {"classification": chamber, "name": {"lower": "House", "upper": "Senate"}.get(chamber, "Legislature")}, "description": words}


class LocalDays(unittest.TestCase):
    """A step given as a moment in UTC is dated by the state's own clock; a step given as a day is kept."""

    def saved(self, place: str, actions: list[dict], first: str, latest: str) -> list[dict]:
        bill = {"jurisdiction": {"id": f"ocd-jurisdiction/country:us/state:{place}/government", "classification": "state"},
                "first_action_date": first, "latest_action_date": latest, "actions": actions}
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "phrase1-page001.json").write_text(json.dumps({"results": [bill]}), encoding="utf-8")
            return list(state_bills(Path(folder)))

    def test_wyoming_hb179_evening_steps_keep_their_day(self) -> None:
        # Wyoming HB 179 (2026): received for introduction 11 February at 17:49 Mountain time, which is
        # 00:49 UTC on 12 February; it failed introduction on 13 February at 17:30, 00:30 UTC on 14 February.
        actions = [
            {"date": "2026-02-14T00:30:39+00:00", "classification": [], "organization": {"classification": "lower", "name": "House"}, "description": "H Failed Introduction 31-29-2-0-0"},
            {"date": "2026-02-12T00:49:32+00:00", "classification": ["filing"], "organization": {"classification": "lower", "name": "House"}, "description": "H Received for Introduction"},
            {"date": "2026-02-11T20:16:14+00:00", "classification": ["reading-1"], "organization": {"classification": "executive", "name": "Governor"}, "description": "Bill Number Assigned"},
        ]
        [bill] = self.saved("wy", actions, "2026-02-11T20:16:14+00:00", "2026-02-14T00:30:39+00:00")
        bill["from_organization"] = {"classification": "lower"}
        self.assertEqual([a["date"] for a in bill["actions"]], ["2026-02-13", "2026-02-11", "2026-02-11"])
        self.assertEqual((bill["first_action_date"], bill["latest_action_date"]), ("2026-02-11", "2026-02-13"))
        self.assertEqual(introduced_on(bill), "2026-02-11")
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2026-02-13"))

    def test_a_governor_step_takes_the_day_its_words_give(self) -> None:
        # Vermont H 611 (2026): both steps are logged under 29 May, and their words give 2 and 8 June.
        actions = [
            {"date": "2026-05-29", "classification": ["executive-receipt"], "organization": {"classification": "lower", "name": "House"}, "description": "Delivered to Governor on June 2, 2026"},
            {"date": "2026-05-29", "classification": ["executive-signature"], "organization": {"classification": "executive", "name": "Governor"}, "description": "Signed by Governor on June 8, 2026"},
        ]
        [bill] = self.saved("vt", actions, "2026-01-08", "2026-05-29")
        self.assertEqual([a["date"] for a in bill["actions"]], ["2026-06-02", "2026-06-08"])
        self.assertEqual(bill["latest_action_date"], "2026-06-08")
        for words, logged, day in (
            ("Reported Signed by Governor on April 1, 2025 Session Law Chapter 246 Effective: 07/01/2025", "2025-04-02", "2025-04-01"),
            ("Enrolled and presented to Governor on Monday, March 30, 2026", "2026-04-09", "2026-03-30"),
            ("Approved by Governor except line item veto of Secs. 15(b) and (c); 181(a). on Wednesday, April 8, 2026", "2026-04-09", "2026-04-08"),
            ("Signed by Governor 04/02", "2025-04-04", "2025-04-02"),
        ):
            self.assertEqual(governor_day(words, logged), day, words)

    def test_a_day_that_is_not_the_governors_step_moves_nothing(self) -> None:
        for words in ("Cavanaugh, M. MO58 Bracket until May 1, 2025 filed", "Governor's Action Deadline 11:59 p.m., June 29, 2026", "Signed by Governor",
                      "Approved by Governor-Chapter 1 (effective 7/1/2026)", "Signed by Governor on Smarch 8, 2026", "Signed by Governor on June 8, 2024"):
            self.assertEqual(governor_day(words, "2026-06-22"), "2026-06-22", words)

    def test_a_state_that_gives_days_keeps_them(self) -> None:
        # Hawaii gives each step as a day, with no time.
        actions = [{"date": "2025-01-21", "classification": ["introduction", "reading-1"], "organization": {"classification": "lower", "name": "House"}, "description": "Introduced and Pass First Reading."}]
        [bill] = self.saved("hi", actions, "2025-01-17", "2025-01-21")
        self.assertEqual((bill["actions"][0]["date"], bill["first_action_date"]), ("2025-01-21", "2025-01-17"))
        self.assertEqual(local_day("2025-01-17", "hi"), "2025-01-17")

    def test_each_zone_turns_on_its_own_clock(self) -> None:
        self.assertEqual(local_day("2026-02-12T04:30:00+00:00", "ny"), "2026-02-11")
        self.assertEqual(local_day("2026-02-12T05:30:00+00:00", "ny"), "2026-02-12")
        self.assertEqual(local_day("2026-07-12T06:30:00+00:00", "or"), "2026-07-11")


class EndedByItsWords(unittest.TestCase):
    def test_died_in_committee_with_nothing_after(self) -> None:
        bill = {"actions": [step("2026-01-19", ["introduction"], "lower"), step("2026-02-03", [], "lower", "Died In Committee")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2026-02-03"))

    def test_a_death_the_record_moves_past_does_not_count(self) -> None:
        # New York: "DIED IN ASSEMBLY" at the end of the first year, then the bill is taken up again.
        bill = {"actions": [step("2025-01-08", ["introduction"], "upper"), step("2025-06-01", ["passage"], "upper"),
                            step("2026-01-07", [], "lower", "DIED IN ASSEMBLY"), step("2026-01-27", ["committee-passage"], "upper", "REPORTED AND COMMITTED TO RULES")]}
        self.assertEqual(stage_of(bill)[0], "Passed the Senate")

    def test_withdrawn_by_author_before_the_session_ends(self) -> None:
        bill = {"actions": [step("2025-01-15", ["introduction"], "upper"), step("2025-01-30", [], "upper", "Withdrawn by author."), step("2025-05-05", [], "upper", "Sine Die adjournment")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2025-01-30"))


class EndedByAFailureStep(unittest.TestCase):
    """A last step the record classifies as "failure" and nothing else ends the bill; other failure kinds do not."""

    def test_kansas_died_in_committee(self) -> None:
        bill = {"actions": [step("2026-04-10", ["failure"], "upper", "Died in Committee"), step("2025-02-06", ["referral-committee"], "upper"),
                            step("2025-02-05", ["introduction"], "upper", "Introduced")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2026-04-10"))

    def test_kansas_passed_one_chamber_then_died_in_the_other(self) -> None:
        bill = {"actions": [step("2026-01-20", ["introduction"], "lower"), step("2026-02-25", ["passage"], "lower", "Final Action - Passed"),
                            step("2026-02-27", ["referral-committee"], "upper"), step("2026-04-10", ["failure"], "upper", "Died in Senate Committee")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2026-04-10"))

    def test_florida_died_in_subcommittee(self) -> None:
        bill = {"actions": [step("2026-01-08", ["filing"], "lower", "Filed"), step("2026-01-15", ["referral-committee"], "lower"),
                            step("2026-03-13", ["failure"], "lower", "Died in Health Care Facilities & Systems Subcommittee")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2026-03-13"))

    def test_wisconsin_failed_to_pass_at_the_session_end(self) -> None:
        bill = {"actions": [step("2025-02-24", ["introduction"], "lower"), step("2025-02-24", ["reading-1", "referral-committee"], "lower"),
                            step("2026-03-23", ["failure"], "lower", "Failed to pass pursuant to Senate Joint Resolution 1")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2026-03-23"))

    def test_new_hampshire_bill_killed_after_a_committee_failure(self) -> None:
        bill = {"actions": [step("2025-01-23", ["introduction", "referral-committee"], "upper"),
                            step("2025-02-20", ["committee-failure"], "upper", "Committee Report: Inexpedient to Legislate"),
                            step("2025-03-06", ["failure"], "upper", "Inexpedient to Legislate, MA, VV === BILL KILLED ===")]}
        self.assertEqual(stage_of(bill)[:2], ("Did not pass", "2025-03-06"))

    def test_rhode_island_held_for_further_study_is_not_an_end(self) -> None:
        bill = {"actions": [step("2025-01-22", ["introduction", "referral-committee"], "lower"),
                            step("2025-03-06", ["committee-failure"], "legislature", "Committee recommended measure be held for further study")]}
        self.assertEqual(stage_of(bill)[0], "Introduced")

    def test_hawaii_a_failed_amendment_vote_is_not_an_end(self) -> None:
        bill = {"actions": [step("2025-01-23", ["introduction", "reading-1"], "upper"), step("2025-03-04", ["passage"], "upper"),
                            step("2025-04-04", ["passage"], "lower"), step("2025-04-08", ["amendment-failure"], "upper", "Senate disagrees with House amendments.")]}
        self.assertEqual(stage_of(bill)[0], "Passed the legislature")

    def test_washington_an_unfavorable_minority_report_is_not_an_end(self) -> None:
        bill = {"actions": [step("2026-01-12", ["introduction"], "lower"), step("2026-01-23", ["committee-passage-favorable"], "lower", "Majority; do pass."),
                            step("2026-02-09", ["committee-passage-unfavorable"], "lower", "Minority; do not pass.")]}
        self.assertEqual(stage_of(bill)[0], "Reported by committee")

    def test_utah_a_failed_motion_that_later_steps_follow_is_not_an_end(self) -> None:
        bill = {"actions": [step("2025-01-21", [], "upper", "Senate/ 1st reading (Introduced)"),
                            step("2025-02-28", ["failure"], "upper", "Senate Comm - Motion to Recommend Failed"),
                            step("2025-03-03", [], "upper", "Senate Comm - Returned to Rules")]}
        self.assertEqual(stage_of(bill)[0], "Introduced")


class IntroducedOn(unittest.TestCase):
    """The day a bill was filed or introduced, in the chamber it started in."""

    def test_montana_drafting_steps_are_not_filing(self) -> None:
        # Montana HB 740 (2025): its drafting office's steps start 8 December 2024; the House introduced it on 25 February 2025.
        bill = {"from_organization": {"classification": "lower"}, "first_action_date": "2024-12-08T02:27:29+00:00", "actions": [
            step("2024-12-08", [], "legislature", "(LC) Drafter Assigned"),
            step("2025-02-24", [], "legislature", "(LC) Draft Ready for Delivery"),
            step("2025-02-25", [], "lower", "(H) Introduced"),
            step("2025-02-25", ["referral-committee"], "lower", "(H) Referred to Committee"),
            step("2025-03-15", [], "upper", "(S) 1st Reading"),
            step("2025-05-05", ["executive-signature"], "lower", "(H) Signed by Governor"),
        ]}
        self.assertEqual(introduced_on(bill), "2025-02-25")

    def test_second_chamber_arrival_is_not_the_first_introduction(self) -> None:
        # Mississippi HB 856 (2025): "Transmitted To Senate" is marked as an introduction; the bill started in the House on 16 January.
        bill = {"from_organization": {"classification": "lower"}, "actions": [
            step("2025-01-16", ["referral-committee"], "lower", "Referred To Public Health and Human Services"),
            step("2025-02-06", ["passage"], "lower", "Passed As Amended"),
            step("2025-02-10", ["introduction"], "lower", "Transmitted To Senate"),
        ]}
        self.assertEqual(introduced_on(bill), "2025-01-16")
        self.assertEqual(stage_of({**bill, "actions": bill["actions"][:1]})[:2], ("Introduced", "2025-01-16"))

    def test_marked_introduction_in_the_first_chamber_wins(self) -> None:
        # Hawaii HB 712 (2025): "Pending introduction." on 17 January, "Introduced and Pass First Reading." on 21 January.
        bill = {"from_organization": {"classification": "lower"}, "actions": [
            step("2025-01-17", [], "lower", "Pending introduction."),
            step("2025-01-21", ["introduction", "reading-1"], "lower", "Introduced and Pass First Reading."),
            step("2025-03-06", ["introduction", "receipt"], "upper", "Received from House."),
        ]}
        self.assertEqual(introduced_on(bill), "2025-01-21")

    def test_a_bill_with_no_steps_keeps_its_first_action_date(self) -> None:
        self.assertEqual(introduced_on({"first_action_date": "2026-12-01T06:00:00+00:00", "actions": []}), "2026-12-01")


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

    def test_titles_and_versions_hold_no_non_breaking_space(self) -> None:
        self.assertEqual(plain_spaces("5634\u00a0 SUB A\u00a0as amended"), "5634 SUB A as amended")
        self.assertEqual(plain_spaces("Approved;  SJ 6"), "Approved;  SJ 6")
        for row in self.state:
            self.assertNotIn("\u00a0", row["title"] + row["text_version"], row["bill_id"])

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
        self.assertEqual(self.bills["co-2025a-sb25124"]["stage"], "Did not pass")
        row = next(r for r in rows_of(ROOT / "read" / "outcomes.csv") if r["bill_id"] == "co-2025a-sb25124")
        self.assertEqual(row["reached"], "Passed both chambers")
        self.assertNotIn("stage_reached", self.bills["co-2025a-sb25124"], "the tables keep their columns")

    def test_known_bills_listed(self) -> None:
        for row in rows_of(ROOT / "known-bills.csv"):
            match = [b for b in self.state if b["jurisdiction"] == row["jurisdiction"] and b["bill"] == row["bill"] and b["session"]]
            self.assertTrue(match, f"{row['jurisdiction']} {row['bill']} is in known-bills.csv but not listed")
        for name in ("or-2025r1-hb3409", "va-2026s1-hb30"):
            self.assertEqual(self.bills[name]["stage"], "Became law", name)


if __name__ == "__main__":
    unittest.main()
