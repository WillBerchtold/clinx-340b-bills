"""Compare a sample of the state bills in data/bills.csv with each state's own page.

    python3 -I tools/official_check.py [--bills ID,ID] [--also alert.md] [--all] [--offline]

Each day up to 12 bills are checked, at most 2 from one state site, taken in turn by the date so
that every bill from a site this reads comes round within ROUND days.
Bills listed in the open alert (--also, lines "- <bill_id>: ...") are checked every day until the
page and the table agree. --bills checks the bills named instead of the day's.

For each bill its state's page (see address) is read on its own terms, with no rule from tools/state.py:
  a. the newest action on the page, dated today or earlier, against the table's latest_action_date
     (a newer action on the page is normal for a few days after the table was made);
  b. whether the words of that newest action say the bill ended or became law, against the stage;
  c. where the page shows the whole history, whether stage_date and introduced_date are on it.
Each bill agrees, differs, or could not be told (with the reason). Could not tell is never agreement.

The report (markdown) lists each difference as "- <bill_id>: ...". Exit 0: no difference.
Exit 1: a difference, or a bill from the alert not yet confirmed. Exit 2: under half the sample
could be read, so the check could not be done.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import re
import sys
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web  # noqa: E402
from federal import eastern_today  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DAILY, PER_HOST, ROUND, LAG, PAUSE = 12, 2, 14, 3, 3.0

# The state sites this reads: where the list of actions starts and ends on the page, whether an
# action's words come after or before its date, and whether the page shows every action ("all")
# or only the last one ("last"), or only the bill's status ("status": the stage is compared, not the dates).
HOSTS = {
    "leg.colorado.gov": ("CO", r"Bill history \(\d+\)", r"Prime Sponsor|Session laws \(|Quick Links", "after", "all"),
    "flsenate.gov": ("FL", r"Bill History Date Chamber Action", r"Related Bills", "after", "all"),
    "www.legis.iowa.gov": ("IA", r"Bill History for", r"Bill History for|© Iowa", "after", "all"),
    "ftp.ilga.gov": ("IL", r"Actions Date Chamber Action", r"Footer Disclaimer|Back To Top|ILGA\.GOV", "after", "all"),
    "apps.legislature.ky.gov": ("KY", r"Actions Top", r"Last updated", "after", "all"),
    "malegislature.gov": ("MA", r"Bill History Date Branch Action", r"The information contained", "after", "all"),
    "legislature.mi.gov": ("MI", r"History \(House actions", r"Acceptable Use Policy", "after", "all"),
    "www.revisor.mn.gov": ("MN", r"Actions Separated Chronological", r"House Actions Senate|Senate Actions House|About the Leg", "after", "all"),
    "www.ncleg.gov": ("NC", r"History Date Date Chamber Action", r"North Carolina General Assembly Legislative", "after", "all"),
    # Kansas lists its actions only in the browser, but prints the bill's status before "Bill Progress".
    "www.kslegislature.gov": ("KS", r"\b(?:cancel|check_circle|block|verified|schedule|gavel) ([^.]{1,60}?) Bill Progress", "", "", "status"),
    "www.gencourt.state.nh.us": ("NH", r"Date Body Description", r"Previous Bill|NH House", "after", "all"),
    "www.palegis.us": ("PA", r"Last Action:", r"House Bill was|Senate Bill was", "before", "last"),
    "docs.legis.wisconsin.gov": ("WI", r"History Date / House Action Journal", r"Content subject to change", "after", "all"),
    "www.wvlegislature.gov": ("WV", r"ACTIONS: Chamber Description Date", r"Bill Status \|", "before", "all"),
}
NOT_COVERED = (
    "Not checked: CA, HI and NY refuse this reader; TN, OK and WA ask robots to stay away, as does "
    "Maine's LawMakerWeb and the Missouri House's and Texas's bill pages; AR, AZ, GA, MS, MT, NE, NJ, NV, OH, OR, RI, SD, UT, VA, "
    "VT and WY show their actions only in a browser or a PDF, as do the Missouri Senate's and New "
    "Hampshire's newer bill pages; Idaho, New Mexico and North Dakota print some action dates without the year."
)

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?![\d/])"
                  r"|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}),? (\d{4})\b")
# A date inside an action's words ("placed on the calendar for 4/29/2025") is not when it happened.
INSIDE = re.compile(r"(?i)\b(for|to|on|until|through|hearing:|meeting:|effective:?)\s*([a-z]+day,?\s*)?$")
ENDED = re.compile(r"(?i)indefinitely postponed|postponed indefinitely|inexpedient to legislate|enacting clause"
                   r" (stricken|struck)|\bvetoed\b|veto sustained|\bdied\b|failed to pass|failed (of )?passage"
                   r"|bill killed|withdrawn from (further )?consideration|withdrawn by (the )?(sponsor|author)"
                   r"|no further action allowed|ought not to pass")
ENDS = {"Did not pass", "Vetoed"}
LAW = re.compile(r"(?i)signed by (the )?gov(ernor|\.)|governor (signed|approved)|approved by (the )?governor"
                 r"|became law|veto overridden|public act[ .]*(no\.? ?)?\d|\bchaptered\b|session law|\bch(apter|\.) \d+|act no\.? ?\d"
                 r"|filed with (the )?secretary of state")
# A stage the whole history must show: a bill the table says became law (or was vetoed) has an action saying so.
SHOWN = {"Became law": LAW, "Vetoed": re.compile(r"(?i)\bveto")}


def words(page: str) -> str:
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def actions(text: str, after: bool) -> list[tuple[dt.date, str]]:
    """The dated entries in an action list, each with its words."""
    found = []
    for m in DATE.finditer(text):
        if INSIDE.search(text[max(0, m.start() - 24):m.start()]):
            continue
        mo, d, y = (m[1], m[2], m[3]) if m[1] else (MONTHS.index(m[4].lower()) + 1, m[5], m[6])
        try:
            found.append((dt.date(int(y) + (2000 if len(y) == 2 else 0), int(mo), int(d)), m.start(), m.end()))
        except ValueError:
            pass
    return [(day, text[e:found[i + 1][1]] if i + 1 < len(found) else text[e:e + 200]) if after
            else (day, text[found[i - 1][2] if i else max(0, s - 200):s]) for i, (day, s, e) in enumerate(found)]


def shows_bill(text: str, bill: str) -> bool:
    """The page names the bill: "HF 4466", "H.F. 4466", "HF4466" or "House File 4466"."""
    m = re.match(r"([A-Z]+)\s*([\d-]+)$", bill.strip())
    if not m:
        return False
    number = r"[-\s]?".join(m[2].lstrip("0").split("-")) + r"(?!\d)"
    short = r"(?<![A-Za-z])" + r"\.?\s?".join(m[1]) + r"\.?\s?0*" + number
    chamber = {"H": "House", "S": "Senate", "A": "Assembly"}.get(m[1][0], "-")
    long = chamber + (r" File" if m[1][1:] == "F" else r" Bill") + r" (No\. ?)?0*" + number
    return re.search(f"{short}|{long}", text) is not None


def judge(row: dict, text: str, today: dt.date, by_hand: bool) -> tuple[str, str]:
    """('agrees' | 'differs' | 'could not tell', the reason in plain words)."""
    _, start, end, side, shows = HOSTS[host(row)]
    if not shows_bill(text, row["bill"]):
        return "could not tell", f"the page does not show {row['bill']}"
    m = re.search(start, text)
    if not m:
        return "could not tell", "the list of actions was not found on the page"
    stage = row["stage"]
    if shows == "status":
        said = m[1]
        page = "law" if LAW.search(said) else "ended" if ENDED.search(said) else ""
        table = "law" if stage == "Became law" else "ended" if stage in ENDS else ""
        if page == table:
            return "agrees", f'the page\'s status "{said}" fits the stage (dates not checked)'
        if not page:
            return "could not tell", f'the page\'s status "{said}" is not read here as ended or law'
        return "differs", f'the page\'s status reads "{said}" but the table\'s stage is "{stage}" (dates not checked)'
    rest = text[m.end():]
    stop = re.search(end, rest)
    entries = [(d, w) for d, w in actions(rest[:stop.start()] if stop else rest, side == "after") if d <= today]
    table = dt.date.fromisoformat(row["latest_action_date"])
    newest = max((d for d, _ in entries), default=None)
    if newest and newest > table and newest >= dt.date.fromisoformat(row["retrieved"]) - dt.timedelta(days=LAG):
        newest = max((d for d, _ in entries if d <= table), default=None)  # normal lag: judge what the table holds
    if not newest:
        return "could not tell", "no dated action the table should hold was found on the page"
    said = " ".join(dict.fromkeys(" ".join(w.split()) for d, w in entries if d == newest))[:200]
    out = [f"the table's latest action is older: {table}"] if newest > table else []
    if newest < table:
        out.append(f"the table's latest action is later: {table}, \"{row['latest_action']}\"")
    ended, law = ENDED.search(said), LAW.search(said)
    if ended and not law and stage not in ENDS:
        out.append(f"that says the bill ended (\"{ended[0]}\") but the table's stage is \"{stage}\"")
    if law and not ended and stage != "Became law":
        out.append(f"that says the bill became law (\"{law[0]}\") but the table's stage is \"{stage}\"")
    if shows == "all":
        days = {d for d, _ in entries}
        for name in ("introduced_date", "stage_date"):
            if row[name] and dt.date.fromisoformat(row[name]) not in days and not (name == "stage_date" and by_hand):
                out.append(f"the table's {name.replace('_', ' ')} {row[name]} is not among the page's action dates")
        if stage in SHOWN and not any(SHOWN[stage].search(w) for _, w in entries):
            out.append(f"the table's stage is \"{stage}\" but no action on the page says so")
    if out:
        return "differs", f"the page's newest action ({newest}) reads \"{said}\"; " + "; ".join(out)
    return "agrees", f"newest action {newest} as in the table"


def sample(rows: list[dict], today: dt.date) -> list[dict]:
    """The day's bills. Each bill has one day in a cycle of as few days as hold every bill with at most
    DAILY a day and PER_HOST from one site; the cycle runs by the date, so no state is kept."""
    hosts: dict[str, list[dict]] = {}
    for r in sorted(rows, key=lambda r: r["bill_id"]):
        hosts.setdefault(host(r), []).append(r)
    days = max([-(-len(rows) // DAILY)] + [-(-len(b) // PER_HOST) for b in hosts.values()])
    while True:
        load: list[list[dict]] = [[] for _ in range(days)]
        for name, bills in sorted(hosts.items(), key=lambda h: (-len(h[1]), h[0])):
            for r in bills:
                room = [d for d in range(days) if len(load[d]) < DAILY and sum(host(x) == name for x in load[d]) < PER_HOST]
                if room:
                    load[min(room, key=lambda d: len(load[d]))].append(r)
        if sum(map(len, load)) == len(rows):
            return load[today.toordinal() % days]
        days += 1


def address(row: dict) -> str:
    """The page to read: bill_url, or for an Illinois bill of a regular session the same record in the
    public file repository, where the legislature asks programs to read (copied from its site nightly)."""
    if urlsplit(row["bill_url"]).netloc.removeprefix("www.") == "ilga.gov":
        session = re.match(r"(\d+)(st|nd|rd|th) Regular Session$", row["session"])
        bill = re.match(r"([A-Z]+) (\d+)$", row["bill"])
        if session and bill:
            return f"https://ftp.ilga.gov/Legislation/{session[1]}/BillStatus/HTML/{session[1]}00{bill[1]}{int(bill[2]):04d}.html"
    return row["bill_url"]


def host(row: dict) -> str:
    return urlsplit(address(row)).netloc


def for_every_robot(saved: Path | None) -> tuple[list[str], float]:
    """What the standard robots reader can miss in the rules for every robot: rules with "*" or "$",
    turned into patterns (a page matching one is not read), and the seconds to wait between pages,
    which older Pythons do not see in a second "User-agent: *" part (Illinois)."""
    out, wait, agents, after_agent = [], 0.0, set(), False
    for line in saved.read_text(errors="replace").splitlines() if saved else []:
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            agents = (agents if after_agent else set()) | {value.lower()}
        elif key == "disallow" and "*" in agents and re.search(r"[*$]", value):
            out.append(re.escape(value).replace(r"\*", ".*").replace(r"\$", "$"))
        elif key == "crawl-delay" and "*" in agents and re.fullmatch(r"\d+(\.\d+)?", value):
            wait = max(wait, float(value))
        after_agent = key == "user-agent"
    return out, wait


class Site:
    """Asks each site politely: robots.txt first, a pause between pages, never again after a refusal."""

    def __init__(self, pages: Path):
        self.pages, self.robots, self.next, self.refused = pages, {}, {}, {}

    def fetch(self, row: dict) -> tuple[str | None, str]:
        url, name = address(row), host(row)
        if name in self.refused:
            return None, self.refused[name]
        if name not in self.robots:
            status, said = web.get(f"https://{name}/robots.txt", self.pages / f"robots-{name}.txt", limit=30)
            rules = urllib.robotparser.RobotFileParser()
            if status in web.REFUSED or not status or status >= 500:
                # No clear answer about robots is taken as a no, and the report says which it was.
                self.refused[name] = (f"{name} refused this reader ({status})" if status in web.REFUSED
                                      else f"{name} did not answer ({said or status})")
                return None, self.refused[name]
            if status == 200:
                rules.parse((self.pages / f"robots-{name}.txt").read_text(errors="replace").splitlines())
            else:
                rules.allow_all = True  # no robots.txt (404): no rules
            wild, wait = for_every_robot(self.pages / f"robots-{name}.txt" if status == 200 else None)
            self.robots[name] = rules, wild, max(PAUSE, wait, float(rules.crawl_delay(web.AGENT) or 0))
            self.next[name] = time.monotonic() + self.robots[name][2]
        (rules, wild, pause), path = self.robots[name], urlsplit(url).path or "/"
        if not rules.can_fetch(web.AGENT, url) or any(re.match(w, path) for w in wild):
            self.refused[name] = f"{name}/robots.txt asks robots not to read this page"
            return None, self.refused[name]
        time.sleep(max(0.0, self.next[name] - time.monotonic()))
        saved = self.pages / f"{row['bill_id']}.html"
        status, said = web.get(url, saved, limit=60)
        self.next[name] = time.monotonic() + pause
        if status in web.REFUSED:
            self.refused[name] = f"{name} refused this reader ({status})"
        if status != 200:
            return None, f"the page did not come ({said or status})"
        return saved.read_text(errors="replace"), ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--table", default=str(ROOT / "data" / "bills.csv"))
    ap.add_argument("--also", help="text of the open alert; its '- <bill_id>:' lines are checked again")
    ap.add_argument("--bills", default="", help="bill ids to check instead of the day's, separated by commas")
    ap.add_argument("--all", action="store_true", help="every bill from a site this reads")
    ap.add_argument("--pages", default=str(ROOT / "raw" / "official"), help="where pages are kept")
    ap.add_argument("--offline", action="store_true", help="read the pages already kept, fetch nothing")
    ap.add_argument("--today", default=eastern_today())
    ap.add_argument("--report", default=str(ROOT / "raw" / "official-check.md"))
    a = ap.parse_args()
    today, pages = dt.date.fromisoformat(a.today), Path(a.pages)
    pages.mkdir(parents=True, exist_ok=True)
    rows = {r["bill_id"]: r for r in csv.DictReader(open(a.table, newline="", encoding="utf-8"))}
    by_hand = {r["bill_id"] for r in csv.DictReader(open(ROOT / "read" / "outcomes.csv", newline="", encoding="utf-8"))}
    readable = [r for r in rows.values() if r["jurisdiction"] != "US" and host(r) in HOSTS]
    carried = [b for b in re.findall(r"(?m)^- ([a-z0-9-]+):", Path(a.also).read_text()) if b in rows] if a.also else []
    by_name = [b for b in a.bills.split(",") if b in rows]
    chosen = [r["bill_id"] for r in (readable if a.all else [] if by_name else sample(readable, today))]
    ids = list(dict.fromkeys(chosen + by_name + carried))
    # Asked in turns, one bill from each site and then the next, so the pauses for one site overlap.
    site, results = Site(pages), {}
    for b in sorted(ids, key=lambda b: ([i for i in ids if host(rows[i]) == host(rows[b])].index(b), b)):
        row = rows[b]
        if host(row) not in HOSTS:
            results[b] = ("could not tell", f"pages from {host(row)} are not read by this check")
            continue
        if a.offline:
            kept = [p for p in (pages / f"{b}.html", pages / f"{b}.txt") if p.exists()]
            page, why = (kept[0].read_text(errors="replace"), "") if kept else (None, "no page kept for it")
        else:
            page, why = site.fetch(row)
        results[b] = judge(row, words(page), today, b in by_hand) if page is not None else ("could not tell", why)
    return report(results, rows, carried, today, Path(a.report), Path(a.table).name)


def report(results: dict, rows: dict, carried: list, today: dt.date, out: Path, table: str) -> int:
    differ = [b for b, (v, _) in results.items() if v == "differs"]
    unread = [b for b, (v, _) in results.items() if v == "could not tell"]
    pending = [b for b in carried if b in unread]
    states = sorted({rows[b]["jurisdiction"] for b in results if b not in unread})
    lines = [f"Official state pages compared with {table} on {today}: {len(results)} bills, "
             f"{len(results) - len(unread)} read, from {len(states)} states ({', '.join(states)}).", ""]
    if differ or pending:
        lines += ["Differences (each stays listed here until the page and the table agree):", ""]
        lines += [f"- {b}: {results[b][1]}. The table: stage \"{rows[b]['stage']}\" since {rows[b]['stage_date']}, latest "
                  f"action {rows[b]['latest_action_date']}. {rows[b]['bill_url']}" for b in differ]
        lines += [f"- {b}: not yet confirmed: listed before, and this time {results[b][1]}. {rows[b]['bill_url']}"
                  for b in pending]
        lines.append("")
    if unread:
        lines += ["Could not tell (not counted as agreeing):", ""]
        lines += [f"* {b}: {results[b][1]}. {rows[b]['bill_url']}" for b in unread if b not in pending] + [""]
    lines += [f"Agree: {', '.join(b for b, (v, _) in results.items() if v == 'agrees') or 'none'}.", "",
              f"Counts: {len(results) - len(unread) - len(differ)} agree, {len(differ)} differ, {len(unread)} could"
              f" not tell, {len(pending)} listed before and not yet confirmed.", "", NOT_COVERED]
    done = 2 * (len(results) - len(unread)) >= len(results) > 0
    if not done:
        lines.insert(2, "The check could not be done: fewer than half of the bills could be read.\n")
    text = "\n".join(lines) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if differ or pending else 0 if done else 2


if __name__ == "__main__":
    sys.exit(main())
