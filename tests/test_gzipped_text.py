"""A bill's text sent gzipped, though nobody asked for that, is unpacked before it is read.

Run it from this folder:  python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import gzip
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import fetch_state_texts  # noqa: E402


class GzippedText(unittest.TestCase):
    def test_the_pdf_reader_is_given_the_unpacked_pdf(self) -> None:
        def reader(command: list[str], **_) -> SimpleNamespace:  # stands in for pdftotext: gives back the file it was handed
            return SimpleNamespace(stdout=Path(command[2]).read_bytes())

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(fetch_state_texts.subprocess, "run", reader):
            words = fetch_state_texts.words_of(gzip.compress(b"%PDF-1.7 a 340B entity"), "", Path(folder) / "scratch.pdf")
        self.assertEqual(words, "%PDF-1.7 a 340B entity")


if __name__ == "__main__":
    unittest.main()
