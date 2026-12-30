"""The day each legislative session ended, read on official pages, in place of the finder's day.

In plain words: Open States gives a day for the end of each session, and it is often wrong: a planned
day that the legislature passed or never reached, or the end of formal sittings in a legislature that
goes on sitting (Massachusetts). A bill is shown as finished once its session has ended, so a wrong day
can call a live bill dead. `read/session-ends.csv` holds the days Claude read on official pages, one row
for each session, and those days replace Open States' in the bills table and on the calendar.

The day is the last one on which a bill of that session could still pass. Where a legislature's last
day for passing bills and its formal end differ, `basis` says which day the row gives.

A session that is over and has no row here is named in the refresh's report, to be checked.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

SESSION_ENDS = Path(__file__).resolve().parent.parent / "read" / "session-ends.csv"
COLUMNS = ["jurisdiction", "session", "ends", "basis", "source_url", "read_on"]
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")

Key = tuple[str, str]  # (the state's two letters, the session's name as Open States writes it)


def read_ends(path: Path = SESSION_ENDS) -> dict[Key, dict[str, str]]:
    """Return the rows by place and session; stop with a plain message on any bad row."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        return checked(list(csv.DictReader(handle)))


def checked(rows: list[dict[str, str]]) -> dict[Key, dict[str, str]]:
    ends: dict[Key, dict[str, str]] = {}
    problems: list[str] = []
    for row in rows:
        key = (row.get("jurisdiction") or "", row.get("session") or "")
        name = " ".join(key).strip() or "a row"
        problems += [f"{name} has no {column}" for column in COLUMNS if not (row.get(column) or "").strip()]
        problems += [f"{name}: {column} is not a date written year-month-day" for column in ("ends", "read_on") if row.get(column) and not DAY.fullmatch(row[column])]
        if not (row.get("source_url") or "").startswith("https://"):
            problems.append(f"{name}: source_url is not a web address")
        if key in ends:
            problems.append(f"{name} is named twice")
        ends[key] = row
    if problems:
        raise SystemExit("read/session-ends.csv:\n  " + "\n  ".join(problems))
    return ends


def apply_ends(bills: list[dict[str, str]], ends: dict[Key, dict[str, str]]) -> None:
    """Give each bill of a session in the file the day the file holds."""
    for bill in bills:
        row = ends.get((bill["jurisdiction"], bill["session"]))
        if row:
            bill["session_end"] = row["ends"]


def to_check(bills: list[dict[str, str]], ends: dict[Key, dict[str, str]], today: str) -> list[str]:
    """The state sessions in the table that are over by Open States' day alone, for a person to check."""
    over = {(b["jurisdiction"], b["session"], b["session_end"]) for b in bills if b["jurisdiction"] != "US" and b["session_end"] < today}
    return [f"{place} {session}: Open States says it ended on {day}" for place, session, day in sorted(over) if (place, session) not in ends]
