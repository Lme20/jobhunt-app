#!/usr/bin/env bash
# Builds jobhunt's menu bar app: dist/jobhunt.app, and dist/jobhunt-mac-<arch>.zip for the Releases page
# of Lme20/jobhunt-app. Run it on a Mac, from anywhere: ./build_app.sh  (see README, "Menu bar app").
# NOTE: builds for this Mac's chip only (arm64 or x86_64), and checks the app really is. Unsigned: see README for the first open.
set -euo pipefail
cd "$(dirname "$0")"

TECTONIC_VERSION=0.15.0  # NOTE: pinned; bump on purpose and test a CV and a letter after
# NOTE: python.org's Python runs natively on both chips and needs no Homebrew files; pyenv's or
# /usr/local's may be Intel builds, which made 0.1 to 0.3 Intel apps that hang on Macs without Rosetta
PYORG=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
if [ -n "${PYTHON:-}" ]; then PY=$PYTHON; elif [ -x "$PYORG" ]; then PY=$PYORG; else PY=python3; fi

ARCH=$(uname -m)
case "$ARCH" in
  arm64) TECTONIC_ARCH=aarch64 ;;
  x86_64) TECTONIC_ARCH=x86_64 ;;
  *) echo "Unknown Mac chip: $ARCH" >&2; exit 1 ;;
esac

"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
  echo "The app needs Python 3.11+ to build (python3 is $("$PY" --version 2>&1)). Set PYTHON=/path/to/python3.12" >&2
  exit 1
}

chip() { "$1" -c 'import platform; print(platform.machine())' 2>/dev/null; }
if [ "$(chip "$PY")" != "$ARCH" ]; then
  echo "$PY runs as $(chip "$PY"), not natively on this $ARCH Mac. Install Python 3.11+ from python.org," >&2
  echo "or set PYTHON=/path/to/a/native/python3" >&2
  exit 1
fi

echo "== Python tools (.venv-app)"
if [ -d .venv-app ] && [ "$(chip .venv-app/bin/python)" != "$ARCH" ]; then
  echo "(.venv-app is for $(chip .venv-app/bin/python), not $ARCH: making it again)"
  rm -rf .venv-app
fi
[ -d .venv-app ] || "$PY" -m venv .venv-app
.venv-app/bin/pip install --quiet --upgrade pip
.venv-app/bin/pip install --quiet -r requirements-app.txt

echo "== Web UI (web/dist)"
(cd web && npm ci && npm run build)

echo "== Tectonic $TECTONIC_VERSION ($TECTONIC_ARCH)"
mkdir -p build/bin
if [ ! -x build/bin/tectonic ] || ! build/bin/tectonic --version | grep -q "$TECTONIC_VERSION"; then
  url="https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40${TECTONIC_VERSION}/tectonic-${TECTONIC_VERSION}-${TECTONIC_ARCH}-apple-darwin.tar.gz"
  # NOTE: if this 404s, check the asset name on the release page and fix the line above
  curl -fsSL "$url" | tar -xz -C build/bin
  chmod +x build/bin/tectonic
fi
build/bin/tectonic --version

echo "== PyInstaller"
JH_ARCH=$ARCH .venv-app/bin/pyinstaller --noconfirm --clean jobhunt.spec
built=$(lipo -archs dist/jobhunt.app/Contents/MacOS/jobhunt)
if [ "$built" != "$ARCH" ]; then
  echo "The app came out as $built, not $ARCH: not zipping it" >&2
  exit 1
fi

echo "== Zip for Releases"
rm -f "dist/jobhunt-mac-$ARCH.zip"
ditto -c -k --keepParent dist/jobhunt.app "dist/jobhunt-mac-$ARCH.zip"  # NOTE: ditto keeps the app's symlinks
echo "Done: dist/jobhunt.app and dist/jobhunt-mac-$ARCH.zip"
