#!/usr/bin/env bash
# Publishes the web app's public site, https://lme20.github.io/jobhunt-app/, from this Mac (no Actions).
# Builds web/ for Pages into build/site and force-pushes only that to the gh-pages branch of Lme20/jobhunt-app.
# Visitors without the app see the download page (web/src/pages/get), never the demo.
# Run it after the app's release is up, so the Download button works: ./publish_site.sh
# NOTE: needs Node 22.23.4+ (`nvm use` in web/) and gh signed in as the repo's owner.
set -euo pipefail
cd "$(dirname "$0")"

REPO=Lme20/jobhunt-app
export JH_BASE=/jobhunt-app/
export PUBLIC_JH_DOWNLOAD="https://github.com/$REPO/releases/latest/download/jobhunt-mac-arm64.zip"

SITE=build/site  # NOTE: not web/dist, which ./jh serve and the app's build use with base /
echo "== Build $SITE for $JH_BASE"
rm -rf "$SITE"
(cd web && npm ci && npm run build -- --outDir "../$SITE")
touch "$SITE/.nojekyll"  # NOTE: or Pages hides Astro's _astro/ folder (Jekyll skips names starting with _)

echo "== Check: nothing personal in the build"
# NOTE: your [me] details from private/config.toml must not appear anywhere in what gets published
python3 - <<'EOF'
import pathlib, sys, tomllib
cfg = pathlib.Path("private/config.toml")
me = tomllib.loads(cfg.read_text()).get("me", {}) if cfg.exists() else {}
# NOTE: not `github`: the site links its own public repo (github.com/Lme20/jobhunt-app) on purpose
needles = [str(me[k]) for k in ("name", "email", "phone", "linkedin", "website") if len(str(me.get(k, ""))) >= 4]
found = [(str(f), n) for f in pathlib.Path("build/site").rglob("*") if f.is_file()
         for n in needles if n.encode() in f.read_bytes()]
if found:
    sys.exit("Not published: your details are in the build:\n" + "\n".join(f"  {f}" for f, _ in found))
print(f"OK: none of your {len(needles)} [me] details are in build/site")
EOF

echo "== Push to $REPO (gh-pages)"
ID=$(gh api user --jq .id)
LOGIN=$(gh api user --jq .login)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R "$SITE/." "$tmp"
# NOTE: a fresh repo with one commit: no history of builds, and nothing from this private repo
git -C "$tmp" init -q -b gh-pages
git -C "$tmp" add -A
# NOTE: the noreply address, so your own email never lands in the public repo
git -C "$tmp" -c user.name="$LOGIN" -c user.email="$ID+$LOGIN@users.noreply.github.com" commit -q -m "Update site"
# NOTE: HTTPS with gh's sign-in, not SSH: this Mac's SSH key may belong to another GitHub account
git -C "$tmp" -c credential.helper= -c credential.helper='!gh auth git-credential' \
  push -q -f "https://github.com/$REPO.git" gh-pages
echo "Done. Live in a minute at https://lme20.github.io$JH_BASE"
