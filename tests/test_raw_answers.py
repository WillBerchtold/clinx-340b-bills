"""Tests on real answers, as Open States and GovInfo sent them (tests/raw/, see its README).

Each bill goes through the same functions the refresh uses, and the stage, the day it was reached,
the day the bill was introduced and its latest step are checked against what the bill's own record
says, read by a person. A case where the tools read the record differently from that reading is
marked as an expected failure, with the reason, rather than changed to match.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "tests" / "raw"
sys.path.insert(0, str(ROOT / "tools"))
import federal  # noqa: E402
from fetch_state_texts import bill_id, state_bills  # noqa: E402
from state import carried_over, introduced_on, stage_of  # noqa: E402

# bill: (stage, stage day, introduced, latest step day, latest step words), read from each record.
STATE = {
    # Wyoming gives its steps as UTC moments; all three were taken in the afternoon or evening in Cheyenne.
    "wy-2026-hb179": ("Did not pass", "2026-02-13", "2026-02-11", "2026-02-13", "H Failed Introduction 31-29-2-0-0"),
    "ks-20252026-sb68": ("Did not pass", "2026-04-10", "2025-01-23", "2026-04-10", "Died in Committee"),
    "fl-2026-sb886": ("Did not pass", "2026-03-13", "2025-12-12", "2026-03-13", "Died in Health Policy"),
    "wi-2025-sb50": ("Did not pass", "2026-03-23", "2025-02-21", "2026-03-23", "Failed to pass pursuant to Senate Joint Resolution 1"),
    "nh-2025-sb253": ("Did not pass", "2025-03-06", "2025-01-09", "2025-03-06", "Inexpedient to Legislate, MA, VV === BILL KILLED ===; 03/06/2025;  SJ 6"),
    "ms-2025-sb2751": ("Did not pass", "2025-02-04", "2025-01-20", "2025-02-04", "Died In Committee"),
    # Withdrawn by its author on 30 January; the only later step is the session's end.
    "ar-2025-sb86": ("Did not pass", "2025-01-30", "2025-01-21", "2025-05-05", "Sine Die adjournment"),
    # Passed the Senate in 2025, died in the Assembly at the year's end, passed the Senate again on 24 February 2026.
    "ny-20252026-s371": ("Passed the Senate", "2026-02-24", "2025-01-08", "2026-02-24", "REFERRED TO HIGHER EDUCATION"),
    # Vetoed, then the veto overridden by the House and the Senate on 29 May.
    "ok-2025-hb2048": ("Became law", "2025-05-29", "2025-02-03", "2025-05-29", "Filed with Secretary of State"),
    "ri-2025-hb5634": ("Became law", "2025-06-27", "2025-02-26", "2025-06-27", "06/27/2025 Signed by Governor"),
    "mn-20252026-hf3756": ("Introduced", "2026-02-26", "2026-02-26", "2026-02-26", "Introduction and first reading, referred to Health Finance and Policy"),
    "ok-2025-sb1063": ("Introduced", "2025-02-03", "2025-02-03", "2025-02-04", "Second Reading referred to Health and Human Services"),
}


def read_state_bills() -> dict[str, dict]:
    """Put the saved bills on one finder page in a scratch folder and read them as the refresh does."""
    with tempfile.TemporaryDirectory() as scratch:
        bills = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((RAW / "openstates").glob("*.json"))]
        (Path(scratch) / "phrase1-page001.json").write_text(json.dumps({"results": bills}), encoding="utf-8")
        return {bill_id(bill): bill for bill in state_bills(Path(scratch))}


class StateAnswers(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bills = read_state_bills()

    def check(self, name: str, part: str) -> None:
        bill = self.bills[name]
        stage, stage_day, _ = stage_of(bill)
        got = {"stage": (stage, stage_day), "introduced": introduced_on(bill), "latest": ((bill.get("latest_action_date") or "")[:10], (bill.get("latest_action_description") or "").strip())}
        want = STATE[name]
        self.assertEqual(got[part], {"stage": want[:2], "introduced": want[2], "latest": want[3:]}[part], f"{name} {part}")

    def test_every_case(self) -> None:
        for name in STATE:
            for part in ("stage", "introduced", "latest"):
                if (name, part) in {("nh-2025-sb253", "introduced"), ("ny-20252026-s371", "stage")}:
                    continue  # the two cases below
                with self.subTest(bill=name, part=part):
                    self.check(name, part)

    @unittest.expectedFailure
    def test_new_hampshire_introduced_on_the_day_its_step_names(self) -> None:
        # The step is dated 23 January (the Senate Journal's day) and its words say "Introduced 01/09/2025".
        # The tools take the step's date. Today's answer is checked in test_the_two_known_gaps_read_as_described.
        self.assertEqual(introduced_on(self.bills["nh-2025-sb253"]), "2025-01-09")

    @unittest.expectedFailure
    def test_new_york_passed_the_senate_again_after_it_died_in_the_assembly(self) -> None:
        # The rule keeps the first passage (20 May 2025), which lapsed when the bill died in the Assembly.
        self.assertEqual(stage_of(self.bills["ny-20252026-s371"])[:2], ("Passed the Senate", "2026-02-24"))

    def test_the_two_known_gaps_read_as_described(self) -> None:
        # What the tools say today in the two cases above, so that each fails for the reason given and no other.
        self.assertEqual(introduced_on(self.bills["nh-2025-sb253"]), "2025-01-23")
        self.assertEqual(stage_of(self.bills["ny-20252026-s371"])[:2], ("Passed the Senate", "2025-05-20"))

    def test_minnesota_postponed_bill_is_read_with_its_postponement(self) -> None:
        # The rules do not take "indefinitely postponed" as an end; read/outcomes.csv says how such a bill ended.
        # This checks only what state.py reads from the record.
        bill = self.bills["mn-20252026-hf4466"]
        self.assertEqual(introduced_on(bill), "2026-03-18")
        self.assertEqual((bill["latest_action_date"][:10], bill["latest_action_description"]), ("2026-05-05", "HF indefinitely postponed"))
        self.assertIn("Bills not identical, SF substituted on General Register", [a["description"] for a in bill["actions"]])

    def test_oklahoma_carried_over_pair_is_listed_once(self) -> None:
        rows = [{"bill_id": name, "jurisdiction": "OK", "bill": self.bills[name]["identifier"], "title": self.bills[name]["title"]} for name in ("ok-2025-sb1063", "ok-2026-sb1063")]
        steps = {name: [a["date"][:10] for a in self.bills[name]["actions"]] for name in ("ok-2025-sb1063", "ok-2026-sb1063")}
        kept, left_out = carried_over(rows, steps)
        self.assertEqual([row["bill_id"] for row in kept], ["ok-2025-sb1063"])
        self.assertEqual(left_out, {"ok-2026-sb1063": "ok-2025-sb1063"})


class FederalAnswers(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = tempfile.TemporaryDirectory()
        govinfo = Path(cls.scratch.name) / "govinfo"
        govinfo.mkdir()
        for archive, pattern in (("BILLSTATUS-119-hr.zip", "BILLSTATUS-119hr*.xml"), ("BILLSTATUS-119-s.zip", "BILLSTATUS-119s*.xml"), ("BILLS-119-1-hr.zip", "BILLS-119hr*.xml")):
            with zipfile.ZipFile(govinfo / archive, "w") as files:
                for path in sorted((RAW / "govinfo").glob(pattern)):
                    files.write(path, path.name)
        out = Path(cls.scratch.name) / "federal-bills.csv"
        subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "federal.py"), str(govinfo), str(out)], check=True, capture_output=True)
        with out.open(encoding="utf-8", newline="") as handle:
            cls.rows = {row["bill_id"]: row for row in csv.DictReader(handle)}
        cls.statuses = federal.read_statuses(govinfo)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scratch.cleanup()

    def test_only_the_bills_that_name_the_program_are_listed(self) -> None:
        self.assertEqual(sorted(self.rows), ["us-119-hr2197", "us-119-hr44"])

    def test_hr44_named_in_title_summary_and_text(self) -> None:
        row = self.rows["us-119-hr44"]
        self.assertEqual((row["stage"], row["stage_date"], row["introduced_date"]), ("Introduced", "2025-01-03", "2025-01-03"))
        self.assertEqual((row["latest_action_date"], row["latest_action"]), ("2025-01-03", "Referred to the House Committee on Energy and Commerce."))
        self.assertEqual((row["names_program_in"], row["text_version"]), ("title;summary;text", "Introduced in House"))

    def test_hr2197_named_in_title_and_text(self) -> None:
        row = self.rows["us-119-hr2197"]
        self.assertEqual((row["stage"], row["stage_date"], row["introduced_date"], row["latest_action_date"]), ("Introduced", "2025-03-18", "2025-03-18", "2025-03-18"))
        self.assertEqual(row["names_program_in"], "title;text")

    def test_s4138_became_law(self) -> None:
        bill = self.statuses[(119, "S", 4138)]
        self.assertEqual(federal.stage_of(bill)[:2], ("Became law", "2026-03-20"))
        self.assertEqual(bill.findtext("introducedDate"), "2026-03-18")
        self.assertEqual((bill.findtext("latestAction/actionDate"), bill.findtext("latestAction/text")), ("2026-03-20", "Became Public Law No: 119-80."))

    def test_both_chambers_have_passed_the_same_words_from_the_last_agreement(self) -> None:
        def bill(*steps: tuple[str, str, str]) -> ET.Element:
            items = "".join(
                f"<item><actionCode>{code}</actionCode><actionDate>{day}</actionDate><text>{text}</text>"
                "<sourceSystem><name>Library of Congress</name></sourceSystem></item>"
                for day, code, text in steps
            )
            return ET.fromstring(f"<bill><actions>{items}</actions></bill>")

        votes = (("2025-12-09", "8000", "Passed/agreed to in House"), ("2026-12-10", "17000", "Passed Senate with amendments"))
        changed = ("2026-12-14", "19500", "House agreed to Senate amendments with amendments pursuant to H. Res. 1697")
        agreed = ("2026-12-20", "20500", "Senate agreed to the House amendments to Senate amendments 1 and 3 by Voice Vote.")
        self.assertEqual(federal.stage_of(bill(*votes))[:2], ("Passed both chambers", "2026-12-10"))
        self.assertEqual(federal.stage_of(bill(*votes, changed))[:2], ("Passed both chambers", "2026-12-10"))
        self.assertEqual(federal.stage_of(bill(*votes, changed, agreed))[:2], ("Passed both chambers", "2026-12-20"))


if __name__ == "__main__":
    unittest.main()
