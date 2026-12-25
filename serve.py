"""The local engine behind the web UI: `./jh serve`. Standard library only, 127.0.0.1 only.

Serves web/dist and a JSON API. Reads run in-process; actions run `./jh <command>`, one at a time,
streamed to the page as server-sent events.
"""
import datetime as dt
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import onboard
import schedule as when
from home import OUT, STATE

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web" / "dist"  # `npm run build` in web/
VERSION = "0.6"
PORT = int(os.environ.get("JH_PORT", "8737"))
DEV_ORIGIN = "http://localhost:4321"  # `npm run dev` in web/
# NOTE: the public site (lme20.github.io/jobhunt-app/); an origin has no path. It still needs the key.
PAGES_ORIGIN = os.environ.get("JH_PAGES_ORIGIN", "https://lme20.github.io").rstrip("/")


def jh_command(args):
    """How to run `./jh ARGS` from here. The bundled app has no python or jh file to call, so it runs
    itself with --jh (menubar.main)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--jh", *args]
    return [sys.executable, str(ROOT / "jh"), *args]


def lasting_key():
    """The page's key, kept across restarts so bookmarks and the menu bar link keep working."""
    path = STATE / "engine-key"
    if path.exists() and len(key := path.read_text().strip()) >= 32:
        return key
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(24)
    path.touch(mode=0o600)
    path.write_text(key)  # NOTE: 0600 from touch; only this user can read it
    return key


TOKEN = lasting_key()  # TODO: a "forget this browser" button that makes a new one
ORIGINS = set()  # filled by run()


# ---------- events: one stream, many open pages ----------

class Events:
    """Sends each event to every open page; remembers Puffie's mood for late joiners."""

    def __init__(self):
        self.subs, self.lock = set(), threading.Lock()
        self.mood = {"mood": "idle", "say": ""}

    def publish(self, **ev):
        if "mood" in ev:
            self.mood = {"mood": ev["mood"], "say": ev.get("say", "")}
        with self.lock:
            for q in list(self.subs):
                q.put(ev)

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            self.subs.add(q)
        q.put({"type": "hello", "version": VERSION, "update": UPDATE or None, **self.mood})
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.subs.discard(q)


EVENTS = Events()


# ---------- tasks: the CLI, one at a time ----------

# kind -> Puffie's mood while it runs, and what Puffie says
RUNNING = {"fetch": ("searching", "Looking for new jobs..."),
           "rate": ("thinking", "Rating how well the jobs fit you"),
           "clean": ("searching", "Checking which ads have closed"),
           "tailor": ("thinking", "Writing your CV and letter"),
           "build": ("thinking", "Building the PDFs"),
           "learn": ("thinking", "Saving your edits"),
           "mail": ("thinking", "Opening the email draft"),
           "install": ("thinking", "Installing Claude Code")}
DONE = {"fetch": "New jobs are on the board", "rate": "Jobs rated", "clean": "Closed ads hidden",
        "build": "PDFs rebuilt", "learn": "Your edits are saved for the next letters",
        "mail": "Draft opened in Mail. Attach the PDFs, then send it yourself",
        "install": "Claude Code is installed. Now connect your Claude account"}


# TODO: lock against a ./jh command run from a terminal at the same time
class Tasks:
    def __init__(self):
        self.q, self.current, self.proc = queue.Queue(), None, None
        threading.Thread(target=self.loop, daemon=True).start()

    def submit(self, kind, args):
        tid = secrets.token_hex(4)
        self.q.put((tid, kind, args))
        EVENTS.publish(type="task", id=tid, kind=kind, state="queued")
        return {"task": tid}

    def cancel(self, tid):
        if self.current == tid and self.proc:
            self.proc.terminate()
            return {"cancelled": tid}
        return {"cancelled": None}

    def loop(self):
        while True:
            tid, kind, args = self.q.get()
            self.current = tid
            mood, say = RUNNING[kind]
            EVENTS.publish(type="task", id=tid, kind=kind, state="running", mood=mood, say=say)
            stopped = ""
            try:
                self.proc = subprocess.Popen(jh_command(args), cwd=ROOT, text=True,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                             env={**os.environ, "PYTHONUNBUFFERED": "1", "NO_COLOR": "1"})
                for line in self.proc.stdout:
                    line = line.rstrip()
                    EVENTS.publish(type="log", id=tid, line=line)
                    if line.startswith("Stopped:"):  # NOTE: tailor.render on a skip verdict
                        stopped = line.removeprefix("Stopped:").strip()
                ok = self.proc.wait() == 0
            except OSError as e:
                EVENTS.publish(type="log", id=tid, line=f"Couldn't start ./jh: {e}")
                ok = False
            if not ok:
                mood, say = "error", "Something went wrong. The activity log says what"
            elif stopped:
                mood, say = "needs-you", stopped[0].upper() + stopped[1:]
            elif kind == "tailor":  # TODO: also follow file state (letter not opened yet)
                mood, say = "needs-you", "Files ready. Read them over before you send them"
            else:
                mood, say = "done", DONE[kind]
            EVENTS.publish(type="task", id=tid, kind=kind, state="done" if ok else "failed", mood=mood, say=say)
            EVENTS.publish(type="changed", kind=kind)
            self.current = self.proc = None


