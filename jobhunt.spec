# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for jobhunt's menu bar app. Run by ./build_app.sh (see README, "Menu bar app").
# NOTE: bundles code and shared files only: never private/, state/, out/ or anything personal.
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
sys.path.insert(0, str(ROOT))
import menubar  # NOTE: standard library only at import; serve/home would create files, so they're not imported

VERSION = re.search(r'^VERSION = "([^"]+)"', (ROOT / "serve.py").read_text(), re.M).group(1)

# Every engine module: jh imports some only inside commands (sync, clean, track, learn, serve...),
# where PyInstaller can't see them. Not the terminal UI (textual) or the tests.
SKIP = {"menubar", "ui"}
ENGINE = sorted(p.stem for p in ROOT.glob("*.py") if p.stem not in SKIP and not p.stem.startswith("test_"))
TRAY = {"darwin": ["pystray._darwin"], "win32": ["pystray._win32"]}.get(sys.platform, ["pystray._appindicator", "pystray._xorg"])

datas = [
    (str(ROOT / "jh"), "."),  # NOTE: run by menubar.run_cli for `--jh ARGS`
    (str(ROOT / "web" / "dist"), "web/dist"),
    (str(ROOT / "examples"), "examples"),  # starter files home.seed() copies for a new user
    (str(ROOT / "data" / "fields.toml"), "data"),
    (str(ROOT / "data" / "swedish.toml"), "data"),
    (str(ROOT / "data" / "humanizer"), "data/humanizer"),
    (str(ROOT / "templates" / "fonts"), "templates/fonts"),
    (str(ROOT / "templates" / "icons"), "templates/icons"),
]
# NOTE: only the .tex sources from templates/, not PDFs compiled there by hand
datas += [(str(p), "templates") for p in sorted((ROOT / "templates").glob("*.tex"))]

tectonic = ROOT / "build" / "bin" / "tectonic"  # downloaded by build_app.sh
binaries = [(str(tectonic), "bin")] if tectonic.exists() else []
if not binaries:
    print("NOTE: build/bin/tectonic is missing: this app can only make PDFs where TeX is installed")

# The app icon: Puffie on pale sky, drawn from the same pixels as the menu bar icon
ICON = ROOT / "build" / "puffie.png"
ICON.parent.mkdir(parents=True, exist_ok=True)
menubar.puffie_image(scale=46, square=True, background="#E8F4FC").save(ICON)

# NOTE: our humanize.py shares its name with the PyPI package `humanize`, whose contrib hook crashes looking
# for that package. An empty hook of our own takes its place.
HOOKS = ROOT / "build" / "hooks"
HOOKS.mkdir(parents=True, exist_ok=True)
(HOOKS / "hook-humanize.py").write_text("# jobhunt's own humanize.py: nothing to add\n")

a = Analysis(
    [str(ROOT / "menubar.py")],
    pathex=[str(ROOT)],
    hookspath=[str(HOOKS)],
    binaries=binaries,
    datas=datas,
    hiddenimports=ENGINE + TRAY + ["pypdf", "certifi"],
    excludes=["tkinter", "textual", "textual_image", "playwright"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="jobhunt",
    console=False,
    argv_emulation=False,  # NOTE: --jh ARGS must reach main() as given
    # NOTE: the chip build_app.sh checked the Python for; PyInstaller then refuses a mismatched Python
    target_arch=__import__("os").environ.get("JH_ARCH") or None,
    icon=str(ICON),
)
coll = COLLECT(exe, a.binaries, a.datas, name="jobhunt")
app = BUNDLE(
    coll,
    name="jobhunt.app",
    icon=str(ICON),  # NOTE: PyInstaller turns the PNG into .icns (needs Pillow, in requirements-app.txt)
    bundle_identifier="se.jobhunt.app",
    version=VERSION,
    info_plist={
        "CFBundleName": "jobhunt",
        "CFBundleDisplayName": "jobhunt",
        "CFBundleShortVersionString": VERSION,
        "LSUIElement": True,  # NOTE: menu bar only: no Dock icon, no app menu
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
    },
)
