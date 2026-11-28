"""Swipas — Solomon Shasanmi's portfolio (Flask).

Route contract (documented in README.md, "Routes"):

    GET  /                                  Swipas landing (3D identity + creator/poetry/projects previews)
    GET  /creator                           Creator page (about, specialties, documents, contact)
    GET  /poetry                            Poetry library (one screen per book)
    GET  /poetry/<book_id>                  Library opened at that book
    GET  /poetry/<poem_id>                  Legacy poem URL -> 301 to /poetry/<book_id>/<poem_id>
    GET  /poetry/<book_id>/<poem_id>        Reader (200 completed/current, 403 locked)
    POST /poetry/<book_id>/<poem_id>/unlock Key check -> 303 to the next poem / back with an error
    GET  /poetry/<book_id>/complete         Completed-book page (403 until the book is finished)
    POST /poetry/<book_id>/restart          Clear progress for one book
    GET  /projects                          Live-project showcase (horizontal)
    GET  /projects/more                     Showcase with the More Projects archive opened
    GET  /projects/<slug>                   Project detail
    GET  /documents/<resume|cv>             In-browser document viewer
    GET  /stats/keys                        Key-use counts per poem (JSON; needs STATS_TOKEN, else 404)
    GET  /healthz                           Liveness/content check for deploy smoke tests
"""
import hmac
import os
import re
import secrets

from datetime import timedelta
from flask import (Flask, abort, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.middleware.proxy_fix import ProxyFix

import content
import poetry
import stats

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, instance_relative_config=True)


# ── Configuration ────────────────────────────────────────────────────────────

def _secret_key():
    """SECRET_KEY env var in production; otherwise a per-machine key kept in
    instance/secret_key (git-ignored) so progress survives dev restarts."""
    env = os.environ.get('SECRET_KEY')
    if env:
        return env
    path = os.path.join(app.instance_path, 'secret_key')
    try:
        with open(path, encoding='utf-8') as f:
            key = f.read().strip()
            if key:
                return key
    except FileNotFoundError:
        pass
    os.makedirs(app.instance_path, exist_ok=True)
    key = secrets.token_hex(32)
    try:
        # O_EXCL: when several workers start at once, exactly one key wins and all share it.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        with open(path, encoding='utf-8') as f:
            return f.read().strip()
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(key)
    return key


app.config.update(
    SECRET_KEY=_secret_key(),
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),     # D-008
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    # Secure cookies by default whenever a production SECRET_KEY is configured.
    SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE', '1' if os.environ.get('SECRET_KEY') else '0') == '1',
    SITE_URL=os.environ.get('SITE_URL', '').rstrip('/'),
    DATA_DIR=os.path.join(BASE_DIR, 'data'),
    # Anonymous key-use counts (stats.py). On Render, point this at a persistent disk.
    STATS_DB=os.environ.get('STATS_DB') or os.path.join(app.instance_path, 'stats.sqlite3'),
    # Secret for GET /stats/keys; unset = the page does not exist (404).
    STATS_TOKEN=os.environ.get('STATS_TOKEN', ''),
)
os.makedirs(os.path.dirname(app.config['STATS_DB']) or '.', exist_ok=True)

# Behind Render's (or any) TLS-terminating proxy, trust one hop of X-Forwarded-* so
# request.url_root / canonical URLs use https and the real host. Render sets RENDER=true.
if os.environ.get('TRUST_PROXY', '1' if os.environ.get('RENDER') else '0') == '1':
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)


# ── Content (validated once at startup; tests may call reload_content) ──────

def reload_content():
    data_dir = app.config['DATA_DIR']
    app.config['PROJECTS'] = content.load_projects(data_dir)
    app.config['BOOKS'] = content.load_books(data_dir)


reload_content()


def all_projects():
    return [resolve_screenshots(dict(p)) for p in app.config['PROJECTS']]


def books():
    return app.config['BOOKS']


def find_book(book_id):
    return next((b for b in books() if b.id == book_id), None)


