"""Terminal UI: browse ranked jobs, fetch, rate and tailor. Run: ./jh ui
Needs `pip install textual`. For PDF pages inside the terminal (Ghostty, kitty, iTerm2, WezTerm):
`pip install 'textual-image[textual]'` and `brew install poppler`. Without them, `o` opens the PDFs in Preview."""
import contextlib
import json
import shutil
import subprocess
import sys
import time
import webbrowser

try:
    import textual_image.renderable  # noqa: F401  before the app starts: it asks the terminal what it can draw
    from textual_image.widget import Image
except ImportError:
    Image = None

from rich.console import Group
from rich.rule import Rule
from rich.text import Text
from textual import work
from textual.app import App
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.coordinate import Coordinate
from textual.screen import ModalScreen
from textual.widgets import DataTable, Footer, Header, RichLog, Static

import fetch
import rank
import tailor
from sources import short_id


def grade(value, good, ok):
    return "dim" if value < 0 else "green" if value >= good else "yellow" if value >= ok else "red"


def pdfs(job):
    d, stem = tailor.out_path(job), tailor.file_stem()
    return [p for p in (d / f"{stem}_CV.pdf", d / f"{stem}_Cover_Letter.pdf") if p.exists()]


def pages(paths):
    """Each PDF page as a PNG (pdftoppm, from poppler), since terminals draw images, not PDFs."""
    out = []
    for pdf in paths:
        (pdf.parent / "preview").mkdir(exist_ok=True)
        prefix = pdf.parent / "preview" / pdf.stem
        subprocess.run(["pdftoppm", "-png", "-r", "150", pdf, prefix], check=True)
        out += sorted(prefix.parent.glob(f"{pdf.stem}-*.png"))  # pdftoppm names them <stem>-1.png, -2.png ...
    return out


CLIPBOARD = shutil.which("pbcopy") and shutil.which("pbpaste")
waiting = {}  # {"sid": job whose prompt is on the clipboard}, so a reply can't land on the wrong job


def answer_on_clipboard():
    try:
        ans = tailor.parse_answer(subprocess.run(["pbpaste"], capture_output=True, text=True).stdout)
        return ans if "verdict" in ans else None
    except ValueError:  # the prompt itself, or anything else that isn't Claude's JSON
        return None


def tailor_one(sid):
    """t: ask Claude for a verdict, CV and letter, and build them. A job tailored before keeps its
    old files in previous/<time>/, so nothing you edited is lost.
    Without Claude Code or an API key, asking takes two presses: the first copies the prompt,
    the second reads Claude's JSON reply from the clipboard."""
    job = tailor.load_job(sid)
    d = tailor.out_dir(job)
    system, user = tailor.build_prompt(job, tailor.load_bank())
    if tailor.backend():
        print(f"Asking Claude via {tailor.backend()}. This takes a minute or two.")
        ans = tailor.parse_answer(tailor.ask_claude(system, user))
    elif waiting.get("sid") == sid and (ans := answer_on_clipboard()):
        waiting.clear()
    else:
        (d / "prompt.md").write_text(system + "\n\n---\n\n" + user)
        if not CLIPBOARD:
            print(f"Paste {d / 'prompt.md'} into Claude, save its reply as reply.json there, run ./jh render.")
            return
        subprocess.run(["pbcopy"], input=system + "\n\n---\n\n" + user, text=True, check=True)
        waiting["sid"] = sid
        print("Step 1 of 2: the prompt is on your clipboard. Paste it into Claude (claude.ai),\n"
              "copy Claude's whole JSON reply, then come back and press t again on this job.")
        return
    if kept := keep_previous(d):
        print(f"Your earlier version is in {kept}")
    (d / "reply.json").write_text(json.dumps(ans, indent=2, ensure_ascii=False))
    tailor.render(job, ans)
    if ans["verdict"] == "skip":
        print("Claude says skip, so no PDFs. b builds them anyway.")
    elif pdfs(job):
        print("Done. v views the PDFs here, o opens them in Preview.")


def keep_previous(d):
    """Move this job's earlier CV, letter and answer into previous/<time>/ before a new tailoring."""
    old = [f for f in d.iterdir() if f.is_file() and (f.suffix in (".tex", ".pdf") or f.name == "answer.json")]
    if not old:
        return None
    dest = d / "previous" / time.strftime("%Y-%m-%d_%H%M%S")
    dest.mkdir(parents=True)
    for f in old:
        f.rename(dest / f.name)
    return dest


def build_one(sid):
    """b: build the PDFs from what's in the job's folder, without asking Claude: compile the .tex
    files (after you edit them), or build from Claude's saved answer even if it said skip."""
    job = tailor.load_job(sid)
    d = tailor.out_path(job)
    if list(d.glob("*.tex")):
        tailor.build(d)
    elif (d / "answer.json").exists():
        print("Building from Claude's saved answer.")
        tailor.render(job, json.loads((d / "answer.json").read_text()), force=True)
    else:
        print("Nothing to build yet. Press t to tailor this job.")
        return
    if pdfs(job):
        print("Done. v views the PDFs here, o opens them in Preview.")


