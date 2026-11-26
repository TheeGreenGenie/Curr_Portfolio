"""Checkpoints 1, 4, 6, 7, 8: route contract, legacy URLs, page structure, links."""
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

import pytest


@pytest.mark.parametrize('url, status', [
    ('/', 200), ('/creator', 200), ('/poetry', 200), ('/poetry/shitty-poetry-1', 200),
    ('/poetry/selfishness-book-1', 403), ('/poetry/shitty-poetry-1/myself', 200),
    ('/projects/divine-rock-of-refuge', 200), ('/projects/covidash', 200),
    ('/projects', 200), ('/projects/more', 200), ('/projects/ticket-leader', 200),
    ('/projects/vocalytics', 200), ('/projects/focus', 200), ('/documents/resume', 200),
    ('/healthz', 200), ('/does-not-exist', 404), ('/projects/nope', 404), ('/poetry/nope', 404),
    ('/poetry/shitty-poetry-1/nope', 404), ('/documents/passport', 404),
])
def test_route_contract(client, url, status):
    assert client.get(url).status_code == status


def test_legacy_poem_urls_redirect_permanently(client):
    r = client.get('/poetry/myself')
    assert r.status_code == 301 and r.headers['Location'].endswith('/poetry/shitty-poetry-1/myself')
    r = client.get('/poetry/p')
    assert r.headers['Location'].endswith('/poetry/selfishness-book-1/p')


def test_healthz_reports_content(client):
    assert client.get('/healthz').get_json() == {
        'status': 'ok', 'projects': 28, 'live': 7, 'books': 2, 'poems': 19}


# ── Landing ──────────────────────────────────────────────────────────────────

def test_landing_is_two_vertical_screens(client):
    html = client.get('/').get_data(as_text=True)
    assert html.count('class="vscreen') == 2
    assert 'id="swipas"' in html and 'id="explore"' in html
    assert 'class="sw-poster"' in html and 'role="img"' in html        # poster fallback + label
    assert 'sw-3d-pending' in html                                     # poster hidden while 3D loads
    assert 'three@0.160.0' in html                                     # pinned 3D build
    assert 'loading="lazy"' not in html.split('class="sw-poster"')[1].split('</svg>')[0]


def test_landing_link_tabs_have_one_thumbnail_each(client):
    html = client.get('/').get_data(as_text=True)
    tabs = re.findall(r'<a class="link-tab" href="([^"]+)"[^>]*>(.*?)</a>', html, re.S)
    assert [h for h, _ in tabs] == ['/creator', '/poetry', '/projects']
    for _, body in tabs:
        assert body.count('<img') == 1 and '/static/swipas/thumbs/' in body
    assert [re.sub(r'<[^>]+>', '', b).strip() for _, b in tabs] == ['Creator', 'Poetry', 'Projects']


def test_contact_reachable_from_every_page(client):
    html = client.get('/').get_data(as_text=True)                       # via the menu dialog
    assert 'data-email-user="swipasint"' in html
    assert 'swipasint@gmail.com' not in html                     # not exposed whole to scrapers
    assert 'https://github.com/TheeGreenGenie' in html and 'linkedin.com/in/solomon-shasanmi' in html


def test_external_links_are_safe_and_labelled(client):
    for url in ('/', '/creator', '/projects', '/projects/ticket-leader'):
        html = client.get(url).get_data(as_text=True)
        for tag in re.findall(r'<a [^>]*target="_blank"[^>]*>', html):
            assert 'rel="noopener' in tag, tag


# ── Projects ─────────────────────────────────────────────────────────────────

def test_carousel_contains_only_live_projects(client):
    html = client.get('/projects').get_data(as_text=True)
    deck = html.split('id="live-deck"')[1].split('data-deck-controls')[0]
    ids = re.findall(r'<section class="screen" id="p-([a-z0-9-]+)"', deck)
    assert ids == ['ggafrikaneleganz', 'divine-rock-of-refuge', 'ticket-leader', 'covidash', 'etch-a-sketch', 'js-calculator', 'rock-paper-scissors']
    assert 'vocalytics' not in deck


def test_archive_holds_the_22_others_and_starts_hidden(client):
    html = client.get('/projects').get_data(as_text=True)
    archive = html.split('id="more"')[1]
    assert html.split('<section class="archive"')[1].split('>')[0].count('hidden') == 1
    cards = re.findall(r'data-project="([a-z0-9-]+)"', archive)
    assert len(cards) == 21 and 'ticket-leader' not in cards and 'covidash' not in cards
    assert 'More Projects' in html and 'aria-controls="more"' in html


