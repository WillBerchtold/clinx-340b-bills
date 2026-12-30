# 340B bills, federal notices and calendar

Every bill in Congress and in the state legislatures that names the federal 340B drug pricing
program, every federal rule and notice that names it, and a calendar of what has happened to each
one and what is still ahead. The tables are free to download and build on. They are shown at
[clinx.org/bills](https://clinx.org/bills/), [clinx.org/notices](https://clinx.org/notices/) and
[clinx.org/calendar](https://clinx.org/calendar/).

## What it is

One table of bills (`data/bills.csv`, and the same rows in `data/340b-bills.json`): what each
bill is called, who introduced it, how far it has got, its latest step, a plain sentence on what
it does about 340B, and a link to the legislature's own page.

One table of federal notices (`data/notices.csv`, and `data/340b-notices.json`): the rules,
proposed rules and notices that federal agencies have published in the Federal Register since
1 January 2025 and that name 340B, each with its dates, a plain sentence on what it does about
340B, and a link to the document.

One table of dates (`data/events.csv`, and `data/340b-events.json`): the dated steps of every
listed bill, hearings that name one, the days each session starts and ends, and the days a
federal notice was published, closes for comments and takes effect.

All are built from official sources: the Government Publishing Office's files for Congress, each
state legislature's record as gathered by Open States, the bill texts on the legislatures' own
sites, and the Federal Register's own data service. A hosted job refreshes the tables every
morning (see "The daily refresh"); the day each row was last brought up to date is in its
`retrieved` column.

It sits beside the laws table, and the two join up: when a state bill becomes law, Claude reads
it, it is added to the laws table, and the bill's row links to the law.

## The rules

1. **Official sources only.** A bill's row links to the legislature's own page for that bill. A
   finder may be used to discover bills (Open States for the states), but nothing is copied from a
   paid tracker, and no value is shown that the official record does not hold.
2. **A bill is listed only if its title, official summary or text names the program**: "340B", or
   its section of federal law, "42 U.S.C. 256b". The automatic test is narrow on purpose: "section
   340(b)" of some other act does not count.
3. **Nothing is guessed.** The stage of a bill comes from the official record of its steps. A
   value the record does not hold is left blank.
4. **Where the program is named is said plainly**: in the title, in the summary, in the text, or
   only in an earlier version of the text. A bill about 340B and a large bill that mentions it
   once are both listed, and a reader can tell them apart.
5. **Kinds are assigned by reading**, with the same seven kinds as the laws table. A new bill
   appears the day it is found, with its official title and status; its kinds and one plain
   sentence about what it would do are added once it has been read. Claude, Anthropic's AI model,
   does the reading, and what it adds is kept apart from what the record holds, in `read/`.
6. **A site that refuses is left alone.** The tools read each legislature's robots.txt first and do
   not fetch a page it bars. On 22 December 2026 those of Oklahoma, Tennessee and Texas bar their
   bill texts, so a new text there is put on the list in `needs-reading.csv` for a person to open. The
   tools ask each site slowly, one page at a time, and wait as long between pages as its robots.txt
   asks, up to two minutes. If a site answers that it does not allow this, the tools stop asking it for the
   rest of the run and do not look for a way round; a bill text it refused is asked for again
   after 14 days. Its bills are listed meanwhile only where the title or summary names the
   program. A request that gets no answer, or a server error, is tried up to three times.

## The columns

| Column | What it holds |
|---|---|
| `bill_id` | A stable name for the row, for example `us-119-hr5256` |
| `jurisdiction` | `US` for Congress, or the state's two letters |
| `session` | The Congress or legislative session |
| `session_end` | The last day a bill of that session can pass, or could. A bill the legislature has not passed by then goes no further. The day is read on an official page where `read/session-ends.csv` has the session; otherwise it is Open States' |
| `bill` | The bill's number as the legislature writes it, for example `H.R. 5256` |
| `title` | Its short title, as printed |
| `official_title` | Its long title, as printed |
| `role` | Added by reading: `main` (the bill is about 340B), `part` (it has a part on 340B) or `mention` (it names 340B in passing). Blank until the bill has been read |
| `kinds` | Added by reading: the kinds of provision, from the laws table's seven |
| `summary` | Added by reading: one plain sentence on what the bill would do |
| `names_program_in` | Where it names 340B: `title`, `summary`, `text`, or `earlier text` |
| `text_mentions` | How many times the newest text names the program |
| `quote` | The first passage of the text that names the program |
| `introduced_date` | The day it was introduced, in the state's own time. Where a legislature records a bill before its chamber introduces it (Hawaii's "Pending introduction", Montana's drafting steps, Utah's numbering), this is the day the chamber introduced it; where the record marks no introduction, it is the chamber's first step, which for a Missouri bill is the day it was prefiled |
| `sponsor` | Who introduced it, as printed |
| `cosponsors` | How many cosponsors |
| `committees` | The committees it was sent to |
| `stage` | How far it has got (see below) |
| `stage_date` | The day it reached that stage |
| `failed_vote` | A vote on passage that failed, if there was one |
| `latest_action_date`, `latest_action` | Its latest step, in the official wording |
| `law` | The law it became, if it did |
| `same_as` | An identical bill in the other chamber |
| `bill_url` | The legislature's own page for the bill |
| `text_version`, `text_date`, `text_url` | The newest text read, and where it is |
| `status_updated` | When the official record last changed |
| `retrieved` | The day the files were fetched, in US Eastern time |

Stages, in order: Introduced, Reported by committee, Passed the House / Passed the Senate, Passed
both chambers, Sent to the President (or Governor), Vetoed, Did not pass, Became law.

`Did not pass` means the bill is over: it died, and it did not become law. `tools/state.py` sets it
from the record, dated by the step that ended the bill, when that step is followed by nothing but the
session's end and either the record classifies it as `failure` and nothing else, or the record does
not classify it and its own words say the bill failed a vote to be introduced, died in a committee or
in conference, or was withdrawn by its author. Other failed steps (a committee's vote, an amendment,
an unfavorable report, or a failed step that later steps follow) do not end the bill.
Where the record has no such step, Claude sets it after reading. `read/outcomes.csv` holds one row for each such
bill: `bill_id`, `outcome`, `day`, `official_words`, `source_url` and `read_on`. The outcome is read on the
legislature's own page, and the page's words go into the row. The row also says how far the bill
got before it died (`reached`, one of the stages above), with the page's words for those steps
(`reached_words`), kept with the outcome; the tables do not carry it yet. The build sets the
bill's `stage` to the outcome and its `stage_date` to that day, and leaves the rest of the row,
including the latest step, as the official record has it. The build stops, with a plain message, if a row names a bill
that is not in the table, names a bill that became law, or leaves a field empty. The same file is
applied again on every refresh. The first row is Colorado SB 25-124, which the legislature's page
shows as lost: the two chambers passed different versions and the Senate adhered to its own.
It reached `Passed both chambers`.

## What works today

Every tool is run from this folder. `raw/` holds what was fetched and is not part of the table.

**Congress.** `tools/fetch_federal.py` fetches the official bulk files from GovInfo (the
Government Publishing Office; no key needed): a status file for every bill and the text of every
version. `tools/federal.py` reads them and writes `federal-bills.csv`.

The table starts with the 119th Congress. A Congress ends, and the next one begins, on 3 January of
each odd year (the Twentieth Amendment), so from that day the tools ask for the next Congress's
files too. The rows of a Congress that is over stay in the table, and its files are still asked
for: a bill passed in the last days can become law after the Congress ends, and the official
records are updated long afterward. GovInfo has no file for a kind of bill until it holds the first
one, so in the first 60 days of a new session a missing or empty file is named in the run's log and
does not stop it. After that, and for an older session at any time, it does.

On 15 November 2026 it read 19,962 bills of the 119th Congress and listed 42 that name the
program. Two of the 42 became law. All 42 have been read (`read/federal.csv`).

    python3 -I tools/fetch_federal.py raw/govinfo
    python3 -I tools/federal.py raw/govinfo federal-bills.csv

**The states.** Three steps.

1. `tools/find_state.py` asks Open States for bills whose text holds the phrase "340B", filed since
   1 January 2025. Open States is only the finder. It needs a free key, which is kept in a private
   file outside this folder and is never written here.
2. `tools/fetch_state_texts.py` then fetches each bill's newest text from the legislature's own
   site, unless the site's robots.txt bars it, and checks that the text names the program. It keeps the page as it came (`.src`) and its
   plain words (`.txt`). Illinois's site refuses programs and points them to its public file
   repository (ftp.ilga.gov), so its texts are fetched there. Run it again at any time: it skips what is settled. `--again` fetches
   everything afresh; `--reread` reads the kept pages again without fetching.
3. `tools/state.py` writes `state-bills.csv`, and `state-bills-not-listed.csv` for the bills that
   were found but are not listed, each with the reason.

On 15 November 2026 the finder returned 236 state bills; 220 are listed, in 43 states. On 3 December
2026, with each carried-over bill listed once, resolutions, amendments and drafting requests left out,
and two laws added from `known-bills.csv`, 206 state bills are listed, in 42 states.

**Bills the search does not return.** The search misses a bill entered before its start day
(Indiana enters bills in December for the next year's session) and a bill whose text it does not
hold (Virginia's texts, some of Oregon's). Where a reader finds such a bill, for example in the
ClinX laws table, it goes in `known-bills.csv` (`jurisdiction`, `session`, `bill`, `why`), and
`tools/find_state.py` asks Open States for it by its number. It is then checked and listed like any other.

**A bill carried over.** Hawaii's and Oklahoma's legislatures sit for two years, and a bill not
finished in the first year is carried into the second. The finder returns it once for each year.
Where two rows have the same place, number and title and their records start with the same step,
`tools/state.py` lists the bill once: the row whose record holds the most steps, or on a tie
the year it was filed in. The other row is written to `state-bills-not-listed.csv` with the name
of the row kept.

**A veto overridden.** When both chambers vote to override the governor's veto, the bill becomes
law on the day of the second vote, even where the record has no step called "became law".

**Which version is read.** A legislature links several papers for one bill: the bill as
introduced, substitutes, engrossed and enrolled copies, the act or chapter it became, and
side papers such as amendments, summaries and fiscal notes. The reader ranks them by name
(`VERSION_RANKS` in `tools/fetch_state_texts.py`): the law as passed first, then enrolled,
engrossed, substitute and introduced copies, with side papers last. It reads the newest one
that it can open. Where only an older paper, or an amendment, names 340B and the newest text
does not, the table says `earlier text` and names the paper that was read.

**Things that are not bills.** `not-bills.csv` lists what the finder returns that is not a
bill, with the reason: a committee report filed under a bill number, a resolution (which cannot
become law), an amendment offered to another bill, a request for a bill to be drafted. They are left out.

    python3 -I tools/find_state.py raw/openstates 2025-01-01
    python3 -I tools/fetch_state_texts.py raw/openstates raw/state-texts
    python3 -I tools/state.py raw/openstates raw/state-texts state-bills.csv state-bills-not-listed.csv

**Read with Claude.** `read/federal.csv` and `read/state.csv` hold, for each bill that has been
read, its role (`main`, `part` or `mention`), its kinds and one plain sentence on what it does
about 340B. Each row was written with Claude. Each state bill was read from the passages that
name 340B in the version the table names. Each row's `text_read` and `stage_read` give the text
and the stage it was read at. For each state bill that has been read, `state-texts-index.json`
keeps a passage that names the program in the text last fetched, which may be newer than the
one read. A law is written in the present tense and a bill as what it would do. A row drawn
from an amendment says so.

**The day a session ends.** Open States' day is often wrong: a planned day that a legislature
passed or never reached, or the end of formal sittings in a legislature that goes on sitting. A
wrong day can show a live bill as finished. `read/session-ends.csv` (`jurisdiction`, `session`,
`ends`, `basis`, `source_url`, `read_on`) holds the days Claude read on official pages, and
`tools/session_ends.py` puts them in the bills table and on the calendar. On 29 December 2026, 40
sessions were read. The refresh's report names each session that is over and has no row there.

**One table.** `tools/build.py` joins Congress, the states and what has been read into
`data/bills.csv` and `data/340b-bills.json`, and stops if a date, a link or a session's end is not
in the expected form.

    python3 -I tools/build.py

The tests in `tests/` check these rules and the tables they build, some of them on real answers
kept in `tests/raw/` (its README says what each is); the refresh runs them after the build.

    python3 -I -m unittest discover -s tests

## Federal notices

Laws are only part of the picture. Much of what changes for a 340B clinic or hospital in a given
year comes from federal agencies: a pilot program, a payment rate, a reporting duty, a form. All
of it is published in the Federal Register.

`tools/fetch_notices.py` asks the Federal Register's own data service (federalregister.gov/api,
run by the Office of the Federal Register and the Government Publishing Office; it needs no key)
for every document published since 1 January 2025 whose text holds "340B" or "256b", and saves
each document's text once. `tools/notices.py` then writes `data/notices.csv`, and the same rows in
`data/340b-notices.json`, one row per document.

The columns: `notice_id` (fr- and the Federal Register's document number), `document_number`,
`citation` (volume and page, such as 91 FR 48883), `type` (Rule, Proposed Rule, Notice or
Presidential Document), `action` (the agency's own label, such as "Final rule."), `agencies`,
`title`, `role`, `summary`, `names_program_in`, `text_mentions`, `quote`, `published`,
`comments_close`, `effective`, `dates` (the document's official words about its dates), `docket`,
`pages`, `notice_url`, `pdf_url` and `retrieved`. The JSON file also carries, for each document,
`dates_read`: the other days Claude read in it.

**"340B" is not always the drug program.** It is also an aircraft (the Saab 340B) and part of
other numbers. A document is listed only when its text also holds one of the phrases that go with
the drug program, such as "340B Program" or "340B covered entity"; the list is `PROGRAM` in
`tools/notices.py`. `not-notices.csv` names, after reading, any other document that is not about the
program. Everything left out is written to `notices-not-listed.csv` with the reason.

**Read with Claude.** `read/notices.csv` holds, for each document Claude has read, its `role` and
one plain sentence. The roles are the ones bills use: `main` (about 340B), `part` (a larger
document with a policy, a decision or a question on 340B, such as a Medicare payment rule that
sets what Medicare pays for 340B drugs) and `mention` (it names 340B in passing, such as in a
summary of public comments). A long rule can name 340B hundreds of times because it answers
comments; the sentence says what the rule decides. The program never writes the sentence. Until
Claude has read a new document it is listed with its official facts and no sentence, and it is
on the list in `needs-reading.csv`.

**Other dates.** The Federal Register gives three days for a document: published, comments close,
takes effect. A document often sets more: a deadline for a first report, the day a model starts.
`read/notice-dates.csv` holds those, read by Claude, each with the document's own words
(`words`). `tools/notices.py` checks that those words are in the document's text.

**The record of what was read from each text.** `notices-index.json` keeps, for each document,
how often its text names the program and the passage from the first place it does. A published
document does not change, so a machine that starts without the texts does not fetch them again.

    python3 -I tools/fetch_notices.py raw/notices 2025-01-01
    python3 -I tools/notices.py raw/notices data

On 15 November 2026 the search returned 41 documents. 38 are listed: 12 about 340B, 15 with a
part on it and 11 that only mention it. All 38 have been read. Three are not the drug program.

## The calendar

`tools/events.py` writes `data/events.csv`, and the same rows in `data/340b-events.json`, one
row per dated event:

- **Steps.** Every dated step in the official record of a listed bill that is one of:
  introduced, sent to committee, reported by committee, failed in committee, vote on passage,
  sent for signature, signed, vetoed, became law. The words are the legislature's own. For
  Congress the steps are the ones the Library of Congress marks with a code.
- **Hearings.** `tools/fetch_events.py` saves each state's list of hearings from Open States.
  A hearing is kept only where its agenda names a listed bill. In November 2026, with most
  legislatures out of session, none does yet.
- **Session days.** The day each legislature's session starts and ends, from Open States' list
  of sessions, and the day each Congress in the table ends. Where `read/session-ends.csv` has the
  session, the last day and its link are the ones read on an official page.
- **Report days.** The day a law or a budget sets for a state agency's or a covered entity's
  report, kind `report due`. They are kept in `read/report-dates.csv` (`event_id`,
  `day`, `jurisdiction`, `what`, `body`, `official_words`, `link`, `read_on`): Claude reads the
  day in the official source and copies its words into the row. The words are repeated in the
  calendar's `source` column. A yearly date is entered only when the saved law text itself states
  the day. Where a law says "before" a day, the row stands on the day before it, the last one in
  time, and says so. `tools/events.py` adds the file on every run and stops on a missing field or a name
  used twice.
- **Federal notices.** For each document in the notices table that is about 340B or has a part
  on it: the day it was published, the day comments close and the day it takes effect, as the
  Federal Register gives them, and the other days Claude read in the document. These rows
  have `FED` (federal agencies) as their `jurisdiction`, where Congress has `US`, and they name
  their document in `notice_id`. A document that only mentions 340B puts no date on the
  calendar.

The columns are `event_id`, `day`, `time`, `jurisdiction`, `kind`, `bill_id`, `bill`,
`notice_id`, `what`, `body`, `where`, `link`, `source` and `retrieved`. A row names a bill, or a
notice, or (for a session day) neither. The JSON file also says in plain words what
each kind means. `day` is the state's own day, and a hearing's `time` is in UTC. A step to or by
the governor carries the day its own words give, where the legislature logged it under another day. Nothing is
guessed: a step with no date is left out. A date can move, so the
link on every row goes to the legislature's own page.

    python3 -I tools/fetch_events.py raw/events 30
    python3 -I tools/events.py raw/openstates raw/events raw/govinfo data

## The daily refresh

`tools/refresh.sh` runs every step above in order: Congress, the states, the one table, federal
notices, the calendar. It then compares the new tables with the ones from before and says what changed.

    sh tools/refresh.sh

Every tool that fetches a file gives the same name, `ClinX Open Data Reader`, with the address of
the page that explains how ClinX reads public files (https://clinx.org/methods/). No tool here
calls itself a browser.

It is built to be run every day without leaning on anyone's site:

- **It asks only for what is new.** GovInfo's files are fetched only when GovInfo has a newer
  copy. A legislature's site is asked for a bill's text only when the bill is new or the
  legislature has posted a newer version. On a quiet day no legislature's site is asked at all.
  The Federal Register is asked for its list once a day, and for a document's text only the
  first time the document appears.
- **A site that refused the text check is not asked again** because a link changed, only after
  14 days.
- **A hearing stays on the calendar after its day.** Open States is asked for the last thirty
  days of hearings; an older one is carried over from the table, unless it was called off or
  its bill is no longer listed.
- **A refresh that looks broken stops.** `tools/changes.py` ends with an error when the new
  tables hold more than 5% fewer bills, notices or dates than before, or when a place that had bills has
  none. A legislature does not lose its bills overnight; a fetch that failed does.

What a run leaves behind:

- `raw/report.md`: the day's changes in words. New bills, bills that moved to another stage,
  bills with a newer text, new federal notices, new dates, dates that went away.
- `needs-reading.csv`: the bills and federal notices still to be read, each with the
  reason. (A notice is listed there under its own name, fr- and its number, with FED as its
  place and its link in the last column.) A bill nobody
  has read; a bill whose text is newer than the one that was read; a bill that became law after
  it was read, so its sentence is in the wrong tense; a text the site's robots.txt kept the job from
  fetching, for a person to open. The program never writes a bill's plain
  sentence. Until Claude has read a new bill it is listed with its title, stage and links, and
  no sentence.
- `state-texts-index.json`: which bill texts have been read, where each was read and the passage
  that names the program. It is kept here so that a machine starting from nothing does not ask
  every legislature for every bill again.

`read/federal.csv` and `read/state.csv` carry two columns for this, `text_read` and `stage_read`:
the text and the stage a bill had on the day Claude read it.

**The hosted job.** `.github/workflows/refresh.yml` runs the refresh on GitHub every morning. It
has three parts, each with only the permission it needs. The first fetches and checks, and can
read this repository but not change it. The second commits the new tables, and runs only when the
repository variable `RECORD_ENABLED` is set to `true`; until then a run changes nothing, and its
report and tables can be read on the run's own page. The third keeps one issue, "Daily refresh
failed": a run that fails or is stopped opens it, or adds to it if it is open, and the next run
that passes closes it (`tools/alert.sh`).
The Open States key is a repository secret named `OPENSTATES_KEY`. It is handed to the step that
asks Open States, and to a small first step that only looks whether it is set, and is never
printed. A run without the key says so and stops, fetching nothing and reporting no failure.

**Checks.** `.github/workflows/checks.yml` runs on every pull request, with no key and no outside
site: every Python file compiles, `tools/build.py` makes exactly the tables committed in `data/`,
the tests pass, and `tools/changes.py` finds nothing lost against the base branch's tables.

The first whole run on one machine, on 15 November 2026, took eleven minutes and found nothing
changed since that morning.

## Checked against the states' own pages

The tests above compare the tables with themselves. `tools/official_check.py` compares them with
the legislatures' own pages. Each day it reads up to twelve state bills' pages, at most two from one
site, so that every bill it can read comes round within two weeks. On each page it finds the list
of actions with its own reading, without the rules in `tools/state.py`, and asks: is
the newest action the table's latest action? Do its words say the bill ended (died, indefinitely
postponed, vetoed...) or became law, and does the table's stage say the same? Are the table's
introduced date and stage date among the page's actions, and if the table says the bill became law
or was vetoed, does an action say so? A newer action posted in the last few days is not held
against the table.

    python3 -I tools/official_check.py                        # today's bills
    python3 -I tools/official_check.py --bills mn-20252026-hf4466

Each bill agrees, differs, or could not be told (with the reason, never counted as agreeing).
It reads 14 states' sites: Colorado, Florida, Illinois, Iowa, Kansas, Kentucky, Massachusetts,
Michigan, Minnesota, New Hampshire, North Carolina, Pennsylvania, West Virginia and Wisconsin. Kansas
shows its list of actions only in a browser, so there only the bill's status (died, law, or
neither) is compared with the stage, and the dates are not checked. Illinois asks programs to use its
public file repository (ftp.ilga.gov, copied from its site every night), so its bills are read there.
The other states are not checked. Some refuse readers like this one or ask robots to stay away, some show their
actions only in a browser or a PDF, and some print dates without the year. The list is at the
top of the script and at the end of every report.

Two kinds of error it cannot see: a bill that ended only because its session closed, where the page
names no end, and wording it does not know (Massachusetts sends a bill to a study order).

`.github/workflows/official-check.yml` runs it every day and keeps one issue, "Official records
differ from the table". A difference opens it, or adds the day's report to it. The bills it lists
are read again every day, so it closes only when the page and the table agree. A day when fewer
than half the pages could be read, or the check did not run, is added to it as well. While a
difference stands, the run ends failed.

## How a bill's text is read

A legislature's page is made for people, not for programs, so a few plain rules turn it into words:

- **Line numbers** printed down the margin are dropped, so a passage reads as prose. A number is
  taken for a line number only when it carries on the count from the line before. A number the
  bill itself starts a line with, such as "30 days", stays.
- **A non-breaking space** in a bill's title or in the name of a version is written as an ordinary space.
- **The page's alphabet** is the one the page declares. Some older pages are not in today's usual
  one; reading them the wrong way would break a section sign or a dash.
- **Other things on the page**, such as a menu or a summary above the bill, are cut where the page
  is known to carry them (New York).
- **"340B" as some other number** does not count. Hawaii has a chapter 340B of its own statutes;
  a bill that only lists it among chapter numbers is not listed.
- **Massachusetts filing dockets** (HD and SD numbers) are left out where the same bill is listed
  under its bill number.

## What the table does not hold yet

- For state bills: the committees, the law a bill became, and the identical bill in the other
  chamber. These are blank.
- For state bills: the stage comes from Open States' reading of the official record of steps, and so
  does the session's end where `read/session-ends.csv` has no row for the session. The latest step is in the legislature's own words.
- One state bill has not been read, so it carries no role, kinds or plain sentence:
  California's site does not allow its text to be fetched.
- Hearings in Congress are not on the calendar yet.
- California's site does not allow the text check, so its bill is listed from its title and
  summary only.
- Hawaii and Oklahoma carry a bill over from one year to the next; such a bill is listed once (see "A bill carried over").
- A new bill in Oklahoma, Tennessee or Texas that names the program only in its text is not listed:
  the job may not read the text, so the bill waits in `needs-reading.csv` for a person.
- A few passages keep what the page prints between lines, such as a page footer.

## What is not built yet

- **Hearings in Congress.**

## Licence

The code in `tools/` is under the [MIT licence](LICENSE). The tables in `data/` and `read/`, and
the working tables beside them, are under [Creative Commons Attribution 4.0](LICENSE-DATA). Bill
titles, the legislatures' own wording of each step and the passages quoted from bill texts are
public records; no rights in them are claimed.
