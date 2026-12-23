"""Second pass on the cover letter: remove AI tells, keep his voice and every fact.

Runs in tailor.render() after Claude's reply, before the letter is written. The CV is never
touched: its text is his own, from data/bank.toml.

Guides (see data/humanizer/README.md): blader/humanizer for English letters; the
humanizer-svenska skill installed in ~/.claude/skills for Swedish ones.

The rewrite is checked before it's used: same paragraphs, same numbers, no names dropped,
no [placeholders], about the same length, no new lint hits. If any check fails, the draft
is kept and the reason printed. answer.json keeps both: "paragraphs" (the letter that was
built) and "paragraphs_draft" (Claude's first version).
"""
import json
import re
from pathlib import Path

import tailor
from home import DATA, SHARED
from lint import BANNED, lint, sentences

GUIDES = {"en": SHARED / "humanizer" / "en.md",
          "sv": Path.home() / ".claude" / "skills" / "humanizer-svenska" / "SKILL.md"}

# NOTE: %NAME% comes from your own config.toml at run time (rewrite); no name lives in the code
PROMPT = f"""You edit one %KIND% that %NAME% will send under their own name. The draft was written
by an AI from their facts; make it read like they wrote it themselves. You get an editing guide,
samples of their own writing, their facts (profile and CV), and the draft as JSON.

This is embedded mode: return only the final text, as JSON, no notes.

Hard rules (they override the guide):
- Change how it is said, never what is said. Keep every fact, name, tool, company, place, number
  and reason for applying. Add nothing that is not already in the draft: their profile and CV are
  there so you can check facts, not to add new ones.
- Keep the same number of paragraphs, in the same order; each paragraph keeps its job.
- Never write placeholders in brackets. If a sentence needs a detail you don't have, write a
  simpler sentence.
- Their writing samples decide the voice: sentence length, word choice, openings, transitions.
  Do not make them sharper, funnier or more confident than the samples are.
- "His corrections of earlier drafts" show what they changed before sending, tagged with their
  language. Where the draft has the same kind of sentence as a "Draft:" in the same language,
  rewrite it the way they did ("He wrote:"). Corrections in the other language: meaning only.
- Never translate. The text stays in its language and must read as if written in it from the
  start; a sentence that looks like a word-for-word rendering of another language is a tell to
  fix by rewriting it from what it means. Samples in the other language give voice, not wording.
- About the same length as the draft (%LENGTH%).
- Same language as the draft. Never use em dashes or en dashes. Never use: {", ".join(BANNED)}.
- Swedish: natural Swedish as in their own letter, not translated English. Main clauses keep the
  verb second; join two main clauses with a full stop or "och", not a comma.
- Only fix real tells from the guide. Never make a sentence longer, more formal or vaguer:
  "jag bygger" beats "jag ansvarar för att bygga", "I build" beats "I am responsible for building".
  Never swap a plain word for a synonym just to change it.
- If a paragraph already reads like them, return it unchanged, word for word. A text with
  no tells comes back as it was.
- Sentences listed under "Flagged sentences" must change so the flag no longer applies:
  [repeats CV]: the CV already says this word for word. Say it in fresh words, or say what it
  gave them instead of restating what they did; keep the facts. [stock opener]: start the sentence
  another way ("As a teaching assistant, I saw" -> "Working as a teaching assistant showed me";
  never "Being a ..." either).
  [banned: x]: drop the word. [dash]: use a full stop or a comma.

Reply with only: {{"paragraphs": ["...", "..."]}}
"""

FIX_ROUND = """
This is a follow-up on a text you already edited. Change ONLY the flagged sentences, as the
rules above say, and return every other sentence exactly as it is."""

ROUNDS = 2  # extra calls at most, when flagged sentences survive the humanize pass


def guide(lang):
    """(guide text, note). Swedish falls back to the English guide if the skill isn't installed."""
    path = GUIDES.get(lang, GUIDES["en"])
    if path.exists():
        return path.read_text(), ""
    return GUIDES["en"].read_text(), f"No Swedish guide at {path}; using the English one."


def _words(paragraphs):
    return sum(len(p.split()) for p in paragraphs)


def _names(paragraphs):
    """Capitalised words that don't start a sentence: names, tools, companies, places."""
    out = set()
    for s in sentences(" ".join(paragraphs)):
        tokens = re.findall(r"[\wÅÄÖåäöÉé+#]+(?:\.[\w]+)*", s)
        out |= {t for t in tokens[1:] if len(t) > 1 and any(c.isupper() for c in t)}
    return out


def problems(draft, new, cv_plain=""):
    """Why a rewrite can't be used (empty list = fine)."""
    if not isinstance(new, list) or not all(isinstance(p, str) and p.strip() for p in new):
        return ["reply is not a list of paragraphs"]
    found = []
    if len(new) != len(draft):
        found.append(f"{len(new)} paragraphs instead of {len(draft)}")
    if sorted(re.findall(r"\d+", " ".join(draft))) != sorted(re.findall(r"\d+", " ".join(new))):
        found.append("numbers changed")
    if missing := _names(draft) - _names(new) - {t for p in new for t in re.findall(r"[\w+#]+", p)}:
        found.append("dropped " + ", ".join(sorted(missing)))
    if any(re.search(r"\[[^\]]*\]", p) for p in new):
        found.append("left a [placeholder]")
    if not 0.85 <= _words(new) / max(_words(draft), 1) <= 1.15:
        found.append(f"{_words(new)} words instead of about {_words(draft)}")
    if len(lint(" ".join(new), cv_plain)) > len(lint(" ".join(draft), cv_plain)):
        found.append("new lint hits: " + "; ".join(r for r, _ in lint(" ".join(new), cv_plain)))
    return found


