"""Fetch the official bulk files of one Congress from GovInfo (the Government Publishing Office).

    python3 -I tools/fetch_federal.py raw/govinfo

In plain words: the status file of every bill, and the text of every version of every House and
Senate bill. No key or account is needed. Each file is fetched to a side name and moved into place
only when it arrived whole. A file already held is asked for only if the official copy is newer,
so a quiet day downloads almost nothing. Any other answer stops the run.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import web  # noqa: E402
from federal import CONGRESS  # noqa: E402

BULK = "https://www.govinfo.gov/bulkdata"
PAUSE = 1.0
LIMIT = 900  # seconds for one file; the largest are about 50 MB


def files() -> list[tuple[str, str]]:
    """Return (file name, address) for every bulk file asked for."""
    out = []
    for kind in ("hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres"):
        name = f"BILLSTATUS-{CONGRESS}-{kind}.zip"
        out.append((name, f"{BULK}/BILLSTATUS/{CONGRESS}/{kind}/{name}"))
    for session in (1, 2):
        for kind in ("hr", "s"):
            name = f"BILLS-{CONGRESS}-{session}-{kind}.zip"
            out.append((name, f"{BULK}/BILLS/{CONGRESS}/{session}/{kind}/{name}"))
    return out


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("raw/govinfo")
    out.mkdir(parents=True, exist_ok=True)
    for name, address in files():
        saved = out / name
        status, words = web.get(address, saved, since=saved, limit=LIMIT)
        if status == 304:
            print(f"unchanged {name}", flush=True)
        elif status == 200:
            print(f"fetched {name}", flush=True)
        else:
            raise SystemExit(f"{name}: GovInfo answered {status or words}: stopped")
        time.sleep(PAUSE)
    for saved in sorted(out.iterdir()):
        print(f"{saved.stat().st_size:>12} {saved.name}")


if __name__ == "__main__":
    main()
