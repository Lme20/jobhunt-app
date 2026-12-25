"""Fetches jobs by itself, also while jobhunt is closed ("When to look" in Settings).

On macOS a LaunchAgent (this user's own background job) runs `jh fetch --scheduled` at login and every
hour. That command exits at once unless a fetch is due, so sleep, shutdowns and failed runs sort themselves
out. Elsewhere only the engine checks, while it runs (serve.schedule).
"""
import contextlib
import datetime as dt
import hashlib
import os
import plistlib
import subprocess
import sys
import tomllib
from pathlib import Path

import home

DEFAULT = {"fetch_on_start": False, "every_hours": 48}  # NOTE: for people who never chose
LAST = home.STATE / "last-fetch"  # when the last good fetch ended, UTC
LOCK = home.STATE / "fetch.lock"
AGENTS = Path.home() / "Library" / "LaunchAgents"
# NOTE: a hash of the files' folder: the app and a source checkout on one Mac each get their own job
LABEL = "io.github.lme20.jobhunt." + hashlib.sha256(str(home.HOME).encode()).hexdigest()[:8]


class Busy(SystemExit):
    """Another fetch is running."""


def settings():
    return tomllib.loads(home.CONFIG.read_text(encoding="utf-8")).get("schedule", DEFAULT)


def ready():
    """Getting started is over, so there's something to look for."""
    import onboard
    return bool(onboard.answers().get("done_at")) or onboard.welcomed()


def due(now=None):
    hours = float(settings().get("every_hours") or 0)
    if hours <= 0:
        return False
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        last = dt.datetime.fromisoformat(LAST.read_text().strip())
        if last <= now < last + dt.timedelta(hours=hours):  # NOTE: a time in the future (clock changed) doesn't count
            return False
    except (OSError, ValueError, TypeError):
        pass  # never fetched
    return ready()


def record(now=None):
    LAST.write_text((now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"))


@contextlib.contextmanager
def lock():
    """One fetch at a time: the app, a terminal and the background job share the same files."""
    try:
        import fcntl
    except ImportError:  # TODO: a lock on Windows (msvcrt), once there's a Windows app
        yield
        return
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as f:  # NOTE: the system lets go when the process ends, even after a crash
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy("Another fetch is already running. Its jobs will be on the board soon.") from None
        yield


# ---------- the LaunchAgent ----------

def plist(command):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}  # NOTE: to find Claude Code. Never API keys: this file is plain text
    if os.environ.get("JH_HOME"):
        env["JH_HOME"] = str(home.HOME)
    log = str(home.STATE / "fetch.log")
    return {"Label": LABEL, "ProgramArguments": command, "EnvironmentVariables": env, "RunAtLoad": True,
            "StartInterval": 3600, "ProcessType": "Background", "StandardOutPath": log, "StandardErrorPath": log}


def launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=20)


def apply(command):
    """Make this Mac's LaunchAgent match the settings. Returns a problem to log, or ''."""
    if sys.platform != "darwin":
        return ""
    if "/AppTranslocation/" in command[0]:
        # NOTE: macOS runs a just-downloaded app from a temporary folder; the next start from Applications installs it
        return "background fetch not installed: move jobhunt to Applications and open it again"
    path, me = AGENTS / f"{LABEL}.plist", f"gui/{os.getuid()}"
    try:
        want = plistlib.dumps(plist(command)) if float(settings().get("every_hours") or 0) > 0 and ready() else None
        have = path.read_bytes() if path.exists() else None
        if want == have and (want is None or launchctl("print", f"{me}/{LABEL}").returncode == 0):
            return ""
        launchctl("bootout", f"{me}/{LABEL}")  # NOTE: fails when it isn't loaded, which is fine
        if want is None:
            path.unlink(missing_ok=True)
            return ""
        AGENTS.mkdir(parents=True, exist_ok=True)
        path.write_bytes(want)
        import time
        for _ in range(5):  # NOTE: bootout finishes a moment after it returns; loading too soon fails
            r = launchctl("bootstrap", me, str(path))
            if r.returncode == 0:
                return ""
            time.sleep(0.5)
        return f"background fetch not loaded: {r.stderr.strip()}"
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return f"background fetch not set up: {type(e).__name__}: {e}"
