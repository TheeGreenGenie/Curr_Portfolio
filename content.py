"""Content loading and validation for the Swipas portfolio.

All site content lives in ``data/projects.json`` and ``data/poems.json``. This
module loads both files, validates them against the v2 schema (documented in
README.md, "Content schema"), and returns ready-to-render objects. Any problem
raises :class:`ContentError` listing every issue found, so a bad edit fails
loudly at startup / in tests instead of rendering a half-broken page.
"""
import json
import os
import re
from collections import OrderedDict

# ── Swipas colorways ─────────────────────────────────────────────────────────
# Sampled from the supplied logo references (static/swipas/source/*.jpg).
# `bg` is the stage colour, `deep` a darker companion used for depth/gradients.
COLORWAYS = OrderedDict([
    ('black',  {'label': 'Black',  'bg': '#000000', 'deep': '#000000'}),
    ('red',    {'label': 'Red',    'bg': '#FE0000', 'deep': '#B00000'}),
    ('blue',   {'label': 'Blue',   'bg': '#0400B5', 'deep': '#02006E'}),
    ('gold',   {'label': 'Gold',   'bg': '#B59D00', 'deep': '#7A6A00'}),
    ('green',  {'label': 'Green',  'bg': '#009418', 'deep': '#005C0F'}),
    ('pink',   {'label': 'Pink',   'bg': '#D00094', 'deep': '#8A0062'}),
    ('purple', {'label': 'Purple', 'bg': '#8B00B5', 'deep': '#560070'}),
    ('silver', {'label': 'Silver', 'bg': '#9594A6', 'deep': '#5E5D6E'}),
    ('aqua',   {'label': 'Aqua',   'bg': '#00FBFE', 'deep': '#00A3A5'}),
])
LOGO_INK = '#D00300'      # signature + lettering ink (sampled)
LOGO_GLOBE = '#FFFFFF'    # globe linework
# Landing finale ink changes, sampled from the owner's reference sheet (swipas_imgs/unnamed.jpg).
# Each step's shift is measured from the sheet's own red (`reference`) to that ink, then applied
# to LOGO_INK and to the ORIGINAL colorways — never chained from the previous step. After the
# last ink the sequence returns to the original red.
INK_SHEET = {
    'reference': '#9D0E0A',
    'sequence': ['#0F8841', '#0A2486', '#A90D6B', '#5C0C9D', '#5C9D15'],   # green, navy, magenta, indigo, olive
}

PROJECT_STATUSES = ('live', 'in-development', 'archived')
PREVIEW_MODES = ('iframe', 'screenshots')
PROJECT_TYPES = ('personal', 'school', 'hackathon')
RESERVED_PROJECT_IDS = {'more'}          # /projects/more is the archive route
RESERVED_POEM_IDS = {'complete', 'restart'}   # /poetry/<book>/complete, /poetry/<book>/restart
SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
DATE_RE = re.compile(r'^\d{4}-\d{2}$')


class ContentError(ValueError):
    """Raised when content files break the schema. ``errors`` lists every problem."""

    def __init__(self, source, errors):
        self.source = source
        self.errors = errors
        super().__init__(f'{source}: {len(errors)} content error(s):\n  - ' + '\n  - '.join(errors))


def _read(data_dir, name):
    path = os.path.join(data_dir, name)
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ContentError(name, [f'invalid JSON: {e}'])


# ── Projects ─────────────────────────────────────────────────────────────────

def validate_projects(projects):
    errors = []
    if not isinstance(projects, list):
        raise ContentError('projects.json', ['top level must be a list'])
    seen = set()
    for i, p in enumerate(projects):
        where = f'project #{i + 1} ({p.get("id", "?") if isinstance(p, dict) else "?"})'
        if not isinstance(p, dict):
            errors.append(f'{where}: must be an object')
            continue
        pid = p.get('id')
        if not isinstance(pid, str) or not SLUG_RE.match(pid):
            errors.append(f'{where}: id must be a lowercase slug')
        elif pid in seen:
            errors.append(f'{where}: duplicate id')
        elif pid in RESERVED_PROJECT_IDS:
            errors.append(f'{where}: id "{pid}" is reserved by a route')
        seen.add(pid)
        for field in ('title', 'description'):
            if not isinstance(p.get(field), str) or not p[field].strip():
                errors.append(f'{where}: {field} is required')
        status = p.get('status')
        if status not in PROJECT_STATUSES:
            errors.append(f'{where}: status must be one of {PROJECT_STATUSES}')
        if not isinstance(p.get('is_highlighted'), bool):
            errors.append(f'{where}: is_highlighted must be true/false')
        if p.get('preview_mode') not in PREVIEW_MODES:
            errors.append(f'{where}: preview_mode must be one of {PREVIEW_MODES}')
        if p.get('project_type') not in PROJECT_TYPES:
            errors.append(f'{where}: project_type must be one of {PROJECT_TYPES}')
        if p.get('date') and not DATE_RE.match(str(p['date'])):
            errors.append(f'{where}: date must be YYYY-MM')
        live = p.get('live')
        if status == 'live':
            if not isinstance(live, dict):
                errors.append(f'{where}: live projects need a "live" object')
            else:
                url = live.get('url') or ''
                if not url.startswith('https://'):
                    errors.append(f'{where}: live.url must be an https:// URL')
                if live.get('approved') is not True:
                    errors.append(f'{where}: live.approved must be true for status "live"')
                if 'cold_start' in live and not isinstance(live['cold_start'], bool):
                    errors.append(f'{where}: live.cold_start must be true/false')
                if not DATE_RE.match(str(live.get('approved_on', ''))[:7]):
                    errors.append(f'{where}: live.approved_on must be a date (YYYY-MM-DD)')
        else:
            if p.get('is_highlighted'):
                errors.append(f'{where}: only status "live" projects can be highlighted')
            if live not in (None, {}):
                errors.append(f'{where}: only status "live" projects may carry live-link metadata')
            if p.get('preview_mode') == 'iframe':
                errors.append(f'{where}: preview_mode "iframe" requires status "live"')
        gh = p.get('github_url') or ''
        if gh and not gh.startswith('https://'):
            errors.append(f'{where}: github_url must be https://')
        for c in p.get('collaborators') or []:
            if not isinstance(c, dict) or not c.get('name'):
                errors.append(f'{where}: collaborators need a name')
    if errors:
        raise ContentError('projects.json', errors)
    return projects


