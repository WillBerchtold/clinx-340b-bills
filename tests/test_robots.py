"""Tests for tools/robots.py, and for what the text fetcher and the reading list do with its answers.

Nothing here asks any site for anything: the one function that does the asking is a stand-in.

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
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import changes  # noqa: E402
import fetch_state_texts  # noqa: E402
import robots  # noqa: E402
import state  # noqa: E402

TEXAS = "User-agent: *\nDisallow: /Search/\nDisallow: /TLODOCS/\n"  # two lines of the real file, 22 December 2026
OLD = "http://capitol.texas.gov/tlodocs/90R/billtext/html/HB00703I.HTM"
NEW = "http://capitol.texas.gov/tlodocs/90R/billtext/html/HB00703H.HTM"


def bars(text: str, path: str) -> bool:
    return bool(robots.barred(robots.rules_of(text)[0], f"https://example.gov{path}"))


class Rules(unittest.TestCase):
    def test_a_barred_path_and_an_open_one(self) -> None:
        self.assertTrue(bars("User-agent: *\nDisallow: /bills/", "/bills/hb1.htm"))
        self.assertFalse(bars("User-agent: *\nDisallow: /bills/", "/laws/hb1.htm"))
        self.assertTrue(bars("User-agent: *\nDisallow: /", "/anything"))
        self.assertFalse(bars("User-agent: *\nDisallow:", "/anything"))

    def test_capital_and_small_letters_are_the_same(self) -> None:
        self.assertTrue(robots.barred(robots.rules_of(TEXAS)[0], OLD))
        self.assertTrue(bars("User-agent: *\nDisallow: /tlodocs/", "/TLODOCS/90R/x.htm"))

    def test_wildcards(self) -> None:
        text = "User-agent: *\nDisallow: /*.pdf$\nDisallow: /*?\nDisallow: */Reports/*\n"
        for path, no in (("/a/b.pdf", True), ("/a/b.pdf.htm", False), ("/a.aspx?bill=HB781", True), ("/a.aspx", False), ("/x/reports/1", True), ("/reports", False)):
            with self.subTest(path):
                self.assertEqual(bars(text, path), no)

    def test_the_longest_rule_decides_and_of_two_as_long_the_one_that_allows(self) -> None:
        self.assertFalse(bars("User-agent: *\nDisallow: /docs/\nAllow: /docs/bills/", "/docs/bills/1"))
        self.assertTrue(bars("User-agent: *\nAllow: /\nDisallow: /docs/", "/docs/bills/1"))
        self.assertFalse(bars("User-agent: *\nDisallow: /docs/\nAllow: /docs/", "/docs/bills/1"))

    def test_a_space_written_two_ways(self) -> None:
        self.assertTrue(bars("User-agent: *\nDisallow: /House Bills/", "/House%20Bills/1.htm"))

    def test_rules_for_another_robot_are_not_ours_and_rules_for_this_reader_are(self) -> None:
        self.assertFalse(bars("User-agent: GPTBot\nDisallow: /\n", "/a"))
        self.assertTrue(bars("User-agent: GPTBot\nUser-agent: *\nDisallow: /\n", "/a"))
        self.assertTrue(bars("User-agent: *\nDisallow:\n\nUser-agent: ClinX\nDisallow: /\n", "/a"))
        self.assertFalse(bars("User-agent: *\nDisallow: /\n\nUser-agent: ClinX\nDisallow:\n", "/a"))

    def test_parts_for_every_robot_are_read_together(self) -> None:
        text = "\ufeffUser-agent: *\nDisallow: /admin  # not for robots\n\nUser-agent: Googlebot\nCrawl-delay: 90\n\nUser-agent: *\nCrawl-delay: 10\n"
        self.assertEqual(robots.rules_of(text), ([("/admin", False)], 10.0))

    def test_a_web_page_in_place_of_the_file_holds_no_rules(self) -> None:
        self.assertEqual(robots.rules_of("<!doctype html><p>Sorry, we can't find the page: try again"), ([], 0.0))


class Texts(unittest.TestCase):
    """The text fetcher, the state rows and the reading list, on one made-up Texas bill."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root, self.clock, self.asked = Path(scratch.name), 1000.0, []
        (self.root / "read").mkdir()

    def get(self, url: str, saved: Path, **_: object) -> tuple[int, str]:
        self.asked.append((url, self.clock))
        if not url.endswith("/robots.txt"):
            saved.write_text("<p>covered entity under the 340B program " * 20)
            return 200, ""
        if isinstance(self.robots, str):
            saved.write_text(self.robots)
            return 200, ""
        return self.robots, "" if self.robots else "timed out"

    def sleep(self, seconds: float) -> None:
        self.clock += seconds

    def run_job(self, robots_txt: str | int, *links: str, index: dict | None = None, title: str = "Relating to hospitals") -> dict:
        """Fetch the texts and build the rows; return the bill's entry in the index."""
        self.robots, self.asked = robots_txt, []
        place = {"id": "ocd-jurisdiction/country:us/state:tx/government", "classification": "state"}
        bill = {"jurisdiction": place, "session": "90R", "identifier": "HB 703", "title": title, "sponsorships": [], "updated_at": "2027-01-12", "openstates_url": "https://example.org/tx",
                "sources": [{"url": "https://capitol.texas.gov/BillLookup/History.aspx?Bill=HB703"}],
                "actions": [{"date": "2027-01-12", "classification": ["introduction"], "description": "Filed", "organization": {"classification": "lower", "name": "House"}}],
                "versions": [{"note": note, "links": [{"url": url, "media_type": "text/html"}]} for note, url in zip(("Introduced", "House Committee Report"), links)]}
        (self.root / "phrase1-page001.json").write_text(json.dumps({"results": [bill]}))
        (self.root / "jurisdictions1.json").write_text(json.dumps({"results": [place | {"legislative_sessions": [{"identifier": "90R", "name": "90th", "end_date": "2027-05-31"}]}]}))
        if index is not None:
            (self.root / "index.json").write_text(json.dumps(index))
        rows, left_out = self.root / "state-bills.csv", self.root / "state-bills-not-listed.csv"
        with mock.patch.object(robots.web, "get", self.get), mock.patch.object(robots.time, "sleep", self.sleep), mock.patch.object(robots.time, "monotonic", lambda: self.clock), contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(sys, "argv", ["", str(self.root), str(self.root)]):
                fetch_state_texts.main()
            with mock.patch.object(sys, "argv", ["", str(self.root), str(self.root), str(rows), str(left_out)]):
                state.main()
        return json.loads((self.root / "index.json").read_text())["tx-90r-hb703"]

    def to_read(self, read: list[dict] = ()) -> list[tuple[str, str, str]]:
        """The reading list the job would write: (bill, why, link)."""
        with (self.root / "read" / "state.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, ["bill_id", "text_read", "stage_read"])
            writer.writeheader()
            writer.writerows(read)
        with mock.patch.object(changes, "ROOT", self.root):
            todo = changes.needs_reading(changes.rows_of(self.root / "state-bills.csv"), [], changes.rows_of(self.root / "state-bills-not-listed.csv"), json.loads((self.root / "index.json").read_text()))
        return [(row["bill_id"], row["why"], row["text_url"]) for row in todo]

    def pages_asked(self) -> list[str]:
        return [url.rsplit("/", 1)[1] for url, _ in self.asked]

    def test_a_new_bill_whose_text_is_barred_is_not_fetched_and_is_reported(self) -> None:
        why = "capitol.texas.gov/robots.txt asks robots not to read this page"
        entry = self.run_job(TEXAS, OLD)
        self.assertEqual(self.pages_asked(), ["robots.txt"])
        self.assertEqual((entry["result"], entry["why"], entry["refused_on"]), ("site refused", why, fetch_state_texts.eastern_today()))
        self.assertEqual(self.to_read(), [("tx-90r-hb703", f"found but not listed yet; a person opens its text: {why}", OLD)])
        again = self.run_job(TEXAS, OLD)  # the next day: nothing is asked for, and the bill is still on the list
        self.assertEqual((again, self.asked, len(self.to_read())), (entry, [], 1))

    def test_a_new_bill_whose_title_names_the_program_is_listed_and_reported(self) -> None:
        self.run_job(TEXAS, OLD, title="Relating to the 340B program")
        self.assertEqual(self.to_read(), [("tx-90r-hb703", "not read yet; a person opens its text: capitol.texas.gov/robots.txt asks robots not to read this page", OLD)])
        self.assertEqual(self.to_read([{"bill_id": "tx-90r-hb703", "text_read": OLD, "stage_read": "Introduced"}]), [])

    def test_a_reading_stays_when_a_newer_text_is_barred(self) -> None:
        self.run_job(404, OLD)
        before, words = json.loads((self.root / "index.json").read_text()), (self.root / "tx-90r-hb703.txt").read_text()
        after = self.run_job(TEXAS, OLD, NEW, index=before)
        self.assertEqual(self.pages_asked(), ["robots.txt"])
        why = "capitol.texas.gov/robots.txt asks robots not to read this page"
        left = {"url": NEW, "version": "House Committee Report", "why": why}
        self.assertEqual(after, before["tx-90r-hb703"] | {"asked_newest": NEW, "left_unread": left})
        self.assertEqual((self.root / "tx-90r-hb703.txt").read_text(), words)
        self.assertEqual([(row["bill_id"], row["text_url"]) for row in changes.rows_of(self.root / "state-bills.csv")], [("tx-90r-hb703", OLD)])
        read = {"bill_id": "tx-90r-hb703", "text_read": OLD, "stage_read": "Introduced"}
        self.assertEqual(self.to_read([read]), [("tx-90r-hb703", f"a newer text has been posted since it was read; a person opens it: {why}", NEW)])
        self.assertEqual(self.to_read([read | {"text_read": NEW}]), [])  # a person has read it
        self.run_job(TEXAS, OLD, NEW)
        self.assertEqual(self.asked, [])  # and it is not asked about every day

    def test_no_robots_file_means_no_rules(self) -> None:
        entry = self.run_job(404, OLD)
        self.assertEqual((entry["result"], self.pages_asked()), ("named", ["robots.txt", "HB00703I.HTM"]))
        self.assertNotIn("left_unread", entry)

    def test_a_robots_file_that_will_not_come_is_a_no_for_this_run_only(self) -> None:
        for answer, said in ((503, "503"), (0, "timed out")):
            with self.subTest(answer):
                entry = self.run_job(answer, OLD, index={})
                self.assertEqual((entry["result"], self.pages_asked()), ("could not fetch", ["robots.txt"]))
                self.assertIn(f"capitol.texas.gov did not answer ({said})", self.to_read()[0][1])
                self.assertEqual(self.run_job(404, OLD)["result"], "named")  # the next day
                self.assertEqual(self.run_job(answer, OLD, NEW)["url"], OLD)  # a newer text: the reading is kept
                self.assertEqual(self.run_job(404, OLD, NEW)["url"], NEW)  # and the newer text is read the day after

    def test_a_site_that_refuses_its_robots_file_is_treated_as_refusing(self) -> None:
        for answer in (401, 403):
            entry = self.run_job(answer, OLD, index={})
            self.assertEqual((entry["result"], entry["why"], self.pages_asked()), ("site refused", f"capitol.texas.gov refused this reader ({answer})", ["robots.txt"]))

    def test_the_wait_a_site_asks_for_is_kept(self) -> None:
        with mock.patch.object(fetch_state_texts, "mentions_of", return_value=[]):  # no version names it, so both are fetched
            self.run_job("User-agent: *\nCrawl-delay: 20\n", OLD, NEW)
        self.assertEqual([when - self.asked[0][1] for _, when in self.asked], [0, 20, 40])

    def test_a_site_that_asks_for_too_long_a_wait_is_left_for_a_person(self) -> None:
        self.run_job("User-agent: *\nCrawl-delay: 600\n", OLD)
        self.assertEqual(self.pages_asked(), ["robots.txt"])
        self.assertIn("capitol.texas.gov/robots.txt asks for 600 seconds between pages, longer than this job can wait", self.to_read()[0][1])


if __name__ == "__main__":
    unittest.main()