TASKS = Tasks()


# ---------- reads, in this process ----------

def _files(j):
    """A job's PDFs and text files, as /api/files URLs."""
    import tailor
    d = tailor.out_path(j)
    if not d.is_dir():
        return []
    return [{"name": f.name, "url": "/api/files/" + quote(f"{d.name}/{f.name}")}
            for f in sorted(d.iterdir()) if f.suffix in (".pdf", ".txt")]


def _fresh():
    """URLs first seen on the latest fetch day (state/seen.json maps url -> date)."""
    f = STATE / "seen.json"
    seen = json.loads(f.read_text()) if f.exists() else {}
    last = max(seen.values(), default=None)
    # NOTE: dates, not runs: every fetch on the latest day counts as new
    return {u for u, d in seen.items() if d == last}


def _row(fit, cov, j, gaps, years, reason, matched, wanted, applied, fresh=frozenset()):
    """One board row, from a rank.rows() tuple."""
    # NOTE: rank.rows() uses -1 for "no fit" and "no coverage"
    import tailor
    from sources import short_id
    return {"id": short_id(j), "title": j["title"], "company": j["company"], "location": j.get("location", ""),
            "posted": str(j.get("posted", ""))[:10], "url": j.get("url", ""), "source": j.get("source", ""),
            "fit": fit if isinstance(fit, (int, float)) and fit >= 0 else None, "reason": reason,
            "stack": round(cov * 100) if cov is not None and cov >= 0 else None,
            "matched": matched, "wanted": wanted, "gaps": gaps, "years": years,
            "applied": (j.get("url") or j["id"]) in applied, "tailored": tailor.out_path(j).is_dir(),
            "new": j.get("url", "") in fresh}


def status(_q, _body):
    import tailor
    return {"version": VERSION, "ai": tailor.backend() or "copy-paste", "task": TASKS.current, "update": UPDATE or None,
            **EVENTS.mood}


# ---------- updates: is there a newer app on jobhunt-app's Releases? ----------

UPDATE_REPO = "Lme20/jobhunt-app"
UPDATE = {}  # NOTE: {"version", "url"} once a newer release is found; empty until then


def newer(tag, current=None):
    """'v0.3' is newer than '0.2': compared number by number."""
    nums = lambda v: tuple(int(n) for n in re.findall(r"\d+", v))
    return nums(tag) > nums(current or VERSION)


