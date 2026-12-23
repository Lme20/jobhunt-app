"""Fit verdict, CV selection and cover letter for one job. Used by ./jh."""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import ats
import crawl
from fetch import load_config
from lint import lint
import home
from home import DATA, OUT, SHARED, STATE
from sources import get, html_to_text, short_id

ROOT = Path(__file__).parent  # NOTE: the code and templates/; your own files are in home.HOME


# ---------- inputs ----------

def load_job(arg, render=False):
    """A job id or URL from state/jobs.jsonl, any job posting URL, or a .txt file with an ad."""
    p = Path(arg)
    if p.is_file():
        return {"id": p.stem, "title": p.stem, "company": "", "url": "", "text": p.read_text()}
    last = STATE / "last_rank.json"
    if arg.isdigit() and last.exists():  # a row number from the last `./jh rank` table
        order = json.loads(last.read_text())
        if not 1 <= int(arg) <= len(order):
            raise SystemExit(f"No row {arg} in the last ranking ({len(order)} rows). Run ./jh rank again.")
        arg = order[int(arg) - 1]
    jobs = STATE / "jobs.jsonl"
    saved = [f.read_text() for f in sorted(OUT.glob("*/job.json"))]  # tailored before; a pull
    for line in (jobs.read_text().splitlines() if jobs.exists() else []) + saved:  # may have dropped them
        j = json.loads(line)
        if arg in (j["id"], j["url"], short_id(j)):
            if len(j["text"]) < 300 and j["url"]:  # list APIs without descriptions: read the job page
                j["text"] = crawl.fetch_posting(j["url"], render).get("text") or j["text"]
            return j
    if arg.startswith("http"):
        return add_job(arg, render)
    raise SystemExit(f"No job {arg!r}. Run `git pull` to get the latest jobs, or pass a URL or a .txt file.")


def add_job(url, render=False):
    """Read one posting from its URL and save it, so it gets an id like every fetched job."""
    j = crawl.fetch_posting(url, render)
    j.update(id="web-" + re.sub(r"\W+", "", url)[-24:], score=0)
    if len(j["text"]) < 300:
        print("Warning: little text found on that page. If it's a JavaScript site, retry with --render.")
    STATE.mkdir(exist_ok=True)
    with open(STATE / "jobs.jsonl", "a") as f:
        f.write(json.dumps(j, ensure_ascii=False) + "\n")
    print(f"Saved as {j['id']}: {j['title']} | {j['company']}")
    return j


def out_path(job):
    """Where a job's CV and letter go. Doesn't create anything (the UI calls this while browsing)."""
    return OUT / re.sub(r"[^a-z0-9]+", "-", f"{job['company']} {job['title']}".lower()).strip("-")[:60]


def out_dir(job):
    d = out_path(job)
    d.mkdir(parents=True, exist_ok=True)
    (d / "job.json").write_text(json.dumps(job, indent=2, ensure_ascii=False))
    return d


def load_bank():
    """bank.toml, with every list there even when empty: a new user may have no projects yet."""
    bank = tomllib.loads((DATA / "bank.toml").read_text())
    for k in ("job", "item", "project"):
        bank.setdefault(k, [])
    bank.setdefault("summaries", {})
    return bank


def latex_plain(s):
    """Rough LaTeX -> text, for the prompt and the CV-overlap check."""
    s = re.sub(r"\\href\{[^}]*\}\{[^}]*\}", "", s)
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s).replace("\\&", "&")
    return re.sub(r"\s+", " ", re.sub(r"[{}]", " ", s)).strip()


SV_WORDS = set("och att det som för med har till är av på ett vi du din dig oss vår inom eller kan ska".split())
EN_WORDS = set("and the to of for with you your we our is are in an or can will be as".split())


def ad_language(text):
    """'en' or 'sv': the language the application should be written in. An ad that asks for
    English ("preferably in English", "på engelska") gets English; otherwise the ad's own language
    by its common words. Used to pick his corrections in that language before Claude decides."""
    if re.search(r"\b(preferably|application|apply|cv|resume)\b[^.]{0,40}\bin english\b"
                 r"|\b(ansökan|ansök|cv)\b[^.]{0,40}\bpå engelska\b", text, re.I):
        return "en"
    words = re.findall(r"[a-zåäö]+", text.lower())
    return "sv" if sum(w in SV_WORDS for w in words) > sum(w in EN_WORDS for w in words) else "en"


def profile_text():
    """data/profile.md without <!-- comments --> (outlines waiting to be filled in)."""
    return re.sub(r"<!--.*?-->\n?", "", (DATA / "profile.md").read_text(), flags=re.S)


def note_template():
    """His note template (data/voice/note_template.md) without comments; "" if there is none."""
    f = DATA / "voice" / "note_template.md"
    return re.sub(r"<!--.*?-->\n?", "", f.read_text(), flags=re.S).strip() if f.exists() else ""


