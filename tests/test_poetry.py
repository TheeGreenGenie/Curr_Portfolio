"""Checkpoint 5: enforced reading order with server-validated keys."""
import re
from collections import Counter

import pytest

import poetry

KEY_RE = re.compile(r'id="key-value"[^>]*>([^<]+)<')
BOOK = 'shitty-poetry-1'


def reader(book, poem):
    return f'/poetry/{book}/{poem}'


def get_key(client, book, poem):
    r = client.get(reader(book, poem))
    assert r.status_code == 200, r.status_code
    m = KEY_RE.search(r.get_data(as_text=True))
    assert m, 'key not rendered'
    return m.group(1)


def unlock(client, book, poem, key):
    return client.post(reader(book, poem) + '/unlock', data={'key': key})


@pytest.fixture
def book(books):
    return next(b for b in books if b.id == BOOK)


# ── Order enforcement ───────────────────────────────────────────────────────

def test_first_poem_open_and_rest_locked(client, book):
    assert client.get(reader(BOOK, book.at(1)['id'])).status_code == 200
    for n in range(2, len(book) + 1):
        r = client.get(reader(BOOK, book.at(n)['id']))
        assert r.status_code == 403
        assert book.at(n)['content'].split('\n')[0] not in r.get_data(as_text=True)   # content withheld


def test_direct_link_bypass_attempts_fail(client, book):
    last = book.at(len(book))
    assert client.get(reader(BOOK, last['id'])).status_code == 403
    assert unlock(client, BOOK, last['id'], 'aaaaa').status_code == 403
    assert client.get(f'/poetry/{BOOK}/complete').status_code == 403
    assert client.get(reader('selfishness-book-1', 'pe')).status_code == 403


def test_poem_from_other_book_404s(client):
    assert client.get(reader(BOOK, 'pe')).status_code == 404


def test_correct_key_unlocks_exactly_the_next_poem(client, book):
    p1, p2, p3 = book.at(1), book.at(2), book.at(3)
    key = get_key(client, BOOK, p1['id'])
    r = unlock(client, BOOK, p1['id'], key)
    assert r.status_code == 303
    assert r.headers['Location'].endswith(reader(BOOK, p2['id']))
    assert key not in r.headers['Location']                       # never echoed in a URL
    assert client.get(reader(BOOK, p2['id'])).status_code == 200
    assert client.get(reader(BOOK, p3['id'])).status_code == 403


def test_full_book_in_order_then_complete_and_restart(client, book):
    for n in range(1, len(book) + 1):
        poem = book.at(n)
        r = unlock(client, BOOK, poem['id'], get_key(client, BOOK, poem['id']))
        assert r.status_code == 303
    assert r.headers['Location'].endswith(f'/poetry/{BOOK}/complete')
    page = client.get(f'/poetry/{BOOK}/complete')
    assert page.status_code == 200 and 'You finished' in page.get_data(as_text=True)
    # Completed poems stay readable without a key form
    html = client.get(reader(BOOK, book.at(1)['id'])).get_data(as_text=True)
    assert 'key-input' not in html and "You've completed this poem" in html
    # Deliberate restart re-locks
    assert client.post(f'/poetry/{BOOK}/restart').status_code == 303
    assert client.get(reader(BOOK, book.at(2)['id'])).status_code == 403


def test_books_open_in_order(client, book):
    """D-032: book 2 stays locked (403, content withheld) until book 1 is finished."""
    other = 'selfishness-book-1'
    for url in (f'/poetry/{other}', reader(other, 'v'), f'/poetry/{other}/complete'):
        r = client.get(url)
        assert r.status_code == 403 and 'Books open in order' in r.get_data(as_text=True)
    assert client.post(reader(other, 'v') + '/unlock', data={'key': 'aaaaa'}).status_code == 403
    shelf = client.get('/poetry').get_data(as_text=True)
    assert shelf.count('class="shelf-item is-locked"') == 1 and 'Locked — finish' in shelf
    for n in range(1, len(book) + 1):
        poem = book.at(n)
        unlock(client, BOOK, poem['id'], get_key(client, BOOK, poem['id']))
    done = client.get(f'/poetry/{BOOK}/complete').get_data(as_text=True)
    assert 'Now unlocked: Selfishness Book #1' in done
    assert client.get(f'/poetry/{other}').status_code == 200
    assert client.get(reader(other, 'v')).status_code == 200
    assert client.get(reader(other, 'l')).status_code == 403          # poems inside still in order
    assert 'is-locked' not in client.get('/poetry').get_data(as_text=True)
    # Restarting book 1 locks book 2 again
    client.post(f'/poetry/{BOOK}/restart')
    assert client.get(f'/poetry/{other}').status_code == 403


