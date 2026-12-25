"""Checks for automatic fetching: due times, the lock, and the LaunchAgent. Run: python3 test_schedule.py
Uses a temporary folder and a fake launchctl: never your own files or this Mac's background jobs."""
import datetime as dt
import json
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

tmp = Path(tempfile.mkdtemp())
os.environ["JH_HOME"] = str(tmp / "home")
os.environ["JOOBLE_KEY"] = "secret-key"

import fetch  # noqa: E402
import home  # noqa: E402
import onboard  # noqa: E402
import schedule  # noqa: E402

home.STATE.mkdir(parents=True, exist_ok=True)
onboard.claude_status = lambda fresh=False: {"ready": False}
now = dt.datetime(2026, 12, 25, 12, tzinfo=dt.timezone.utc)
hours = lambda n: now + dt.timedelta(hours=n)

# --- when a fetch is due
assert schedule.settings()["every_hours"] == 48 and not schedule.due(now), "nothing before Getting started is over"
onboard.save_answers("done_at", "2026-12-25T10:00:00")
assert schedule.due(now), "never fetched"
schedule.record(now)
assert not schedule.due(hours(47)) and schedule.due(hours(48)) and schedule.due(hours(500))
assert schedule.due(hours(-5)), "a last fetch in the future doesn't block"
onboard.save("schedule", {"every_hours": 6})
assert not schedule.due(hours(5)) and schedule.due(hours(6)), "a new interval counts at once"
onboard.save("schedule", {"every_hours": 0})
assert not schedule.due(hours(500)), "switched off"
schedule.LAST.write_text("nonsense")
onboard.save("schedule", {"every_hours": 48})
assert schedule.due(now)

# --- what counts as a fetch
import rank  # noqa: E402
rank.score = lambda jobs: ""
fetch.make_filter = lambda f: (lambda j: j)
onboard.CONFIG.write_text("[filters]\n" + onboard.CONFIG.read_text())
def offline():
    raise OSError("offline")
schedule.LAST.unlink()
fetch.tasks = lambda *a: [("Board", offline), ("adzuna", lambda: [])]  # NOTE: no Adzuna key: nothing, even offline
fetch.run()
assert not schedule.LAST.exists(), "an offline run isn't a fetch"
fetch.tasks = lambda *a: [("Board", lambda: []), ("Broken", offline)]
fetch.run("board")
assert not schedule.LAST.exists(), "--only isn't a full fetch"
fetch.run()
assert schedule.LAST.exists() and not schedule.due(), "one broken board doesn't matter"

# --- one fetch at a time, also from another process
fetch_cmd = [sys.executable, "jh", "fetch"]
before = schedule.LAST.read_text()
with schedule.lock():
    try:
        fetch.run()
        raise AssertionError("two fetches at once")
    except schedule.Busy:
        pass
    r = subprocess.run(fetch_cmd, capture_output=True, text=True, cwd=home.APP)
    assert r.returncode == 0 and "Stopped: Another fetch" in r.stdout, r
    schedule.LAST.unlink()
    r = subprocess.run(fetch_cmd + ["--scheduled"], capture_output=True, text=True, cwd=home.APP)
    assert (r.returncode, r.stdout) == (0, ""), r
schedule.LAST.write_text(before)
r = subprocess.run(fetch_cmd + ["--scheduled"], capture_output=True, text=True, cwd=home.APP)
assert (r.returncode, r.stdout) == (0, "") and schedule.LAST.read_text() == before, "not due: does nothing"

# --- the LaunchAgent follows the setting
loaded, calls = set(), []
def launchctl(cmd, *args):
    calls.append(cmd)
    if cmd == "bootstrap":
        loaded.add(schedule.LABEL)
    if cmd == "bootout":
        loaded.discard(schedule.LABEL)
    return SimpleNamespace(returncode=0 if cmd != "print" or schedule.LABEL in loaded else 1, stderr="")
schedule.launchctl, schedule.AGENTS = launchctl, tmp / "agents"
path, cmd = schedule.AGENTS / f"{schedule.LABEL}.plist", ["/x/jobhunt", "--jh", "fetch", "--scheduled"]
if sys.platform == "darwin":
    assert "Applications" in schedule.apply(["/private/var/x/AppTranslocation/y/jobhunt"]) and not path.exists()
    assert schedule.apply(cmd) == "" and loaded
    p = plistlib.loads(path.read_bytes())
    assert p["ProgramArguments"] == cmd and p["StartInterval"] == 3600 and p["EnvironmentVariables"]["JH_HOME"] == str(home.HOME)
    assert b"secret-key" not in path.read_bytes(), "keys stay out of the file"
    calls.clear()
    assert schedule.apply(cmd) == "" and calls == ["print"], "nothing changed: left alone"
    schedule.apply(["/moved/jobhunt"])
    assert plistlib.loads(path.read_bytes())["ProgramArguments"] == ["/moved/jobhunt"], "a moved app is followed"
    onboard.save("schedule", {"every_hours": 0})
    assert schedule.apply(cmd) == "" and not path.exists() and not loaded, "off removes it"
    onboard.save("schedule", {"every_hours": 24})
    schedule.launchctl = lambda *a: (_ for _ in ()).throw(OSError("no launchctl"))
    assert "no launchctl" in schedule.apply(cmd), "a failure is reported, not raised"

# --- saving "When to look" in Settings applies it
import serve  # noqa: E402
applied = []
serve.when.apply = lambda command: applied.append(command) or ""
s = serve.setup_save({}, {"every_hours": 12}, "schedule")
assert applied and applied[0][-2:] == ["fetch", "--scheduled"] and s["answers"]["schedule"]["every_hours"] == 12
print("ok schedule")
