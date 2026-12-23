"""Phone alert after a GitHub run with new jobs, via ntfy (https://ntfy.sh, free, no account).

Install the ntfy app, subscribe to your topic, and save the same topic name as the
repository secret NTFY_TOPIC. The workflow runs this after opening the report issue;
tapping the alert opens that issue. Nothing is sent without a topic or without new jobs.
The topic name is the only key: anyone who knows it can read the alerts, so keep it random.
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

JOB = re.compile(r"^- \*\*fit (\S+) · stack \S+\*\* · \*\*(.+?)\*\* · (.+?) · ")


def message(report, top=3):
    """(title, body, priority) from out/latest.md, or None when the run found no new jobs."""
    m = re.match(r"## (\d+) new jobs", report)
    if not m or m.group(1) == "0":
        return None
    jobs = [j.groups() for j in map(JOB.match, report.splitlines()) if j]  # best fit first
    fits = [int(f.split("/")[0]) for f, _, _ in jobs if f != "-"]
    title = f"{m.group(1)} new job{'' if m.group(1) == '1' else 's'}" +(f", best fit {max(fits)}/10" if fits else "")
    body = "\n".join(f"{'' if f == '-' else f + ' · '}{t} · {c}" for f, t, c in jobs[:top])
    return title, body or "See the report.", 4 if fits and max(fits) >= 7 else 3  # 4 = high


def send(topic, title, body, priority, click=""):
    data = {"topic": topic, "title": title, "message": body, "priority": priority, "tags": ["briefcase"]}
    if click:
        data["click"] = click
    req = urllib.request.Request("https://ntfy.sh", data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


if __name__ == "__main__":
    topic, report = os.environ.get("NTFY_TOPIC"), Path("out/latest.md")
    if not topic:  # exit 0: nothing to send isn't a failure; a failed send still is
        print("NTFY_TOPIC not set: no phone alert.")
        sys.exit()
    msg = message(report.read_text()) if report.exists() else None
    if not msg:
        print("No new jobs: no phone alert.")
        sys.exit()
    send(topic, *msg, os.environ.get("ISSUE_URL", ""))
    print(f"Sent: {msg[0]}")
