"""Ask a site for one file, the same way in every fetch tool here.

    status, words = web.get(address, saved)

In plain words: curl fetches the address into `saved` and the answer's status code is returned
(0 when no answer came), with curl's own words when something went wrong. Each tool decides what
to do with each answer; this only does the asking.

* Every request has a time limit, and gives the same name (AGENT) saying who is asking.
* No answer, a time out, a transfer broken half way, or a server error (5xx) is tried again, up to
  three tries in all, with a wait before each new try. The waits are longer than any tool's own
  pause between requests to a site, so that pause holds between tries too.
* A refusal (401, 403 or 429) is never asked again: the site said no.
* The answer is written to a side name and moved to `saved` only when it arrived whole, so a
  failed try never leaves half a file there.
* `header` (for example a key) is handed to curl on its standard input, never on the command line,
  and is never printed.
* `since` is a file already held: the site is asked for the file only if its copy is newer, and the
  new file keeps the site's own time. When it is not newer, 304 is returned and `saved` is left as
  it was.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

# The name every fetch tool here gives: who is asking, and where to read about it.
AGENT = "ClinX Open Data Reader (+https://clinx.org/methods/)"
WAITS = (10.0, 30.0)  # seconds before the second and the third try
REFUSED = (401, 403, 429)
# A server that leaves the certificate between its own and the trusted root out of its answer, which a
# Mac finds by itself and Linux does not. It is handed to curl here; every certificate is still checked.
CERTIFICATES = {"ftp.ilga.gov": Path(__file__).resolve().parent / "certs" / "sectigo-ov-r40.pem"}


def get(url: str, saved: Path, *, params=(), header: str = "", since: Path | None = None, limit: int = 120) -> tuple[int, str]:
    """Fetch one address into `saved`. Return (status, curl's words); status 0 means no answer."""
    saved = Path(saved)
    part = saved.with_name(saved.name + ".part")
    command = ["curl", "-sS", "-L", "--max-time", str(limit), "-A", AGENT, "-o", str(part), "-w", "%{http_code}"]
    if urlsplit(url).netloc in CERTIFICATES:
        command += ["--cacert", str(CERTIFICATES[urlsplit(url).netloc])]
    if header:
        command += ["-H", "@-"]
    if since is not None:
        command.append("-R")
        if Path(since).exists():
            command += ["-z", str(since)]
    if params:
        command.append("-G")
        for name, value in params:
            command += ["--data-urlencode", f"{name}={value}"]
    command.append(url)
    for attempt in range(len(WAITS) + 1):
        if attempt:
            time.sleep(WAITS[attempt - 1])
        part.unlink(missing_ok=True)
        got = subprocess.run(command, input=header + "\n" if header else "", capture_output=True, text=True, check=False)
        answer = got.stdout.strip()
        status = int(answer) if answer.isdigit() and got.returncode == 0 else 0
        words = got.stderr.strip().split("\n")[0][:200]
        if status == 0 or status >= 500:
            continue
        break
    if 200 <= status < 300 and since is not None and Path(since).exists() and not (part.exists() and part.stat().st_size):
        status, words = 304, "not newer than the copy held"
    if 200 <= status < 300:
        part.replace(saved) if part.exists() else saved.write_bytes(b"")
    part.unlink(missing_ok=True)
    return status, words or (f"answered {status}" if status not in (200, 304) else "")
