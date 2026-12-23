"""Rank saved jobs by fit. Used by `./jh rank`.

Two signals:
- stack coverage (free, offline): share of the tech terms an ad names that your CV also has,
  plus the most years of experience the ad asks for.
- fit 0-10 (Claude): a judgment against data/profile.md, done in one batch for many jobs,
  either by pasting a prompt into Claude or via the API. Saved in state/fit.json.
"""
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path

import ats
import tailor
from home import DATA, OUT, STATE
from sources import dedup_key, short_id

ROOT = Path(__file__).parent
FIT = STATE / "fit.json"

# TODO: say the candidate's name, not "he", once setup asks for it (also tailor.build_prompt, jh apply)
PROMPT = """You rate how well each job fits one candidate, 0-10. Score mainly on the tech stack:
how much of what the role uses day to day (languages, engines, frameworks, tools, domain) he has
actually worked with. His profile's "Tech stack" section gives levels: comfortable > used >
basics; anything not listed he has not used. A core stack he only has basics in is a gap. Then lower the score for hard requirements
he lacks: years of experience, seniority, a required degree. Be strict:
9-10 = his stack matches and he'd likely get an interview; 5 = partial stack, a stretch;
0-3 = mostly a stack he hasn't used, or far too senior. Interests alone don't raise a score.

Reply with only a JSON list, one object per job, same ids:
[{"id": "<job id>", "fit": <0-10>, "reason": "<one short sentence: the deciding factor>"}]
"""


def load_jobs(n):
    path = STATE / "jobs.jsonl"
    if not path.exists():
        raise SystemExit("No jobs yet. Run `./jh fetch`, or `./jh sync` to get the GitHub runner's jobs.")
    import fetch
    keep = fetch.make_filter(fetch.load_config()["filters"])  # today's rules, also for older jobs
    jobs, hidden = {}, load_closed()
    for line in path.read_text().splitlines():
        j = json.loads(line)
        if j["url"] not in hidden and keep(dict(j)):
            jobs[dedup_key(j)] = j  # same job from two boards (or saved twice): keep the latest
    recent = list(jobs.values())[-n:]
    # Jobs you've tailored stay on the board even if the shared list no longer has them (a pull
    # can replace state/ with the GitHub runner's copy) or today's filters would drop them.
    listed = {dedup_key(j) for j in recent}
    for f in sorted(OUT.glob("*/job.json")):
        j = json.loads(f.read_text())
        if dedup_key(j) not in listed and j["url"] not in hidden:  # hidden: applied, folder kept
            recent.append(j)
            listed.add(dedup_key(j))
    return recent


def cv_text():
    bank = tailor.load_bank()
    parts = [tailor.latex_plain(x) for x in bank["summaries"].values()]
    parts += [tailor.latex_plain(i["latex"]) for i in bank["item"] + bank["project"]]
    # NOTE: hidden awards count too; they're true, just not on the page
    parts += [tailor.latex_plain(x) for x in tailor.bank_sections({**bank, "award": [
        {**a, "hidden": False} for a in bank.get("award", [])]}).values()]
    parts.append(cv_skills())
    parts.append((DATA / "profile.md").read_text())
    return "\n".join(parts)


YEARS = re.compile(r"(?<![\d.])(\d{1,2})\s*\+?\s*(?:(?:-|–|to|till)\s*\d{1,2}\s*)?(?:years?|yrs?|års?|år)\b", re.I)


def years_asked(text):
    """Largest 'N years' figure in the ad (0 if none). Rough: also catches 'founded 20 years ago'."""
    nums = [int(m.group(1)) for m in YEARS.finditer(text) if int(m.group(1)) <= 15]
    return max(nums, default=0)


def stack_levels():
    """{'comfortable': 'C++, ...', 'used': ..., 'basics': ...} from the Tech stack section of profile.md."""
    text = (DATA / "profile.md").read_text()
    return {m.group(1).lower(): m.group(2) for m in
            re.finditer(r"^- (comfortable|used|basics):\s*(.+)$", text, re.M | re.I)}


