"""Ask a site for its robots.txt before any page of it, and keep to what it says: one rule for every tool here.

    sites = robots.Robots(folder)
    answer = sites.ask(address)  # answer.why_not is "" when the page may be read

In plain words: a site's robots.txt says which of its pages programs should leave alone, and how long
to wait between two pages. It is asked for once in a run, before the site's first page.

* A page it bars is not read. The longest rule that fits the address decides, as the standard (RFC 9309)
  says. "*" stands for anything, and "$" at the end of a rule for the end of the address.
* Capital and small letters are the same here. The standard tells them apart, but these servers do not:
  /TLODOCS/ and /tlodocs/ open the same folder in Texas, so a site that bars the one means both.
* No clear answer is a no for this run: the site refuses (401, 403, 429), fails (5xx) or does not answer.
  No such file (404) means no rules.
* The wait it asks for is kept, up to LONGEST seconds. A site that asks for more is left for a person.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web  # noqa: E402

LONGEST = 120.0  # seconds: a few pages at this pace still fit in the daily job's hour and a half
NAME = web.AGENT.split()[0].lower()  # a part of the file for "ClinX" is for this reader


class Answer(NamedTuple):
    why_not: str  # why the page is not read, in plain words; "" when it may be
    pause: float  # the seconds the site asks for between two pages
    asked: float  # when its robots.txt was asked for (time.monotonic), so the first page waits too
    no_answer: bool  # the file did not come at all: tomorrow's run may ask again


def rules_of(text: str) -> tuple[list[tuple[str, bool]], float]:
    """Return the rules that hold for this reader, each with whether it allows, and the seconds to wait.

    They are the ones for "ClinX" if the file has any, else the ones for every robot ("*"). Parts of the
    file for the same robot are read together (Illinois gives its wait in a second part).
    """
    rules: dict[bool, list[tuple[str, bool]]] = {}  # True: the parts naming this reader; False: those for every robot
    waits: dict[bool, float] = {}
    names: list[str] = []
    naming = False
    for line in text.lstrip("\ufeff").splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            names = (names if naming else []) + [value.lower()]
            naming = True
        elif key in ("allow", "disallow", "crawl-delay"):
            naming = False
            for ours in {NAME in name for name in names if name == "*" or NAME in name}:
                held = rules.setdefault(ours, [])
                if key != "crawl-delay" and value:
                    held.append((value, key == "allow"))
                elif re.fullmatch(r"\d+(\.\d+)?", value):
                    waits[ours] = max(waits.get(ours, 0.0), float(value))
    ours = True in rules
    return rules.get(ours, []), waits.get(ours, 0.0)


def barred(rules: list[tuple[str, bool]], url: str) -> str:
    """Return the rule that bars this address, or "" when none does. Of two rules as long, the one that allows holds."""
    parts = urlsplit(url)
    path = unquote((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
    fits = []
    for rule, allows in rules:
        words = re.escape(re.sub(r"\*+", "*", unquote(rule.removesuffix("$")))).replace(r"\*", ".*")
        if re.match(words + (r"\Z" if rule.endswith("$") else ""), path, re.I | re.S):
            fits.append((len(rule), allows, rule))
    _, allows, rule = max(fits, default=(0, True, ""))
    return "" if allows else rule


class Robots:
    """What each site's robots.txt says, asked for once in a run and kept in `folder`."""

    def __init__(self, folder: Path):
        self.folder, self.sites = Path(folder), {}

    def ask(self, url: str) -> Answer:
        """May this address be read, and how long is the wait between two pages of its site?"""
        parts = urlsplit(url)
        site = f"{parts.scheme}://{parts.netloc}"
        if site not in self.sites:
            self.sites[site] = self.read(site, parts.netloc)
        rules, answer = self.sites[site]
        if not answer.why_not and barred(rules, url):
            return answer._replace(why_not=f"{parts.netloc}/robots.txt asks robots not to read this page")
        return answer

    def read(self, site: str, host: str) -> tuple[list[tuple[str, bool]], Answer]:
        saved = self.folder / f"robots-{host}.txt"
        status, said = web.get(f"{site}/robots.txt", saved, limit=30)
        why_not, no_answer = "", not status or status >= 500
        if status in web.REFUSED:
            why_not = f"{host} refused this reader ({status})"
        elif no_answer:
            why_not = f"{host} did not answer ({said or status})"
        rules, pause = rules_of(saved.read_text(encoding="utf-8", errors="replace")) if status == 200 else ([], 0.0)
        if pause > LONGEST:
            why_not = f"{host}/robots.txt asks for {pause:g} seconds between pages, longer than this job can wait"
        return rules, Answer(why_not, pause, time.monotonic(), no_answer)
