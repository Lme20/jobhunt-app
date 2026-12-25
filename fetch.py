"""Fetch jobs from every source in config.toml, filter, drop seen ones, write out/latest.md."""
import datetime as dt
import json
import os
import re
import tomllib
from pathlib import Path

import crawl
import schedule
import sources as S

from home import CONFIG, OUT, STATE


def words(patterns):
    """Whole-word, case-insensitive regex from a list of fragments ('' list never matches)."""
    if not patterns:
        return re.compile(r"(?!x)x")
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)", re.I)


def make_filter(f):
    inc, exc = words(f["title_include"]), words(f["title_exclude"])
    text_exc, boost = words(f["text_exclude"]), words(f["boost"])
    def places(names):  # whole words: "kista" must not match "Pakistan"
        return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)", re.I)
    ok, block = places(f["locations_ok"]), places(f["locations_block"])
    open_ = places(["remote", "worldwide", "anywhere", "global"])
    conditional = [(words([c["title"]]),
                    words([c["keep_if_title"]]) if c.get("keep_if_title") else None,
                    re.compile(c["keep_if_text"], re.I) if c.get("keep_if_text") else None)
                   for c in f.get("conditional", [])]

    def location_ok(loc):
        if not loc or ok.search(loc):  # "USA or Europe" passes on "europe"
            return True
        if block.search(loc):
            return False
        return bool(open_.search(loc))

    def title_ok(title):  # title-only rules, so the crawler can skip pages before fetching them
        if not inc.search(title) or exc.search(title):
            return False
        return not any(t.search(title) and need_title and not need_title.search(title)
                       for t, need_title, _ in conditional)

    def keep(j):
        if not title_ok(j["title"]) or text_exc.search(j["text"]):
            return None
        if any(t.search(j["title"]) and need_text and not need_text.search(j["text"])
               for t, _, need_text in conditional):
            return None
        if j["source"] != "jobtech" and not location_ok(j["location"]):
            return None
        j["score"] = len(boost.findall(j["title"] + " " + j["text"]))
        return j
    keep.title_ok = title_ok
    return keep


def board(b):
    """One [[board]] stanza's jobs right now."""
    return S.BOARDS[b["kind"]](b["slug"], b["name"], **({"search": b["search"]} if "search" in b else {}))


def tasks(cfg, since, keep, seen):
    """(name, zero-arg function) for every enabled source."""
    s = cfg.get("sources", {})  # NOTE: setup writes [sources] and [jobtech] at its sources step
    out = [("JobTech", lambda: S.jobtech(cfg["jobtech"], since))] if "jobtech" in cfg else []
    out += [(b["name"], lambda b=b: board(b)) for b in cfg.get("board", [])]
    out += [(c["name"], lambda c=c: crawl.crawl(c, lambda u: u in seen, keep.title_ok))
            for c in cfg.get("crawl", []) if c.get("enabled", True)]
    optional = {
        "remotive": lambda: S.remotive(s["remotive"]),
        "arbeitnow": S.arbeitnow,
        "thehub": lambda: S.thehub(s["thehub"]),
        "jobicy": lambda: S.jobicy(s["jobicy"]),
        "himalayas": lambda: S.himalayas(s["himalayas"]),
        "workingnomads": S.workingnomads,
        "weworkremotely": S.weworkremotely,
        "hn_whoishiring": lambda: S.hn_whoishiring(s["hn_whoishiring"]),
        "jooble": lambda: S.jooble(cfg["jooble"]),
        "adzuna": lambda: S.adzuna(cfg["adzuna"]),
    }
    out += [(name, fn) for name, fn in optional.items() if s.get(name)]
    return out


def load_config():
    return tomllib.loads(CONFIG.read_text())


def run(only=None):
    """only: run just the sources whose name contains this text (for testing one source).
    schedule.Busy when another fetch is running."""
    with schedule.lock():
        return _run(only)


