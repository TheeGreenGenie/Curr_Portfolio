"""Server-side reading order for the poetry books (Checkpoint 5, D-007/D-008).

How it works
------------
* Progress lives in Flask's signed session cookie (permanent, 30 days):
  ``session['poetry'][book_id] = {'done': n, 'k': {...}}`` where ``done`` is how
  many poems of that book are completed, in order.
* Poem ``n + 1`` is the *current* poem; poems ``<= n`` are completed and readable;
  everything after the current poem is locked (HTTP 403, content withheld).
* Viewing the current poem issues a key. The key itself is **never stored**: the
  session holds only a random 128-bit nonce, the poem it belongs to, the issue
  time and an attempt counter. The 5-character key is derived on the server as
  HMAC-SHA256(secret_key, book|poem|nonce), mapped onto the approved alphabet
  with rejection sampling (no modulo bias). Because the nonce comes from
  ``secrets``, every key is cryptographically random, yet refreshes and duplicate
  tabs show the *same* key until it is used or expires.
* Submitting the key compares in constant time (``hmac.compare_digest``). On
  success ``done`` advances by exactly one and the nonce is discarded, so the key
  can never be reused or accepted for another poem/session.
"""
import hashlib
import hmac
import secrets
import time

ALPHABET = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_.~'
KEY_LENGTH = 5
KEY_TTL_SECONDS = 60 * 60          # a key stays valid for one hour after it is issued
MAX_ATTEMPTS = 8                   # wrong guesses before the key is rotated
MAX_INPUT_LENGTH = 64              # anything longer is rejected before processing

# Spoken names so screen readers announce symbols and letter case unambiguously.
_SYMBOL_NAMES = {'-': 'dash', '_': 'underscore', '.': 'dot', '~': 'tilde'}

# check_key() results
UNLOCKED = 'unlocked'        # correct key; next poem unlocked
ALREADY = 'already'          # poem was already completed (e.g. duplicate tab); nothing changes
LOCKED = 'locked'            # poem not reachable yet
MALFORMED = 'malformed'      # wrong length / characters outside the alphabet
EXPIRED = 'expired'          # key timed out; a fresh one has been issued
WRONG = 'wrong'              # well-formed but incorrect
ROTATED = 'rotated'          # too many wrong attempts; a fresh key has been issued
NO_KEY = 'no-key'            # no key issued for this poem (view the poem first)

assert len(set(ALPHABET)) == 66


def spoken(key):
    """Human/screen-reader friendly spelling, e.g. 'uppercase A, digit 4, tilde'."""
    out = []
    for ch in key:
        if ch.isdigit():
            out.append(f'digit {ch}')
        elif ch.isalpha():
            out.append(f'{"uppercase" if ch.isupper() else "lowercase"} {ch}')
        else:
            out.append(_SYMBOL_NAMES[ch])
    return ', '.join(out)


def derive_key(secret, book_id, poem_id, nonce):
    if isinstance(secret, str):
        secret = secret.encode()
    out, counter = [], 0
    limit = 256 - (256 % len(ALPHABET))      # 198: largest multiple of 66 <= 256
    while len(out) < KEY_LENGTH:
        msg = f'{book_id}|{poem_id}|{nonce}|{counter}'.encode()
        for byte in hmac.new(secret, msg, hashlib.sha256).digest():
            if byte < limit:
                out.append(ALPHABET[byte % len(ALPHABET)])
                if len(out) == KEY_LENGTH:
                    break
        counter += 1
    return ''.join(out)


def normalize(raw):
    """Strip all whitespace (paste-friendly). Returns None if malformed."""
    if not isinstance(raw, str) or len(raw) > MAX_INPUT_LENGTH:
        return None
    key = ''.join(raw.split())
    if len(key) != KEY_LENGTH or any(ch not in ALPHABET for ch in key):
        return None
    return key


class Progress:
    """Reading progress for one visitor, stored in the (signed) Flask session."""

    def __init__(self, session, secret, clock=None):
        self.session = session
        self.secret = secret
        self.clock = clock or (lambda: time.time())    # resolved at call time (testable)

    # ── state ────────────────────────────────────────────────────────────
    def _all(self):
        return self.session.get('poetry') or {}

    def _book(self, book):
        return self._all().get(book.id) or {}

    def _save(self, book, state):
        data = dict(self._all())
        if state:
            data[book.id] = state
        else:
            data.pop(book.id, None)
        self.session['poetry'] = data
        self.session.permanent = True
        self.session.modified = True

    def completed(self, book):
        done = self._book(book).get('done', 0)
        return max(0, min(int(done), len(book)))

    def is_complete(self, book):
        return self.completed(book) >= len(book)

    def current(self, book):
        """The poem the reader must finish next, or None when the book is complete."""
        return book.at(self.completed(book) + 1)

    def state(self, book, poem):
        done = self.completed(book)
        order = poem['poem_order']
        if order <= done:
            return 'completed'
        if order == done + 1:
            return 'current'
        return 'locked'

    # ── keys ─────────────────────────────────────────────────────────────
    def issue_key(self, book, poem):
        """Return (key, renewed) for the current poem. ``renewed`` is True when a
        previous key for this poem had expired and was replaced."""
        state = dict(self._book(book))
        k = state.get('k')
        now = self.clock()
        renewed = False
        if k and k.get('p') == poem['id']:
            if now - k.get('t', 0) <= KEY_TTL_SECONDS:
                return derive_key(self.secret, book.id, poem['id'], k['n']), False
            renewed = True
        state['k'] = {'p': poem['id'], 'n': secrets.token_hex(16), 't': now, 'a': 0}
        state.setdefault('done', self.completed(book))
        self._save(book, state)
        return derive_key(self.secret, book.id, poem['id'], state['k']['n']), renewed

    def check_key(self, book, poem, raw):
        st = self.state(book, poem)
        if st == 'completed':
            return ALREADY
        if st == 'locked':
            return LOCKED
        key = normalize(raw)
        if key is None:
            return MALFORMED
        state = dict(self._book(book))
        k = state.get('k')
        if not k or k.get('p') != poem['id']:
            return NO_KEY
        if self.clock() - k.get('t', 0) > KEY_TTL_SECONDS:
            state.pop('k', None)
            self._save(book, state)
            self.issue_key(book, poem)
            return EXPIRED
        expected = derive_key(self.secret, book.id, poem['id'], k['n'])
        if hmac.compare_digest(expected.encode(), key.encode()):
            state['done'] = poem['poem_order']
            state.pop('k', None)              # the key is spent
            self._save(book, state)
            return UNLOCKED
        k = dict(k, a=k.get('a', 0) + 1)
        state['k'] = k
        self._save(book, state)
        if k['a'] >= MAX_ATTEMPTS:
            state.pop('k', None)
            self._save(book, state)
            self.issue_key(book, poem)
            return ROTATED
        return WRONG

    def restart(self, book):
        self._save(book, None)

    # ── books (D-032): books open in order, like the poems inside them ──
    def book_unlocked(self, book, books):
        """Book 1 is always open; every later book opens once the book before it is finished."""
        prev = next((b for b in books if b.order == book.order - 1), None)
        return prev is None or self.is_complete(prev)

    def blocking_book(self, book, books):
        """The unfinished earlier book a reader must complete first (None if unlocked)."""
        if self.book_unlocked(book, books):
            return None
        return next(b for b in books if b.order == book.order - 1)
