"""Find state bills that may name the 340B program, using Open States as the finder.

In plain words: Open States keeps a searchable copy of the bills of every state legislature. This
tool asks it for every bill whose text holds one of a few phrases ("340B", "U.S.C. 256b"), and
saves the answers as they came, one file per page, in raw/openstates/. It decides nothing: another
tool reads these answers, checks each bill, and builds the table.

It needs a free Open States key, kept in a private file outside this repository. The key is never
printed and never saved with the answers.

Run it:  python3 -I tools/find_state.py raw/openstates 2025-01-01

Some bills the phrase search does not return: a bill entered before the start day (Indiana files
bills in December for the next year's session), or one whose text the search does not hold
(Virginia's, Oregon's). Where a reader finds such a bill, for example in the laws table, it is put
in known-bills.csv with the reason, and this tool asks for it by its number.

Two things learned the hard way about the search:
* a bare 340B finds nothing (the service reads it as a bill number), so every phrase is in quotes;
* it answers at most 20 bills a page, so the tool walks the pages, a few seconds apart.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import web  # noqa: E402

API = "https://v3.openstates.org/bills"
JURISDICTIONS = "https://v3.openstates.org/jurisdictions"
KEY_FILE = Path.home() / ".config" / "clinx" / "openstates.key"


def read_key() -> str:
    """The Open States key: from the environment where a hosted job passes it, else from the private file."""
    return os.environ.get("OPENSTATES_KEY", "").strip() or KEY_FILE.read_text(encoding="utf-8").strip()


PHRASES = ['"340B"', '"U.S.C. 256b"', '"USC 256b"', '"U.S.C. Sec. 256b"', '"U.S.C. Section 256b"']
INCLUDE = ["abstracts", "actions", "sources", "sponsorships", "versions", "documents", "other_titles"]
PAUSE = 7.0  # seconds between calls; the free key's limits are not published
KNOWN = Path(__file__).resolve().parent.parent / "known-bills.csv"  # bills asked for by number


def known_bills() -> list[dict[str, str]]:
    """Return the rows of known-bills.csv (jurisdiction, session, bill, why), stopping on one that is incomplete."""
    with KNOWN.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        if not all((row.get(c) or "").strip() for c in ("jurisdiction", "session", "bill", "why")):
            raise SystemExit(f"known-bills.csv: a row is incomplete: {row}")
    return rows


def ask(key: str, params: list[tuple[str, str]], saved: Path, api: str = "") -> dict:
    """Return one page of answers (fetched into `saved`, then removed). Stops the run on any answer but a full one."""
    status, words = web.get(api or API, saved, params=params, header=f"X-API-KEY: {key}", limit=60)
    if status != 200:
        saved.unlink(missing_ok=True)
        raise SystemExit(f"Open States answered {status or words}. Stopping; run again later.")
    try:
        return json.loads(saved.read_text(encoding="utf-8"))
    finally:
        saved.unlink()


def main() -> None:
    out, since = Path(sys.argv[1]), sys.argv[2]
    # Everything is saved to a side folder first and swapped in only when every call has answered,
    # so a run that stops half way leaves yesterday's answers whole.
    final, out = out, out / "incoming"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    key = read_key()
    calls = 0
    # The list of each state's sessions, with the days they start and end (two pages).
    page = 1
    while True:
        if calls:
            time.sleep(PAUSE)
        found = ask(key, [("classification", "state"), ("include", "legislative_sessions"), ("per_page", "52"), ("page", str(page))], out / "answer.txt", JURISDICTIONS)
        calls += 1
        (out / ("jurisdictions.json" if page == 1 else f"jurisdictions-{page}.json")).write_text(json.dumps(found, indent=1), encoding="utf-8")
        if page >= found["pagination"]["max_page"]:
            break
        page += 1
    for number, phrase in enumerate(PHRASES, start=1):
        page = 1
        while True:
            params = [("q", phrase), ("created_since", since), ("per_page", "20"), ("page", str(page)), ("sort", "updated_desc")]
            params += [("include", name) for name in INCLUDE]
            if calls:
                time.sleep(PAUSE)
            found = ask(key, params, out / "answer.txt")
            calls += 1
            (out / f"phrase{number}-page{page:03d}.json").write_text(json.dumps({"phrase": phrase, "since": since, **found}, indent=1), encoding="utf-8")
            pages = found["pagination"]["max_page"]
            print(f"{phrase}: page {page} of {pages}, {found['pagination']['total_items']} bills in all", flush=True)
            if page >= pages:
                break
            page += 1
    # The bills a reader found that the search does not return, asked for one at a time by number.
    for number, row in enumerate(known_bills(), start=1):
        time.sleep(PAUSE)
        params = [("jurisdiction", row["jurisdiction"].lower()), ("session", row["session"]), ("identifier", row["bill"])]
        found = ask(key, params + [("include", name) for name in INCLUDE], out / "answer.txt")
        calls += 1
        if len(found["results"]) != 1:
            raise SystemExit(f"known-bills.csv: Open States has {len(found['results'])} bills for {row['jurisdiction']} {row['session']} {row['bill']}, not one")
        (out / f"known-page{number:03d}.json").write_text(json.dumps({"known": row, **found}, indent=1), encoding="utf-8")
    for old in list(final.glob("phrase*-page*.json")) + list(final.glob("known-page*.json")) + list(final.glob("jurisdictions*.json")):
        old.unlink()
    for new in sorted(out.glob("*.json")):
        new.rename(final / new.name)
    out.rmdir()
    print(f"{calls} calls made")


if __name__ == "__main__":
    main()
