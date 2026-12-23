"""Check a PDF the way an ATS sees it: extract the text layer and inspect it.

Text extraction uses poppler's pdftotext if installed (brew install poppler),
otherwise pypdf (pip install pypdf). Without either, the check is skipped.
"""
import re
import shutil
import subprocess

# Common stack terms. Only terms that appear in the ad are checked against the CV.
TERMS = """C++, C#, Python, Java, JavaScript, TypeScript, Golang, Rust, Kotlin, Swift, Lua, SQL, Bash,
Unreal, Unreal Engine, Unity, Godot, OpenGL, Vulkan, DirectX, HLSL, GLSL, Blender, Houdini, Maya, Perforce,
ROS, ROS2, AUTOSAR, ADAS, OpenSCENARIO, OpenDRIVE, CARLA, Simulink, MATLAB, Linux, Embedded,
React, React Native, Angular, Vue, Node.js, Django, Flask, FastAPI, .NET, Spring, Electron,
REST, GraphQL, gRPC, PostgreSQL, MySQL, MongoDB, SQLite, Redis, Supabase, Firebase,
Docker, Kubernetes, Terraform, AWS, Azure, GCP, Google Cloud, Vercel, CI/CD, Jenkins, GitHub Actions, GitLab, Git,
Agile, Scrum, Kanban, Jira, TDD, Unit testing,
PyTorch, TensorFlow, LLM, Machine learning, Computer vision, OpenCV, NumPy, Pandas,
Procedural generation, PCG, Multithreading"""
TERM_LIST = [t.strip() for t in TERMS.split(",")]  # edit freely; matching is case-insensitive

HEADINGS = {"experience": r"experience|employment|erfarenhet", "education": r"education|utbildning",
            "skills": r"skills|kompetens|färdigheter"}
BAD_CHARS = {
    "(cid:": "unmapped glyph (shows as (cid:NN))",
    "�": "replacement character",
    "¨": "split diaeresis (ä read as ¨ a)",
    "˝": "split accent",
    "\u0308": "decomposed ä/ö (letter + combining diaeresis)",
    "\u030a": "decomposed å (letter + combining ring)",
    "\x00": "unreadable text layer (NUL characters, e.g. broken ActualText from XeTeX)",
    "\u2011": "non-breaking hyphen (U+2011): URLs and names with '-' read wrong",
}


def pdf_text(pdf):
    if shutil.which("pdftotext"):
        return subprocess.run(["pdftotext", "-raw", str(pdf), "-"], capture_output=True, text=True).stdout
    try:
        import pypdf
        return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(str(pdf)).pages)
    except ImportError:
        return None


def page_count(pdf):
    if shutil.which("pdfinfo"):
        out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", out)
        return int(m.group(1)) if m else None
    try:
        import pypdf
        return len(pypdf.PdfReader(str(pdf)).pages)
    except ImportError:
        return None


def has_term(term, text):
    return re.search(r"(?<![\w+#])" + re.escape(term) + r"(?![\w+#])", text, re.I) is not None


def keyword_gaps(ad_text, cv_text, stack=""):
    """Stack terms the ad mentions that the CV text doesn't."""
    wanted = [t for t in TERM_LIST if has_term(t, ad_text) or has_term(t, stack)]
    return [t for t in wanted if not has_term(t, cv_text)], wanted


def scan(pdf, kind="cv"):
    """(text, problems, notes) for one PDF. Each problem is (code, message); the code is for PLAIN.
    text is None when nothing here can read PDFs."""
    text = pdf_text(pdf)
    if text is None:
        return None, [], ["skipped: to check ATS text, pip install pypdf (or brew install poppler)"]
    problems, notes = [], []
    if len(text.strip()) < 200:
        return text, [("empty", "almost no extractable text: an ATS will see an empty document")], notes
    if text.count("\xa0") > max(10, text.count(" ")):
        problems.append(("spaces", "spaces are non-breaking (U+00A0): keyword search may miss words"))
    for needle, why in BAD_CHARS.items():
        if needle in text:
            problems.append(("chars", f"{why}: {text[max(0, text.index(needle) - 20):text.index(needle) + 20]!r}"))
    if re.search(r"[-]", text):
        problems.append(("icons", "icon-font characters in the text layer (private-use Unicode)"))
    if re.search(r"[ﬀ-ﬆ]", text):
        notes.append("ligature characters (ﬁ/ﬂ) in text: most ATS cope, keyword search may not")
    if not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
        problems.append(("email", "no email address found"))
    if not re.search(r"\+?\d[\d ()-]{7,}\d", text):
        problems.append(("phone", "no phone number found"))
    if kind == "cv":
        for name, pat in HEADINGS.items():
            if not re.search(pat, text, re.I):
                problems.append((name, f"no '{name}' section heading found"))
        pages = page_count(pdf)
        if pages and pages > 1:
            problems.append(("pages", f"CV is {pages} pages: cut a bullet in the .tex (then b), or t to re-tailor"))
    return text, problems, notes