def check_update():
    """Ask GitHub for the latest release. Sends nothing about you; any failure (offline, rate limit) is silent."""
    import urllib.request
    req = urllib.request.Request(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": f"jobhunt/{VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            rel = json.load(r)
    except (OSError, ValueError):
        return
    tag = str(rel.get("tag_name") or "")
    if tag and newer(tag) and UPDATE.get("version") != tag.lstrip("v"):
        UPDATE.update(version=tag.lstrip("v"), url=rel.get("html_url") or f"https://github.com/{UPDATE_REPO}/releases/latest")
        EVENTS.publish(type="update", **UPDATE)


def watch_updates():
    """On start and then daily, in the bundled app only: a source checkout updates with git."""
    if not (getattr(sys, "frozen", False) or os.environ.get("JH_CHECK_UPDATES")):
        return
    import time

    def loop():
        while True:
            check_update()
            time.sleep(24 * 3600)
    threading.Thread(target=loop, daemon=True).start()


def list_jobs(q, _body):
    import rank
    try:
        jobs = rank.load_jobs(int(q.get("n", ["100"])[0]))
    except SystemExit:  # NOTE: "No jobs yet" is an empty board, not an error
        return {"jobs": []}
    applied, fresh = rank.load_applied(), _fresh()
    # TODO: cache rows until a task changes jobs; scoring 100 takes ~2 s
    return {"jobs": [_row(*r, applied, fresh) for r in rank.rows(jobs)]}


def _apply(j):
    """The board's apply fields for a job; Platsbanken jobs stored before they were kept are looked up once."""
    if j.get("apply") or j.get("source") != "jobtech":
        return j.get("apply") or {}
    f = STATE / "apply.json"
    cache = json.loads(f.read_text()) if f.exists() else {}
    if j["id"] not in cache:
        from sources import jobtech_apply
        if (found := jobtech_apply(j["id"].removeprefix("jobtech-"))) is None:
            return {}  # NOTE: offline; not cached, so the next look tries again
        cache[j["id"]] = found
        f.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return cache[j["id"]]


def get_job(_q, _body, id):
    import rank
    import tailor
    from sources import short_id
    j = tailor.load_job(id)
    cov, matched, wanted, gaps = rank.coverage(j, rank.cv_text())
    f = rank.load_fit().get(short_id(j), {})
    row = _row(f.get("fit", -1), cov, j, gaps, rank.years_asked(j["text"]), f.get("reason", ""),
               matched, wanted, rank.load_applied(), _fresh())
    d = tailor.out_path(j)
    answer = json.loads((d / "answer.json").read_text()) if (d / "answer.json").exists() else {}
    # NOTE: how_to_apply exists only once Claude has read the ad (after "Make my CV and letter")
    how = answer.get("how_to_apply")
    if how is not None:
        how = tailor.apply_details(how, _apply(j))
    return {**row, "text": j["text"], "files": _files(j), "email": (d / "email.txt").exists(),
            "verdict": answer.get("verdict"), "verdict_reason": answer.get("reason", ""),
            "how_to_apply": how, "missing": answer.get("missing") or [],
            "letter_kind": answer.get("letter_kind") or ("letter" if answer else None),
            "note_plan": answer.get("note_plan") if answer.get("letter_kind") == "note" else None,
            "checks": _checks(d)}


def _checks(d):
    """tailor.report's checks for the board, or None: files made before it existed have none until a rebuild."""
    try:
        return json.loads((d / "checks.json").read_text())
    except (OSError, ValueError):
        return None


def toggle_applied(_q, _body, id):
    """Mark applied (or unmark), then learn from the edits you sent."""
    import tailor
    import track
    j = tailor.load_job(id)
    now = track.toggle(j)
    learned = 0
    if now:
        import learn
        learned = learn.learn(tailor.out_path(j))
    EVENTS.publish(type="changed", kind="applied")
    return {"applied": now, "learned": learned}


# ---------- actions: ./jh commands ----------

def task(kind, *args):
    return lambda _q, _body, **kw: TASKS.submit(kind, [a.format(**kw) for a in args])


def rate(_q, body):
    return TASKS.submit("rate", ["rank", str(int(body.get("n", 50))), "--ai"])


def tailor_job(_q, body, id):
    args = ["apply", id] + (["--force"] if body.get("force") else [])
    if url := body.get("url"):  # company website, for "what they do"
        args += ["--url", str(url)]
    if about := str(body.get("about") or "").strip()[:200]:  # NOTE: a note_plan alternative he clicked
        args += ["--about", about]
    return TASKS.submit("tailor", args)


# ---------- setup (onboard.py) ----------

def setup_save(_q, body, step):
    s = onboard.save(step, body)
    if step == "schedule":
        background()
    return s


def setup_voice(_q, body):
    try:
        return onboard.add_voice(str(body.get("name", "")), str(body.get("text", "")))
    except ValueError as e:
        raise SystemExit(str(e))  # NOTE: shown to the user as is


def lookup(fn):
    """ESCO and JobTech answer slowly or not at all; say so plainly."""
    def call(q, _body):
        try:
            return {"results": fn(q)}
        except (OSError, ValueError) as e:
            raise SystemExit(f"The lookup didn't answer ({type(e).__name__}). Type the titles yourself.")
    return call


def note(problem):
    """One line in state/engine.log."""
    try:
        with open(STATE / "engine.log", "a") as f:
            f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {problem}\n")
    except OSError as e:
        print(f"{problem} (and engine.log can't be written: {e})", file=sys.stderr)


def background():
    """Install or remove the background job to match the settings. Never in the way: a problem only gets logged."""
    if problem := when.apply(jh_command(["fetch", "--scheduled"])):
        note(problem)


def setup_finish(_q, _body):
    s = onboard.finish()
    background()
    return s


def schedule():
    """Fetch on start if you chose that, and whenever one is due while jobhunt is open."""
    import time

    def last():
        return when.LAST.stat().st_mtime if when.LAST.exists() else 0

    def loop():
        tried, seen, problem = 0.0, last(), None
        while True:
            try:
                if last() != seen:  # NOTE: also the background job's fetches: reload the board
                    seen = last()
                    EVENTS.publish(type="changed", kind="fetch")
                # NOTE: at most one try an hour, so being offline doesn't start a fetch every minute
                if time.time() - tried >= 3600 and when.due():
                    tried = time.time()
                    TASKS.submit("fetch", ["fetch", "--scheduled"])
                problem = None
            except Exception as e:  # NOTE: e.g. a config.toml being edited; look again next time
                if problem != (problem := f"schedule: {type(e).__name__}: {e}"):  # NOTE: logged once, not every minute
                    note(problem)
            time.sleep(60)

    try:
        if when.settings().get("fetch_on_start"):
            TASKS.submit("fetch", ["fetch"])
    except (OSError, ValueError) as e:
        note(f"fetch on start: {type(e).__name__}: {e}")
    # NOTE: a thread for both, so launchctl never delays the start
    threading.Thread(target=lambda: (background(), loop()), daemon=True).start()


ID = r"(?P<id>[^/\-][^/]*)"  # NOTE: no leading "-", so an id can't pass as a ./jh flag
ROUTES = [
    ("GET", r"/api/status", status),
    ("GET", r"/api/jobs", list_jobs),
    ("GET", rf"/api/jobs/{ID}", get_job),
    ("POST", r"/api/fetch", task("fetch", "fetch")),
    ("POST", r"/api/rate", rate),
    ("POST", r"/api/clean", task("clean", "clean")),
    ("POST", rf"/api/jobs/{ID}/tailor", tailor_job),
    ("POST", rf"/api/jobs/{ID}/build", task("build", "check", "{id}")),
    ("POST", rf"/api/jobs/{ID}/learn", task("learn", "learn", "{id}")),
    ("POST", rf"/api/jobs/{ID}/mail", task("mail", "mail", "{id}")),
    ("POST", rf"/api/jobs/{ID}/applied", toggle_applied),
    ("GET", r"/api/setup", lambda _q, _b: onboard.state()),
    ("POST", r"/api/setup/voice", setup_voice),
    ("POST", r"/api/setup/finish", setup_finish),
    # NOTE: before the catch-all below, which would take "import" for a section
    ("POST", r"/api/setup/import", lambda _q, b: onboard.import_pdf(str(b.get("kind", "")), b.get("data"))),
    ("GET", r"/api/claude/status", lambda _q, _b: onboard.claude_status(fresh=True)),
    ("POST", r"/api/claude/login", lambda _q, _b: onboard.claude_login()),
    ("POST", r"/api/claude/install", task("install", "install-claude")),
    ("POST", r"/api/setup/(?P<step>[a-z]+)", setup_save),
    ("GET", r"/api/setup/occupations", lookup(lambda q: onboard.occupations(
        q.get("q", [""])[0][:80], q.get("lang", ["en"])[0]))),
    ("GET", r"/api/setup/occupation", lookup(lambda q: onboard.occupation(
        q.get("uri", [""])[0], q.get("lang", ["en"])[0]))),
    ("GET", r"/api/setup/municipalities", lookup(lambda _q: onboard.municipalities())),
    ("DELETE", r"/api/tasks/(?P<tid>[0-9a-f]+)", lambda _q, _b, tid: TASKS.cancel(tid)),
]


# ---------- HTTP ----------

class Server(ThreadingHTTPServer):
    """Quiet about pages that close a connection; other errors go to state/engine.log, not the terminal.
    NOTE: a traceback printed after the terminal is gone killed the engine (SIGPIPE, exit 141)."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        err = sys.exc_info()[1]
        if isinstance(err, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        import traceback
        try:
            with open(STATE / "engine.log", "a") as f:
                f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {traceback.format_exc()}\n")
        except OSError:
            pass

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def allowed_origin(self):
        origin = self.headers.get("Origin")
        return origin if origin in ORIGINS else None

    def guard(self, api):
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        if host not in ("127.0.0.1", "localhost"):  # NOTE: blocks DNS rebinding
            return self.fail(403, "Wrong host")
        if self.headers.get("Origin") and not self.allowed_origin():
            return self.fail(403, "This page isn't allowed to use jobhunt")
        if api:
            given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            # NOTE: ?t= for EventSource and PDF links, which can't send headers
            given = given or parse_qs(urlparse(self.path).query).get("t", [""])[0]
            if not secrets.compare_digest(given, TOKEN):
                return self.fail(401, "Open jobhunt from the jobhunt menu, or the link `./jh serve` printed")
        return True

    def cors(self):
        if origin := self.allowed_origin():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def do_OPTIONS(self):  # NOTE: also answers Chrome's private-network preflight
        if self.guard(api=False):
            self.send_response(204)
            self.cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "600")
            self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            if self.guard(api=False):
                super().do_GET()  # the Astro site
            return
        if not self.guard(api=True):
            return
        if path == "/api/events":
            return self.stream()
        if path.startswith("/api/files/"):
            return self.file(path)
        self.route("GET")

    def do_POST(self):
        if self.guard(api=True):
            self.route("POST")

    def do_DELETE(self):
        if self.guard(api=True):
            self.route("DELETE")

    def route(self, method):
        url = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return self.fail(400, "The request body isn't JSON")
        for m, pattern, fn in ROUTES:
            if m == method and (hit := re.fullmatch(pattern, url.path)):
                kw = {k: unquote(v) for k, v in hit.groupdict().items()}
                try:
                    return self.json(200, fn(parse_qs(url.query), body, **kw))
                except SystemExit as e:  # NOTE: the CLI exits with a message, e.g. "No job"
                    return self.fail(404, str(e))
                except Exception as e:
                    return self.fail(500, f"{type(e).__name__}: {e}")
        self.fail(404, "No such endpoint")

    def stream(self):
        self.send_response(200)
        self.cors()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        q = EVENTS.subscribe()
        try:
            while True:
                try:
                    ev = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")  # NOTE: keeps the stream open, finds closed tabs
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            EVENTS.unsubscribe(q)

    def file(self, path):
        f = (OUT / unquote(path.removeprefix("/api/files/"))).resolve()
        # NOTE: resolve() first, so ../ can't leave out/
        if not f.is_relative_to(OUT.resolve()) or not f.is_file() or f.suffix not in (".pdf", ".txt"):
            return self.fail(404, "No such file")
        raw = f.read_bytes()
        self.send_response(200)
        self.cors()
        self.send_header("Content-Type", "application/pdf" if f.suffix == ".pdf" else "text/plain; charset=utf-8")
        self.send_header("Content-Disposition", f"inline; filename*=UTF-8''{quote(f.name)}")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def json(self, code, data):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def fail(self, code, msg):
        self.json(code, {"error": msg})
        return False

    def log_message(self, *a):  # NOTE: quiet; tasks report through events
        pass


def link(dev=False):
    """The page's address with this computer's key; the same across restarts."""
    return (f"{DEV_ORIGIN}/" if dev else f"http://127.0.0.1:{PORT}/") + f"#t={TOKEN}&engine={PORT}"


def start(dev=False):
    """Bind the engine and start the fetch schedule; returns (server, link). The caller serves it:
    run() in the terminal, menubar.py on a thread. SystemExit when it can't start."""
    import signal
    if hasattr(signal, "SIGPIPE"):  # NOTE: `jh` sets the default (die) for `./jh rank | head`; a server must not
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    if not dev and not (WEB / "index.html").exists():
        sys.exit("The web UI isn't built yet: cd web && npm install && npm run build\n"
                 "(or, while working on the UI: ./jh serve --dev, and `npm run dev` in web/)")
    ORIGINS.update({f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}", PAGES_ORIGIN})
    if dev:
        ORIGINS.add(DEV_ORIGIN)
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is taken. Is jobhunt already running? Or pick another: JH_PORT=8738 ./jh serve")
    schedule()
    watch_updates()
    return server, link(dev)


def run(open_browser=True, dev=False):
    server, url = start(dev)
    # NOTE: flush, or the link stays buffered when output goes to a file or pipe
    print(f"jobhunt is running at {url}\nThe link carries this computer's key: keep it to yourself. Ctrl+C stops it.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