def answered(counts):
    """Sources that really replied. Without its key a source returns nothing, even offline."""
    keys = {"jooble": ["JOOBLE_KEY"], "adzuna": ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]}
    return [n for n in counts if all(os.environ.get(k) for k in keys.get(n, []))]


def _run(only):
    cfg = load_config()
    STATE.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    seen_file = STATE / "seen.json"
    seen = json.loads(seen_file.read_text()) if seen_file.exists() else {}
    now = dt.datetime.now(dt.timezone.utc)
    # Look back further than the 2-day cadence; seen.json removes the overlap,
    # so a failed or delayed run doesn't leave a gap.
    since = now - dt.timedelta(days=4)  # TODO: since the last fetch, when that's longer ago (a holiday)

    keep, found, errors, counts = make_filter(cfg["filters"]), {}, [], {}
    dup = set()  # (title, company): the same ad listed on several boards
    for name, fn in tasks(cfg, since, keep, seen):
        if only and only.lower() not in name.lower():
            continue
        try:
            kept = 0
            for j in fn():
                if j["url"] and j["url"] not in seen and j["url"] not in found and (j := keep(j)) \
                        and S.dedup_key(j) not in dup:
                    dup.add(S.dedup_key(j))
                    found[j["url"]] = j
                    kept += 1
            counts[name] = kept
        except Exception as e:  # one broken source must not kill the run
            errors.append(f"{name}: {type(e).__name__}: {e}")

    new = list(found.values())
    import rank  # here, not at the top: rank imports tailor, which imports this module
    note = rank.score(new) if new else ""
    new.sort(key=lambda j: (j.get("fit") if j.get("fit") is not None else -1,
                            j.get("stack") if j.get("stack") is not None else -1, j["score"]), reverse=True)
    today = now.date().isoformat()
    seen.update({u: today for u in found})
    cutoff = (now - dt.timedelta(days=120)).date().isoformat()
    seen = {u: d for u, d in seen.items() if d >= cutoff}  # old ads are long closed

    with open(STATE / "jobs.jsonl", "a") as f:  # full ads, so tailoring can look them up by id
        for j in new:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    seen_file.write_text(json.dumps(seen, indent=0, sort_keys=True))

    if not only and (answered(counts) or not errors):  # NOTE: offline: not recorded, so the schedule tries again
        schedule.record()

    latest = OUT / "latest.md"
    latest.unlink(missing_ok=True)
    if new or errors:
        latest.write_text(report(new, errors, counts, today, note))
    print(f"{len(new)} new jobs, {len(errors)} source errors")
    for e in errors:
        print("  " + e)
    return new


def report(new, errors, counts, today, note=""):
    lines = [f"## {len(new)} new jobs ({today})", "",
             "Sorted by **fit** (Claude's 0-10, mainly tech-stack match), then **stack** "
             "(tech terms in the ad that your CV has, e.g. 4/5).", ""]
    if note:
        lines += [f"> {note}", ""]
    for j in new:
        fit = f"fit {j['fit']}/10" if j.get("fit") is not None else "fit -"
        stack = f"stack {j['stack_n']}" if j.get("stack") is not None else "stack -"
        loc = j["location"] if len(j["location"]) <= 60 else j["location"][:57] + "..."
        lines.append(f"- **{fit} · {stack}** · **{j['title']}** · {j['company']} · {loc or 'n/a'}  ")
        if j.get("reason"):
            lines.append(f"  {j['reason']}  ")
        if j.get("missing"):
            lines.append(f"  missing from your CV: {', '.join(j['missing'][:6])}  ")
        lines.append(f"  [{j['source']}]({j['url']}) · `./jh prompt {S.short_id(j)}`")
    lines += ["", "New per source: " + ", ".join(f"{k} {v}" for k, v in counts.items() if v)]
    if errors:
        lines += ["", "### Source errors", *[f"- {e}" for e in errors]]
    body = "\n".join(lines)
    return body[:60000] + ("\n\n(truncated)" if len(body) > 60000 else "")  # GitHub issue body limit


if __name__ == "__main__":
    run()