def progress():
    return poetry.Progress(session, app.config['SECRET_KEY'])


PROJECT_COLORWAYS = ['red', 'blue', 'gold', 'green', 'pink', 'purple', 'silver', 'aqua', 'black']


def showcase():
    """(live, archive): live = owner-approved highlighted projects in JSON order (D-010);
    archive = everything else, best-illustrated first."""
    projects = all_projects()
    live = [p for p in projects if p['status'] == 'live' and p['is_highlighted']]
    for i, p in enumerate(live):
        p['colorway'] = PROJECT_COLORWAYS[i % len(PROJECT_COLORWAYS)]
    archive = [p for p in projects if p not in live]
    archive.sort(key=lambda p: (-len(p['gallery']), not p.get('featured', False),
                                -int(p.get('date', '0000-00').replace('-', '') or 0), p['title'].lower()))
    for p in archive:
        p['colorway'] = PROJECT_COLORWAYS[sum(map(ord, p['id'])) % len(PROJECT_COLORWAYS)]
    return live, archive


# ── Project screenshots ──────────────────────────────────────────────────────

SCREENSHOT_EXTS = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.avif', '.svg')


def _static_image_path(rel):
    return os.path.join(app.static_folder, 'images', *rel.split('/'))


def resolve_screenshots(project):
    """Attach the ordered screenshot list to a project.

    Files live in ``static/images/<folder>`` (default ``projects/<id>``). The JSON
    "screenshots" list sets the order; unlisted files are appended alphabetically;
    entries with no file on disk are dropped. The first one is the display picture.
    """
    folder = (project.get('screenshot_folder') or 'projects/' + project['id']).strip('/')
    abs_dir = os.path.join(app.static_folder, 'images', *folder.split('/'))

    ordered = []
    for name in project.get('screenshots') or []:
        name = name.strip().strip('/')
        if not name:
            continue
        rel = name if '/' in name else folder + '/' + name
        if rel not in ordered:
            ordered.append(rel)

    if os.path.isdir(abs_dir):
        for name in sorted(os.listdir(abs_dir)):
            if name.lower().endswith(SCREENSHOT_EXTS):
                rel = folder + '/' + name
                if rel not in ordered:
                    ordered.append(rel)

    ordered = [rel for rel in ordered if os.path.isfile(_static_image_path(rel))]

    project['screenshot_folder'] = folder
    project['screenshots'] = ordered
    preview = (project.get('preview_image') or '').strip()
    if preview and not os.path.isfile(_static_image_path(preview)):
        preview = ''
    project['display_image'] = ordered[0] if ordered else preview
    project['gallery'] = ordered + [
        img for img in (project.get('images') or [])
        if img and img not in ordered and os.path.isfile(_static_image_path(img))
    ]
    return project


@app.template_filter('variant')
def image_variant(rel, size='preview'):
    """Path (under static/images) of a WebP derivative made by tools/make_derivatives.py,
    or the original when no derivative exists. size: 'thumb' (240w) or 'preview' (1280w)."""
    if not rel:
        return rel
    stem = os.path.splitext(rel)[0]
    candidate = f'derived/{stem}.{size}.webp'
    return candidate if os.path.isfile(_static_image_path(candidate)) else rel


# ── Documents (resume / CV) ──────────────────────────────────────────────────

DOCUMENTS = {
    'resume': {
        'title':    'Resume',
        'keywords': ('resume', 'résumé'),
        'blurb':    'A one-page overview of my experience, education, and technical background.',
    },
    'cv': {
        'title':    'CV',
        'keywords': ('cv', 'curriculum', 'vitae'),
        'blurb':    'The long-form version — full history of projects, education, and work.',
    },
}


