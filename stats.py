"""Anonymous key-use counter for the poetry books.

Every time a reader enters a correct key, the count for that poem goes up by one.
Nothing about the reader is stored (no IP, cookie, session or key) — only
``book_id, poem_id, uses, last_used``. A book's last poem counts how many times
someone has finished that book.

Storage is a single SQLite file (Python standard library). SQLite's own locking
keeps counts exact when several gunicorn workers write at once. The file lives
at ``STATS_DB`` (default ``instance/stats.sqlite3``).

Counting must never break reading: any storage error is logged and ignored.
"""
import logging
import sqlite3
import time

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS key_uses (
    book_id   TEXT    NOT NULL,
    poem_id   TEXT    NOT NULL,
    uses      INTEGER NOT NULL DEFAULT 0,
    last_used REAL,
    PRIMARY KEY (book_id, poem_id)
)
"""


def _connect(path):
    conn = sqlite3.connect(path, timeout=5)
    conn.execute(_SCHEMA)
    return conn


def record_key_use(path, book_id, poem_id, now=None):
    """Add one use for this poem. Returns True when it was recorded."""
    try:
        with _connect(path) as conn:          # commits on success
            conn.execute(
                'INSERT INTO key_uses (book_id, poem_id, uses, last_used) VALUES (?, ?, 1, ?) '
                'ON CONFLICT (book_id, poem_id) DO UPDATE SET uses = uses + 1, last_used = excluded.last_used',
                (book_id, poem_id, now if now is not None else time.time()))
        return True
    except sqlite3.Error:
        log.exception('could not record key use for %s/%s', book_id, poem_id)
        return False


def key_uses(path):
    """{(book_id, poem_id): (uses, last_used)} for every poem with at least one use."""
    try:
        with _connect(path) as conn:
            rows = conn.execute('SELECT book_id, poem_id, uses, last_used FROM key_uses').fetchall()
    except sqlite3.Error:
        log.exception('could not read key-use counts')
        return {}
    return {(b, p): (u, t) for b, p, u, t in rows}


def report(path, books):
    """Counts for every poem in reading order (0 for poems never unlocked)."""
    counts = key_uses(path)
    out = []
    for book in sorted(books, key=lambda b: b.order):
        poems = []
        for p in book.poems:
            uses, last = counts.get((book.id, p['id']), (0, None))
            poems.append({'poem_order': p['poem_order'], 'id': p['id'], 'title': p['title'],
                          'key_uses': uses,
                          'last_used': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(last)) if last else None})
        out.append({'book_id': book.id, 'title': book.title,
                    'times_finished': poems[-1]['key_uses'] if poems else 0,
                    'total_key_uses': sum(p['key_uses'] for p in poems),
                    'poems': poems})
    return out
