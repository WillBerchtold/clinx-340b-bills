"""A text GovInfo holds before the bill's status file lists it: the row links the text it quotes.

Run from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import federal  # noqa: E402

STATUS = """<bill><title>Made-up Memorial Act</title><introducedDate>2026-01-05</introducedDate>
<actions/><textVersions><item><type>Engrossed Amendment Senate</type><date>2026-02-01T05:00:00Z</date>
<formats><item><url>https://www.govinfo.gov/content/pkg/BILLS-119hr9999eas/xml/BILLS-119hr9999eas.xml</url></item></formats>
</item></textVersions></bill>"""
EARLIER = "https://www.govinfo.gov/content/pkg/BILLS-119hr9999eas/html/BILLS-119hr9999eas.htm"
NEWER = "https://www.govinfo.gov/content/pkg/BILLS-119hr9999eah/html/BILLS-119hr9999eah.htm"


def row(texts: dict[str, tuple[int, str]]) -> dict[str, str]:
    return federal.row_of((119, "HR", 9999), ET.fromstring(STATUS), texts, "2026-02-03")


class UnlistedText(unittest.TestCase):
    def test_the_row_links_the_text_it_quotes(self) -> None:
        made = row({"eas": (0, ""), "eah": (1, "a drug under section 340B")})
        self.assertEqual((made["text_url"], made["text_version"], made["text_date"]), (NEWER, "Engrossed Amendment House", ""))
        self.assertEqual((made["quote"], made["text_mentions"], made["names_program_in"]), ("a drug under section 340B", "1", "text"))

    def test_a_listed_text_that_names_the_program_is_linked_as_before(self) -> None:
        made = row({"eas": (2, "section 340B"), "eah": (0, "")})
        self.assertEqual((made["text_url"], made["text_version"], made["text_date"]), (EARLIER, "Engrossed Amendment Senate", "2026-02-01"))


if __name__ == "__main__":
    unittest.main()
