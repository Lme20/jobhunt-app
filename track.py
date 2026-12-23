"""Jobs you applied to: when, who to write to, where each one stands, and when to follow up.

state/applied.json (url -> entry) is the record. `a` in the UI, the web UI and `./jh applied ID`
add to it; `./jh applied` lists it; `./jh followup ID` opens a follow-up email as a draft.
An entry keeps what the follow-up needs (title, company, contacts, language), so it still works
after `./jh clean` has hidden the ad and deleted its folder.
"""
import datetime as dt
import re
import urllib.parse

import rank

FOLLOW_UP_DAYS = 14
STATUSES = ("applied", "interview", "offer", "rejected", "withdrawn")  # NOTE: only "applied" gets reminders
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def key(j):
    return j.get("url") or j["id"]


def contacts(j):
    """Who to write to: the address the ad says to apply to, then any other address in the ad.
    No-reply and generic job-board addresses are left out."""
    import json
    import tailor
    found = []
    answer = tailor.out_path(j) / "answer.json"
    if answer.exists():
        found.append(((json.loads(answer.read_text()).get("how_to_apply") or {}).get("to") or "").strip())
    found += EMAIL.findall(j.get("text", ""))
    bad = re.compile(r"no-?reply|donotreply|example\.|\.(png|jpe?g|gif|svg)$", re.I)
    return list(dict.fromkeys(e.rstrip(".").lower() for e in found if EMAIL.fullmatch(e.rstrip(".")) and not bad.search(e)))


def mark(j, on=None):
    """Record j as applied (keeps an existing entry). Returns the entry."""
    import tailor
    applied, k = rank.load_applied(), key(j)
    if k not in applied:
        applied[k] = {"on": on or dt.date.today().isoformat(), "title": j["title"], "company": j.get("company", ""),
                      "id": j["id"], "status": "applied", "contacts": contacts(j),
                      "lang": tailor.ad_language(j.get("text", ""))}
        rank.write_json(rank.APPLIED, applied, indent=1)
    return applied[k]


def unmark(j):
    applied = rank.load_applied()
    if applied.pop(key(j), None) is not None:
        rank.write_json(rank.APPLIED, applied, indent=1)


def backfill():
    """Entries marked before the tracker existed: add company, contacts and language from the saved ad."""
    import tailor
    applied, changed = rank.load_applied(), False
    for k, a in applied.items():
        if "contacts" in a:
            continue
        try:
            j = tailor.load_job(a.get("id") or k)
        except (SystemExit, Exception):  # NOTE: the ad may be gone; keep what the entry has
            continue
        a.update(company=a.get("company") or j.get("company", ""), id=j["id"], status=a.get("status", "applied"),
                 contacts=contacts(j), lang=tailor.ad_language(j.get("text", "")))
        changed = True
    if changed:
        rank.write_json(rank.APPLIED, applied, indent=1)


def toggle(j):
    """For the UI's `a` key: applied <-> not applied. Returns True when it is now applied."""
    if key(j) in rank.load_applied():
        unmark(j)
        return False
    mark(j)
    return True


def update(k, **fields):
    applied = rank.load_applied()
    applied[k].update(fields)
    rank.write_json(rank.APPLIED, applied, indent=1)
    return applied[k]


def find(arg):
    """An applied entry by job id, URL, or a word from its title or company. -> (key, entry)."""
    applied = rank.load_applied()
    hits = [(k, a) for k, a in applied.items() if arg in (k, a.get("id"))]
    if not hits:
        hits = [(k, a) for k, a in applied.items()
                if arg.lower() in f"{a.get('title', '')} {a.get('company', '')}".lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit(f"No applied job matches {arg!r}. See them with ./jh applied")
    raise SystemExit(f"{len(hits)} applied jobs match {arg!r}: " + "; ".join(a["title"] for _, a in hits))


def days_since(a, today=None):
    return ((today or dt.date.today()) - dt.date.fromisoformat(a["on"])).days


def due(applied=None, today=None):
    """Entries to follow up on now: still "applied", never followed up, sent FOLLOW_UP_DAYS or more
    ago, and with someone to write to."""
    applied = rank.load_applied() if applied is None else applied
    return {k: a for k, a in applied.items()
            if a.get("status", "applied") == "applied" and not a.get("followed_up")
            and a.get("contacts") and days_since(a, today) >= FOLLOW_UP_DAYS}


def reminder():
    """One line for fetch/sync and the UI, or "" when nothing is due."""
    n = len(due())
    return f"{n} application{'s' if n > 1 else ''} to follow up on (2 weeks, no answer): ./jh applied" if n else ""


def table(applied=None, today=None):
    applied = rank.load_applied() if applied is None else applied
    if not applied:
        print("No applications yet. Mark one with ./jh applied ID (or `a` in the UI).")
        return
    soon = due(applied, today)
    for k, a in sorted(applied.items(), key=lambda kv: kv[1]["on"], reverse=True):
        n = days_since(a, today)
        status = a.get("status", "applied")
        if k in soon:
            note = f"FOLLOW UP: ./jh followup {a.get('id') or k}"
        elif a.get("followed_up"):
            note = f"followed up {a['followed_up']}"
        elif status == "applied" and not a.get("contacts"):
            note = "no contact in the ad"
        elif status == "applied":
            note = f"follow up in {FOLLOW_UP_DAYS - n} days"
        else:
            note = ""
        print(f"{a['on']}  {n:>3}d  {status:<9}  {a['title'][:45]:<45}  {a.get('company', '')[:22]:<22}  {note}")
    print(f"\nStatus: ./jh applied ID --status {'|'.join(STATUSES[1:])}")


def followup_text(a, name):
    """(subject, body) of a short, polite follow-up in the language of the ad."""
    on = dt.date.fromisoformat(a["on"])
    if a.get("lang") == "sv":
        import tailor
        d = f"{on.day} {tailor.MONTHS_SV[on.month - 1]}"
        return (f"Min ansökan: {a['title']}",
                f"Hej,\n\nJag sökte tjänsten som {a['title']} den {d} och undrar om det finns något nytt "
                f"i rekryteringen. Jag är fortfarande mycket intresserad av tjänsten och skickar gärna "
                f"mer underlag om ni behöver.\n\nMed vänliga hälsningar,\n{name}")
    return (f"My application: {a['title']}",
            f"Hello,\n\nI applied for the {a['title']} position on {on.day} {on:%B} and wanted to ask "
            f"whether there is any news about the recruitment. I am still very interested in the role "
            f"and happy to send anything else you need.\n\nBest regards,\n{name}")


def mailto(a, name):
    subject, body = followup_text(a, name)
    q = urllib.parse.urlencode({"subject": subject, "body": body}, quote_via=urllib.parse.quote)
    return f"mailto:{','.join(a.get('contacts', [])[:1])}?{q}"
