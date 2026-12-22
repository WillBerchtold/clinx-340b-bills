"""Fetch the official bulk files of each Congress since the 119th from GovInfo (the Government Publishing Office).

    python3 -I tools/fetch_federal.py raw/govinfo

In plain words: the status file of every bill, and the text of every version of every House and
Senate bill. No key or account is needed. Each file is fetched to a side name and moved into place
only when it arrived whole. A file already held is asked for only if the official copy is newer,
so a quiet day downloads almost nothing. In the first weeks of a new session a file that is not there
yet, or holds nothing, is named in a printed line. Any other answer stops the run.
"""

from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import web  # noqa: E402
from federal import MAY_BE_MISSING, congresses, eastern_today, may_be_missing, opens  # noqa: E402

BULK = "https://www.govinfo.gov/bulkdata"
PAUSE = 1.0
LIMIT = 900  # seconds for one file; the largest are about 50 MB


def files(today: str) -> list[tuple[str, str, bool]]:
    """Return (file name, address, whether it may still be missing) for every bulk file asked for.

    A Congress that is over is asked for as long as its rows are in the table. Bills can become law after its
    last day, and a fifth of the 119th's status files were updated more than a year after the bill's last step.
    """
    out = []
    for congress in congresses(today):
        for kind in ("hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres"):
            name = f"BILLSTATUS-{congress}-{kind}.zip"
            out.append((name, f"{BULK}/BILLSTATUS/{congress}/{kind}/{name}", may_be_missing(congress, 1, today)))
        for session in (1, 2):
            for kind in ("hr", "s") if opens(congress, session) <= today else ():
                name = f"BILLS-{congress}-{session}-{kind}.zip"
                out.append((name, f"{BULK}/BILLS/{congress}/{session}/{kind}/{name}", may_be_missing(congress, session, today)))
    return out


def holds_nothing(saved: Path) -> bool:
    """Say whether a file arrived empty: no bytes, or a zip with no file inside."""
    if not zipfile.is_zipfile(saved):
        return saved.stat().st_size == 0
    with zipfile.ZipFile(saved) as inside:
        return not inside.namelist()


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("raw/govinfo")
    out.mkdir(parents=True, exist_ok=True)
    for name, address, new in files(eastern_today()):
        saved = out / name
        held = saved.exists()
        status, words = web.get(address, saved, since=saved, limit=LIMIT)
        missing = status == 404
        if status == 200 and holds_nothing(saved):
            saved.unlink()
            status, words, missing = 0, "with an empty file", True
        if status == 304:
            print(f"unchanged {name}", flush=True)
        elif status == 200:
            print(f"fetched {name}", flush=True)
        elif missing and new and not held:
            print(f"NOT THERE YET {name}: GovInfo answered {status or words}. Allowed only in the first {MAY_BE_MISSING} days of a session.", flush=True)
        else:
            raise SystemExit(f"{name}: GovInfo answered {status or words}: stopped")
        time.sleep(PAUSE)
    for saved in sorted(out.iterdir()):
        print(f"{saved.stat().st_size:>12} {saved.name}")


if __name__ == "__main__":
    main()