def test_more_route_opens_archive(client):
    html = client.get('/projects/more').get_data(as_text=True)
    assert '<section class="archive" id="more" aria-labelledby="more-title" >' in html
    assert 'aria-expanded="true"' in html


def test_iframe_previews_are_sandboxed_titled_and_lazy(client):
    html = client.get('/projects').get_data(as_text=True)
    frames = re.findall(r'<iframe [^>]*>', html)
    assert len(frames) == 6                                    # ggafrikaneleganz blocks embedding
    assert 'data-timeout="60000"' in html and 'Waking up the server' in html   # CoviDash cold start
    for f in frames:
        assert 'sandbox=' in f and 'title="Live preview of' in f and 'data-src=' in f and ' src=' not in f


def test_non_live_detail_has_no_live_action(client):
    html = client.get('/projects/vocalytics').get_data(as_text=True)
    assert 'Open live site' not in html and '<iframe' not in html
    assert '/projects/more?from=vocalytics' in html            # back link restores archive position


def test_live_detail_links_back_to_its_screen(client):
    html = client.get('/projects/ticket-leader').get_data(as_text=True)
    assert 'Open live site' in html and '/projects#p-ticket-leader' in html


def test_reserved_more_route_beats_slug(client):
    assert 'id="more"' in client.get('/projects/more').get_data(as_text=True)


# ── Poetry library ───────────────────────────────────────────────────────────

def test_bookshelf_shows_every_book_as_a_cover(client):
    html = client.get('/poetry').get_data(as_text=True)
    assert html.count('class="shelf-item') == 2
    assert '/static/swipas/covers/purple.webp' in html and '/static/swipas/covers/black.webp' in html
    assert 'Shitty Poetry #1' in html and 'Selfishness Book #1' in html
    assert 'Purple' in html and 'Black' in html                       # colour named, not colour alone
    assert html.count('class="book-lock"') == 1 and 'Locked — finish' in html


def test_book_route_shows_cover_and_contents(client):
    html = client.get('/poetry/shitty-poetry-1').get_data(as_text=True)
    assert 'book-card-cover' in html and html.count('toc-locked') == 9
    assert 'Logo colour: <strong>Purple</strong>' in html


# ── Every page: metadata + internal links resolve ────────────────────────────

PAGES = ['/', '/creator', '/poetry', '/projects', '/projects/more', '/projects/ticket-leader',
         '/projects/vocalytics', '/poetry/shitty-poetry-1/myself', '/documents/resume', '/nope']


@pytest.mark.parametrize('url', PAGES)
def test_page_metadata(client, url):
    html = client.get(url).get_data(as_text=True)
    assert re.search(r'<title>[^<]{3,}</title>', html)
    assert '<meta name="description" content="' in html
    assert '<link rel="canonical" href="' in html
    assert 'property="og:image"' in html and 'og:title' in html
    assert html.count('<h1') == 1, url                        # exactly one page heading
    assert 'lang="en"' in html


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for key in ('href', 'src', 'action', 'data-src', 'data-module', 'data-signature', 'data-time-map', 'data-lettering'):
            v = a.get(key)
            if v and v.startswith('/') and not v.startswith('//'):
                self.urls.add(v.split('#')[0])


def test_no_broken_internal_links(client):
    seen, broken = set(), []
    queue = list(PAGES)
    while queue:
        url = queue.pop()
        if url in seen:
            continue
        seen.add(url)
        r = client.get(url)
        if url != '/nope' and r.status_code not in (200, 301, 403):
            broken.append((url, r.status_code))
        if r.mimetype == 'text/html' and r.status_code in (200, 403, 404):
            p = Links()
            p.feed(r.get_data(as_text=True))
            for u in p.urls:
                path = urlparse(u).path
                if path.endswith('/unlock') or path.endswith('/restart'):
                    continue                                    # POST-only endpoints
                if path not in seen:
                    queue.append(u if not u.startswith('/static') else u.split('?')[0])
    assert not broken, broken
    assert len(seen) > 60                                       # crawled the whole site


def test_security_headers(client):
    r = client.get('/')
    assert r.headers['X-Content-Type-Options'] == 'nosniff'
    assert r.headers['Referrer-Policy'] == 'strict-origin-when-cross-origin'


def test_500_page(app, client, monkeypatch):
    def boom():
        raise RuntimeError('boom')
    monkeypatch.setitem(app.view_functions, 'healthz', boom)
    monkeypatch.setitem(app.config, 'PROPAGATE_EXCEPTIONS', False)
    r = client.get('/healthz')
    assert r.status_code == 500 and 'Something broke' in r.get_data(as_text=True)