def check_summary(d):
    """checks.txt (written on every build) in one line; the full list is in the log when you press t."""
    lines = (d / "checks.txt").read_text().splitlines() if (d / "checks.txt").exists() else []
    parts = []
    if n := sum(line.startswith("letter: [") for line in lines):
        parts.append(f"{n} letter issue{'s' * (n > 1)}")
    if n := sum("ATS problem" in line for line in lines):
        parts.append(f"{n} ATS problem{'s' * (n > 1)}")
    if any("skipped:" in line for line in lines):
        parts.append("ATS check skipped (pip install pypdf)")
    return ("Checks: " + ", ".join(parts) + ". b lists them in the log.") if parts else "Checks clean."


VERDICT_STYLE = {"apply": "bold green", "maybe": "bold yellow", "skip": "bold red"}


def saved_answer(job):
    """Claude's answer from this job's last tailoring, or {}."""
    answer = tailor.out_path(job) / "answer.json"
    return json.loads(answer.read_text()) if answer.exists() else {}


def verdict_line(job):
    """Claude's verdict from the last tailoring, as a coloured line for the job pane."""
    if not (ans := saved_answer(job)):
        return None
    t = Text()
    t.append(f"Verdict: {ans.get('verdict', '?').upper()}", VERDICT_STYLE.get(ans.get("verdict"), "bold"))
    t.append(f"  {ans.get('reason', '')}\n")
    if ans.get("how_to_apply"):  # the ad's own instructions: where to send it, reference, what to include
        for line in tailor.how_to_apply(ans).splitlines():
            t.append(line + "\n", "yellow" if line.startswith("Not in your profile") else "cyan")
        if (tailor.out_path(job) / "email.txt").exists():
            t.append("They want an email: m opens it as a Mail draft (attach the PDFs yourself).\n", "cyan")
    return t


def status(job):
    """One line on where this job is in the tailoring flow, and what to press next."""
    d = tailor.out_path(job)
    if waiting.get("sid") == short_id(job):  # first: you may be re-tailoring a job that has PDFs
        return "Waiting for Claude's reply: copy its whole JSON answer, then press t.", "yellow"
    built, answer = pdfs(job), d / "answer.json"
    newest_pdf = max((p.stat().st_mtime for p in built), default=0)
    if answer.exists() and answer.stat().st_mtime > newest_pdf:  # the latest answer built nothing
        ans = json.loads(answer.read_text())
        if ans.get("verdict") == "skip":
            return "No PDFs: Claude says skip (why below). b builds them anyway.", "yellow"
    if built:
        return "Built: " + " and ".join("CV" if "_CV" in p.name else "letter" for p in built) + ". " + \
            check_summary(d), "green"
    if list(d.glob("*.tex")):
        hint = "Press b to build them." if tailor.shutil.which("tectonic") else \
            "Install LaTeX (brew install tectonic), then press b."
        return f"CV and letter written, but no PDFs yet. {hint}", "yellow"
    return "Not tailored yet. Press t.", "dim"


class LogWriter:
    """File-like: print() inside the job modules lands in the log pane, line by line."""
    def __init__(self, app):
        self.app, self.buf = app, ""

    def write(self, s):
        self.buf += s
        *lines, self.buf = self.buf.split("\n")
        for line in lines:
            self.app.call_from_thread(self.app.say, line)
        return len(s)

    def flush(self):
        pass


class PdfScreen(ModalScreen):
    BINDINGS = [("escape,q,v", "app.pop_screen", "close"),
                ("right,l", "page(1)", "next page"), ("left,h", "page(-1)", "previous page")]
    CSS = "PdfScreen { align: center middle; } PdfScreen Image { width: auto; height: 100%; }"

    def __init__(self, pngs):
        super().__init__()
        self.pngs, self.i = pngs, 0

    def compose(self):
        yield Image(self.pngs[0])
        yield Footer()

    def action_page(self, step):
        self.i = (self.i + step) % len(self.pngs)
        self.query_one(Image).image = self.pngs[self.i]