# ── Keys ─────────────────────────────────────────────────────────────────────

def test_wrong_and_malformed_keys(client, book):
    pid = book.at(1)['id']
    key = get_key(client, BOOK, pid)
    wrong = ('b' if key[0] != 'b' else 'c') + key[1:]
    for bad, msg in [(wrong, 'doesn’t match'), ('abc', 'exactly 5'), ('abc d!', 'exactly 5'),
                     ('ab<>"', 'exactly 5'), ('x' * 500, 'exactly 5'), ('', 'exactly 5'), ('åbcde', 'exactly 5')]:
        r = unlock(client, BOOK, pid, bad)
        assert r.status_code == 303 and r.headers['Location'].endswith('#key-input')
        page = client.get(reader(BOOK, pid)).get_data(as_text=True)
        assert msg in page and 'aria-invalid="true"' in page
        assert '&lt;&gt;' not in page                            # submitted input never echoed
    assert client.get(reader(BOOK, book.at(2)['id'])).status_code == 403


def test_paste_with_whitespace_is_accepted(client, book):
    pid = book.at(1)['id']
    key = get_key(client, BOOK, pid)
    spaced = '  ' + ' '.join(key) + '\n'
    assert unlock(client, BOOK, pid, spaced).headers['Location'].endswith(reader(BOOK, book.at(2)['id']))


def test_special_characters_round_trip(client, book, monkeypatch):
    """Force a key full of the approved symbols and check form submission end to end."""
    monkeypatch.setattr(poetry, 'derive_key', lambda *a, **k: '-_.~Z')
    pid = book.at(1)['id']
    key = get_key(client, BOOK, pid)
    assert key == '-_.~Z'
    r = unlock(client, BOOK, pid, key)
    assert r.headers['Location'].endswith(reader(BOOK, book.at(2)['id']))


def test_refresh_and_duplicate_tabs_share_one_key(client, book):
    pid = book.at(1)['id']
    assert get_key(client, BOOK, pid) == get_key(client, BOOK, pid)
    key = get_key(client, BOOK, pid)
    assert unlock(client, BOOK, pid, key).status_code == 303
    # The second tab submits the same (now spent) key: harmless, nothing extra unlocks
    r = unlock(client, BOOK, pid, key)
    assert r.status_code == 303 and r.headers['Location'].endswith(reader(BOOK, book.at(2)['id']))
    assert client.get(reader(BOOK, book.at(3)['id'])).status_code == 403


def test_reused_key_not_accepted_for_next_poem(client, book):
    p1, p2 = book.at(1), book.at(2)
    k1 = get_key(client, BOOK, p1['id'])
    unlock(client, BOOK, p1['id'], k1)
    k2 = get_key(client, BOOK, p2['id'])
    assert k1 != k2
    unlock(client, BOOK, p2['id'], k1)
    assert client.get(reader(BOOK, book.at(3)['id'])).status_code == 403


def test_key_not_valid_in_another_session(app, book):
    a, b = app.test_client(), app.test_client()
    key = get_key(a, BOOK, book.at(1)['id'])
    get_key(b, BOOK, book.at(1)['id'])
    unlock(b, BOOK, book.at(1)['id'], key)            # session A's key in session B
    # Keys are random per session, so B is still locked unless the 1-in-66^5 collision happens.
    assert b.get(reader(BOOK, book.at(2)['id'])).status_code == 403


def test_expired_key_is_replaced(client, book, monkeypatch):
    pid = book.at(1)['id']
    now = [1_000_000.0]
    monkeypatch.setattr(poetry.time, 'time', lambda: now[0])
    old = get_key(client, BOOK, pid)
    now[0] += poetry.KEY_TTL_SECONDS + 1
    r = unlock(client, BOOK, pid, old)
    assert 'expired' in client.get(reader(BOOK, pid)).get_data(as_text=True)
    new = get_key(client, BOOK, pid)
    assert new != old
    assert unlock(client, BOOK, pid, new).headers['Location'].endswith(reader(BOOK, book.at(2)['id']))


