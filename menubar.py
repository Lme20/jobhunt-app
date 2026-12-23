"""jobhunt's menu bar app: the engine (serve.py) plus Puffie in the menu bar, bundled by PyInstaller.

Opening the app starts the engine and opens jobhunt in the browser; a new user lands in Getting started.
The menu: what Puffie is up to, Open jobhunt, Fetch new jobs now, Quit. Your files live in the per-user
folder home.py picks for the bundled app (~/Library/Application Support/jobhunt on macOS).

The app is also the CLI: `jobhunt --jh fetch` runs `./jh fetch` (serve.jh_command uses it for tasks).
From the repo, `python3 menubar.py` runs the same thing without bundling (needs pystray and Pillow).
"""
import os
import sys
import threading
import webbrowser
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
APP = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # NOTE: the bundle's files, or the repo


def widen_path():
    """An app opened from Finder gets PATH=/usr/bin:/bin:/usr/sbin:/sbin, so tailor and onboard wouldn't find
    Claude Code, Homebrew or TinyTeX. Call before importing them: tailor looks for `claude` on import."""
    home = Path.home()
    first = [home / ".local" / "bin", home / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"),
             *sorted((home / "Library" / "TinyTeX" / "bin").glob("*"))]
    last = [APP / "bin"]  # NOTE: the bundled Tectonic; a user's own install comes first
    have = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    add = lambda dirs: [str(d) for d in dirs if d.is_dir() and str(d) not in have]
    os.environ["PATH"] = os.pathsep.join(add(first) + have + add(last))
    # NOTE: the bundled OpenSSL looks for certificates in the build Mac's Homebrew folder; use certifi's.
    # Set before anything fetches; the --jh children inherit it.
    if getattr(sys, "frozen", False) and not os.environ.get("SSL_CERT_FILE"):
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()


def run_cli(args):
    """`./jh ARGS` inside the bundled app: runs the bundled jh script in this process."""
    import runpy
    # NOTE: the frozen interpreter may ignore PYTHONUNBUFFERED; the engine streams these lines as they come
    sys.stdout.reconfigure(line_buffering=True)
    sys.argv = [str(APP / "jh"), *args]
    runpy.run_path(str(APP / "jh"), run_name="__main__")  # NOTE: jh's sys.exit ends the process with its code


# ---------- Puffie ----------
# NOTE: the same body and idle face as web/src/lib/puffie.ts; change both together

BODY = [
    "......WWW.......",
    "....WWWWWW.WW...",
    "...WWWWWWWWWWW..",
    "..WWWWWWWWWWWWW.",
    ".WWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    ".SSSSSSSSSSSSSS.",
    "..SSSSSSSSSSSS..",
    "....k......k....",
    "...kk.....kk....",
]
INK, BLUSH, SKY, WHITE = "#1F4A63", "#F6B8C8", "#A8D4EE", "#FFFFFF"
EYES = [(5, 4), (6, 4), (5, 10), (6, 10)]
MOUTH = [(8, 7), (8, 8)]
CHEEKS = [(7, 2), (7, 3), (7, 12), (7, 13)]


def _pixels():
    """[(row, col, colour)] with the outline, in body coordinates (outline reaches -1 and 16)."""
    filled = lambda r, c: 0 <= r < len(BODY) and 0 <= c < 16 and BODY[r][c] != "."
    colors = {"W": WHITE, "S": SKY, "k": INK}
    out = []
    for r in range(-1, len(BODY) + 1):
        for c in range(-1, 17):
            if filled(r, c):
                out.append((r, c, colors[BODY[r][c]]))
            elif any(filled(r + a, c + b) and BODY[r + a][c + b] != "k" for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0))):
                out.append((r, c, INK))  # NOTE: outline: an empty pixel next to the body; feet are ink already
    return out + [(r, c, BLUSH) for r, c in CHEEKS] + [(r, c, INK) for r, c in EYES + MOUTH]