def cv_wording(bank, lang):
    """The rest of what the CV prints, so Claude can quote it in "requirements": education and languages,
    and for a Swedish ad the Swedish text of every entry."""
    sv = lang == "sv"
    pick = lambda e, k: e.get(f"{k}_sv", e.get(k, "")) if sv else e.get(k, "")
    lines = [f"- {latex_plain(pick(e, 'latex'))}" for e in bank.get("education", [])]
    lines += [f"- {pick(x, 'label')}: {latex_plain(pick(x, 'text'))}" for x in bank.get("personal", [])]
    if sv:
        lines += [f"- {e['id']}: {latex_plain(e['latex_sv'])}" for e in bank["item"] + bank["project"] if "latex_sv" in e]
        lines += [f"- {s.get('label_sv', s['label'])}: {', '.join(skill_name(n) for n in s['items_sv'])}"
                  for s in bank.get("skill", []) if "items_sv" in s]
    return ["## CV wording (only for quoting in \"requirements\", never for the letter)"] + lines if lines else []


def build_prompt(job, bank, company_text="", about=""):
    """about: an example he picked for a short note (a note_plan alternative)."""
    lines = ["# Profile", profile_text(), "# CV bank", "## summaries"]
    lines += [f"- {k}: {latex_plain(v)}" for k, v in bank["summaries"].items()]
    lines += ["## items"] + [f"- {i['id']} (job: {i['job']}): {latex_plain(i['latex'])}" for i in bank["item"]]
    lines += ["## projects"] + [f"- {p['id']}" + (f" ({p['status']})" if p.get("status") else "")
                                + f": {latex_plain(p['latex'])}" for p in bank["project"]]
    lines += ["## skills (pick names from these only)"]
    lines += [f"- {skill_name(s['label'])}: {', '.join(skill_name(n) for n in s['items'])}" for s in bank.get("skill", [])]
    lines += cv_wording(bank, ad_language(job["text"]))
    lines += ["# His own writing (match this voice)"]
    lines += [f"## {f.name}\n{f.read_text()}" for f in sorted((DATA / "voice").glob("*.txt"))]
    import learn  # here: learn imports this module
    if corrections := learn.for_prompt(ad_language(job["text"])):
        lines += [corrections]
    if template := note_template():  # NOTE: a .md file, so the *.txt samples above leave it out
        lines += ["# His note template (only when letter_kind is \"note\")", template]
    lines += [f"# Job ad: {job['title']} at {job['company']}", job.get("url", "")]
    if job.get("location"):
        lines += [f"Location given by the job board: {job['location']}"]
    lines += [job["text"][:12000]]
    if company_text:
        lines += ["# Company website (excerpt)", company_text[:6000]]
    if about:  # NOTE: the wording instructions.md looks for
        lines += [f"# His choice\nHe wants the note to be about: {about}"]
    return home.instructions(DATA), "\n\n".join(lines)


def company_text(url):
    return html_to_text(get(url, as_json=False)) if url else ""


CLAUDE_CLI = shutil.which("claude")  # Claude Code: runs on your Claude subscription, no API key


def find_claude():
    """CLAUDE_CLI, looked up again while it's missing: Claude Code may be installed after jobhunt started
    (Getting started's Install button puts it in ~/.local/bin)."""
    global CLAUDE_CLI
    if not CLAUDE_CLI:
        local = Path.home() / ".local" / "bin" / "claude"
        CLAUDE_CLI = shutil.which("claude") or (str(local) if local.is_file() and os.access(local, os.X_OK) else None)
    return CLAUDE_CLI


def backend():
    """How this machine reaches Claude: 'API', 'Claude Code', or None (copy-paste)."""
    return "API" if os.environ.get("ANTHROPIC_API_KEY") else "Claude Code" if CLAUDE_CLI else None


