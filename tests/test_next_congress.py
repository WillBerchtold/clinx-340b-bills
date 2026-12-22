"""Tests for the day one Congress ends and the next begins, on made-up files.

Every test sets the day itself, so none depends on the day it is run. GovInfo is played by a set of
made-up files: what is in the set is sent once, what is not there is answered 404.

Run them from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build  # noqa: E402
import changes  # noqa: E402
import events  # noqa: E402
import federal  # noqa: E402
import fetch_federal  # noqa: E402

STATUS_KINDS = ("hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres")
EMPTY_ZIP = b"PK\x05\x06" + bytes(18)


def zipped(files: dict[str, str]) -> bytes:
    """A zip holding these files."""
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as out:
        for name, words in files.items():
            out.writestr(name, words)
    return held.getvalue()


def status(congress: int, number: int, day: str, title: str, listed: bool = True, same: tuple[tuple[int, int], ...] = ()) -> str:
    """A made-up status file of one House bill; `same` holds (Congress, number) of identical Senate bills."""
    text = f"<item><type>Introduced in House</type><date>{day}T05:00:00Z</date><formats><item><url>https://www.govinfo.gov/content/pkg/BILLS-{congress}hr{number}ih/xml/BILLS-{congress}hr{number}ih.xml</url></item></formats></item>"
    related = "".join(f"<item><type>S</type><number>{n}</number><congress>{c}</congress><relationshipDetails><item><type>Identical bill</type></item></relationshipDetails></item>" for c, n in same)
    return (
        f"<billStatus><bill><number>{number}</number><type>HR</type><congress>{congress}</congress><introducedDate>{day}</introducedDate>"
        f"<title>{title}</title><updateDateIncludingText>{day}T08:00:00Z</updateDateIncludingText>"
        f"<actions><item><actionDate>{day}</actionDate><text>Introduced in House</text><actionCode>1000</actionCode><sourceSystem><name>Library of Congress</name></sourceSystem></item></actions>"
        f"<latestAction><actionDate>{day}</actionDate><text>Introduced in House</text></latestAction>"
        f"<relatedBills>{related}</relatedBills><textVersions>{text if listed else ''}</textVersions></bill></billStatus>"
    )


def of_119th() -> dict[str, bytes]:
    """Every file of the 119th Congress: H.R. 1 names the program, H.R. 2 does not."""
    files = {f"BILLSTATUS-119-{kind}.zip": zipped({"note.txt": "made up"}) for kind in STATUS_KINDS}
    files |= {f"BILLS-119-{session}-{kind}.zip": zipped({"note.txt": "made up"}) for session in (1, 2) for kind in ("hr", "s")}
    files["BILLSTATUS-119-hr.zip"] = zipped({"BILLSTATUS-119hr1.xml": status(119, 1, "2025-01-03", "Old 340B Act", same=((119, 5), (118, 9))), "BILLSTATUS-119hr2.xml": status(119, 2, "2025-01-03", "Roads Act")})
    files["BILLS-119-1-hr.zip"] = zipped({"BILLS-119hr1ih.xml": "<bill>the 340B program, as it was</bill>", "BILLS-119hr2ih.xml": "<bill>roads</bill>"})
    return files


def of_120th() -> dict[str, bytes]:
    """The first files of the 120th Congress: some kinds are there, one is an empty zip, one has no bytes."""
    return {
        "BILLSTATUS-120-hr.zip": zipped({
            "BILLSTATUS-120hr1.xml": status(120, 1, "2027-01-05", "New Clinic Act", same=((120, 7),)),
            "BILLSTATUS-120hr2.xml": status(120, 2, "2027-01-06", "Another Act", listed=False),
        }),
        "BILLS-120-1-hr.zip": zipped({
            "BILLS-120hr1ih.xml": "<bill>the 340B program, made new</bill>",
            "BILLS-120hr2ih.xml": "<bill>a covered entity under 42 U.S.C. 256b</bill>",
            "BILLS-120hr3ih.xml": "<bill>340B, with no status file yet</bill>",
        }),
        "BILLSTATUS-120-s.zip": EMPTY_ZIP,
        "BILLSTATUS-120-hres.zip": b"",
    }


class NextCongress(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.raw = self.root / "raw"
        self.there = of_119th()
        self.asked: list[str] = []

    def answer(self, address: str, saved: Path, **_: object) -> tuple[int, str]:
        """What GovInfo would answer: the file, 304 when it is held already, a set refusal, or 404."""
        name = address.rsplit("/", 1)[1]
        self.asked.append(name)
        held = self.there.get(name, 404)
        if isinstance(held, int):
            return held, f"answered {held}"
        if saved.exists():
            return 304, ""
        saved.write_bytes(held)
        return 200, ""

    def run_tool(self, tool, day: str, *args: str) -> str:
        printed = io.StringIO()
        days = [mock.patch.object(module, "eastern_today", lambda: day) for module in (fetch_federal, federal, events)]
        with contextlib.ExitStack() as stack:
            for change in [*days, mock.patch.object(fetch_federal.web, "get", self.answer), mock.patch.object(fetch_federal, "PAUSE", 0), mock.patch.object(sys, "argv", ["tool", *args])]:
                stack.enter_context(change)
            stack.enter_context(contextlib.redirect_stdout(printed))
            tool.main()
        return printed.getvalue()

    def collect(self, day: str) -> tuple[dict[str, dict[str, str]], str]:
        """Fetch and read on this day; return the rows by name, and what the tools printed."""
        self.asked = []
        said = self.run_tool(fetch_federal, day, str(self.raw))
        said += self.run_tool(federal, day, str(self.raw), str(self.root / "federal-bills.csv"))
        return self.rows("federal-bills.csv", "bill_id"), said

    def rows(self, name: str, key: str) -> dict[str, dict[str, str]]:
        with (self.root / name).open(encoding="utf-8", newline="") as handle:
            return {row[key]: row for row in csv.DictReader(handle)}

    def test_which_congresses_follow_from_the_day(self) -> None:
        for day, expected in (("2026-12-22", [119]), ("2027-01-02", [119]), ("2027-01-03", [119, 120]), ("2029-01-02", [119, 120]), ("2029-01-03", [119, 120, 121])):
            self.assertEqual(federal.congresses(day), expected, day)
        self.assertEqual([federal.ordinal(n) for n in (111, 112, 113, 119, 120, 121, 122, 123)], ["111th", "112th", "113th", "119th", "120th", "121st", "122nd", "123rd"])

    def test_2_january_asks_only_for_the_119th(self) -> None:
        rows, said = self.collect("2027-01-02")
        self.assertEqual(sorted(self.asked), sorted(self.there))
        self.assertEqual(list(rows), ["us-119-hr1"])
        self.assertNotIn("NOT THERE YET", said)

    def test_3_january_before_the_files_exist(self) -> None:
        before, _ = self.collect("2027-01-02")
        after, said = self.collect("2027-01-03")
        wanted = [f"BILLSTATUS-120-{kind}.zip" for kind in STATUS_KINDS] + ["BILLS-120-1-hr.zip", "BILLS-120-1-s.zip"]
        self.assertEqual(self.asked[12:], wanted)  # the second session's files are not asked for before it opens
        for name in wanted:
            self.assertIn(f"NOT THERE YET {name}: GovInfo answered 404", said)
        self.assertEqual(after["us-119-hr1"], before["us-119-hr1"] | {"retrieved": "2027-01-03"})
        self.assertEqual(list(after), ["us-119-hr1"])

    def test_the_first_files_of_the_120th(self) -> None:
        old, _ = self.collect("2027-01-02")
        self.there |= of_120th()
        rows, said = self.collect("2027-01-12")
        self.assertEqual(list(rows), ["us-119-hr1", "us-120-hr1", "us-120-hr2"])
        self.assertEqual(rows["us-119-hr1"], old["us-119-hr1"] | {"retrieved": "2027-01-12"})
        self.assertEqual((rows["us-119-hr1"]["session"], rows["us-119-hr1"]["session_end"]), ("119th Congress", "2027-01-03"))
        new = rows["us-120-hr1"]
        self.assertEqual((new["session"], new["session_end"], new["bill"]), ("120th Congress", "2029-01-03", "H.R. 1"))
        self.assertEqual((new["bill_url"], new["quote"]), ("https://www.congress.gov/bill/120th-congress/house-bill/1", "the 340B program, made new"))
        # An identical bill is named only when it is of the same Congress.
        self.assertEqual((rows["us-119-hr1"]["same_as"], new["same_as"]), ("S. 5", "S. 7"))
        # A text its status file does not list yet still counts; a text with no status file waits.
        self.assertEqual([rows["us-120-hr2"][column] for column in ("names_program_in", "text_mentions", "text_url")], ["text", "1", "https://www.govinfo.gov/content/pkg/BILLS-120hr2ih/html/BILLS-120hr2ih.htm"])
        self.assertIn("Not listed until GovInfo has their status files: [(120, 'HR', 3)]", said)
        for name in ("BILLSTATUS-120-s.zip", "BILLSTATUS-120-hres.zip"):
            self.assertIn(f"NOT THERE YET {name}: GovInfo answered with an empty file", said)
            self.assertFalse((self.raw / name).exists())  # so the whole file is asked for the next day

    def test_the_tables_keep_two_bills_with_one_number_apart(self) -> None:
        self.there |= of_120th()
        self.collect("2027-01-12")
        (self.root / "read").mkdir()
        (self.root / "tools").mkdir()
        note = {"bill_id": "us-119-hr1", "role": "main", "kinds": "other", "summary": "Read.", "text_read": "", "stage_read": "Introduced"}
        with (self.root / "read" / "federal.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(note))
            writer.writeheader()
            writer.writerow(note)
        data = self.root / "data"
        with mock.patch.object(build, "ROOT", self.root), mock.patch.object(changes, "ROOT", self.root), mock.patch.object(events, "__file__", str(self.root / "tools" / "events.py")), mock.patch.object(events, "REPORT_DATES", self.root / "none.csv"):
            self.run_tool(build, "2027-01-12")
            self.run_tool(events, "2027-01-12", str(self.root / "none"), str(self.root / "none"), str(self.raw), str(data))
            self.run_tool(changes, "2027-01-12", str(self.root / "none"), str(self.root / "report.md"))
        roles = {bill["bill_id"]: bill["role"] for bill in json.loads((data / "340b-bills.json").read_text(encoding="utf-8"))["bills"]}
        self.assertEqual(roles, {"us-119-hr1": "main", "us-120-hr1": "", "us-120-hr2": ""})
        self.assertEqual({name: row["why"] for name, row in self.rows("needs-reading.csv", "bill_id").items()}, {"us-120-hr1": "not read yet", "us-120-hr2": "not read yet"})
        calendar = self.rows("data/events.csv", "event_id")
        self.assertEqual({name: (row["day"], row["what"]) for name, row in calendar.items() if row["kind"] == "session ends"},
                         {"us-ends-119": ("2027-01-03", "119th Congress"), "us-ends-120": ("2029-01-03", "120th Congress")})
        self.assertEqual({row["bill_id"] for row in calendar.values() if row["kind"] == "introduced"}, set(roles))

    def test_the_calendar_names_the_120th_from_3_january(self) -> None:
        for day, expected in (("2027-01-02", ["us-ends-119"]), ("2027-01-03", ["us-ends-119", "us-ends-120"])):
            self.run_tool(events, day, str(self.raw), str(self.raw), str(self.raw), str(self.root))
            self.assertEqual([name for name in self.rows("events.csv", "event_id") if name.startswith("us-ends-")], expected)

    def test_past_the_limit_a_missing_or_empty_file_stops_the_run(self) -> None:
        _, said = self.collect("2027-03-03")  # the 60th day
        self.assertIn("NOT THERE YET BILLSTATUS-120-hr.zip", said)
        with self.assertRaisesRegex(SystemExit, "BILLSTATUS-120-hr.zip: GovInfo answered 404: stopped"):
            self.collect("2027-03-04")
        self.there |= {name: EMPTY_ZIP for name in ("BILLSTATUS-120-hr.zip",)}
        with self.assertRaisesRegex(SystemExit, "BILLSTATUS-120-hr.zip: GovInfo answered with an empty file: stopped"):
            self.collect("2027-03-04")

    def test_past_the_limit_a_text_with_no_status_file_stops_the_run(self) -> None:
        self.there |= of_120th()
        self.collect("2027-01-12")
        with self.assertRaisesRegex(SystemExit, "Texts with no status file"):
            self.run_tool(federal, "2027-03-04", str(self.raw), str(self.root / "federal-bills.csv"))

    def test_what_stops_the_run_on_any_day(self) -> None:
        self.there |= of_120th()
        self.collect("2027-01-12")
        for name, answer in (("BILLSTATUS-119-sres.zip", 404), ("BILLSTATUS-120-sres.zip", 403), ("BILLSTATUS-120-sres.zip", 503), ("BILLSTATUS-120-hr.zip", 404)):
            # A file of the 119th that is gone; a refusal; a server error; a file of the 120th that was there before.
            with self.subTest(name=name, answer=answer), mock.patch.dict(self.there, {name: answer}), self.assertRaisesRegex(SystemExit, f"{name}: GovInfo answered {answer}: stopped"):
                self.collect("2027-01-13")

    def test_the_second_session_gets_the_same_weeks(self) -> None:
        self.there |= {name: zipped({"note.txt": "made up"}) for name, _, _ in fetch_federal.files("2027-12-31")}
        self.assertNotIn("BILLS-120-2-hr.zip", self.there)
        self.assertNotIn("NOT THERE YET", self.collect("2028-01-02")[1])
        self.assertIn("NOT THERE YET BILLS-120-2-hr.zip", self.collect("2028-01-03")[1])
        with self.assertRaisesRegex(SystemExit, "BILLS-120-2-hr.zip"):
            self.collect("2028-03-03")


if __name__ == "__main__":
    unittest.main()