def load_projects(data_dir):
    return validate_projects(_read(data_dir, 'projects.json'))


# ── Poems & books ────────────────────────────────────────────────────────────

class Book:
    def __init__(self, book_id, title, order, color):
        self.id = book_id
        self.title = title
        self.order = order
        self.color = color
        self.color_label = COLORWAYS[color]['label']
        self.poems = []

    def __len__(self):
        return len(self.poems)

    def poem(self, poem_id):
        return next((p for p in self.poems if p['id'] == poem_id), None)

    def at(self, order):
        """Poem with 1-based ``poem_order`` == order, or None."""
        return self.poems[order - 1] if 1 <= order <= len(self.poems) else None


BOOK_FIELDS = ('book_id', 'book_title', 'book_order', 'logo_color')


def validate_poems(poems):
    errors = []
    if not isinstance(poems, list):
        raise ContentError('poems.json', ['top level must be a list'])
    seen = set()
    books = {}
    for i, p in enumerate(poems):
        where = f'poem #{i + 1} ({p.get("id", "?") if isinstance(p, dict) else "?"})'
        if not isinstance(p, dict):
            errors.append(f'{where}: must be an object')
            continue
        pid = p.get('id')
        if not isinstance(pid, str) or not SLUG_RE.match(pid):
            errors.append(f'{where}: id must be a lowercase slug')
        elif pid in seen:
            errors.append(f'{where}: duplicate id')
        elif pid in RESERVED_POEM_IDS:
            errors.append(f'{where}: id "{pid}" is reserved by a route')
        seen.add(pid)
        if not isinstance(p.get('title'), str) or not p['title'].strip():
            errors.append(f'{where}: title is required')
        if not isinstance(p.get('content'), str) or not p['content'].strip():
            errors.append(f'{where}: content is required')
        bid = p.get('book_id')
        if not isinstance(bid, str) or not SLUG_RE.match(bid):
            errors.append(f'{where}: book_id must be a lowercase slug')
            continue
        if p.get('logo_color') not in COLORWAYS:
            errors.append(f'{where}: logo_color must be one of {list(COLORWAYS)}')
        for f in ('book_order', 'poem_order'):
            if not isinstance(p.get(f), int) or isinstance(p.get(f), bool) or p[f] < 1:
                errors.append(f'{where}: {f} must be a positive integer')
        if not isinstance(p.get('book_title'), str) or not p['book_title'].strip():
            errors.append(f'{where}: book_title is required')
        ref = books.setdefault(bid, {'meta': {k: p.get(k) for k in BOOK_FIELDS}, 'orders': []})
        for k in BOOK_FIELDS:
            if p.get(k) != ref['meta'][k]:
                errors.append(f'{where}: {k} {p.get(k)!r} conflicts with {ref["meta"][k]!r} used elsewhere in book {bid}')
        if isinstance(p.get('poem_order'), int):
            ref['orders'].append(p['poem_order'])
    book_orders = [b['meta']['book_order'] for b in books.values()]
    if sorted(book_orders) != list(range(1, len(books) + 1)):
        errors.append(f'book_order values must be 1..{len(books)} with no gaps or repeats (got {sorted(book_orders)})')
    for bid, b in books.items():
        if sorted(b['orders']) != list(range(1, len(b['orders']) + 1)):
            errors.append(f'book {bid}: poem_order must be contiguous 1..{len(b["orders"])} (got {sorted(b["orders"])})')
    if seen & set(books):
        errors.append(f'poem ids may not equal book ids: {sorted(seen & set(books))}')
    if errors:
        raise ContentError('poems.json', errors)
    return poems


def build_books(poems):
    """Ordered list of Book objects; poems sorted by explicit poem_order."""
    books = {}
    for p in poems:
        b = books.get(p['book_id'])
        if b is None:
            b = books[p['book_id']] = Book(p['book_id'], p['book_title'], p['book_order'], p['logo_color'])
        b.poems.append(p)
    for b in books.values():
        b.poems.sort(key=lambda p: p['poem_order'])
    return sorted(books.values(), key=lambda b: b.order)


def load_books(data_dir):
    return build_books(validate_poems(_read(data_dir, 'poems.json')))
