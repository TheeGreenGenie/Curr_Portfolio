"""Checkpoint 1: content schema validation."""
import copy
import json

import pytest

import content
from content import ContentError


# ── Real data ────────────────────────────────────────────────────────────────

def test_real_projects_validate(raw_projects):
    assert len(content.validate_projects(raw_projects)) == 28


def test_real_poems_validate_and_build_two_ordered_books(raw_poems):
    books = content.build_books(content.validate_poems(raw_poems))
    assert [b.title for b in books] == ['Shitty Poetry #1', 'Selfishness Book #1']
    assert [b.color for b in books] == ['purple', 'black']          # D-009
    assert [len(b) for b in books] == [10, 9]
    for b in books:
        assert [p['poem_order'] for p in b.poems] == list(range(1, len(b) + 1))


def test_every_poem_belongs_to_a_book(raw_poems):
    assert len(raw_poems) == 19
    assert all(p['book_id'] for p in raw_poems)


def test_duplicate_p_was_renamed(raw_poems):
    ids = [p['id'] for p in raw_poems]
    assert len(ids) == len(set(ids))
    assert {'p', 'pe'} <= set(ids)


def test_live_projects_are_the_owner_approved_sites(raw_projects):
    live = sorted(p['id'] for p in raw_projects if p['status'] == 'live')
    assert live == sorted(['ggafrikaneleganz', 'divine-rock-of-refuge', 'ticket-leader', 'covidash', 'etch-a-sketch', 'js-calculator', 'rock-paper-scissors'])
    assert sum(p['status'] != 'live' for p in raw_projects) == 21


def test_cold_start_flag(raw_projects):
    cov = next(p for p in raw_projects if p['id'] == 'covidash')
    assert cov['live']['cold_start'] is True
    with pytest.raises(ContentError, match='cold_start'):
        content.validate_projects([_project(status='live', is_highlighted=True, live=dict(LIVE, cold_start='yes'))])


# ── Projects: invalid content fails clearly ─────────────────────────────────

def _project(**kw):
    p = {'id': 'demo', 'title': 'Demo', 'description': 'd', 'status': 'archived', 'is_highlighted': False,
         'preview_mode': 'screenshots', 'live': None, 'project_type': 'personal', 'date': '2024-01',
         'github_url': '', 'collaborators': []}
    p.update(kw)
    return p


LIVE = {'url': 'https://example.com', 'approved': True, 'approved_on': '2026-11-26'}


@pytest.mark.parametrize('bad, message', [
    (_project(id='Bad Id'), 'lowercase slug'),
    (_project(id='more'), 'reserved'),
    (_project(status='gone'), 'status must be'),
    (_project(is_highlighted=True), 'only status "live" projects can be highlighted'),
    (_project(preview_mode='iframe'), 'requires status "live"'),
    (_project(live=LIVE), 'live-link metadata'),
    (_project(status='live', is_highlighted=True, live=None), 'need a "live" object'),
    (_project(status='live', is_highlighted=True, live=dict(LIVE, url='http://x.com')), 'https://'),
    (_project(status='live', is_highlighted=True, live=dict(LIVE, approved=False)), 'approved must be true'),
    (_project(date='June'), 'YYYY-MM'),
    (_project(title=''), 'title is required'),
    (_project(collaborators=['Name only']), 'collaborators need a name'),
])
def test_invalid_project_is_rejected(bad, message):
    with pytest.raises(ContentError) as exc:
        content.validate_projects([bad])
    assert message in str(exc.value)


def test_duplicate_project_ids_rejected():
    with pytest.raises(ContentError, match='duplicate id'):
        content.validate_projects([_project(), _project()])


def test_all_errors_are_reported_together():
    with pytest.raises(ContentError) as exc:
        content.validate_projects([_project(id='X', status='nope', title='')])
    assert len(exc.value.errors) >= 3


# ── Poems ────────────────────────────────────────────────────────────────────

def _poem(pid, order, book='b1', border=1, color='purple', title='Book'):
    return {'id': pid, 'title': pid.title(), 'content': 'line', 'book_id': book, 'book_title': title,
            'book_order': border, 'poem_order': order, 'logo_color': color, 'date': '2026-06'}


def test_valid_minimal_book():
    books = content.build_books(content.validate_poems([_poem('b', 2), _poem('a', 1)]))
    assert [p['id'] for p in books[0].poems] == ['a', 'b']        # explicit order, not JSON order


@pytest.mark.parametrize('poems, message', [
    ([_poem('a', 1), _poem('b', 3)], 'contiguous'),
    ([_poem('a', 1), _poem('b', 1)], 'contiguous'),
    ([_poem('a', 1, color='teal')], 'logo_color'),
    ([_poem('a', 1), _poem('b', 2, color='black')], 'conflicts'),
    ([_poem('a', 1), _poem('a', 2)], 'duplicate id'),
    ([_poem('a', 1, border=2)], 'book_order'),
    ([_poem('complete', 1)], 'reserved'),
    ([dict(_poem('a', 1), content='')], 'content is required'),
    ([dict(_poem('a', 1), poem_order='1')], 'positive integer'),
])
def test_invalid_poems_rejected(poems, message):
    with pytest.raises(ContentError) as exc:
        content.validate_poems(poems)
    assert message in str(exc.value)


def test_empty_book_list_is_valid():
    assert content.build_books(content.validate_poems([])) == []


def test_malformed_json_file_fails_clearly(tmp_path):
    (tmp_path / 'projects.json').write_text('{oops', encoding='utf-8')
    with pytest.raises(ContentError, match='invalid JSON'):
        content.load_projects(str(tmp_path))


def test_colorways_cover_every_reference():
    assert list(content.COLORWAYS) == ['black', 'red', 'blue', 'gold', 'green', 'pink', 'purple', 'silver', 'aqua']
    for cw in content.COLORWAYS.values():
        assert cw['bg'].startswith('#') and len(cw['bg']) == 7
