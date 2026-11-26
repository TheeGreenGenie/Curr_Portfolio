"""One-time migration of data/*.json to the Swipas v2 schema (Checkpoint 1).

Kept for auditability; running it again is a no-op on already-migrated data.

Projects
  has_live_site / coming_soon / live_url  ->  status, is_highlighted, preview_mode, live{...}
  * status "live"            only where the owner had flagged has_live_site + a URL (D-010)
  * status "in-development"  where coming_soon was true
  * status "archived"        everything else
Poems
  collection  ->  book_id, book_title, book_order, poem_order, logo_color   (D-009)
  * the blank entry (no id/title/content) is removed
  * the duplicate id "p" (second occurrence, "Perspective") becomes "pe"
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPROVED_ON = '2026-11-26'

# preview_mode chosen from tools/check_live.py results on 2026-11-26
PREVIEW_MODE = {
    'ggafrikaneleganz': 'screenshots',   # sends X-Frame-Options; cannot be embedded
    'ticket-leader': 'iframe',
    'etch-a-sketch': 'iframe',
    'js-calculator': 'iframe',
    'rock-paper-scissors': 'iframe',
}

BOOKS = {
    'Shitty Poetry #1':    {'book_id': 'shitty-poetry-1',    'book_order': 1, 'logo_color': 'purple'},
    'Selfishness Book #1': {'book_id': 'selfishness-book-1', 'book_order': 2, 'logo_color': 'black'},
}


def path(name):
    return os.path.join(ROOT, 'data', name)


def migrate_projects():
    with open(path('projects.json'), encoding='utf-8') as f:
        projects = json.load(f)
    out = []
    for p in projects:
        # Collaborators were stored as bare names; the schema needs {name, linkedin}.
        p['collaborators'] = [c if isinstance(c, dict) else {'name': c, 'linkedin': ''}
                              for c in p.get('collaborators') or []]
        if 'status' in p:
            out.append(p)
            continue
        is_live = bool(p.pop('has_live_site', False)) and bool((p.get('live_url') or '').strip())
        coming = bool(p.pop('coming_soon', False))
        url = (p.pop('live_url', '') or '').strip()
        q = {}
        for k, v in p.items():
            q[k] = v
            if k == 'title':
                q['status'] = 'live' if is_live else ('in-development' if coming else 'archived')
                q['is_highlighted'] = is_live
                q['preview_mode'] = PREVIEW_MODE.get(p['id'], 'screenshots') if is_live else 'screenshots'
                q['live'] = ({'url': url, 'approved': True, 'approved_on': APPROVED_ON,
                              'note': 'Owner-flagged live site (has_live_site) carried over under policy D-010.'}
                             if is_live else None)
        out.append(q)
    with open(path('projects.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return out


def migrate_poems():
    with open(path('poems.json'), encoding='utf-8') as f:
        poems = json.load(f)
    if poems and 'book_id' in poems[0]:
        return poems
    poems = [p for p in poems if (p.get('id') or '').strip() or (p.get('content') or '').strip()]
    seen, counters, out = set(), {}, []
    for p in poems:
        if p['id'] in seen:
            if p['id'] == 'p' and p['title'] == 'Perspective':
                p['id'] = 'pe'
            else:
                raise SystemExit(f"Unexpected duplicate poem id {p['id']!r}")
        seen.add(p['id'])
        book = BOOKS[p['collection']]
        counters[book['book_id']] = counters.get(book['book_id'], 0) + 1
        out.append({
            'id': p['id'],
            'title': p['title'],
            'book_id': book['book_id'],
            'book_title': p['collection'],
            'book_order': book['book_order'],
            'poem_order': counters[book['book_id']],
            'logo_color': book['logo_color'],
            'date': p['date'],
            'background_image': p.get('background_image', ''),
            'content': p['content'],
        })
    with open(path('poems.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return out


if __name__ == '__main__':
    pr = migrate_projects()
    po = migrate_poems()
    print('projects', len(pr), 'live', sum(p['status'] == 'live' for p in pr))
    print('poems', len(po))