def find_document(kind):
    """Filename of the resume/CV PDF in static/files, or None."""
    meta = DOCUMENTS.get(kind)
    if meta is None:
        return None
    files_dir = os.path.join(app.static_folder, 'files')
    if not os.path.isdir(files_dir):
        return None
    pdfs = sorted(f for f in os.listdir(files_dir) if f.lower().endswith('.pdf'))
    exact = kind + '.pdf'
    for name in pdfs:
        if name.lower() == exact:
            return name
    for name in pdfs:
        words = re.split(r'[^a-zé]+', os.path.splitext(name)[0].lower())
        if any(kw in words for kw in meta['keywords']):
            return name
    return None


# ── Creator / contact (single source for every template) ─────────────────────

CREATOR = {
    'name': 'Solomon Shasanmi',
    'role': 'Developer · Poet · Builder',
    'location': 'Philadelphia, PA',
    'photo': 'profile/photo.png',          # under static/images; WebP derivative used when present
    'email_user': 'swipasint',
    'email_domain': 'gmail.com',
    'links': [
        {'id': 'github', 'label': 'GitHub', 'handle': 'TheeGreenGenie',
         'url': 'https://github.com/TheeGreenGenie'},
        {'id': 'linkedin', 'label': 'LinkedIn', 'handle': 'Solomon Shasanmi',
         'url': 'https://www.linkedin.com/in/solomon-shasanmi-a38b32245/'},
    ],
}

SPECIALTIES = [
    {'icon': 'code', 'title': 'Full-Stack Development',
     'desc': 'End-to-end web applications with Python (Flask), JavaScript, and modern frontend tools.'},
    {'icon': 'loop', 'title': 'Automation & Scripting',
     'desc': 'Automation pipelines, bots, and CLI tools that eliminate repetitive work.'},
    {'icon': 'chart', 'title': 'Data & APIs',
     'desc': 'Integrating third-party APIs, processing datasets, and surfacing insights through clean interfaces.'},
    {'icon': 'pen', 'title': 'Creative Writing',
     'desc': 'Poetry and prose that find meaning in the everyday — precision matters in words too.'},
    {'icon': 'film', 'title': 'Video & Media Tools',
     'desc': 'Automated video generation and media pipelines with Python, FFmpeg, and MoviePy.'},
    {'icon': 'bulb', 'title': 'Problem Solving',
     'desc': 'Breaking ambiguous challenges into structured solutions — from product thinking to working code.'},
]


@app.context_processor
def inject_globals():
    return {
        'colorways': content.COLORWAYS,
        'logo_ink': content.LOGO_INK,
        'ink_sheet': content.INK_SHEET,
        'creator': CREATOR,
        'site_url': app.config['SITE_URL'] or request.url_root.rstrip('/'),
        'resume_file': find_document('resume'),
        'cv_file': find_document('cv'),
    }


@app.after_request
def security_headers(resp):
    resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
    resp.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    resp.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    return resp


def no_store(resp):
    """Poem pages carry a live key: never cache them anywhere."""
    resp.headers['Cache-Control'] = 'no-store, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    return resp


# ── Landing & creator ────────────────────────────────────────────────────────

# Landing link tabs (screen 2): label + one Swipas colorway thumbnail each.
LANDING_LINKS = [
    {'endpoint': 'creator', 'label': 'Creator', 'colorway': 'blue'},
    {'endpoint': 'poetry_library', 'label': 'Poetry', 'colorway': 'purple'},
    {'endpoint': 'projects', 'label': 'Projects', 'colorway': 'green'},
]


@app.route('/')
def index():
    return render_template('index.html', links=LANDING_LINKS)


@app.route('/creator')
def creator():
    return render_template('creator.html', specialties=SPECIALTIES)


# ── Documents ────────────────────────────────────────────────────────────────

@app.route('/documents/<name>')
def document_view(name):
    meta = DOCUMENTS.get(name)
    if meta is None:
        abort(404)
    filename = find_document(name)
    if filename is None:
        abort(404)
    other_key = 'cv' if name == 'resume' else 'resume'
    other = None
    if find_document(other_key):
        other = {'key': other_key, 'title': DOCUMENTS[other_key]['title']}
    return render_template('document.html', doc=meta, name=name, filename=filename, other=other)


# ── Projects ─────────────────────────────────────────────────────────────────

