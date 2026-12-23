"""Optional: keep your state/ and a runner's (branch jobs-data) in step, both ways, without conflicts.

Only for a private git repo of your own inside your files' folder (private/.git); without one, nothing
is synced or sent anywhere. The code's own repo is public and never used here.

The runner commits its copy to the jobs-data branch; this reads
those files with `git show` (no checkout), merges them into your local ones as data, then pushes
the merged files back to jobs-data. So the runner also knows the jobs your own fetches found, and
its report and phone alert only count jobs that are new to you. The push builds a commit on top of
origin/jobs-data with a temporary index: no checkout, your working tree and main are untouched."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import home
from rank import FIT, write_json

ROOT = home.HOME  # NOTE: git runs in your files' folder, never in the code's checkout (its origin is public)
STATE = home.STATE
BRANCH = "jobs-data"


SHARED = ("jobs.jsonl", "seen.json", "fit.json")  # what the runner reads; closed/applied stay local
# NOTE: what the runner needs of your own files to fetch and score jobs; lands under private/ on jobs-data.
# Keep that repo private: anyone who can read it can read these.
RUNNER = ("config.toml", "data/profile.md", "data/bank.toml")


def git(*args, env=None, input=None):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, input=input,
                          env={**os.environ, "GIT_DIR": str(ROOT / ".git"), **(env or {})})  # NOTE: or git walks up to the code's repo


def remote_file(name):
    r = git("show", f"origin/{BRANCH}:state/{name}")
    return r.stdout if r.returncode == 0 else ""


def local_file(name):
    p = STATE / name
    return p.read_text() if p.exists() else ""


def merge_jobs(local, remote):
    """Union by URL (id for jobs without one). Your lines keep their order; the runner's new ones follow."""
    key = lambda j: j.get("url") or j.get("id")
    out, have = [], set()
    for line in local.splitlines() + remote.splitlines():
        if line.strip():
            j = json.loads(line)
            if key(j) not in have:
                have.add(key(j))
                out.append(line)
    return out


def merge_seen(local, remote):
    """url -> date seen. Union, keeping the later date when both have one."""
    out = dict(remote)
    for u, d in local.items():
        out[u] = max(d, out.get(u, d))
    return dict(sorted(out.items()))


def merge_fit(local, remote):
    """One entry per job id: the most recent rating wins (entries without 'at' count as oldest)."""
    out = dict(remote)
    for k, v in local.items():
        if k not in out or v.get("at", "") >= out[k].get("at", ""):
            out[k] = v
    return dict(sorted(out.items()))


def run(send=True):
    """Fetch jobs-data, merge it into state/, and (send=True) push the merged files back."""
    r = git("fetch", "--quiet", "origin", BRANCH)
    if r.returncode:
        raise SystemExit(f"Could not fetch {BRANCH}: {r.stderr.strip()}")
    STATE.mkdir(parents=True, exist_ok=True)

    before = len([l for l in local_file("jobs.jsonl").splitlines() if l.strip()])
    jobs = merge_jobs(local_file("jobs.jsonl"), remote_file("jobs.jsonl"))
    tmp = STATE / "jobs.jsonl.tmp"
    tmp.write_text("\n".join(jobs) + "\n" if jobs else "")
    tmp.replace(STATE / "jobs.jsonl")

    load = lambda s: json.loads(s) if s.strip() else {}
    write_json(STATE / "seen.json",
               merge_seen(load(local_file("seen.json")), load(remote_file("seen.json"))), indent=0)
    write_json(FIT, merge_fit(load(local_file("fit.json")), load(remote_file("fit.json"))), indent=1)

    print(f"Synced from {BRANCH}: {len(jobs) - before} new jobs ({len(jobs)} total).")
    if send:
        push()


def push(retry=True):
    """Send your merged jobs.jsonl, seen.json and fit.json to jobs-data, so the runner skips what you
    already have, and the RUNNER files it needs to fetch and score. Only those files change; nothing is pushed when they already match. If the runner
    pushed in between, merge its new commit in and try once more."""
    base = git("rev-parse", f"origin/{BRANCH}").stdout.strip()
    if not base:
        return print(f"Not sent to {BRANCH}: no origin/{BRANCH}.")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", base, env=env)
        for name in SHARED:
            if (STATE / name).exists():
                blob = git("hash-object", "-w", str(STATE / name)).stdout.strip()
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},state/{name}", env=env)
        for rel in RUNNER:
            if (home.HOME / rel).exists():
                blob = git("hash-object", "-w", str(home.HOME / rel)).stdout.strip()
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},private/{rel}", env=env)
        tree = git("write-tree", env=env).stdout.strip()
    if tree == git("rev-parse", f"{base}^{{tree}}").stdout.strip():
        return print(f"{BRANCH} already has your jobs.")
    commit = git("commit-tree", tree, "-p", base, input="jobs: from local\n").stdout.strip()
    r = git("push", "--quiet", "origin", f"{commit}:refs/heads/{BRANCH}")
    if r.returncode == 0:
        git("update-ref", f"refs/remotes/origin/{BRANCH}", commit)
        return print(f"Sent your jobs to {BRANCH}: the next GitHub run skips what you already have.")
    if retry and "rejected" in r.stderr:  # the runner pushed meanwhile: merge its copy, then retry
        run(send=False)
        return push(retry=False)
    print(f"Not sent to {BRANCH} ({r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'push failed'}).")


def then_fetch(only=None):
    """Pull the runner's jobs first, so its finds show up and seen.json stops them coming back as new;
    after your own fetch, send the result back so the runner doesn't report it again."""
    online = False
    # NOTE: no repo in your files' folder (the usual case): no runner to sync with, and on a Mac without the
    # developer tools, calling git pops up an "install command line tools" dialog
    if (ROOT / ".git").exists():
        try:
            run()
            online = True
        except SystemExit as e:  # offline or no remote: fetch locally anyway
            print(e)
    import fetch
    new = fetch.run(only)
    if online and new:
        push()
    return new


if __name__ == "__main__":
    run()