def coverage(job, cv):
    """(sort score 0-1 or None, matched, wanted, missing terms). With a Tech stack section in
    profile.md, only comfortable + used count as matches and basics are marked; without one,
    anything in the CV text counts. The score is smoothed, (matched + 1) / (wanted + 2), so an
    ad naming one term you have (1/1 = 67%) doesn't outrank one naming five (5/5 = 86%)."""
    levels = stack_levels()
    have = levels.get("comfortable", "") + ", " + levels.get("used", "") if levels else cv
    gaps, wanted = ats.keyword_gaps(job["text"], have)
    if not wanted:
        return None, 0, 0, gaps
    basics = levels.get("basics", "")
    gaps = [f"{g} (basics)" if basics and ats.has_term(g, basics) else g for g in gaps]
    matched = len(wanted) - len(gaps)
    return (matched + 1) / (len(wanted) + 2), matched, len(wanted), gaps


CLOSED = STATE / "closed.json"  # ads `./jh clean` found closed: url -> when and why


def load_closed():
    return json.loads(CLOSED.read_text()) if CLOSED.exists() else {}


APPLIED = STATE / "applied.json"  # jobs you marked applied (`a` in the UI): url -> when; `clean` hides them


def load_applied():
    return json.loads(APPLIED.read_text()) if APPLIED.exists() else {}


def load_fit():
    return json.loads(FIT.read_text()) if FIT.exists() else {}


def write_json(path, data, **kw):
    """Write to a temp file, then rename: the file is never half-written."""
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, **kw))
    os.replace(tmp, path)


def save_fit(answers):
    """One entry per job id; 'at' lets `./jh sync` keep the newest rating when merging."""
    fit = load_fit()
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for a in answers:
        fit[str(a["id"])] = {"fit": a["fit"], "reason": a.get("reason", ""), "at": now}
    write_json(FIT, dict(sorted(fit.items())), indent=1)
    return fit


def cv_skills():
    """The CV's Skills section as text, from bank.toml's [[skill]] tables."""
    return "\n".join(f"{tailor.latex_plain(k['label'])}: " + ", ".join(k["items"]).replace("\\#", "#")
                     for k in tailor.load_bank().get("skill", []))


def batch_prompt(jobs):
    lines = ["# Candidate", (DATA / "profile.md").read_text(), "## CV skills", cv_skills(), "# Jobs"]
    for j in jobs:
        lines.append(f"## id: {short_id(j)}\n{j['title']} | {j['company']} | {j['location']}\n{j['text'][:1500]}")
    return "\n\n".join(lines)


def score(jobs, max_fetch=30, chunk=20):
    """Add stack (0-100 or None), missing, and, if Claude is reachable (tailor.backend), fit (0-10) + reason to
    each job, in place. Used by every fetch run. Returns a note for the report, or ''."""
    import crawl
    for j in [j for j in jobs if len(j["text"]) < 300 and j["url"]][:max_fetch]:
        try:  # list APIs without descriptions (Workday, SmartRecruiters): read the job page
            j["text"] = crawl.fetch_posting(j["url"]).get("text") or j["text"]
        except Exception:
            pass
    cv = cv_text()
    for j in jobs:
        cov, matched, wanted, gaps = coverage(j, cv)
        j["stack"], j["stack_n"], j["missing"] = (None if cov is None else round(cov * 100)), f"{matched}/{wanted}", gaps
    if not tailor.backend():
        return "Fit scores need Claude Code or the ANTHROPIC_API_KEY secret; only stack coverage is shown."
    try:
        fit = {}
        for i in range(0, len(jobs), chunk):
            fit = save_fit(parse_reply(tailor.ask_claude(PROMPT, batch_prompt(jobs[i:i + chunk]))))
        for j in jobs:
            f = fit.get(short_id(j), {})
            j["fit"], j["reason"] = f.get("fit"), f.get("reason", "")
        return ""
    except Exception as e:  # scoring must never cost you the job list
        return f"Fit scoring failed ({type(e).__name__}: {e}); only stack coverage is shown."