@app.route('/projects')
def projects():
    live, archive = showcase()
    return render_template('projects.html', live=live, archive=archive, archive_open=False)


@app.route('/projects/more')
def projects_more():
    live, archive = showcase()
    return render_template('projects.html', live=live, archive=archive, archive_open=True)


@app.route('/projects/<slug>')
def project_detail(slug):
    live, archive = showcase()
    project = next((p for p in live + archive if p['id'] == slug), None)
    if project is None:
        abort(404)
    is_live = project in live
    if is_live:
        back_url = url_for('projects') + '#p-' + project['id']
    else:
        back_url = url_for('projects_more', **{'from': project['id']})
    return render_template('project_detail.html', project=project, is_live=is_live, back_url=back_url)


# ── Poetry ───────────────────────────────────────────────────────────────────

def _book_or_404(book_id):
    book = find_book(book_id)
    if book is None:
        abort(404)
    return book


def _card(prog, b):
    return {
        'book': b,
        'done': prog.completed(b),
        'current': prog.current(b),
        'unlocked': prog.book_unlocked(b, books()),
        'blocker': prog.blocking_book(b, books()),
        'states': {p['id']: prog.state(b, p) for p in b.poems},
    }


def _book_locked_response(book, prog):
    """403 for anything inside a book whose previous book isn't finished (D-032)."""
    resp = app.make_response((render_template('poem_locked.html', book=book, poem=None, current=None,
                                              blocker=prog.blocking_book(book, books())), 403))
    return no_store(resp)


@app.route('/poetry')
def poetry_library():
    prog = progress()
    cards = [_card(prog, b) for b in books()]
    return no_store(app.make_response(render_template('poetry.html', cards=cards)))


@app.route('/poetry/<slug>')
def poetry_book(slug):
    book = find_book(slug)
    if book is not None:
        prog = progress()
        if not prog.book_unlocked(book, books()):
            return _book_locked_response(book, prog)
        return no_store(app.make_response(render_template('book.html', card=_card(prog, book),
                                                          total_books=len(books()))))
    # Legacy /poetry/<poem_id> links (pre-Swipas) -> canonical reader URL
    for b in books():
        poem = b.poem(slug)
        if poem is not None:
            return redirect(url_for('poem_reader', book_id=b.id, poem_id=poem['id']), 301)
    abort(404)


@app.route('/poetry/<book_id>/complete')
def poetry_complete(book_id):
    book = _book_or_404(book_id)
    prog = progress()
    if not prog.book_unlocked(book, books()):
        return _book_locked_response(book, prog)
    if not prog.is_complete(book):
        current = prog.current(book)
        resp = app.make_response((render_template('poem_locked.html', book=book, poem=None,
                                                  current=current), 403))
        return no_store(resp)
    next_book = next((b for b in books() if b.order == book.order + 1), None)
    return no_store(app.make_response(render_template('book_complete.html', book=book, next_book=next_book)))


@app.route('/poetry/<book_id>/restart', methods=['POST'])
def poetry_restart(book_id):
    book = _book_or_404(book_id)
    progress().restart(book)
    flash(f'“{book.title}” has been reset. Start again from the first poem.', 'info')
    return redirect(url_for('poetry_book', slug=book.id), 303)


@app.route('/poetry/<book_id>/<poem_id>')
def poem_reader(book_id, poem_id):
    book = _book_or_404(book_id)
    poem = book.poem(poem_id)
    if poem is None:
        abort(404)
    prog = progress()
    if not prog.book_unlocked(book, books()):
        return _book_locked_response(book, prog)
    state = prog.state(book, poem)
    if state == 'locked':
        resp = app.make_response((render_template('poem_locked.html', book=book, poem=poem,
                                                  current=prog.current(book)), 403))
        return no_store(resp)
    key, renewed = (None, False)
    if state == 'current':
        key, renewed = prog.issue_key(book, poem)
        if renewed:
            flash('Your previous key expired, so here is a fresh one at the end of the poem.', 'info')
    order = poem['poem_order']
    resp = app.make_response(render_template(
        'poem_detail.html', book=book, poem=poem, state=state,
        key=key, key_spoken=poetry.spoken(key) if key else '',
        key_length=poetry.KEY_LENGTH, key_ttl_minutes=poetry.KEY_TTL_SECONDS // 60,
        prev_poem=book.at(order - 1), next_poem=book.at(order + 1),
        is_last=order == len(book), done=prog.completed(book),
    ))
    return no_store(resp)