def ask_claude(system, user):
    # Always name the model: without --model, `claude -p` uses the account's default, which can
    # change under you (it became Fable 5.2, which needs usage credits). CLAUDE_MODEL overrides.
    model = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
    if backend() == "API":
        body = json.dumps({"model": model, "max_tokens": 6000,  # NOTE: room for "requirements"
                           "system": system, "messages": [{"role": "user", "content": user}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
            "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return "".join(b.get("text", "") for b in json.load(r)["content"])
    if backend() == "Claude Code":
        # Headless Claude Code: our instructions replace its own, the ad comes in on stdin.
        # An empty temp dir as cwd, so it doesn't pick up a CLAUDE.md or files from this repo.
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "system.md").write_text(system)
            cmd = [CLAUDE_CLI, "-p", "--system-prompt-file", "system.md", "--model", model]
            r = subprocess.run(cmd, input=user, cwd=d, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            out = (r.stderr or r.stdout).strip()
            # NOTE: the claude CLI has its own sign-in, apart from the desktop app's
            if "Not logged in" in out or "/login" in out:
                raise SystemExit("Claude Code isn't signed in. Run `claude` in a terminal, type /login, "
                                 "then try again. Or set ANTHROPIC_API_KEY, or use `./jh prompt <id>`.")
            raise RuntimeError(f"claude -p failed: {out[-300:]}")
        return r.stdout
    raise SystemExit("No way to reach Claude: install Claude Code (`claude`), or set ANTHROPIC_API_KEY. "
                     "Or use `./jh prompt <id>` and paste the prompt yourself.")


def parse_answer(text):
    return json.loads(text[text.find("{"): text.rfind("}") + 1])  # tolerates ```json fences


# ---------- rendering ----------

ESC = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
       "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def escape(s):
    return "".join(ESC.get(c, c) for c in s)


def skill_name(n):
    """A skill as plain text ('C\\#' -> 'C#'), the form Claude sees and answers with."""
    return n.replace("\\", "").strip()


def check_ids(ans, bank):
    """The model's answer is untrusted input: every ID must exist in the bank."""
    items = {i["id"] for i in bank["item"]}
    projects = {p["id"] for p in bank["project"]}
    known = {skill_name(n).lower() for s in bank.get("skill", []) for n in s["items"]}
    bad = [x for x in ans.get("items", []) if x not in items]
    bad += [x for x in ans.get("projects", []) if x not in projects]
    bad += [f"skill:{x}" for x in ans.get("skills") or [] if skill_name(x).lower() not in known]
    if (bank["summaries"] and not cv_summary(ans, "en")  # NOTE: a written summary needs no key
            and ans.get("summary") not in bank["summaries"]):  # NOTE: no summary yet is fine
        bad.append(f"summary:{ans.get('summary')}")
    if bad:
        raise SystemExit(f"Answer uses unknown CV ids: {bad}")


def language(ans, bank):
    """'sv' when the ad is Swedish and every CV entry chosen for it has Swedish text, else 'en'.
    One language per CV: a half-translated CV reads worse than an English one."""
    if ans.get("language") != "sv":
        return "en"
    items = [i for i in bank["item"] if i["id"] in ans["items"]]
    projects = [p for p in bank["project"] if p["id"] in ans["projects"]]
    missing = [e["id"] for e in bank["job"] if "header_sv" not in e]
    missing += [e["id"] for e in items + projects if "latex_sv" not in e]
    if bank["summaries"] and not cv_summary(ans, "sv") and ans.get("summary") not in bank.get("summaries_sv", {}):
        missing.append(f"summary {ans.get('summary')}")
    if missing:
        print("Swedish ad, but no Swedish text in bank.toml for: " + ", ".join(missing) + ". CV stays English.")
        return "en"
    return "sv"


def translate(tex, part, lang):
    """Swap the template's fixed English text for Swedish (swedish.toml, shared)."""
    if lang == "sv":
        for pair in tomllib.loads((SHARED / "swedish.toml").read_text())[part]:
            tex = tex.replace(pair["en"], pair["sv"])
    return tex


def nfc(s):
    """One code point per å/ä/ö. Decomposed text (a + combining ring) can extract as 'a˚' or 'a ̊'."""
    return unicodedata.normalize("NFC", s)


def me():
    return load_config().get("me", {})


COUNTRY_ONLY = re.compile(r"^\W*(sweden|sverige|europe|eu|emea|nordics?|norden|unknown|okänd)?\W*$", re.I)


def job_place(job, ans=None):
    """Where the job is, as far as we know: Claude's reading of the ad first (it sees the whole
    text), then the board's location field."""
    said = ((ans or {}).get("job_location") or "").strip()
    return said if said and said.lower() != "unknown" else (job.get("location") or "").strip()


def is_local(job, ans=None):
    """False when the job is somewhere other than where he lives ([me] near in config.toml): the
    CV and letter then leave his location out. Remote, or no place more precise than a country,
    counts as local: there is nothing to hide."""
    where = job_place(job, ans)
    near = me().get("near") or [re.escape(me().get("location", "").split(",")[0])]
    if COUNTRY_ONLY.match(where) or re.search(r"\b(remote|distans|på distans|hemifrån)\b", where, re.I):
        return True
    return bool(re.search(r"\b(" + "|".join(n for n in near if n) + r")", where, re.I))


def contact(lang="en", who=None, local=True):
    """The header's contact lines, from [me] in config.toml: where, phone, email; then links.
    local=False leaves "where" out (a job in another city)."""
    who = me() if who is None else who
    url = lambda u: u.replace("%", r"\%").replace("#", r"\#")
    shown = lambda u: re.sub(r"^linkedin\.com/in/", "in/", re.sub(r"^https?://(www\.)?", "", u).rstrip("/"))
    where = who.get("location_sv" if lang == "sv" else "location") or who.get("location") or who.get("city")
    first = [f"\\contactplain{{location}}{{{escape(where)}}}"] if where and local else []
    if phone := who.get("phone"):
        first.append(f"\\contactlink{{phone}}{{tel:{re.sub(r'[^+0-9]', '', phone)}}}{{{escape(phone)}}}")
    if email := who.get("email"):
        first.append(f"\\contactlink{{envelope}}{{mailto:{url(email)}}}{{{escape(email)}}}")
    links = [f"\\contactlink{{{icon}}}{{{url(who[k])}}}{{{escape(shown(who[k]))}}}"
             for k, icon in (("website", "cloud"), ("linkedin", "linkedin"), ("github", "github")) if who.get(k)]
    lines = ["%\n    ".join(x) + "\\unskip" for x in (first, links) if x]
    return "\\\\[2pt]\n    ".join(lines)


def personal(tex, lang, local=True):
    """Fill %%NAME%% and %%CONTACT%% from [me]."""
    who = me()
    if not who.get("email"):  # TODO: say this in the check output, not just here
        print("Note: no email in [me] in config.toml, so the CV and letter have none.")
    return tex.replace("%%NAME%%", escape(who.get("name", ""))).replace("%%CONTACT%%", contact(lang, who, local))


def fill_sections(tex, parts):
    """%%X%% gets its text; %%IF:X%% ... %%END:X%% goes when X has none."""
    for name, body in parts.items():
        block = re.compile(rf"%%IF:{name}%%\n(.*?)%%END:{name}%%\n", re.S)
        tex = block.sub(lambda m: m.group(1) if body else "", tex).replace(f"%%{name}%%", body)
    return tex


def bank_sections(bank, lang="en"):
    """Education, awards and the languages/interests lines, from bank.toml."""
    sv = lang == "sv"
    pick = lambda d, k: d.get(f"{k}_sv", d[k]) if sv else d[k]
    return {
        "EDUCATION": "\n".join(pick(e, "latex") for e in bank.get("education", [])),
        "AWARDS": "\n".join("  \\item " + pick(a, "latex") for a in bank.get("award", []) if not a.get("hidden")),
        "PERSONAL": "\n".join(f"  \\item \\textbf{{{pick(x, 'label')}:}}\\atsspace{{}} {pick(x, 'text')}"
                              for x in bank.get("personal", [])),
    }


def cv_summary(ans, lang):
    """The CV intro Claude wrote for this job, in lang, or "" (older answers only pick a key)."""
    s = ans.get("cv_summary")
    return (s.get(lang) or "").strip() if isinstance(s, dict) else ""


def skill_lines(bank, ans, sv=False):
    """The Skills section: only the names Claude picked for this job (most relevant first within
    each group), groups with none left out. An answer without "skills" (older answers) shows
    the ones its chosen CV entries mention."""
    picked = ans.get("skills")
    if picked is None:
        chosen = set(ans.get("items", [])) | set(ans.get("projects", []))
        text = " ".join(latex_plain(e["latex"]) for e in bank["item"] + bank["project"] if e["id"] in chosen)
        picked = [n for s in bank.get("skill", []) for n in s["items"] if ats.has_term(skill_name(n), text)]
    rank_of = {skill_name(n).lower(): i for i, n in enumerate(picked)}
    lines = []
    for s in bank.get("skill", []):
        names, shown = s["items"], (s.get("items_sv", s["items"]) if sv else s["items"])
        idx = sorted(
            (i for i, n in enumerate(names) if skill_name(n).lower() in rank_of),
            key=lambda i: rank_of[skill_name(names[i]).lower()])
        if idx:
            label = s.get("label_sv", s["label"]) if sv else s["label"]
            lines.append(f"  \\item \\textbf{{{label}:}}\\atsspace{{}} " + ", ".join(shown[i] for i in idx))
    return lines


def render_cv(ans, bank, lang="en", local=True):
    sv = lang == "sv"
    pick = lambda d, k: d.get(f"{k}_sv", d[k]) if sv else d[k]  # NOTE: language() keeps half-Swedish CVs English
    exp = []
    for jb in bank["job"]:
        mine = [i for i in bank["item"] if i["job"] == jb["id"]]
        by_id = {i["id"]: i for i in mine}
        chosen = [by_id[x] for x in ans["items"] if x in by_id] or mine[:1]  # every job keeps a bullet
        if not chosen:  # NOTE: an empty item list doesn't compile
            continue
        exp += [pick(jb, "header"), "      \\resumeItemListStart",
                *[pick(i, "latex") for i in chosen], "      \\resumeItemListEnd", ""]
    proj = {p["id"]: pick(p, "latex") for p in bank["project"]}
    skills = skill_lines(bank, ans, sv)
    summaries = bank.get("summaries_sv" if sv else "summaries") or bank["summaries"]
    tex = personal(translate((ROOT / "templates" / "cv.tex").read_text(), "cv", lang), lang, local)
    tex = fill_sections(tex, {**bank_sections(bank, lang),
                              "EXPERIENCE": ats_spaces("\n".join(exp)),
                              "PROJECTS": ats_spaces("\n".join(proj[x] for x in ans.get("projects", [])[:3] if x in proj)),
                              "SKILLS": "\n".join(skills)})
    tex = tex.replace("%%ICONDIR%%", (ROOT / "templates" / "icons").as_posix() + "/")
    intro = escape(cv_summary(ans, lang)) or summaries.get(ans.get("summary"), "")
    return nfc(tex.replace("%%SUMMARY%%", ats_spaces(intro)))



def ats_spaces(tex):
    """A real space character wherever a space touches an italic run (\\atsspace = \\pdffakespace).
    pdfTeX writes no space at a style change, so parsers that join text runs read
    'NativeandVercel'. Layout is unchanged; under XeTeX \\atsspace does nothing."""
    tex = re.sub(r"(\\textit\{[^{}]*\})(?=[ \t])", r"\1\\atsspace{}", tex)
    return re.sub(r"(?<=[ \t])(\\textit\{)", r"\\atsspace{}\1", tex)


MONTHS_SV = "januari februari mars april maj juni juli augusti september oktober november december".split()


def render_letter(ans, lang="en", local=True):
    tex = personal(translate((ROOT / "templates" / "letter.tex").read_text(), "letter", lang), lang, local)
    if lang == "sv":  # \today prints an English date
        d = dt.date.today()
        tex = tex.replace("\\today", f"{d.day} {MONTHS_SV[d.month - 1]} {d.year}")
    body = "\n\n".join(escape(p) for p in ans["paragraphs"])
    return nfc(tex.replace("%%FONTDIR%%", (ROOT / "templates" / "fonts").as_posix() + "/")
               .replace("%%ICONDIR%%", (ROOT / "templates" / "icons").as_posix() + "/")
               .replace("%%ROLE%%", escape(ans.get("role_title", "")))
               .replace("%%SALUTATION%%", escape(ans.get("salutation", "Dear hiring team,")))
               .replace("%%BODY%%", body))


def compile_tex(path, engine):
    """pdflatex when asked for and installed: only pdfTeX writes real space characters
    (\\pdfinterwordspaceon, \\pdffakespace), so naive ATS parsers don't glue words. Else tectonic
    (XeTeX: small, fetches only the packages it needs), else the given TeX Live engine."""
    if engine == "pdflatex" and shutil.which("pdflatex"):
        cmd = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", path.name]
    elif shutil.which("tectonic"):
        cmd = ["tectonic", "--keep-logs", path.name]
    elif shutil.which(engine):
        cmd = [engine, "-interaction=nonstopmode", "-halt-on-error", path.name]
    else:
        return None, f"no LaTeX found: `brew install tectonic`, or compile {path.name} in Overleaf"
    for _ in range(1 if cmd[0] == "tectonic" else 2):  # tectonic reruns by itself
        r = subprocess.run(cmd, cwd=path.parent, capture_output=True, text=True)
    pdf = path.with_suffix(".pdf")
    if r.returncode != 0:
        # tectonic can fail before LaTeX starts (no network for its packages, disk full): then there's
        # no .log, so show the tail of what it printed instead
        err = "\n".join((r.stderr or r.stdout).strip().splitlines()[-8:])
        log = path.with_suffix(".log")
        missing = re.search(r"file `([\w.-]+)' not found", log.read_text(errors="ignore") if log.exists() else r.stdout, re.I)
        if missing:  # TinyTeX installs packages on request
            name = missing.group(1)
            known = {"fullpage.sty": "preprint", "sourcesanspro.sty": "sourcesans", "ly1enc.def": "ly1"}
            pkg = known.get(name) or (name[:-4] if name.endswith(".sty") else None)  # x.sty is usually package x
            if pkg:
                return None, f"{path.name}: LaTeX package '{pkg}' is missing. Run: tlmgr install {pkg}"
            return None, (f"{path.name}: LaTeX file '{name}' is missing. Find its package with "
                          f"`tlmgr search --global --file {name}`, then tlmgr install it.")
        return None, f"{path.name} failed to compile ({cmd[0]}):\n{err}"
    note = ("  (XeTeX writes no real spaces around italics: some ATS read 'NativeandVercel'. "
            "Install TinyTeX for pdflatex, see README.)") if engine == "pdflatex" and cmd[0] != "pdflatex" else ""
    return pdf, f"{pdf.name} ok ({cmd[0]}){note}"


def file_stem():
    return me()["name"].replace(" ", "_")


def render(job, ans, force=False, humanize=True):
    """Write CV + letter for an answer, compile, and run all checks. Returns the output folder.
    humanize: give the letter a second pass in his voice first (humanize.py); once per answer."""
    d = out_dir(job)
    (d / "answer.json").write_text(json.dumps(ans, indent=2, ensure_ascii=False))
    print(f"Verdict: {ans['verdict'].upper()}\n  Why: {ans['reason']}\n"
          f"  The company: {ans['company_does']}\n  Their stack: {ans['stack']}\n")
    if ans["verdict"] == "skip" and not force:
        print("Stopped: verdict is skip (add --force to render anyway).")
        return d
    kind = ans.get("letter_kind") or "letter"  # NOTE: answers from before letter_kind are letters
    if not ans.get("paragraphs") and kind != "none":
        print("Stopped: the answer has no cover letter (a skip answer leaves it out; run apply --force).")
        return d
    bank = load_bank()
    check_ids(ans, bank)
    stem = file_stem()
    lang = language(ans, bank)
    print(f"Language: {'Swedish' if lang == 'sv' else 'English'}")
    local = is_local(job, ans)
    if not local:
        print(f"The job is in {job_place(job, ans)}: your location is left out of the CV and letter.")
    fit_one_page(d / f"{stem}_CV.tex", ans, bank, lang, local)
    letter_lang = "sv" if ans.get("language") == "sv" else "en"
    if kind == "note" and (flags := note_checks(ans["paragraphs"], ans.get("note_plan"), job.get("text", ""))):
        print("Note checks: " + "; ".join(flags))
        ans["paragraphs"] = fix_note(ans, flags, letter_lang, job.get("text", ""))
        (d / "answer.json").write_text(json.dumps(ans, indent=2, ensure_ascii=False))
    if humanize:
        import humanize as H
        H.apply(ans, letter_lang)
        (d / "answer.json").write_text(json.dumps(ans, indent=2, ensure_ascii=False))
    if kind == "none":
        # NOTE: the ad doesn't want a letter; remove one from an earlier run so it isn't sent by mistake
        for f in d.glob(f"{stem}_Cover_Letter.*"):
            f.unlink()
        print("The ad doesn't want a cover letter: only the CV is made.")
    else:
        (d / f"{stem}_Cover_Letter.tex").write_text(render_letter(ans, letter_lang, local))
        if kind == "note":
            print("The ad asks for a short note instead of a cover letter: the letter file holds the note.")
    if job.get("apply"):  # NOTE: the board's own apply fields fill what the ad text left out
        ans["how_to_apply"] = apply_details(ans.get("how_to_apply"), job["apply"])
        (d / "answer.json").write_text(json.dumps(ans, indent=2, ensure_ascii=False))
    print(how_to_apply(ans))
    (d / "email.txt").unlink(missing_ok=True)
    if isinstance(ans.get("email"), dict) and ans["email"].get("body"):
        (d / "email.txt").write_text(email_text(ans))
        print(f"Their ad asks for an email: {d / 'email.txt'} (m in the UI opens it as a Mail draft).")
    build(d)
    return d


def apply_details(h, apply):
    """Claude's how_to_apply, with gaps filled from the board's apply fields (Platsbanken's application_details).

    Claude's reading wins where it found something; "method" may become "platsbanken" (apply on the ad page).
    """
    h = dict(h or {"method": "unknown", "to": "", "reference": "", "asks": [], "deadline": ""})
    a = apply or {}
    if h.get("method") in (None, "", "unknown"):
        if a.get("email"):
            h.update(method="email", to=h.get("to") or a["email"])
        elif a.get("url"):
            h.update(method="form", url=a["url"])
        elif a.get("via_af"):
            h["method"] = "platsbanken"
    elif h.get("method") == "email" and not h.get("to") and a.get("email"):
        h["to"] = a["email"]
    elif h.get("method") == "form" and not h.get("url") and a.get("url"):
        h["url"] = a["url"]
    for key in ("reference", "deadline"):
        if not h.get(key) and a.get(key):
            h[key] = a[key]
    return h


def how_to_apply(ans):
    """The ad's application instructions as a few lines, with what your profile can't answer."""
    h = ans.get("how_to_apply") or {}
    where = {"email": f"by email to {h.get('to') or '?'}",
             "form": "through their form" + (f" ({h['url']})" if h.get("url") else " or portal"),
             "platsbanken": "on Platsbanken, through the ad's page"}
    # NOTE: the ad may say what to send but not where; never print "doesn't say" above their asks
    how = where.get(h.get("method"), "the ad doesn't say where to send it; apply through the ad's page")
    lines = [f"How to apply: {how}"
             + (f", reference {h['reference']}" if h.get("reference") else "")
             + (f", deadline {h['deadline']}" if h.get("deadline") else "") + "."]
    if h.get("asks"):
        lines.append("They ask for: " + "; ".join(h["asks"]) + ".")
    if ans.get("missing"):
        lines.append("Not in your profile, add it yourself: " + "; ".join(ans["missing"]) + ".")
    return "\n".join(lines)


def email_text(ans):
    """email.txt: To, Subject, then the body, ready to paste (or open with mailto())."""
    h, e = ans.get("how_to_apply") or {}, ans["email"]
    attach = f"{file_stem()}_CV.pdf" + (f", {file_stem()}_Cover_Letter.pdf" if ans.get("paragraphs") else "")
    return f"To: {h.get('to', '')}\nSubject: {e.get('subject', '')}\nAttach: {attach}\n\n{e['body'].strip()}\n"


def mailto(d):
    """A mailto: URL for the email in job folder d (Mail can't attach files from a link)."""
    head, body = (d / "email.txt").read_text().split("\n\n", 1)
    fields = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    q = urllib.parse.urlencode({"subject": fields.get("Subject", ""), "body": body.strip()},
                               quote_via=urllib.parse.quote)
    return f"mailto:{fields.get('To', '')}?{q}"


def email_checks(text, ans):
    """Problems with email.txt: lint hits, and the reference the ad asks for not being in it."""
    head, body = text.split("\n\n", 1)
    found = [f"email: [{r}] {s}" for r, s in lint(body)]
    ref = (ans.get("how_to_apply") or {}).get("reference")
    if ref and ref not in text:
        found.append(f"email: the reference {ref} isn't in it")
    return found


def fit_one_page(cv, ans, bank, lang, local=True):
    """Write the CV; while it compiles to more than one page, drop the least relevant project
    (Claude lists them most relevant first). Without LaTeX or a page counter it just writes it."""
    import ats
    projects = ans["projects"][:3]
    for k in range(len(projects), -1, -1):
        cv.write_text(render_cv({**ans, "projects": projects[:k]}, bank, lang, local))
        if k == 0:
            return
        pdf, _ = compile_tex(cv, "pdflatex")
        if not pdf or (ats.page_count(pdf) or 1) <= 1:
            return
        print(f"CV ran over one page: left out project '{projects[k - 1]}'.")


def build(d):
    """Compile whatever .tex files a job folder has, then lint + ATS-check. Also `./jh check`."""
    stem = file_stem()
    for name, engine in ((f"{stem}_CV.tex", "pdflatex"), (f"{stem}_Cover_Letter.tex", "pdflatex")):
        if (d / name).exists():
            print(compile_tex(d / name, engine)[1])  # both pdflatex when installed: real spaces and hyphens
    report(d)


NOTE_WORDS = (150, 250)
# NOTE: a degree or a job: enough to say who he is, in either language
BACKGROUND = re.compile(r"\b(master'?s?|bachelor'?s?|degree|m\.?\s?sc|b\.?\s?sc|graduate[ds]?|studied|"
                        r"thesis|i work|i am a|i'm a|developer at|engineer at|examen|master|kandidat|"
                        r"jag arbetar|jag jobbar|jag är)\b", re.I)


CLOSING_MAX = 20  # words in the last paragraph: "Thank you for your time. I look forward to hearing from you."


def _template_background():
    """The first paragraph of his note template after the salutation, for allowed tool names."""
    paras = [p for p in re.split(r"\n\s*\n", note_template()) if p.strip() and not p.lstrip().startswith(("Dear", "Hej"))]
    return re.sub(r"^\[[^\]]*\]\n", "", paras[0]) if paras else ""


def note_checks(paragraphs, plan=None, ad=""):
    """What a short note is missing: its length, a line of background, his strongest match for the role,
    a short closing line; and tool names from his CV that the ad doesn't use (ad: the job text)."""
    text = " ".join(paragraphs)
    found = []
    lo, hi = NOTE_WORDS
    if not lo <= (n := len(text.split())) <= hi:
        found.append(f"{n} words, it must be {lo}-{hi}")
    if not BACKGROUND.search(text):
        found.append("no background: add one or two sentences on his degree or current role")
    match = ((plan or {}).get("strongest_match") or "").strip()
    if match and match.lower() not in text.lower():
        found.append(f"it never names his strongest match for this role, {match}")
    if paragraphs and len(paragraphs[-1].split()) > CLOSING_MAX:
        found.append("no closing line: end with one short line, as in his template")
    if ad:
        allowed = f"{ad} {match} {_template_background()}".lower()
        names = [latex_plain(n) for s in load_bank().get("skill", []) for n in s["items"]]
        # NOTE: 1-2 letter names ("Go", "C#") are left out: "go" is also a plain word
        extra = sorted({n for n in names if len(n) > 2 and _names_in(n, text) and not _names_in(n, allowed)})
        if extra:
            found.append("names tools the ad doesn't use: " + ", ".join(extra))
    return found


def _names_in(name, text):
    """name as a whole word in text, ignoring case ("Go" isn't found in "good")."""
    return re.search(rf"(?<![\w+#.]){re.escape(name.lower())}(?![\w+#])", text.lower()) is not None


def fix_note(ans, flags, lang, ad=""):
    """One Claude round on the note's flags. Kept only if the checks pass and lint finds nothing new."""
    system = ("You fix a short application note. Keep his facts, voice and paragraph plan; change only what "
              "the problems below need. Use only facts from the profile. Reply with only JSON: "
              '{"paragraphs": ["...", "..."]}')
    user = ["# Profile", profile_text(), "# Note plan", json.dumps(ans.get("note_plan") or {}, ensure_ascii=False),
            f"# Language\n{'Swedish' if lang == 'sv' else 'English'}", "# Problems (must fix)",
            "\n".join(f"- {f}" for f in flags), "# The note", json.dumps({"paragraphs": ans["paragraphs"]}, ensure_ascii=False)]
    if template := note_template():  # NOTE: so a fix keeps his wording and order
        user[:0] = ["# His note template (keep its wording where the note uses it)", template]
    try:
        new = parse_answer(ask_claude(system, "\n\n".join(user))).get("paragraphs")
    except Exception as e:  # NOTE: a failed fix keeps the note; report() lists what is still wrong
        print(f"Note fix didn't run ({e}); keeping the note as it is.")
        return ans["paragraphs"]
    cv = cv_bullets()
    if (not isinstance(new, list) or not new or note_checks(new, ans.get("note_plan"), ad)
            or len(lint(" ".join(new), cv)) > len(lint(" ".join(ans["paragraphs"]), cv))):
        print("Note fix didn't pass the checks; keeping the note as it is.")
        return ans["paragraphs"]
    print("Note fixed.")
    return new


def letter_body(tex_path):
    """The letter's text as it is in the .tex now (your hand edits included), paragraphs
    separated by blank lines."""
    body = tex_path.read_text().split("% BODY START")[1].split("% BODY END")[0].split("\n", 1)[1]
    paras = [latex_plain(p) for p in re.split(r"\n\s*\n", body) if p.strip()]
    return "\n\n".join(re.sub(r"\\([%$#_])", r"\1", p) for p in paras)


def cv_bullets():
    """The CV's item and project text, both languages: what a letter must not repeat word for word.
    The check after building and the humanize pass both use this, so they agree."""
    bank = load_bank()
    return " ".join(latex_plain(i.get(k, "")) for i in bank["item"] + bank["project"]
                    for k in ("latex", "latex_sv"))  # a Swedish letter can repeat the Swedish CV


def report(d):
    """Lint the letter and ATS-check both PDFs in an output folder. Also used by `./jh check`."""
    job = json.loads((d / "job.json").read_text())
    ans = json.loads((d / "answer.json").read_text()) if (d / "answer.json").exists() else {}
    stem, lines = file_stem(), []
    letter_tex = d / f"{stem}_Cover_Letter.tex"
    if letter_tex.exists():  # read the .tex, so hand edits are checked too
        body = letter_body(letter_tex)
        lines += [f"letter: [{r}] {s}" for r, s in lint(body, cv_bullets())]
        # NOTE: a little slack past each range; the closing line counts too
        if ans.get("letter_kind") == "note":
            # NOTE: hand edits are checked too; the closing line counts, so a little slack
            plan = ans.get("note_plan")
            paras = [p for p in body.split("\n\n") if p.strip()]
            lines += [f"note: {f}" for f in note_checks(paras, plan, job.get("text", "")) if "words" not in f]
            if not NOTE_WORDS[0] - 10 <= (n := len(body.split())) <= NOTE_WORDS[1] + 15:
                lines.append(f"note: {n} words, aim for {NOTE_WORDS[0]}-{NOTE_WORDS[1]}")
        elif not 300 <= (n := len(body.split())) <= 480:
            lines.append(f"letter: {n} words, aim for 330-450")
    for lang in ("en", "sv"):  # the CV intro is Claude's own text, so it gets the letter's lint
        lines += [f"cv intro ({lang}): [{r}] {s}" for r, s in lint(cv_summary(ans, lang))]
        if (n := len(cv_summary(ans, lang).split())) > 55:  # NOTE: resume-style intro, 35-55 words
            lines.append(f"cv intro ({lang}): {n} words, aim for 35-55 so it fits the page")
    if (d / "email.txt").exists():  # read the file, so hand edits are checked too
        lines += email_checks((d / "email.txt").read_text(), ans)
    board = {"pdfs": {}, "ad": None}  # NOTE: the job board's version of the checks; checks.txt is the CLI's
    for kind, pdf in (("cv", d / f"{stem}_CV.pdf"), ("letter", d / f"{stem}_Cover_Letter.pdf")):
        if pdf.exists():
            problems, notes = ats.check(pdf, kind, job.get("text", ""), ans.get("stack", ""))
            lines += [f"{kind} ATS problem: {p}" for p in problems] + [f"{kind}: {n}" for n in notes]
            text, found, _ = ats.scan(pdf, kind)
            if text is None:  # nothing here can read PDFs
                continue
            board["pdfs"][kind] = ats.pdf_problems(found)
            if kind == "cv":
                board["ad"] = ats.ad_check(ans.get("requirements"), text, job.get("text", ""), ans.get("stack", ""))
    (d / "checks.json").write_text(json.dumps(board, indent=2, ensure_ascii=False))
    (d / "checks.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines) if lines else "Checks: clean")
    print(f"Files in {d}")
