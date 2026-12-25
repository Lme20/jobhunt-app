# jobhunt

Finds new jobs, then builds an ATS-safe CV and cover letter for the ones you pick.

## Getting started

1. Put yourself in it: your CV entries in `private/data/bank.toml`, facts and gaps in
   `private/data/profile.md`, what you're looking for in `private/config.toml` (see
   [Your files](#your-files)). The first run copies starters from `examples/`.
2. For PDFs, install TinyTeX (below).
3. Pick how you want to use it. All three share the same jobs and files, so you can switch any time:

   | | Run | Needs |
   |---|---|---|
   | **Web UI** | `cd web && npm install && npm run build && cd ..`, then `./jh serve` | the latest [Node](https://nodejs.org) LTS |
   | **Terminal UI** | `./jh ui` | `pip install textual 'textual-image[textual]'` |
   | **CLI** | `./jh fetch`, then `./jh rank` | nothing |

   `./jh serve` opens the board in your browser; the first time, Getting started asks for your CV,
   details and the jobs you want (afterwards it's all under Settings). The link stays the same across
   restarts, so you can bookmark it.
4. For fit ratings and tailoring, have Claude Code installed (`claude`), or set `ANTHROPIC_API_KEY`.
   Without either, jobhunt gives you prompts to paste into claude.ai.

## Requirements

Python 3.11+, no packages to install. For PDFs you need two small LaTeX tools:

- **TinyTeX**, for the CV and the letter: pdflatex is the engine that writes a clean text layer
  (real spaces, plain "-" hyphens), so ATS parsers read what you see. About 84 MB, in
  `~/Library/TinyTeX`, no sudo:

  ```
  curl -sL "https://yihui.org/tinytex/install-bin-unix.sh" | sh
  tlmgr install preprint titlesec enumitem fancyhdr marvosym lm comment sourcesans ly1 fontaxes \
    mweights xkeyval moresize anyfontsize ragged2e csquotes setspace geometry etoolbox
  ```
- **Tectonic** (optional fallback when TinyTeX isn't there): `cd ~/.local/bin && curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net | sh`.
  Its PDFs read worse for ATS (missing spaces, wrong hyphens); the log says so.

## Use

```
./jh fetch                      # find new jobs now; prints them ranked
./jh clean                      # hide closed or expired ads (--dry-run to just list them)
./jh rank                       # newest jobs ranked by fit (`--prompt` adds Claude's 0-10 rating)
./jh prompt <id or URL> --url <company site>   # paste out/<job>/prompt.md into Claude, save reply.json
./jh render <id or URL> out/<job>/reply.json   # CV + letter PDFs, plus checks
./jh check <id>                 # after you edit the .tex files
./jh applied <id>               # mark it applied (also `a` in the UI); ./jh applied lists them all
./jh followup <id>              # 2 weeks on with no answer: a follow-up email opens as a Mail draft
```

Applications live in `state/applied.json`: when you applied, who to write to (taken from the ad),
and a status you set with `./jh applied <id> --status interview|offer|rejected|withdrawn`.
`fetch` and the UI remind you when one is 14 days old, still "applied", and has an email
address to follow up with. `./jh clean` hides applied jobs from the board but keeps the record.

Each CV gets an intro written for that job and only the skills that job needs, picked from the
repertoire in `data/bank.toml`. For a job outside the places in `near` (`[me]` in `config.toml`),
the CV and letter leave your location out.

Copy an id from the `rank` table into `show`, then `prompt`. You never need to open
`state/jobs.jsonl`; it's the program's storage. `git pull` only brings code.

`./jh --help` lists the rest (`fetch`, `add`, `show`, `apply`, `detect`, `test`).
Sites that need JavaScript: add `--render` (needs `pip install playwright && python -m playwright install chromium`).

## Automatic fetching

jobhunt looks for new jobs by itself every 2 days, on your own computer. Change how often, or choose *only
when I ask*, under Settings > When to look.

On macOS this works while jobhunt is closed too: it installs a LaunchAgent (`~/Library/LaunchAgents/io.github.lme20.jobhunt.*.plist`)
that checks at login and every hour whether a fetch is due, and catches up after sleep. It starts after you
finish Getting started. Its output is in `state/fetch.log`.
Before you delete jobhunt, choose *only when I ask*, which removes it.

Keys you set in your shell (below) aren't passed on to it, so Jooble and Adzuna are skipped in those fetches.

## Terminal UI

```
pip install textual 'textual-image[textual]'
brew install poppler          # pdftoppm: PDF pages to images, also used by the ATS check
./jh ui
```

Arrow keys pick a job; the right pane shows the ad, its fit, what's missing from your CV,
and a status line that says what to press next.
`f` fetch, `r` rate fit, `t` tailor (asks Claude; a job tailored before keeps its old files in
`previous/`), `b` build the PDFs from what's there (after you edit a .tex, or when Claude said skip),
`v` view the PDFs in the terminal (←/→ pages), `o` open them in Preview, `u` open the ad. The header shows how it reaches Claude:

- **Claude Code** (if `claude` is installed): `t` and `r` run `claude -p` on your subscription. One press, no key.
- **API**: set `ANTHROPIC_API_KEY` before `./jh ui`. One press, billed per call.
- **copy-paste** (neither): `t` copies the prompt; paste it into claude.ai, copy the JSON reply, press `t` again.

In-terminal PDFs need Ghostty, kitty, iTerm2 or WezTerm.
Company website research is CLI only: `./jh apply <#> --url <site>`.

## Web UI

The same jobs and actions in your browser, run by a small engine on your own machine. Nothing goes
to a server: the engine listens on 127.0.0.1 only, and the CLI and the terminal UI keep working
alongside it (the web UI runs the same `./jh` commands).

```
cd web && npm install && npm run build && cd ..   # once, and after UI changes (needs the latest Node LTS)
./jh serve                                          # opens http://127.0.0.1:8737 with this computer's key
```

The first visit opens Getting started (your CV, details, career and places); it shows once, then the
same sections live under Settings. What you already wrote by hand in `config.toml`, `profile.md` or
`bank.toml` stays yours: setup only writes between its "generated by setup" markers. The key lives in
`state/engine-key`, so the link survives restarts. Puffie, the cloud at the top, says what the engine
is doing and what to do next.

Working on the UI: `cd web && npm run dev` starts the engine and Astro together and opens the page.
`npm run dev:ui` is Astro alone: with no engine it shows a demo with a made-up CV. The public site
never shows the demo: visitors without the app get the download page (`web/src/pages/get/`).

## Menu bar app

For people who never open a terminal: a macOS app with Puffie in the menu bar. They download it, open
it, and jobhunt opens in their browser at Getting started. No Python, no Git, no GitHub account. It's
the same engine as `./jh serve` with its web UI, bundled by PyInstaller (`menubar.py`, `jobhunt.spec`).

- **Menu**: what Puffie is doing, *Open jobhunt*, *Fetch new jobs now*, *Quit jobhunt*. Opening the app
  again while it runs (Finder, Launchpad, Spotlight) opens jobhunt in the browser too.
- **Puffie missing**: on MacBooks with a notch, a full menu bar hides new icons behind it. The app still
  runs; open it again to reach jobhunt, and make room (Cmd-drag other icons out).
- **Log**: `state/menubar.log` in the app's folder says when it started, on which macOS and chip (and
  whether under Rosetta), whether the menu bar came up, and any error there. If the menu bar isn't up
  within 45 s, it also gets where each thread is stuck. Users reach it without Terminal: *Show log in
  Finder* in Puffie's menu, or, after a start that hung, Force Quit and open jobhunt again, which shows
  the log in Finder by itself.
- **Updates**: on start and then daily, the app asks GitHub for jobhunt-app's latest release (nothing
  personal is sent). When it's newer, the page shows a line with the download, and the menu gets
  *Update to jobhunt …*. The user replaces the app by hand; their files stay. `./jh serve` doesn't check
  (set `JH_CHECK_UPDATES=1` to test it).
- **Files**: `~/Library/Application Support/jobhunt` (see [Your files](#your-files)). The first launch
  copies the starters from `examples/`. Nothing personal is inside the app.
- **PDFs**: Tectonic is bundled. The first CV it builds needs the internet, to download the LaTeX
  packages it uses (cached in `~/Library/Caches/Tectonic`). A TinyTeX install, if there is one, is used first.
- **Claude**: Getting started's Claude step installs Claude Code with its official installer, then
  signs in to the user's Claude account in the browser.
- **Actions** run as `jobhunt.app/Contents/MacOS/jobhunt --jh <command>`, so every `./jh` command
  works inside the app the same way.

### Build it

On a Mac with Python 3.11+ and the latest Node LTS:

```
./build_app.sh
```

It builds for this Mac's chip and stops if the Python or the finished app is for another one: an Intel
Python (pyenv's, or one in `/usr/local`) makes an Intel app that hangs on Apple-silicon Macs without
Rosetta. It uses python.org's Python 3.11 when it's installed; otherwise set `PYTHON=/path/to/python3`.

It makes `.venv-app/` with the build tools (`requirements-app.txt`), builds `web/dist`, downloads the
pinned Tectonic into `build/bin/`, runs PyInstaller, and leaves `dist/jobhunt.app` and
`dist/jobhunt-mac-<arch>.zip`. The app is for the chip of the Mac that built it (arm64 or x86_64).
Everything runs on your machine; no GitHub Actions.

Without bundling: `pip install pystray Pillow`, then `python3 menubar.py` runs the menu bar from the
repo, with your files in `private/` as usual.

### Test it like a new user

Your own files stay in `private/`; the app uses its own folder. To start over as a new user, quit the
app and move `~/Library/Application Support/jobhunt` away. Then open `dist/jobhunt.app`: Getting
started should open, and Puffie should be in the menu bar. If something goes wrong, the engine's errors
are in `~/Library/Application Support/jobhunt/state/engine.log`. To see everything it prints, run
`dist/jobhunt.app/Contents/MacOS/jobhunt` in a terminal.

### Publish it

One public repo, [Lme20/jobhunt-app](https://github.com/Lme20/jobhunt-app), has it all: the code on `main`,
the app in its Releases, the site on its Pages (`gh-pages`). App and site are published from your Mac.
Your own files are in none of them.

1. **The app**: first raise `VERSION` in `serve.py` and build, then upload the zip to a new release.
   The site's Download button always points to the latest release's `jobhunt-mac-arm64.zip`, so keep
   that file name. Installed apps see the update only when the release is marked Latest and its tag
   (`v0.3`) is a higher number than their `VERSION`.

   ```
   gh release create v0.3 dist/jobhunt-mac-arm64.zip --repo Lme20/jobhunt-app --target main --latest --title "jobhunt 0.3"
   ```
2. **The site**: `./publish_site.sh`. It builds `web/` for `/jobhunt-app/`, stops if any of your
   `[me]` details from `private/config.toml` are in the build, and force-pushes only `web/dist` to the
   `gh-pages` branch as one commit, signed with your GitHub noreply address.
3. **Once**, after the first push: turn on Pages for the `gh-pages` branch.

   ```
   gh api -X POST repos/Lme20/jobhunt-app/pages -f "source[branch]=gh-pages" -f "source[path]=/"
   ```

The site is then at https://lme20.github.io/jobhunt-app/.

The first release is not signed, so macOS refuses a double-click the first time. Users right-click
the app, choose *Open*, then *Open* again (on macOS 15: System Settings > Privacy & Security >
*Open Anyway*). Sign and notarise it before sharing it widely.

## Checks you get on every render

- **Fit verdict** first; it stops at "skip" unless you add `--force`.
- **Letter lint**: dashes, banned words, sentences that repeat the CV.
- **ATS check** on both PDFs: the text an ATS extracts must be clean (no broken
  å/ä/ö, icon glyphs or unmapped characters), with email, phone and standard
  section headings, plus the ad's keywords that are missing from your CV.
  Install `poppler` (`brew install poppler`) for the most accurate check.

## Optional keys

Set these in your shell before `./jh fetch` for more job sources: `JOOBLE_KEY` (jooble.org/api/about),
`ADZUNA_APP_ID` + `ADZUNA_APP_KEY` (developer.adzuna.com).

## Your files

Everything personal lives in one folder, kept out of git: `private/` next to the code, or the folder
in `JH_HOME` if you set it. The menu bar app uses `~/Library/Application Support/jobhunt`. Paths below
are inside that folder; `state/` and `out/` are there too. The repo's own `data/` holds only what is the
same for everyone (`fields.toml`, `swedish.toml`, `humanizer/`). Nothing in
your folder is ever sent to this repo. Back it up yourself (Time Machine, for example).

| File | What |
|---|---|
| `config.toml` | search terms, filters, sources, company boards (`./jh detect <url>` writes the stanza), crawled sites (`./jh fetch --only <name>` tests one) |
| `data/bank.toml` | your CV bullets and skill repertoire, in your words; the model picks and orders them and writes only the intro |
| `data/profile.md` | facts the model may use, and your honest gaps |
| `data/voice/` | your own writing; more samples give a better voice |
| `data/instructions.md` | letter structure and rules |