def _ask(system, head, paragraphs, flags):
    """One Claude call: the context, the flagged sentences, the draft. Returns its paragraphs."""
    user = head + ["# Flagged sentences (must change)",
                   "\n".join(f"- [{r}] {s}" for r, s in flags) or "(none)",
                   "# The draft", json.dumps({"paragraphs": paragraphs}, ensure_ascii=False)]
    return tailor.parse_answer(tailor.ask_claude(system, "\n\n".join(user))).get("paragraphs")


def rewrite(paragraphs, lang, kind="Letter"):
    """A checked rewrite of these paragraphs in his voice, with lint flags fixed, or None if
    nothing usable came back (the reason is printed). The humanize pass gets the flagged sentences
    as must-fix; up to ROUNDS short follow-ups then fix only what is still flagged. A round is kept
    only if it passes problems() and leaves fewer flags."""
    if not paragraphs:
        return None
    import rank  # here: rank imports tailor
    text, note = guide(lang)
    if note:
        print(note)
    cv = tailor.cv_bullets()  # the same CV text the check after building uses
    voice = [f"## {f.name}\n{f.read_text()}" for f in sorted((DATA / "voice").glob("*.txt"))]
    import learn
    head = ["# Editing guide", text, "# Their own writing (match this voice)", *voice,
            *([c] if (c := learn.for_prompt(lang)) else []),
            "# Their facts (profile and CV)", rank.cv_text()]
    # NOTE: a note is the short text an ad asks for instead of a letter (letter_kind "note")
    what, length = {"Letter": ("cover letter", "330-450 words"), "Note": ("short application note", "120-200 words"),
                    "Email": ("application email", "120-180 words")}[kind]
    name = (str(tailor.me().get("name") or "").split() or ["the applicant"])[0]  # NOTE: first name, from config.toml
    system = PROMPT.replace("%KIND%", what).replace("%LENGTH%", length).replace("%NAME%", name)
    current, accepted = paragraphs, False
    first_flags = lint(" ".join(paragraphs), cv)
    print(f"Humanizing the {kind.lower()} (second pass with Claude)...")
    try:
        new = _ask(system, head, current, first_flags)
        if found := problems(current, new, cv):
            print(f"{kind} not humanized, the rewrite " + "; ".join(found) + ". Using the draft.")
        else:
            current, accepted = new, True
    except Exception as e:  # the draft is still fine
        print(f"{kind} not humanized ({type(e).__name__}: {e}); using the draft.")
    for _ in range(ROUNDS):
        if not (flags := lint(" ".join(current), cv)):
            break
        print(f"Fixing {len(flags)} flagged sentence{'s' * (len(flags) > 1)} in the {kind.lower()}...")
        try:
            new = _ask(system + FIX_ROUND, head, current, flags)
            found = problems(current, new, cv)
        except Exception as e:
            new, found = None, [f"{type(e).__name__}: {e}"]
        if found or len(lint(" ".join(new), cv)) >= len(flags):
            print("  That round didn't help (" + ("; ".join(found) or "same flags") + "); keeping the text before it.")
            break
        current, accepted = new, True
    left = lint(" ".join(current), cv)
    if accepted:
        changed = sum(a != b for a, b in zip(paragraphs, current))
        print(f"{kind} humanized: {changed} of {len(current)} paragraphs edited. The draft is kept in answer.json."
              if changed else f"{kind} checked: nothing changed."
              if left else f"{kind} checked for AI tells: none found, nothing changed.")
    if first_flags:
        print(f"Flagged sentences: {len(first_flags)} before, {len(left)} after"
              + (" (the checks below list them)." if left else "."))
    return current if accepted else None


def apply(ans, lang):
    """Humanize the letter (ans["paragraphs"]) and the application email if there is one, in place.
    Drafts are kept in ans["paragraphs_draft"] and ans["email"]["body_draft"]; anything already
    done (a rebuild) is skipped. Without Claude it does nothing."""
    email = ans.get("email") if isinstance(ans.get("email"), dict) else None
    todo = "paragraphs_draft" not in ans or (email and email.get("body") and "body_draft" not in email)
    if not todo:
        return
    if not tailor.backend():
        print("Letter not humanized: needs Claude Code or ANTHROPIC_API_KEY.")
        return
    kind = "Note" if ans.get("letter_kind") == "note" else "Letter"
    if "paragraphs_draft" not in ans and (new := rewrite(ans["paragraphs"], lang, kind)):
        ans["paragraphs_draft"], ans["paragraphs"] = ans["paragraphs"], new
    if email and email.get("body") and "body_draft" not in email:
        parts = [p.strip() for p in email["body"].split("\n\n") if p.strip()]
        if new := rewrite(parts, lang, "Email"):
            email["body_draft"], email["body"] = email["body"], "\n\n".join(new)
