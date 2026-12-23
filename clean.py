"""Take closed ads off the board: `./jh clean` (or `c` in the UI).

Closed means: the page is gone (404/410), the site sends you elsewhere (We Work Remotely
redirects closed ads to its front page), or the deadline has passed (Platsbanken's
application_deadline, or validThrough in the page's JobPosting data). Anything it can't
tell (blocked, timeouts, JavaScript-only pages, HN comments) stays on the board.

Closed ads are hidden, not deleted: they're listed in state/closed.json, which
rank.load_jobs skips, so `./jh sync` can't bring them back. Delete a line there to
restore one. Jobs you've tailored are checked too; when one closes, its out/<job>/ folder
(CV, letter, PDFs) is deleted.
"""
import concurrent.futures as cf
import datetime as dt
import json
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

import crawl
import rank
from sources import UA, get, html_to_text

DELAY = 1.0  # seconds between requests to the same site
BOARD_SOURCES = {"gh", "lever", "ashby", "tt", "sr", "workable", "recruitee", "personio", "breezy",
                 "workday", "eightfold"}
# ponytail: English/Swedish/German phrases; add one when a site's closed page slips through
GONE = re.compile(r"no longer (available|accepting|active|open)|(job|position|posting) (has )?(expired|been filled|closed)"
                  r"|job (was )?not found|annonsen (har tagits bort|är inte längre)|tjänsten är tillsatt"
                  r"|nicht mehr (verfügbar|aktiv)", re.I)


def live_board_ids():
    """company -> ids currently on its job board. The board's own feed is the truth, so closed
    ads on pages that still load (Workday, other JavaScript sites) get caught. Boards that fail stay out."""
    import fetch
    live = {}
    for b in fetch.load_config().get("board", []):
        try:
            live[b["name"]] = {j["id"] for j in fetch.board(b)}
        except Exception:
            pass
    return live


def _date(text):
    """The date in a validThrough / application_deadline value, or None."""
    m = re.match(r"\d{4}-\d{2}-\d{2}", text or "")
    return dt.date.fromisoformat(m.group()) if m else None


def _open_page(url):
    """(status, final URL, body); HTTP errors come back as a status."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""


def _moved_away(url, final):
    """Redirected to a shorter path (front page, job list): the ad's own page is gone.
    http -> https, a trailing slash or /sv/ added in front don't count."""
    a = urllib.parse.urlparse(url).path.rstrip("/")
    b = urllib.parse.urlparse(final).path.rstrip("/")
    return a != b and len(b) < len(a)


def check(job, today=None):
    """('closed', why) | ('open', '') | ('unknown', why)."""
    today = today or dt.date.today()
    if job["source"] == "hn":
        return "unknown", "HN comments don't close"
    if job["source"] == "himalayas":  # its pages answer scripts with 403; its search API doesn't
        # ponytail: an ad missing from a title+company search counts as closed; use --dry-run to spot misses
        try:
            q = urllib.parse.urlencode({"q": f"{job['title']} {job['company']}"})
            hits = get(f"https://himalayas.app/jobs/api/search?{q}").get("jobs", [])
        except Exception as e:
            return "unknown", type(e).__name__
        listed = {h.get("guid") or h.get("applicationLink") for h in hits}  # how sources.himalayas builds the id
        return ("open", "") if job["id"].split("-", 1)[1] in listed else ("closed", "no longer on Himalayas")
    try:
        if job["source"] == "jobtech":
            try:
                ad = get(f"https://jobsearch.api.jobtechdev.se/ad/{job['id'].split('-', 1)[1]}")
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    return "closed", "removed from Platsbanken"
                return "unknown", f"HTTP {e.code}"
            if ad.get("removed"):
                return "closed", "removed from Platsbanken"
            end = _date(ad.get("application_deadline"))
            return ("closed", f"deadline was {end}") if end and end < today else ("open", "")
        if not job["url"]:
            return "unknown", "no URL"
        if not crawl.allowed(job["url"]):
            return "unknown", "robots.txt"
        status, final, body = _open_page(job["url"])
    except Exception as e:  # timeout, DNS: try again next time
        return "unknown", type(e).__name__
    if status in (404, 410):
        return "closed", f"page gone ({status})"
    if status != 200:
        return "unknown", f"HTTP {status}"
    if _moved_away(job["url"], final):
        return "closed", "ad redirects elsewhere"
    ends = [d for d in map(_date, re.findall(r'"validThrough"\s*:\s*"([^"]+)"', body)) if d]
    if ends and max(ends) < today:
        return "closed", f"deadline was {max(ends)}"
    if GONE.search(html_to_text(body)[:5000]):  # top of the page, not "similar jobs" further down
        return "closed", "page says it's closed"
    return "open", ""