UNLOCK_MESSAGES = {
    poetry.MALFORMED: f'Keys are exactly {poetry.KEY_LENGTH} characters: letters, digits, or - _ . ~',
    poetry.WRONG: 'That key doesn’t match. Check the key at the end of this poem and try again.',
    poetry.EXPIRED: 'That key expired. A fresh key is now shown at the end of the poem.',
    poetry.ROTATED: 'Too many incorrect tries, so the key was replaced. Use the new key at the end of the poem.',
    poetry.NO_KEY: 'Read the poem first — its key appears at the end.',
}


@app.route('/poetry/<book_id>/<poem_id>/unlock', methods=['POST'])
def poem_unlock(book_id, poem_id):
    book = _book_or_404(book_id)
    poem = book.poem(poem_id)
    if poem is None:
        abort(404)
    prog = progress()
    if not prog.book_unlocked(book, books()):
        return _book_locked_response(book, prog)
    result = prog.check_key(book, poem, request.form.get('key', ''))
    nxt = book.at(poem['poem_order'] + 1)
    if result in (poetry.UNLOCKED, poetry.ALREADY):
        if result == poetry.UNLOCKED:
            stats.record_key_use(app.config['STATS_DB'], book.id, poem['id'])
            flash(f'Unlocked. {"You finished the book." if nxt is None else "Next poem: “" + nxt["title"] + "”."}', 'success')
        if nxt is None:
            return redirect(url_for('poetry_complete', book_id=book.id), 303)
        return redirect(url_for('poem_reader', book_id=book.id, poem_id=nxt['id']), 303)
    if result == poetry.LOCKED:
        resp = app.make_response((render_template('poem_locked.html', book=book, poem=poem,
                                                  current=prog.current(book)), 403))
        return no_store(resp)
    flash(UNLOCK_MESSAGES[result], 'error')
    # Never echo the submitted key into the URL, logs, or the page.
    # Fragment targets the (focusable) input: browsers scroll to it and focus it, no JS needed.
    return redirect(url_for('poem_reader', book_id=book.id, poem_id=poem['id']) + '#key-input', 303)


# ── Owner-only stats ─────────────────────────────────────────────────────────

@app.route('/stats/keys')
def key_stats():
    """How many times each poem's key has been used (JSON). Requires STATS_TOKEN,
    sent as ``Authorization: Bearer <token>`` or ``?token=<token>``."""
    expected = app.config.get('STATS_TOKEN') or ''
    if not expected:
        abort(404)
    auth = request.headers.get('Authorization', '')
    given = auth[7:] if auth.startswith('Bearer ') else request.args.get('token', '')
    if not hmac.compare_digest(given.encode(), expected.encode()):
        abort(404)                                   # don't reveal that the page exists
    resp = jsonify(books=stats.report(app.config['STATS_DB'], books()))
    resp.headers['X-Robots-Tag'] = 'noindex'
    return no_store(resp)


# ── Health & errors ──────────────────────────────────────────────────────────

@app.route('/healthz')
def healthz():
    live, archive = showcase()
    return jsonify(status='ok', projects=len(live) + len(archive), live=len(live),
                   books=len(books()), poems=sum(len(b) for b in books()))


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, title='Lost.',
                           message='This page doesn’t exist — or maybe it used to and is gone now. Both feel the same.'), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', code=500, title='Something broke.',
                           message='The page hit an unexpected error. Try again in a moment.'), 500


if __name__ == '__main__':
    app.run(debug=True)
