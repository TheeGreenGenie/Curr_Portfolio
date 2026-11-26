# Swipas International — Solomon Shasanmi's Portfolio

A hand-built Flask portfolio for my work as a developer and a poet, presented as **Swipas
International**: an immersive, screen-snapped site that opens on a 3D rebuild of the Swipas logo —
a revolving hand-drawn wireframe globe, the cursive *swipas* signature written in deep-red ink, and
dimensional **INTERNATIONAL** lettering. No CMS, no database, no front-end build step: content lives
in two JSON files, and everything is validated when the app starts.

The full product plan, decisions, change log and test results live in
[`SWIPAS_AGILE_PLAN.md`](SWIPAS_AGILE_PLAN.md).

---

## About me

I'm a developer and creative based in Philadelphia, PA. I build full-stack web apps, automation
pipelines, and tools that solve real problems — 27 projects across AI, blockchain, data, games,
and web, including hackathon work that's placed at MorganHacks and MLH tracks.

Outside of code I write poetry, which turns out to demand the same precision and rhythm that good
software does. This site is where both live.

---

## Experience at a glance

| Where | What you get |
|---|---|
| **Landing** `/` | Two vertical snap screens: the revolving, floating 3D Swipas identity (swipe sideways to spin the globe that way; tap the red ink to make it vanish and rewrite 2.5 s later), then three small link tabs — Creator, Poetry, Projects — each with one logo thumbnail. |
| **Creator** `/creator` | About, specialties, resume/CV, and contact (email, GitHub, LinkedIn). |
| **Poetry** `/poetry` | Every book on one shelf as a cover made from its Swipas colorway logo, locked until the previous book is finished. Inside a book, poems are read in order: each poem ends with a short key that unlocks the next. |
| **Projects** `/projects` | One screen per owner-approved live site, with a scaled, sandboxed live preview. A centred **More Projects** control expands an archive of every other project below. |

Every primary experience occupies exactly one viewport (`100dvh` + safe-area insets). Browsing is
horizontal: swipe, trackpad, mouse wheel, arrow/Page/Home/End keys, prev/next buttons, position
dots, or a list dialog. The stage colour moves through the nine Swipas colorways (black, red, blue,
gold, green, pink, purple, silver, aqua) with **one 2.5-second transition** shared by the
background, controls, focus halos and 3D lighting. Text always sits on ink panels, so contrast
stays ≥ 4.5:1 even mid-transition.

Navigation chrome is a floating **Swipas** home mark and a **Menu** button that opens a full-screen
dialog — there is no persistent bar.

---

## Stack

| Layer | Choice |
|---|---|
| Backend | Flask 3.0.3 — `app.py` (routes), `content.py` (schema + validation), `poetry.py` (reading order + keys) |
| Frontend | Jinja2 templates, one stylesheet (`static/css/swipas.css`), vanilla JS (no framework, no build) |
| 3D | Three.js r160 (pinned, jsDelivr) as an ES module, loaded only when WebGL is available and motion is allowed |
| Fonts | Bodoni Moda (display, matches the logo lettering), DM Sans, Lora (poems), Space Mono |
| Data | `data/projects.json`, `data/poems.json` |
| Runtime | Python 3.13; production via gunicorn (Render) — see *Deployment* |

Runtime dependencies are unchanged from before the redesign (`requirements.txt`). Tooling and
tests are in `requirements-dev.txt`.

---

## Running it

```bash
python -m venv PortfolioVenv && PortfolioVenv\Scripts\activate      # or: source PortfolioVenv/bin/activate
pip install -r requirements.txt
python app.py                                                     # http://127.0.0.1:5000
```

In development a random secret key is created once in `instance/secret_key` (git-ignored) so
reading progress survives restarts. **In production set `SECRET_KEY`** (see *Deployment*).

---

## Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Landing: 3D identity, then Creator / Poetry / Projects link tabs |
| GET | `/creator` | Creator page (about, specialties, documents, contact) |
| GET | `/poetry` | Bookshelf — every book, with locks on books not yet opened |
| GET | `/poetry/<book_id>` | Book cover + table of contents (**403** while the previous book is unfinished) |
| GET | `/poetry/<book_id>/<poem_id>` | Reader: **200** completed/current poem, **403** locked |
| POST | `/poetry/<book_id>/<poem_id>/unlock` | Key check → **303** to the next poem (or back with an error) |
| GET | `/poetry/<book_id>/complete` | Finished-book page (403 until the book is complete) |
| POST | `/poetry/<book_id>/restart` | Clears progress for one book |
| GET | `/projects` | Live-project showcase |
| GET | `/projects/more` | Showcase with the More Projects archive open (`?from=<id>` restores a card) |
| GET | `/projects/<slug>` | Project detail (no live preview/action unless the project is live) |
| GET | `/documents/<resume\|cv>` | In-browser PDF viewer |
| GET | `/stats/keys` | Key-use counts per poem (JSON; needs `STATS_TOKEN`, otherwise 404) |
| GET | `/healthz` | JSON liveness + content counts (used by the smoke test) |

**Legacy URLs.** `/poetry/<poem_id>` (the old single-poem URL) permanently redirects (301) to
`/poetry/<book_id>/<poem_id>`. `/`, `/projects`, `/projects/<slug>`, `/poetry` and
`/documents/<name>` keep their paths. The old home-page sections (about, specialties, resume)
moved to `/creator`; old `/#about`-style anchors now open the landing's first screen.

Reserved ids: a project may not be called `more`; a poem may not be called `complete` or `restart`.

---

## Content schema

Both files are validated at startup (`content.py`). Any problem stops the app with a
`ContentError` listing **every** issue, and the same checks run in `tests/test_content.py`.

### Projects — `data/projects.json`

```jsonc
{
  "id": "my-project",              // lowercase slug; URL + screenshot folder name; unique
  "title": "My Project",           // required
  "status": "archived",            // live | in-development | archived
  "is_highlighted": false,         // true only for status "live" -> appears in the main carousel
  "preview_mode": "screenshots",   // iframe (live only) | screenshots
  "live": null,                    // live projects only:
  // "live": { "url": "https://…", "approved": true, "approved_on": "2026-11-26", "note": "…",
  //           "cold_start": true },   // optional: slow-waking host (e.g. Render free tier) -> 60 s preview wait
  "description": "One-line summary.",            // required
  "long_description": "Full write-up for the detail page.",
  "how_to_use": "Optional usage notes.",
  "screenshots": [],               // optional display order; others in the folder are appended
  "github_url": "https://…",       // optional, https only
  "project_type": "personal",      // personal | school | hackathon
  "hackathon_wins": [],
  "collaborators": [{ "name": "…", "linkedin": "" }],
  "tags": ["Flask"], "category": "web", "date": "2026-08", "featured": false
}
```

**Live policy (decision D-010):** a project is highlighted only when the owner approves it —
`status: "live"`, `is_highlighted: true` and `live.approved: true` with an https URL.
`python tools/check_live.py` reports whether each approved URL responds and whether it can be
embedded; it never edits the data. Use `preview_mode: "screenshots"` for sites that send
`X-Frame-Options`/`frame-ancestors` (currently GG Afrikan Eleganz).

**Screenshots:** drop images in `static/images/projects/<id>/`, then run
`python tools/make_derivatives.py` to create lightweight WebP versions (240 px thumbs for archive
cards, 1280 px previews). Pages fall back to the originals when no derivative exists.

### Poems & books — `data/poems.json`