key = lambda j: j["url"] or j["id"]


def ads(tailored):
    """Every ad not hidden yet, copies included. The board shows one row per title and company
    (rank.load_jobs), so checking only that row let an older copy take its place once it closed."""
    hidden = rank.load_closed()
    out = {}
    f = rank.STATE / "jobs.jsonl"  # NOTE: a new user has none until the first fetch
    for line in (f.read_text() if f.exists() else "").splitlines():
        if line.strip() and (j := json.loads(line))["url"] not in hidden:
            out[key(j)] = j
    for j in tailored:  # tailored jobs are checked even if hidden: an old run may have kept their folder
        out.setdefault(key(j), j)
    return list(out.values())


def run(dry_run=False):
    made = [(json.loads(f.read_text()), f.parent) for f in (rank.OUT).glob("*/job.json")]
    folders = {key(j): d for j, d in made}  # by URL: deleting one copy's folder never touches the other's
    jobs = ads([j for j, _ in made])
    live = live_board_ids()

    results, rest = [], []
    for j in jobs:
        if j["source"] in BOARD_SOURCES and j["company"] in live:
            # ponytail: Workday/Eightfold feeds stop at 400/200 jobs; a huge employer could look closed
            gone = j["id"] not in live[j["company"]]
            results.append((j, "closed" if gone else "open", "no longer on its job board" if gone else ""))
        else:
            rest.append(j)

    by_site = defaultdict(list)
    for j in rest:
        by_site["jobtech" if j["source"] == "jobtech" else urllib.parse.urlparse(j["url"]).netloc].append(j)
    print(f"Checking {len(jobs)} ads ({len(results)} against their job board, {len(rest)} on {len(by_site)} sites)...")

    def one_site(site_jobs):  # one site at a time, politely; sites in parallel
        out = []
        for i, j in enumerate(site_jobs):
            if i:
                time.sleep(DELAY)
            out.append((j, *check(j)))
        return out

    with cf.ThreadPoolExecutor(8) as pool:
        results += [r for site in pool.map(one_site, by_site.values()) for r in site]
    gone = [(j, why) for j, state, why in results if state == "closed"]
    unknown = sum(state == "unknown" for _, state, _ in results)
    for j, why in gone:
        d = folders.get(key(j))
        print(f"  closed: {j['title'][:60]} | {j['company'][:25]} ({why})" + (f" -> deletes out/{d.name}/" if d else ""))
    applied = rank.load_applied()
    print(f"{len(gone)} closed, {len(results) - len(gone) - unknown} open, {unknown} couldn't be checked."
          + (f" {len(applied)} you applied to come off the board too." if applied else ""))
    if dry_run or not (gone or applied):
        return gone
    closed = rank.load_closed()
    today = dt.date.today().isoformat()
    closed.update({j["url"]: {"on": today, "why": why, "title": j["title"]} for j, why in gone if j["url"]})
    # applied: off the board for good; the folder stays (it's what you sent) until the ad closes
    closed.update({u: {"on": today, "why": "applied", "title": a["title"]} for u, a in applied.items()
                   if u.startswith("http")})
    rank.write_json(rank.CLOSED, dict(sorted(closed.items())), indent=1)
    # NOTE: applied.json stays: it is the application tracker (./jh applied), not just a board filter
    for j, _ in gone:  # CV, letter, prompt, reply, PDFs: everything made for that ad
        if d := folders.get(key(j)):
            shutil.rmtree(d)
    print("Hidden from the board; closed ads' out/ folders deleted. To bring one back, delete its entry in state/closed.json.")
    return gone
