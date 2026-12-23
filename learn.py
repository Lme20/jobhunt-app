"""Learn from your edits: what you changed in a generated letter or email before sending it.

`./jh learn ID`, and `a` in the UI when you mark a job applied, compare what jobhunt wrote with
what you have now: the letter's .tex body against answer.json, and email.txt against the email
in answer.json. Every sentence you rewrote, added or removed goes into data/voice/corrections.md
as a before/after pair, tagged with the draft's language ("[email, en]"). Both Claude passes (the
letter and the humanize pass) read that file, so the next drafts start from your phrasing. Each
draft only sees corrections in its own language: an English fix is never a model for Swedish
wording, or the other way round. It's plain text, newest at the bottom: edit or prune it.
"""
import datetime as dt
import difflib
import json
import re

import tailor
from lint import sentences

FILE = tailor.DATA / "voice" / "corrections.md"
KEEP = 12000  # characters of corrections sent to Claude: the newest entries
HEADER = """# His corrections of earlier drafts

What jobhunt wrote, and what he changed it to before sending. Write the way he corrected,
not the way the drafts did. Each entry is tagged with its language; a draft only sees its own.
(Added by ./jh learn; newest at the bottom.)
"""


def units(text):
    """Sentences, paragraph by paragraph, whitespace normalised (a greeting line is its own unit)."""
    return [" ".join(s.split()) for para in re.split(r"\n+", text) if para.strip() for s in sentences(para)]


def pairs(draft, final):
    """[(before, after)] per changed sentence; '' on one side = added or removed. Within a run of
    changes, each draft sentence is paired with its most similar new one, so one lesson = one pair."""
    a, b = units(draft), units(final)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        new, used = b[j1:j2], set()
        if i2 - i1 == 1 and len(new) == 1:  # one sentence rewritten, however much: that's the pair
            out.append((a[i1], new[0]))
            continue
        for old in a[i1:i2]:
            score, k = max(((difflib.SequenceMatcher(None, old, y).ratio(), k)
                            for k, y in enumerate(new) if k not in used), default=(0, None))
            if score >= 0.5:
                used.add(k)
                out.append((old, new[k]))
            else:
                out.append((old, ""))
        out += [("", y) for k, y in enumerate(new) if k not in used]
    return out


def entry(kind, before, after, lang="en"):
    tag = f"{kind}, {lang}"
    if not before:
        return f'- [{tag}] He added: "{after}"\n'
    if not after:
        return f'- [{tag}] He removed: "{before}"\n'
    return f'- [{tag}] Draft: "{before}"\n  He wrote: "{after}"\n'


def learn(d):
    """Record your edits in job folder d. Returns how many new pairs were saved."""
    ans_file = d / "answer.json"
    if not ans_file.exists():
        return 0
    ans, job = json.loads(ans_file.read_text()), json.loads((d / "job.json").read_text())
    found, lang = [], ans.get("language") or "en"
    letter = d / f"{tailor.file_stem()}_Cover_Letter.tex"
    if letter.exists() and ans.get("paragraphs"):
        found += [("letter", *p) for p in pairs("\n\n".join(ans["paragraphs"]), tailor.letter_body(letter))]
    if (d / "email.txt").exists() and isinstance(ans.get("email"), dict) and ans["email"].get("body"):
        sent = (d / "email.txt").read_text().split("\n\n", 1)[-1]
        found += [("email", *p) for p in pairs(ans["email"]["body"], sent)]
    text = FILE.read_text() if FILE.exists() else HEADER
    new = [e for e in (entry(*f, lang) for f in found) if e not in text]
    if new:
        FILE.write_text(text.rstrip("\n") + f"\n\n## {dt.date.today()} · {job['company']} · {job['title']}\n"
                        + "".join(new))
    return len(new)


def only(text, lang):
    """The corrections tagged with this language (untagged ones count for any), and the headings
    of the jobs that still have some."""
    head, *jobs = text.split("\n## ")
    keep = []
    for job in jobs:
        title, *lines = job.split("\n")
        entries, cur = [], None
        for line in lines:
            if line.startswith("- ["):
                m = re.match(r"- \[\w+(?:, (\w+))?\]", line)
                cur = line if not m or m.group(1) in (None, lang) else None
                if cur is not None:
                    entries.append(line)
            elif line.startswith("  ") and cur is not None:
                entries.append(line)
        if entries:
            keep.append("\n".join([title, *entries]))
    return "\n## ".join([head.rstrip("\n") + "\n", *keep]) + "\n" if keep else ""


def for_prompt(lang=None):
    """The newest corrections in this language (all if lang is None), cut at an entry boundary,
    for both Claude passes ('' if none)."""
    if not FILE.exists():
        return ""
    text = FILE.read_text()
    if lang:
        text = only(text, lang)
    if len(text) > KEEP:
        text = text[-KEEP:]
        text = text[text.find("\n## ") + 1:] if "\n## " in text else text
    return text
