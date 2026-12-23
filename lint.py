#!/usr/bin/env python3
"""Flag AI tells and CV repetition in a cover letter.

python lint.py letter.txt      (plain text or the generated .tex body)
Exit code 1 if anything was flagged.
"""
import re
import sys

BANNED = [
    "leverage", "passionate", "excited", "thrilled", "delve", "seamless", "seamlessly",
    "robust", "cutting-edge", "fast-paced", "synergy", "spearhead", "testament",
    "tapestry", "showcase", "honed", "align with", "aligns with", "eager to",
    "i am writing to", "i am confident", "i believe i would be", "perfect fit",
    "unique opportunity", "drive innovation", "make an impact", "in today's",
    # Swedish
    "brinner för", "passionerad", "sömlös", "sömlöst", "banbrytande", "spjutspets",
    "i dagens", "unik möjlighet", "jag skriver för att", "jag är övertygad om",
    "perfekt match", "mervärde", "synergi", "driven och", "lösningsorienterad",
    "härnäst", "det som fångade mig",
]
BANNED_RE = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, BANNED)) + r")(?!\w)", re.I)
DASH_RE = re.compile(r"\s[–—]\s|—|---|\s--\s")  # em dash, spaced en dash, or LaTeX --- / --
SHINGLE = 7  # sentences sharing a 7-word run with the CV count as repetition. At 5 words, naming a
# project ("a web app for planning") was flagged; 7 catches pasted CV lines, not names.


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def shingles(text):
    w = re.findall(r"[a-zåäöé0-9+#]+", text.lower())
    return {" ".join(w[i:i + SHINGLE]) for i in range(len(w) - SHINGLE + 1)}


# NOTE: "Next, I want to..." reads as a template; "Next.js" mid-sentence is fine
NEXT_RE = re.compile(r"(Next,|Next I\b|Going forward|Moving forward|Nästa steg|Härnäst)", re.I)


def lint(text, cv_text=""):
    """Return a list of (rule, sentence) findings."""
    cv = shingles(cv_text)
    found = []
    for s in sentences(text):
        if DASH_RE.search(s):
            found.append(("dash", s))
        for m in BANNED_RE.finditer(s):
            found.append((f"banned: {m.group(1).lower()}", s))
        if cv and shingles(s) & cv:
            found.append(("repeats CV", s))
        if re.match(r"(As an?|Being an?) ", s) or NEXT_RE.match(s):
            found.append(("stock opener", s))
    return found


if __name__ == "__main__":
    hits = lint(open(sys.argv[1], encoding="utf-8").read())
    for rule, s in hits:
        print(f"[{rule}] {s}")
    sys.exit(1 if hits else 0)