def check(pdf, kind="cv", ad_text="", stack=""):
    """Return (problems, notes). Problems are things an ATS will likely get wrong."""
    text, found, notes = scan(pdf, kind)
    if text and kind == "cv" and (ad_text or stack) and "empty" not in dict(found):
        gaps, wanted = keyword_gaps(ad_text, text, stack)
        notes.append(f"ad keywords found in CV: {len(wanted) - len(gaps)}/{len(wanted)}")
        if gaps:
            notes.append("in the ad but not in your CV: " + ", ".join(gaps)
                         + " (add to bank.toml only if true)")
    return [m for _, m in found], notes


# ---------- the same checks for the job board: plain words, one status per thing the ad asks for ----------

# NOTE: what the board says for each problem code: (what's wrong, what to do about it)
PLAIN = {
    "empty": ("An ATS sees an empty page.", "The text in this PDF can't be read, so make it again before you send it."),
    "spaces": ("An ATS may run words together.", "The spaces in this PDF are a kind some systems don't recognise."),
    "chars": ("Some letters can't be read.", "An ATS would see broken characters in place of a few letters."),
    "icons": ("Some icons turn into odd characters.", "An ATS may show them as broken text."),
    "email": ("There's no email address.", "Add it under About you in Settings, then make them again."),
    "phone": ("There's no phone number.", "Add it under About you in Settings, then make them again."),
    "experience": ("There's no heading for your work experience.", "An ATS uses it to find your jobs."),
    "education": ("There's no heading for your education.", "An ATS uses it to find your studies."),
    "skills": ("There's no heading for your skills.", "An ATS uses it to find what you can do."),
    "pages": ("Your CV is longer than one page.", "Shorten or remove a point under Your CV in Settings, then make them again."),
}


def pdf_problems(found):
    """scan()'s problems in plain words, each kind once."""
    return [{"what": PLAIN[c][0], "fix": PLAIN[c][1]} for c in dict.fromkeys(c for c, _ in found)]


def _words(s):
    return re.findall(r"[\w+#]+", s.lower())


def _haystacks(text):
    """The PDF's words, twice: a word split over two lines ("pipe-", "line") can be two words or one."""
    joined = re.sub(r"(?<=\w)[-\u00ad]\s*\n\s*(?=\w)", "", text)
    return [" " + " ".join(_words(t)) + " " for t in (text, joined)]


def says(phrase, hay):
    """Is the phrase in the PDF, word for word? Case, line breaks and punctuation don't count."""
    w = " ".join(_words(phrase))
    return bool(w) and any(f" {w} " in h for h in hay)


def _strings(v):
    return [x.strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def requirements(asked, cv_text):
    """Claude's requirements list against the finished CV. Each one gets a status:
    found: the CV words Claude pointed to are in the PDF, and so are the ad's own terms
    words: they are there, but a term the ad uses isn't
    missing: Claude found nothing, or what it quoted isn't in the PDF
    NOTE: Claude's answer is untrusted; only the PDF decides."""
    hay, out = _haystacks(cv_text), []
    for r in asked if isinstance(asked, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("ask"), str) or not r["ask"].strip():
            continue
        claimed = _strings(r.get("cv_words"))
        quotes = [q for q in claimed if says(q, hay)]
        # NOTE: "Python | Java" is one term with alternatives; any of them will do
        terms = [[a.strip() for a in t.split("|") if a.strip()] for t in _strings(r.get("terms"))]
        terms = [t for t in terms if t]
        seen = [next((a for a in t if says(a, hay)), None) for t in terms]
        absent = [t[0] for t, hit in zip(terms, seen) if not hit]
        present = [hit for hit in seen if hit]
        if claimed and not quotes and terms and not absent:
            quotes = present  # NOTE: misquoted, but every term the ad names is there
        status = "missing" if not quotes else "words" if absent else "found"
        out.append({"ask": r["ask"].strip(), "status": status, "quotes": quotes[:2],
                    "absent": absent, "present": present})
    return out[:10]


def ad_check(asked, cv_text, ad_text="", stack=""):
    """What the ad asks for against the CV: from Claude's list, else (older answers) the known terms."""
    if items := requirements(asked, cv_text):
        return {"by": "claude", "items": items}
    gaps, wanted = keyword_gaps(ad_text, cv_text, stack)
    return {"by": "terms", "items": [
        {"ask": t, "status": "missing", "quotes": [], "absent": [t], "present": []} if t in gaps else
        {"ask": t, "status": "found", "quotes": [t], "absent": [], "present": [t]} for t in wanted]}
