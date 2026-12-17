# Real answers, kept as test material

A few whole answers from the sources, so the tests can run the real tools on real records
with no key and no network. `tests/test_raw_answers.py` reads them. No value was changed; the Open States
files are laid out one field to a line.

## openstates/

One bill per file: the bill object as Open States (v3.openstates.org/bills, with actions, sources,
sponsorships, versions, documents and other titles) answered it to `tools/find_state.py` on
16 December 2026, taken whole from the saved finder pages. The test puts them on one finder page and
reads them with the same functions `tools/state.py` uses.

| File | What it shows |
| --- | --- |
| wy-2026-hb179 | Steps given as UTC moments, taken in the Wyoming evening: each keeps its local day. Failed introduction. |
| ks-20252026-sb68 | Kansas: died in committee (a step classified as failure) at the end of the two-year session. |
| fl-2026-sb886 | Florida: filed in December, introduced in January, died in committee. |
| wi-2025-sb50 | Wisconsin: failed to pass under the session's closing resolution; UTC midnight steps. |
| nh-2025-sb253 | New Hampshire: killed on the floor after a committee failure. Its first step is dated 23 January and says "Introduced 01/09/2025". |
| ms-2025-sb2751 | Mississippi: "Died In Committee", a step with no classification. |
| ar-2025-sb86 | Arkansas: withdrawn by its author, then only the session's end. |
| ny-20252026-s371 | New York: passed the Senate, died in the Assembly at the end of the first year, passed the Senate again. |
| ok-2025-hb2048 | Oklahoma: vetoed, then the veto overridden by both chambers. |
| ok-2025-sb1063, ok-2026-sb1063 | Oklahoma: one bill carried over, found once for each session. |
| mn-20252026-hf4466 | Minnesota: "HF indefinitely postponed" after the Senate's bill was taken in its place. |
| ri-2025-hb5634 | Rhode Island: signed by the governor. |
| mn-20252026-hf3756 | Minnesota: introduced and referred to a committee, nothing since. |

## govinfo/

Files from the GovInfo bulk zips fetched by `tools/fetch_federal.py` on 16 December 2026
(BILLSTATUS-119-hr.zip, BILLSTATUS-119-s.zip and BILLS-119-1-hr.zip), taken out whole. The test
puts them back into zips of the same names and runs `tools/federal.py` on them.

| File | What it shows |
| --- | --- |
| BILLSTATUS-119hr44.xml, BILLS-119hr44ih.xml | A bill that names the program in its title, its summary and its text. |
| BILLSTATUS-119hr2197.xml, BILLS-119hr2197ih.xml | A bill that names it in its title and its text. |
| BILLSTATUS-119s4138.xml | A small bill that became law (Public Law 119-80): every step from introduction to signing. It does not name the program, so it is not listed. |

These files were checked for anything that looks like a key before they were kept.