```jsonc
{
  "id": "myself",                  // lowercase slug, unique across all books
  "title": "Care for Yourself",
  "book_id": "shitty-poetry-1",    // groups poems into a book
  "book_title": "Shitty Poetry #1",
  "book_order": 1,                 // books are numbered 1..N with no gaps
  "poem_order": 1,                 // reading order inside the book: 1..n, contiguous
  "logo_color": "purple",          // one of the nine colorways; the book's Swipas colour
  "date": "2025-10",
  "background_image": "",
  "content": "Line one\nLine two"  // \n = line break, blank line = stanza break
}
```

Every poem in a book must repeat the same `book_title`, `book_order` and `logo_color`. Order comes
only from `poem_order` / `book_order`, never from position in the file. Current books: **Shitty
Poetry #1** (book 1, purple, 10 poems) and **Selfishness Book #1** (book 2, black, 9 poems).
Book covers and landing thumbnails come from `python tools/make_covers.py` (crops of
`static/swipas/source/swipas_<colorway>.jpg` into `static/swipas/covers/` and `thumbs/`).

### Resume / CV

Put `resume.pdf` and `cv.pdf` in `static/files/` (names like `Solomon-CV.pdf` also match).
Buttons appear only when the file exists.

---

## Poetry reading order

* Progress is stored in Flask's **signed session cookie** (HttpOnly, SameSite=Lax, permanent for
  **30 days**). No accounts. The only server-side record is an anonymous count of key uses (below).
* The first poem of each book is open; later poems return **403** with their text withheld until
  the previous poem is completed.
* At the end of the current poem the server shows a **5-character key** drawn from
  `0-9 a-z A-Z - _ . ~`. The key is never stored: the session keeps only a random 128-bit nonce;
  the key is HMAC-SHA256(secret, book | poem | nonce) mapped to the alphabet without bias. Refreshes
  and duplicate tabs show the same key; it expires after **60 minutes**, rotates after **8** wrong
  tries, and is spent on use (it never works twice, for another poem, or in another session).
* Keys are compared in constant time, submitted by POST (never in a URL), and reader pages are
  sent with `Cache-Control: no-store`. Whitespace in pasted keys is ignored.
* Books open in order too: book 2 unlocks when book 1 is finished (and so on); a locked book,
  its poems and its unlock/complete routes return 403.
* Each book can be restarted deliberately (later books lock again); a finished book gets a completion page.

### Key-use counts

Every correct key adds one to that poem's count (`stats.py`, a SQLite file at `STATS_DB`). Only
`book_id, poem_id, uses, last_used` are stored: no IP, cookie, session or key. Wrong, malformed and
duplicate-tab submissions don't count. A book's last poem doubles as "times finished". A storage
error is logged and never blocks reading.

View the counts (JSON) at `/stats/keys` with the `STATS_TOKEN` secret:

```bash
curl -H "Authorization: Bearer $STATS_TOKEN" https://<your-domain>/stats/keys
# or open https://<your-domain>/stats/keys?token=<STATS_TOKEN> in a browser
```

Without `STATS_TOKEN` set, or with a wrong token, the page returns 404. Tests write to a temporary
database, never to `instance/stats.sqlite3`.

---

## The Swipas 3D identity

All logo geometry is **traced from the supplied art**, not approximated with fonts:

```
swipas_imgs/                       original references (kept untouched)
static/swipas/source/              production copies (swipas_<colorway>.jpg)
tools/trace_swipas.py              tracing pipeline  ->  the four generated files below
  static/swipas/signature.json       signature outlines (globe units) for 3D extrusion
  static/swipas/signature-time.png   per-pixel writing order for the ink-writing reveal
  static/swipas/international.json   Bodoni Moda glyph outlines for the 3D lettering
  templates/_swipas_poster.svg       inline poster: traced globe + signature + lettering
static/js/landing3d.js             Three.js scene (globe rebuilt on the measured 15° grid)
tools/make_og_image.py             renders static/swipas/og-image.png from the poster
```

Re-trace after changing the art: `python tools/trace_swipas.py` (needs the dev requirements).
The globe's line count, thickness and rotation speed are constants at the top of `landing3d.js`.

