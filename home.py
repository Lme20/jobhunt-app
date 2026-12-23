"""Where jobhunt keeps your own files: apart from the code, so the app can be shared without them.

HOME holds config.toml, data/ (profile.md, bank.toml, instructions.md, setup.json, voice/), state/
and out/. JH_HOME picks it; otherwise private/ next to the code (ignored by git), or, in the bundled
menu bar app, the system's folder for app data. The repo's own data/ (SHARED) keeps what is the
same for everyone: fields.toml, swedish.toml, humanizer/.
"""
import hashlib
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
SHARED = APP / "data"
EXAMPLES = APP / "examples"  # NOTE: starter files for a new user; nothing personal


def _default():
    if not getattr(sys, "frozen", False):
        return APP / "private"
    # NOTE: the bundled app can't write inside itself
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "jobhunt"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home()) / "jobhunt"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "jobhunt"


HOME = Path(os.environ.get("JH_HOME") or _default()).expanduser().resolve()
CONFIG = HOME / "config.toml"
DATA = HOME / "data"
STATE = HOME / "state"
OUT = HOME / "out"


def seed():
    """First run (no config.toml yet): copy the starter files into HOME. Never overwrites a file."""
    if CONFIG.exists():
        return
    for src in sorted(EXAMPLES.rglob("*")):
        dst = HOME / src.relative_to(EXAMPLES)
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        elif src.name == "instructions.md":  # NOTE: read from the app (see instructions), so updates reach you
            continue
        elif not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    (DATA / "voice").mkdir(parents=True, exist_ok=True)


# NOTE: 0.1 to 0.4 copied this file into data/ for every user; an identical copy was never edited
COPIED = "4346d9d792d483e14829e04e4b8e0b30103846783cb393bf685f3342e9ff6af3"


def instructions(data=None):
    """The rules Claude follows: your own data/instructions.md if you've edited one, else the app's,
    which each update renews."""
    own = (data or DATA) / "instructions.md"
    if own.exists() and hashlib.sha256(own.read_bytes()).hexdigest() != COPIED:
        return own.read_text(encoding="utf-8")
    return (EXAMPLES / "data" / "instructions.md").read_text(encoding="utf-8")


seed()
