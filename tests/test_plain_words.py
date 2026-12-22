"""Our own summaries keep to words the pages that show them accept: no superlatives. A page that shows
one of these tables refuses "highest", "lowest", "worst", "best" and "top" outside a quotation, and stops
the whole day's refresh over it, so the word is caught here first.

Run from the repository's folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import csv
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFUSED = re.compile(r"\b(?:highest|lowest|worst|best)\b|\btop\s", re.IGNORECASE)


class PlainWords(unittest.TestCase):
    def test_no_summary_uses_a_refused_word(self) -> None:
        found = []
        for path in sorted((ROOT / "read").glob("*.csv")):
            with path.open(newline="", encoding="utf-8") as handle:
                for line, row in enumerate(csv.DictReader(handle), start=2):
                    if REFUSED.search(row.get("summary") or ""):
                        found.append(f"read/{path.name}, row {line}: {row['summary'][:120]}")
        self.assertEqual(found, [], "say it another way, such as 'maximum' for 'top'")


if __name__ == "__main__":
    unittest.main()