def puffie_image(scale=2, square=False, background=None):
    """Puffie as a Pillow image, `scale` screen pixels per Puffie pixel. square=True centres him on a square
    canvas (the app icon)."""
    from PIL import Image, ImageDraw
    px = _pixels()
    top, left = min(r for r, _, _ in px), min(c for _, c, _ in px)
    w = max(c for _, c, _ in px) - left + 1
    h = max(r for r, _, _ in px) - top + 1
    side = max(w, h) + 4 if square else 0
    W, H = (side, side) if square else (w, h)
    ox, oy = (W - w) // 2, (H - h) // 2
    img = Image.new("RGBA", (W * scale, H * scale), background or (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for r, c, color in px:
        x, y = (c - left + ox) * scale, (r - top + oy) * scale
        draw.rectangle([x, y, x + scale - 1, y + scale - 1], fill=color)
    return img


# ---------- the menu bar ----------

def log(line):
    """One line in state/menubar.log: the app has no terminal, so this is where to look on another Mac."""
    import datetime as dt
    import home
    try:
        home.STATE.mkdir(parents=True, exist_ok=True)
        with open(log_path(), "a") as f:
            f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {line}\n")
    except OSError:
        pass


def log_path():
    import home
    return home.STATE / "menubar.log"


def last_start_failed():
    """True when the log's last start never got its menu bar up (it hung, or was force quit)."""
    try:
        lines = log_path().read_text(errors="replace").splitlines()
    except OSError:
        return False
    starts = [i for i, line in enumerate(lines) if line.partition(" ")[2].startswith("start:")]
    if not starts:
        return False
    after = lines[starts[-1] + 1:]
    return not any("menu bar is up" in line or "taken" in line for line in after)


def show_log():
    """Reveal menubar.log in Finder, so it can be sent without Terminal."""
    import subprocess
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", str(log_path())], timeout=15)
    else:
        webbrowser.open(log_path().as_uri())


_DOG = []  # NOTE: keeps the log file open for faulthandler, which writes to it from C


def watchdog(seconds=45):
    """If the menu bar isn't up in time, write where every thread is stuck to the log. watchdog(0) cancels."""
    import faulthandler
    if not seconds:
        faulthandler.cancel_dump_traceback_later()
        return
    try:
        f = open(log_path(), "a")
    except OSError:
        return
    f.write(f"(if the menu bar isn't up in {seconds} s, where each thread is stuck follows)\n")
    f.flush()
    _DOG.append(f)
    faulthandler.dump_traceback_later(seconds, file=f)


def on_main(fn):
    """Run fn on the main thread: AppKit menus must not change from the engine's threads."""
    def safe():
        try:
            fn()
        except Exception as e:  # NOTE: an error here would otherwise vanish
            log(f"menu bar error: {type(e).__name__}: {e}")
    if sys.platform == "darwin":
        from PyObjCTools import AppHelper  # NOTE: comes with pystray's macOS dependencies
        AppHelper.callAfter(safe)
    else:
        safe()


_REOPEN = []  # NOTE: keeps the handler alive; AppKit holds it only weakly


def on_reopen(url):
    """Opening jobhunt again while it runs (Finder, Launchpad, Spotlight) only sends this copy a reopen event:
    answer it by opening the browser. It matters most when Puffie is hidden, e.g. behind a MacBook's notch.
    Call on the main thread once the app is up: AppKit registers its own handler while launching."""
    if sys.platform != "darwin" or _REOPEN:
        return
    import AppKit
    import Foundation

    class ReopenHandler(Foundation.NSObject):
        def handleReopen_withReply_(self, _event, _reply):
            log("opened again: opening the browser")
            webbrowser.open(url)

    code = lambda s: int.from_bytes(s.encode(), "big")  # NOTE: Apple event codes are four characters
    handler = ReopenHandler.alloc().init()
    AppKit.NSAppleEventManager.sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
        handler, b"handleReopen:withReply:", code("aevt"), code("rapp"))
    _REOPEN.append(handler)


def sharp_icon(icon):
    """pystray squeezes the image into a square of the menu bar's height in pixels with a smoothing filter,
    which squashes and blurs pixel art. Give macOS Puffie at 2x pixels and a 22-point size instead."""
    if sys.platform != "darwin":
        return
    import io
    import AppKit
    import Foundation
    raw = io.BytesIO()
    puffie_image(scale=2, square=True).save(raw, "png")  # NOTE: 44x44 px, 2 px per Puffie pixel
    image = AppKit.NSImage.alloc().initWithData_(Foundation.NSData(raw.getvalue()))
    image.setSize_((22, 22))
    # NOTE: pystray's own status item; it sets the image again only when icon.icon changes
    icon._status_item.button().setImage_(image)


def tray(server, url):
    """Puffie in the menu bar, on the main thread, until Quit."""
    import pystray
    from pystray import Menu, MenuItem as Item
    import serve

    def say(_item):
        return serve.EVENTS.mood.get("say") or "Ready when you are"

    def quit_app(icon, _item):
        if serve.TASKS.current:
            serve.TASKS.cancel(serve.TASKS.current)
        server.shutdown()
        icon.stop()

    menu = Menu(
        # NOTE: hidden until the engine finds a newer release (serve.check_update)
        Item(lambda _: f"Update to jobhunt {serve.UPDATE.get('version', '')}…",
             lambda *_: webbrowser.open(serve.UPDATE["url"]), visible=lambda _: bool(serve.UPDATE)),
        Item(say, None, enabled=False),
        Menu.SEPARATOR,
        Item("Open jobhunt", lambda *_: webbrowser.open(url), default=True),
        Item("Fetch new jobs now", lambda *_: serve.TASKS.submit("fetch", ["fetch"])),
        Menu.SEPARATOR,
        Item("Show log in Finder", lambda *_: show_log()),
        Item("Quit jobhunt", quit_app),
    )
    icon = pystray.Icon("jobhunt", puffie_image(scale=2, square=True), "jobhunt", menu)

    def follow():
        """Refresh the menu when the engine's mood changes or an update is found."""
        q = serve.EVENTS.subscribe()
        while True:
            ev = q.get()
            if "mood" in ev or ev.get("type") == "update":
                on_main(icon.update_menu)

    # TODO: Puffie's face could follow the mood too (icon.icon = ...), once the menu bar look is settled
    def setup(icon):
        icon.visible = True
        on_main(lambda: sharp_icon(icon))
        on_main(lambda: on_reopen(url))
        on_main(lambda: (watchdog(0), log("menu bar is up")))
        threading.Thread(target=follow, daemon=True).start()  # NOTE: daemon, so Quit doesn't wait on it

    icon.run(setup=setup)  # NOTE: setup runs on its own thread once the menu bar is up


def subprocess_out(cmd):
    import subprocess
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def main():
    widen_path()
    if len(sys.argv) > 1 and sys.argv[1] == "--jh":
        return run_cli(sys.argv[2:])
    import platform
    failed = last_start_failed()  # NOTE: before this start's own line
    # NOTE: the chip, and whether macOS translates it (Rosetta): 0.1 to 0.3 were Intel apps by mistake
    translated = subprocess_out(["sysctl", "-n", "sysctl.proc_translated"]) == "1"
    log(f"start: macOS {platform.mac_ver()[0] or '-'}, {platform.machine()}{' under Rosetta' if translated else ''}")
    watchdog()  # NOTE: before importing the engine, which could be where it hangs
    import serve  # NOTE: after widen_path; importing it also seeds a new user's folder (home.seed)
    log(f"engine: version {serve.VERSION}, port {serve.PORT}")
    if failed:
        log("the last start never got its menu bar up: showing this log in Finder")
        show_log()
    try:
        server, url = serve.start()
    except SystemExit as e:
        if (serve.WEB / "index.html").exists():
            # NOTE: the port is taken, most likely by jobhunt itself (./jh serve, or an earlier copy):
            # same key (state/engine-key), so its link works
            log(f"port {serve.PORT} taken: opening that one and quitting")
            webbrowser.open(serve.link())
            return
        log(f"couldn't start: {e}")
        sys.exit(e.code)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # TODO: an option not to open the browser, for when the app starts at login
    webbrowser.open(url)
    try:
        tray(server, url)
    except Exception as e:
        log(f"menu bar failed: {type(e).__name__}: {e}")
        raise
    log("quit")
    server.server_close()


if __name__ == "__main__":
    main()