When 3D will be used, the poster stays hidden from first paint (a small loading ring shows) so the
flat logo never flashes first. Fallbacks: the poster SVG is in the HTML from the first byte (never
lazy-loaded) and is what visitors see when **WebGL is unavailable**, **reduced motion** is requested (OS setting or the
on-page *Pause motion* button), the device looks **low-power**, the 3D scene runs below ~22 fps, or
it has not started within 10 s (a late start still takes over).
Rendering pauses when the identity screen is off-screen or the tab is hidden.

---

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests --ignore=tests/e2e        # content, routes, poetry, contrast (~1 s)
python -m pytest tests/e2e                       # browser tests in installed Microsoft Edge
E2E_BROWSERS=msedge,chromium,firefox,webkit python -m pytest tests/e2e
python -m playwright install chromium firefox webkit   # once, for the extra engines
```

The browser suite covers viewport fit at 320×568, 390×844, 768×1024, 1440×900, 1920×1080 and
landscape sizes, the 2.5 s colour transition, keyboard/wheel/trackpad/touch navigation, focus
management, 3D/poster fallbacks, preview timeouts/offline, the More Projects reveal and return snap,
a pointer-free poetry run, and an axe-core WCAG 2.2 AA audit.

Developer tools: `tools/shots.py` (screenshots), `tools/perf_report.py` (page weight + fps vs. the
budgets), `tools/smoke_test.py` (deployment smoke test), `tools/check_live.py` (live URL report).

---

## Deployment

Production runs on Render with gunicorn (`gunicorn app:app`). Required/optional environment:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | **Required in production.** Signs reading-progress cookies; keep it stable across deploys or readers lose progress. |
| `SITE_URL` | Canonical origin for `<link rel=canonical>` / Open Graph (e.g. `https://example.com`). |
| `SESSION_COOKIE_SECURE` | Defaults to `1` when `SECRET_KEY` is set; set `0` only for plain-http testing. |
| `TRUST_PROXY` | Defaults to `1` on Render (`RENDER` is set) so `X-Forwarded-Proto/Host` are honoured. |
| `STATS_TOKEN` | Secret for `/stats/keys` (key-use counts). Unset = the page doesn't exist. |
| `STATS_DB` | Path of the key-use counts file (default `instance/stats.sqlite3`). **On Render, set this to a file on a [persistent disk](https://render.com/docs/disks)** (e.g. `/var/data/stats.sqlite3`); Render's normal filesystem is wiped on every deploy and restart, which resets the counts. |

After deploying, run `python tools/smoke_test.py https://<your-domain>`.

**Rollback.** The last release before the Swipas redesign is commit `a1b171e` on `main`. To roll
back, redeploy that commit in Render (*Manual Deploy → Deploy a specific commit*), or locally:
`git revert --no-commit <redesign-commit>..HEAD` then redeploy. The data migration is reversible
via git history (`data/*.json` at `a1b171e`).

---

## Layout

```
app.py                    routes, screenshots, documents, security headers
content.py                colorways, JSON loading + validation, Book objects
poetry.py                 reading-order state, key derivation and checks
data/                     projects.json, poems.json
static/css/swipas.css     design tokens, colour system, deck/screen shell, all components
static/js/core.js         colour engine, motion prefs, dialogs, contact links, Deck component
static/js/landing.js      landing deck, auto-rotation, 3D upgrade
static/js/landing3d.js    Three.js identity scene (ES module)
static/js/projects.js     live previews, More Projects archive, return snap
static/js/poetry.js       key form + restart confirmation
static/js/detail.js       gallery lightbox
static/swipas/            logo sources and generated logo assets
templates/                base + pages; _macros.html, _contact.html, _swipas_poster.svg
tests/                    pytest suites; tests/e2e = Playwright browser tests
tools/                    asset pipeline, checks and reports (see above)
```
