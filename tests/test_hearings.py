"""A hearing stands on the day it is held in the state, also when its hour in UTC falls on the next day.

    python3 -I -m unittest discover -s tests
"""
import csv
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("events_for_hearings", ROOT / "tools" / "events.py")
events = importlib.util.module_from_spec(spec)
spec.loader.exec_module(events)


def hearing(mark: str, start: str) -> dict:
    """Return one hearing on Ohio's HB 890, as Open States gives it."""
    agenda = [{"related_entities": [{"entity_type": "bill", "name": "HB 890"}]}]
    return {"id": f"ocd-event/{mark}", "status": "confirmed", "start_date": start, "all_day": False, "name": "Committee meeting", "agenda": agenda,
            "jurisdiction": {"id": "ocd-jurisdiction/country:us/state:oh/government"}, "location": {"name": "Room 122"}, "sources": [{"url": "https://www.legislature.ohio.gov/"}]}


class Hearings(unittest.TestCase):
    def test_the_day_is_the_states_own(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("found", "events", "congress", "data", "tools"):
                (root / name).mkdir()
            bill = {"bill_id": "oh-136-hb890", "jurisdiction": "OH", "bill": "HB 890", "bill_url": "https://www.legislature.ohio.gov/", "session_end": "2026-12-31", "introduced_date": "2026-05-01"}
            (root / "data" / "340b-bills.json").write_text(json.dumps({"bills": [bill]}), encoding="utf-8")
            found = [hearing("aaaaaaaa-1", "2026-12-01T14:30:00+00:00"), hearing("bbbbbbbb-1", "2026-12-02T00:30:00+00:00")]
            (root / "events" / "oh-page1.json").write_text(json.dumps({"results": found}), encoding="utf-8")
            out = root / "out"
            out.mkdir()
            args = ["events.py", *(str(root / name) for name in ("found", "events", "congress")), str(out)]
            with mock.patch.object(events, "__file__", str(root / "tools" / "events.py")), mock.patch.object(events, "REPORT_DATES", root / "none.csv"), mock.patch.object(sys, "argv", args), mock.patch("builtins.print"):
                events.main()
            with (out / "events.csv").open(encoding="utf-8", newline="") as handle:
                rows = {row["event_id"][-8:]: (row["day"], row["time"]) for row in csv.DictReader(handle) if row["kind"] == "hearing"}
        self.assertEqual(rows, {"aaaaaaaa": ("2026-12-01", "14:30 UTC"), "bbbbbbbb": ("2026-12-01", "00:30 UTC")})


if __name__ == "__main__":
    unittest.main()
