"""Anonymous key-use counts (stats.py) and the owner-only /stats/keys page."""
import sqlite3

import pytest

import stats
from test_poetry import BOOK, get_key, unlock


@pytest.fixture
def db(app, tmp_path, monkeypatch):
    path = str(tmp_path / 'stats.sqlite3')
    monkeypatch.setitem(app.config, 'STATS_DB', path)
    monkeypatch.setitem(app.config, 'STATS_TOKEN', 'owner-secret')
    return path


@pytest.fixture
def book(books):
    return next(b for b in books if b.id == BOOK)


def counts(db):
    return {p: u for (b, p), (u, _) in stats.key_uses(db).items()}


def test_correct_key_counts_once_per_use(app, db, book):
    p1, p2 = book.at(1)['id'], book.at(2)['id']
    for _ in range(3):                                   # three different readers
        c = app.test_client()
        unlock(c, BOOK, p1, get_key(c, BOOK, p1))
    assert counts(db) == {p1: 3}
    c = app.test_client()
    unlock(c, BOOK, p1, get_key(c, BOOK, p1))
    unlock(c, BOOK, p2, get_key(c, BOOK, p2))
    assert counts(db) == {p1: 4, p2: 1}


def test_wrong_reused_and_duplicate_keys_do_not_count(client, db, book):
    pid = book.at(1)['id']
    key = get_key(client, BOOK, pid)
    unlock(client, BOOK, pid, 'aaaaa' if key != 'aaaaa' else 'bbbbb')   # wrong
    unlock(client, BOOK, pid, 'x')                                     # malformed
    assert counts(db) == {}
    unlock(client, BOOK, pid, key)                                     # correct
    unlock(client, BOOK, pid, key)                                     # duplicate tab: already done
    assert counts(db) == {pid: 1}


def test_full_read_through_counts_as_finished(client, db, book):
    for poem in book.poems:
        unlock(client, BOOK, poem['id'], get_key(client, BOOK, poem['id']))
    report = client.get('/stats/keys?token=owner-secret').get_json()['books']
    first = next(b for b in report if b['book_id'] == BOOK)
    assert first['times_finished'] == 1 and first['total_key_uses'] == len(book)
    assert all(p['key_uses'] == 1 and p['last_used'] for p in first['poems'])
    other = next(b for b in report if b['book_id'] != BOOK)
    assert other['times_finished'] == 0 and all(p['key_uses'] == 0 for p in other['poems'])


def test_nothing_personal_is_stored(client, db, book):
    pid = book.at(1)['id']
    key = get_key(client, BOOK, pid)
    unlock(client, BOOK, pid, key)
    with sqlite3.connect(db) as conn:
        cols = [r[1] for r in conn.execute('PRAGMA table_info(key_uses)')]
        dump = '\n'.join(conn.iterdump())
    assert cols == ['book_id', 'poem_id', 'uses', 'last_used']
    assert key not in dump and '127.0.0.1' not in dump


def test_stats_page_needs_the_token(client, db, monkeypatch, app):
    assert client.get('/stats/keys').status_code == 404
    assert client.get('/stats/keys?token=wrong').status_code == 404
    r = client.get('/stats/keys', headers={'Authorization': 'Bearer owner-secret'})
    assert r.status_code == 200 and 'no-store' in r.headers['Cache-Control']
    monkeypatch.setitem(app.config, 'STATS_TOKEN', '')       # unset -> page doesn't exist
    assert client.get('/stats/keys?token=').status_code == 404


def test_storage_failure_never_blocks_reading(client, app, monkeypatch, book, tmp_path):
    monkeypatch.setitem(app.config, 'STATS_DB', str(tmp_path / 'missing-dir' / 'x.sqlite3'))
    pid = book.at(1)['id']
    r = unlock(client, BOOK, pid, get_key(client, BOOK, pid))
    assert r.status_code == 303 and r.headers['Location'].endswith(book.at(2)['id'])