def test_expired_key_on_view_gets_fresh_key_and_notice(client, book, monkeypatch):
    pid = book.at(1)['id']
    now = [5_000_000.0]
    monkeypatch.setattr(poetry.time, 'time', lambda: now[0])
    old = get_key(client, BOOK, pid)
    now[0] += poetry.KEY_TTL_SECONDS + 5
    r = client.get(reader(BOOK, pid))
    html = r.get_data(as_text=True)
    assert 'expired' in html and KEY_RE.search(html).group(1) != old


def test_too_many_wrong_attempts_rotate_the_key(client, book):
    pid = book.at(1)['id']
    key = get_key(client, BOOK, pid)
    wrong = ('b' if key[0] != 'b' else 'c') + key[1:]
    for _ in range(poetry.MAX_ATTEMPTS):
        unlock(client, BOOK, pid, wrong)
    html = client.get(reader(BOOK, pid)).get_data(as_text=True)
    assert 'replaced' in html
    assert KEY_RE.search(html).group(1) != key
    unlock(client, BOOK, pid, key)                       # the old key no longer works
    assert client.get(reader(BOOK, book.at(2)['id'])).status_code == 403


def test_unlock_without_viewing_first(client, book):
    r = unlock(client, BOOK, book.at(1)['id'], 'abcde')
    assert r.status_code == 303
    assert 'Read the poem first' in client.get(reader(BOOK, book.at(1)['id'])).get_data(as_text=True)


def test_reader_pages_are_never_cached(client, book):
    r = client.get(reader(BOOK, book.at(1)['id']))
    assert 'no-store' in r.headers['Cache-Control']


def test_key_lives_only_at_end_of_poem(client, book):
    html = client.get(reader(BOOK, book.at(1)['id'])).get_data(as_text=True)
    key = KEY_RE.search(html).group(1)
    assert html.index('class="poem-text"') < html.index('id="poem-key"') < html.index(key)
    assert html.count(key) == 1                              # not in titles/meta/data attributes


def test_session_cookie_never_contains_the_key(client, book):
    get_key(client, BOOK, book.at(1)['id'])
    cookie = client.get_cookie('session')
    import base64, zlib, json
    payload = cookie.value.split('.')[0] if not cookie.value.startswith('.') else cookie.value[1:].split('.')[0]
    raw = base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4))
    if cookie.value.startswith('.'):
        raw = zlib.decompress(raw)
    data = json.loads(raw)
    key = get_key(client, BOOK, book.at(1)['id'])
    assert key not in json.dumps(data)
    assert set(data['poetry'][BOOK]['k']) == {'p', 'n', 't', 'a'}


def test_session_is_permanent_for_30_days(client, book):
    r = client.get(reader(BOOK, book.at(1)['id']))
    assert 'Expires=' in r.headers.get('Set-Cookie', '')
    assert 'HttpOnly' in r.headers['Set-Cookie'] and 'SameSite=Lax' in r.headers['Set-Cookie']


# ── Key generator ────────────────────────────────────────────────────────────

def test_alphabet_is_the_approved_one():
    assert poetry.ALPHABET == '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_.~'
    assert poetry.KEY_LENGTH == 5


def test_derived_keys_use_only_the_alphabet_and_are_unbiased():
    counts = Counter()
    for i in range(4000):
        k = poetry.derive_key(b'secret', 'b', 'p', f'nonce{i}')
        assert len(k) == 5 and all(c in poetry.ALPHABET for c in k)
        counts.update(k)
    assert len(counts) == 66                              # every symbol, specials included, appears
    expected = 4000 * 5 / 66
    assert max(counts.values()) < expected * 1.35 and min(counts.values()) > expected * 0.65


def test_keys_are_not_sequential():
    keys = [poetry.derive_key(b's', 'b', 'p', str(i)) for i in range(50)]
    assert len(set(keys)) == 50


def test_spoken_spelling():
    assert poetry.spoken('aZ4-~') == 'lowercase a, uppercase Z, digit 4, dash, tilde'


def test_normalize():
    assert poetry.normalize(' a b\tc\nd e ') == 'abcde'
    assert poetry.normalize('abcd') is None
    assert poetry.normalize('abcd!') is None
    assert poetry.normalize(None) is None