def parse_reply(text):
    return json.loads(text[text.find("["): text.rfind("]") + 1])


LAST = STATE / "last_rank.json"  # row number -> job id, so `./jh show 3` works


def _style(code):
    on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    return (lambda s: f"\033[{code}m{s}\033[0m") if on else (lambda s: s)


BOLD, DIM, GREEN, YELLOW, RED = (_style(c) for c in ("1", "2", "32", "33", "31"))


def _cut(s, width):
    s = " ".join(str(s).split())
    return s if len(s) <= width else s[: width - 1] + "…"


def _grade(value, good, ok):
    """Colour a cell by how good the number is."""
    return GREEN if value >= good else YELLOW if value >= ok else RED


def rows(jobs):
    """(fit, coverage, job, gaps, years, reason, matched, wanted) per job, best first. -1 = not rated."""
    cv, fit = cv_text(), load_fit()
    out = []
    for j in jobs:
        cov, matched, wanted, gaps = coverage(j, cv)
        f = fit.get(short_id(j), {})
        out.append((f.get("fit", -1), cov if cov is not None else -1, j, gaps, years_asked(j["text"]),
                    f.get("reason", ""), matched, wanted))
    # Claude's 0-10 fit where there is one, else stack coverage on the same 0-10 scale. Sorting rated
    # jobs above all unrated ones put every freshly fetched (and rated) job on top, however weak.
    out.sort(key=lambda r: (r[0] if r[0] >= 0 else r[1] * 10, r[1]), reverse=True)
    return out


def table(jobs):
    rows_ = rows(jobs)

    width = shutil.get_terminal_size((120, 20)).columns
    company_w, location_w, id_w = 18, 18, 18
    fixed = 3 + 2 + 5 + 2 + 5 + 2 + 3 + 2 + company_w + 2 + location_w + 2 + id_w  # every column but title
    title_w = max(24, width - fixed - 2)
    head = (f"{'#':>3}  {'fit':>5}  {'stack':>5}  {'yrs':>3}  {'title':<{title_w}}  "
            f"{'company':<{company_w}}  {'location':<{location_w}}  {'id':<{id_w}}")
    print(BOLD(head))
    print(DIM("─" * min(width, len(head))))
    for n, (f, cov, j, gaps, yrs, reason, matched, wanted) in enumerate(rows_, 1):
        fit_s = _grade(f, 7, 5)(f"{f:>2}/10") if f >= 0 else DIM(f"{'-':>5}")
        stack_s = _grade(cov, 0.75, 0.5)(f"{f'{matched}/{wanted}':>5}") if wanted else DIM(f"{'-':>5}")
        yrs_s = (RED if yrs >= 3 else str)(f"{yrs:>3}") if yrs else DIM(f"{'-':>3}")
        print(f"{n:>3}  {fit_s}  {stack_s}  {yrs_s}  {_cut(j['title'], title_w):<{title_w}}  "
              f"{_cut(j['company'], company_w):<{company_w}}  {_cut(j['location'] or '-', location_w):<{location_w}}  "
              f"{DIM(_cut(short_id(j), id_w))}")
        indent = " " * 24  # under the title column
        if reason:
            print(indent + _cut(reason, width - 24))
        if gaps:
            print(indent + DIM(_cut("missing: " + ", ".join(gaps), width - 24)))
    LAST.parent.mkdir(exist_ok=True)
    LAST.write_text(json.dumps([short_id(r[2]) for r in rows_]))
    print(DIM(f"\n{len(rows_)} jobs. Read one: ./jh show <#>   Apply: ./jh prompt <#>"))
    if all(r[0] < 0 for r in rows_):
        print(DIM("fit = Claude's 0-10 rating: ./jh rank --prompt (free) or ./jh rank --ai"))