class JobsApp(App):
    TITLE = "jobhunt"
    CSS = """
    #jobs { width: 55%; }
    #detail { height: 2fr; border: round $primary; padding: 0 1; }
    RichLog { height: 1fr; border: round $secondary; }
    #busy { display: none; height: 1; padding: 0 2; color: $accent; text-style: bold; }
    """
    BINDINGS = [("f", "fetch", "fetch"), ("r", "rate", "rate fit"), ("t", "tailor", "tailor"),
                ("b", "build", "build PDFs"), ("v", "view", "view PDFs"),
                ("o", "open", "open in Preview"), ("u", "url", "open ad"), ("m", "mail", "email draft"),
                ("a", "applied", "applied"),
                ("c", "clean", "clean board"), ("q", "quit", "quit")]

    rows = []

    def compose(self):
        yield Header()
        with Horizontal():
            yield DataTable(id="jobs", cursor_type="row", zebra_stripes=True)
            with Vertical():
                with VerticalScroll(id="detail"):
                    yield Static(id="ad")
                yield RichLog(wrap=True, markup=False)
                yield Static(id="busy")
        yield Footer()

    known = None  # jobs on the board when the UI opened; anything else gets a NEW! tag
    frame = 0
    applied = {}

    def on_mount(self):
        self.query_one(DataTable).add_columns("fit", "stack", "yrs", "title", "company", "location")
        self.reload()
        self.set_interval(0.15, self.wave)
        import track
        if line := track.reminder():
            self.say(line)

    def say(self, line):
        self.query_one(RichLog).write(line)

    def header(self, label):
        """A full-width block in the log, so each run's output starts somewhere you can see."""
        log = self.query_one(RichLog)
        log.write("")
        log.write(Rule(style="cyan"))
        log.write(Text(label, "bold cyan"))
        log.write(Rule(style="cyan"))

    def job(self):
        return self.rows[self.query_one(DataTable).cursor_row][2] if self.rows else None

    def is_new(self, j):
        return (j["url"] or j["id"]) not in self.known

    def title_cell(self, j):
        t = Text(j["title"], VERDICT_STYLE.get(saved_answer(j).get("verdict"), "").replace("bold ", ""))
        if self.is_new(j):
            t.append("  ")
            lit = self.frame % 8  # letters 0-3 take turns; 4-7 is the pause between waves
            for i, ch in enumerate("NEW!"):
                t.append(ch, "bold black on yellow" if i == lit else "bold yellow")
        if self.is_applied(j):
            t = Text("✓ ") + t
            t.stylize("dim")
        return t

    def is_applied(self, j):
        return (j["url"] or j["id"]) in self.applied

    def action_applied(self):
        """Mark the highlighted job applied (or unmark it). `c` then takes it off the board."""
        j = self.job()
        if not j:
            return
        import track
        now = track.toggle(j)
        self.say(f"{'Applied' if now else 'Not applied'}: {j['title']} | {j['company']}")
        if now:  # what you changed before sending teaches the next drafts
            import learn
            if n := learn.learn(tailor.out_path(j)):
                self.say(f"Saved {n} of your edits to your corrections file for the next letters.")
        self.reload()

    def wave(self):
        """Light up NEW! one letter at a time, left to right."""
        new = [(i, r[2]) for i, r in enumerate(self.rows) if self.is_new(r[2])]
        if new:
            self.frame += 1
            table = self.query_one(DataTable)
            for i, j in new:
                table.update_cell_at(Coordinate(i, 3), self.title_cell(j))

    def reload(self):
        table, current = self.query_one(DataTable), self.job()
        table.clear()
        try:
            self.rows = rank.rows(rank.load_jobs(500))
        except SystemExit as e:  # no jobs saved yet
            self.rows = []
            self.say(str(e))
            return
        if self.known is None:
            self.known = {r[2]["url"] or r[2]["id"] for r in self.rows}
        self.applied = rank.load_applied()
        for f, cov, j, gaps, yrs, reason, matched, wanted in self.rows:
            cells = [Text(f"{f}/10" if f >= 0 else "-", grade(f, 7, 5)),
                     Text(f"{matched}/{wanted}" if wanted else "-", grade(cov if wanted else -1, 0.75, 0.5)),
                     Text(str(yrs) if yrs else "-", "red" if yrs >= 3 else "" if yrs else "dim"),
                     self.title_cell(j), Text(j["company"]), Text(j.get("location") or "-")]
            if self.is_applied(j):
                for c in cells:
                    c.stylize("dim")
            table.add_row(*cells)
        rank.LAST.write_text(json.dumps([short_id(r[2]) for r in self.rows]))  # so `./jh show 3` = row 3 here
        ids = [short_id(r[2]) for r in self.rows]
        if current and short_id(current) in ids:  # keep the cursor on the same job after a refresh
            table.move_cursor(row=ids.index(short_id(current)))
        self.sub_title = f"{len(self.rows)} jobs · Claude via {tailor.backend() or 'copy-paste'}"
        if self.rows:
            self.show(table.cursor_row)

    def on_data_table_row_highlighted(self, event):
        self.show(event.cursor_row)

    def show(self, row):
        """Right pane: the job, where it stands, then the ad. Check details stay in the log."""
        f, cov, j, gaps, yrs, reason, matched, wanted = self.rows[row]
        head = Text()
        head.append(j["title"] + "\n", "bold")
        head.append(f"{j['company']} · {j.get('location') or '-'}\n{j['url']}\n\n", "dim")
        fit = Text()  # how the job fits you
        if (verdict := verdict_line(j)):
            fit.append_text(verdict)
        if reason:
            fit.append(f"Fit {f}/10: {reason}\n", grade(f, 7, 5))
        if gaps:
            fit.append("Missing from your CV: " + ", ".join(gaps) + "\n", "yellow")
        line, style = status(j)  # what you have for it, and what to press
        ad = Text(j["text"])
        if len(j["text"]) < 300:
            ad = Text("Short ad from a list API. Tailoring reads the full page.\n\n", "dim") + ad
        blank = Text("")
        head.rstrip()  # in place; the blank lines between blocks come from `blank`
        fit.rstrip()
        parts = [head, blank]
        if fit:
            parts += [fit, blank, Rule(style="dim")]
        t = Group(*parts, Text(line, style), blank, Rule("job ad", style="dim"), ad)
        self.query_one("#ad", Static).update(t)
        self.query_one("#detail").scroll_home(animate=False)

    @work(thread=True, exclusive=True)
    def task(self, label, fn, busy="Working"):
        """Run a slow step off the UI thread, with its print() output in the log pane
        and moving dots above the log until it's done."""
        self.call_from_thread(self.header, label)
        self.call_from_thread(self.busy_start, busy)
        try:
            self._run(fn)
        finally:
            self.call_from_thread(self.busy_stop)

    DOTS = ["●∙∙", "∙●∙", "∙∙●", "∙●∙"]

    def busy_start(self, text):
        self.busy_text, self.busy_since, self.busy_frame = text, time.monotonic(), 0
        self.query_one("#busy").display = True
        self.busy_tick()
        self.busy_timer = self.set_interval(0.3, self.busy_tick)

    def busy_tick(self):
        self.busy_frame += 1
        seconds = int(time.monotonic() - self.busy_since)
        self.query_one("#busy", Static).update(
            f"{self.busy_text} {self.DOTS[self.busy_frame % len(self.DOTS)]} {seconds}s")

    def busy_stop(self):
        self.busy_timer.stop()
        self.query_one("#busy").display = False

    def _run(self, fn):
        with contextlib.redirect_stdout(LogWriter(self)):
            try:
                fn()
            except SystemExit as e:  # the modules exit with a message on user errors
                print(e)
            except Exception as e:  # network or LaTeX trouble must not kill the UI
                print(f"{type(e).__name__}: {e}")
        self.call_from_thread(self.reload)

    def action_fetch(self):
        import sync
        self.task("Syncing GitHub's jobs, then fetching...", sync.then_fetch, "Fetching jobs")

    def action_clean(self):
        import clean
        self.task("Checking which ads are closed...", clean.run, "Checking ads")

    def action_rate(self):
        jobs = [r[2] for r in self.rows if r[0] < 0]
        if not tailor.backend():
            return self.say("Rating needs Claude Code (`claude` on your PATH) or ANTHROPIC_API_KEY.")
        self.task(f"Rating {len(jobs)} unrated jobs, asking Claude...", lambda: print(rank.score(jobs) or "done"),
                  "Asking Claude")

    def action_tailor(self):
        if job := self.job():
            self.task(f"Tailoring: {job['title']} at {job['company']}", lambda: tailor_one(short_id(job)),
                      "Asking Claude")

    def action_build(self):
        if job := self.job():
            self.task(f"Building: {job['title']} at {job['company']}", lambda: build_one(short_id(job)),
                      "Building PDFs")

    def action_view(self):
        if not (job := self.job()):
            return
        if not (paths := pdfs(job)):
            self.say("No PDFs for this job yet. " + status(job)[0])
        elif Image is None or not shutil.which("pdftoppm"):
            self.say("Inline view needs: pip install 'textual-image[textual]' and brew install poppler. "
                     "Press o for Preview.")
        else:
            self.push_screen(PdfScreen(pages(paths)))

    def action_open(self):
        for p in pdfs(self.job()) if self.job() else []:
            subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", p])

    def action_url(self):
        if (job := self.job()) and job["url"]:
            webbrowser.open(job["url"])

    def action_mail(self):
        """m: open the application email as a draft in your mail app. Nothing is sent."""
        if not (job := self.job()):
            return
        d = tailor.out_path(job)
        if not (d / "email.txt").exists():
            return self.say("No email for this job: its ad doesn't ask for one (or press t to tailor it).")
        webbrowser.open(tailor.mailto(d))
        self.say(f"Draft opened in your mail app. Attach the PDFs from {d}, check it, then send it yourself.")


if __name__ == "__main__":
    JobsApp().run()
