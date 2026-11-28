"""Checkpoints 2, 3, 4, 5, 6, 7, 8 — behaviour in a real browser engine."""
import re

import pytest

from conftest import VIEWPORTS

SCREEN_PAGES = ['/', '/#explore', '/creator', '/creator#specialties',
                '/creator#documents', '/creator#contact', '/poetry', '/poetry/shitty-poetry-1', '/poetry/selfishness-book-1',
                '/projects', '/projects#p-ticket-leader', '/projects/vocalytics', '/projects/ticket-leader']
SINGLE_PAGES = ['/poetry/shitty-poetry-1/myself', '/documents/resume', '/nope', '/poetry/selfishness-book-1/l']

FIT_JS = """() => {
  const vh = innerHeight, vw = innerWidth, out = {problems: []};
  const d = document.documentElement;
  if (d.scrollWidth > d.clientWidth + 1) out.problems.push('page scrolls horizontally ' + d.scrollWidth);
  if (document.body.classList.contains('sw-fixed') && document.scrollingElement.scrollHeight > vh + 1)
    out.problems.push('page scrolls vertically ' + document.scrollingElement.scrollHeight);
  const ctrl = document.querySelector('.deck-controls');
  const ctrlTop = ctrl ? ctrl.getBoundingClientRect().top : vh;
  const scr = [...document.querySelectorAll('.screen')].find(s => !s.hasAttribute('inert'))
    || [...document.querySelectorAll('.vscreen')].find(s => Math.abs(s.getBoundingClientRect().top) < 2);
  for (const v of document.querySelectorAll('.vscreen'))
    if (Math.abs(v.getBoundingClientRect().height - vh) > 1) out.problems.push('vscreen not viewport-tall');
  if (scr) {
    const r = scr.getBoundingClientRect();
    if (Math.abs(r.height - vh) > 1 || Math.abs(r.top) > 1 || Math.abs(r.left) > 1)
      out.problems.push(`active screen not snapped/viewport-sized ${r.left},${r.top},${r.width}x${r.height}`);
    const panel = scr.querySelector('.panel');
    if (panel) {
      const p = panel.getBoundingClientRect();
      if (p.bottom > ctrlTop + 1 && p.right > ctrl.getBoundingClientRect().left && p.left < ctrl.getBoundingClientRect().right)
        out.problems.push(`panel overlaps deck controls ${p.bottom} > ${ctrlTop}`);
      if (p.top < 0 || p.left < 0 || p.right > vw + 1) out.problems.push('panel outside viewport');
    }
  }
  const panel = document.querySelector('.reader .panel');
  if (panel) {
    const p = panel.getBoundingClientRect();
    if (p.bottom > vh + 1 || p.top < 0) out.problems.push('reader panel overhangs ' + p.bottom);
  }
  for (const sel of ['.sw-menu-btn', '.sw-home', '.deck-controls', '.more-toggle .btn']) {
    const el = document.querySelector(sel);
    if (!el) continue;
    const r = el.getBoundingClientRect();
    if (r.bottom > vh + 1 || r.right > vw + 1 || r.top < 0 || r.left < 0) out.problems.push(sel + ' clipped');
  }
  return out;
}"""


# ── Checkpoint 2/8: one viewport per experience, at every required size ─────

@pytest.fixture
def fit_check(new_page, base_url):
    def run(w, h):
        page = new_page(None, w, h)
        problems = []
        for path in SCREEN_PAGES + SINGLE_PAGES:
            page.goto(base_url + path, wait_until='load')
            page.wait_for_timeout(350)
            # Let the deck settle (slow software rendering can delay the snap commit).
            page.wait_for_function("""() => { const s = [...document.querySelectorAll('.screen')].find(x => !x.hasAttribute('inert'));
                return !s || Math.abs(s.getBoundingClientRect().left) < 1; }""", timeout=5000)
            res = page.evaluate(FIT_JS)
            problems += [f'{path} @{w}x{h}: {p}' for p in res['problems']]
        assert not page.errors, page.errors
        return problems
    return run


@pytest.mark.parametrize('w,h', VIEWPORTS + [(844, 390), (1024, 768)])
def test_screens_fit_without_overhang(fit_check, w, h):
    problems = fit_check(w, h)
    assert not problems, '\n'.join(problems)


# ── Checkpoint 2: colour system ──────────────────────────────────────────────

COLOR_JS = """async (target) => {
  const root = document.documentElement;
  const read = () => getComputedStyle(root).getPropertyValue('--sw-bg').trim();
  const want = Swipas.color.palette[target].bg.toLowerCase();
  const norm = v => { const m = v.match(/\\d+/g); if (v.startsWith('#')) return v.toLowerCase();
    return '#' + m.slice(0,3).map(n => (+n).toString(16).padStart(2,'0')).join(''); };
  const samples = [];
  const t0 = performance.now();
  Swipas.color.set(target);
  return await new Promise(res => {
    const tick = () => {
      const v = norm(read()), t = performance.now() - t0;
      samples.push([t, v]);
      if (v === want || t > 4000) res({done: t, samples, want});
      else requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}"""


def test_colour_transition_takes_2_5_seconds_without_jumps(new_page):
    page = new_page('/creator')
    page.wait_for_timeout(500)
    res = page.evaluate(COLOR_JS, 'gold')
    assert 2300 <= res['done'] <= 2800, res['done']
    # Every sample follows the shared easeInOutCubic curve over 2.5 s: gradual, no flash or jump.
    def rgb(h): return [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    def ease(t): return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2
    start, end = rgb(res['samples'][0][1]), rgb(res['want'])
    ch = max(range(3), key=lambda c: abs(end[c] - start[c]))
    intermediate = 0
    for t, v in res['samples']:
        actual = (rgb(v)[ch] - start[ch]) / (end[ch] - start[ch])
        assert abs(actual - ease(min(1, t / 2500))) < 0.15, (t, v)
        intermediate += 0.02 < actual < 0.98
    assert intermediate >= 8
    assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == '#B59D00'


def test_reduced_motion_keeps_gentle_fade_and_stops_rotation(new_page):
    page = new_page('/', reduced=True)
    page.wait_for_timeout(600)
    assert page.evaluate('Swipas.color.rotating') is False
    assert page.get_attribute('.identity', 'data-render') == 'poster'
    assert page.evaluate("getComputedStyle(document.querySelector('.sw-poster')).opacity") == '1'
    res = page.evaluate(COLOR_JS, 'red')
    assert 2300 <= res['done'] <= 2800


# ── Checkpoint 3: landing identity & fallbacks ───────────────────────────────

def test_landing_upgrades_to_3d_and_rotates_colours(new_page, browser):
    page = new_page('/')
    page.wait_for_function("document.querySelector('.identity').dataset.render !== 'loading-3d'", timeout=20000)
    render = page.get_attribute('.identity', 'data-render')
    assert render in ('3d', 'poster-slow'), render
    assert page.evaluate('Swipas.color.rotating') is True
    page.keyboard.press('ArrowDown')                              # to the link tabs
    page.wait_for_function('!Swipas.color.rotating', timeout=8000)  # only on the identity screen
    assert page.evaluate('document.activeElement.id') == 'explore-title'
    page.wait_for_function("document.getElementById('landing-scroller').scrollTop === innerHeight", timeout=5000)
    assert not page.errors, page.errors


def test_pause_motion_control(new_page):
    page = new_page('/')
    page.click('[data-motion-toggle]')
    assert page.get_attribute('[data-motion-toggle]', 'aria-pressed') == 'true'
    assert page.evaluate('Swipas.color.rotating') is False
    page.reload()
    assert page.get_attribute('.identity', 'data-render') == 'poster'   # remembered
    page.click('[data-motion-toggle]')
    assert page.evaluate('Swipas.color.rotating') is True


def test_no_webgl_poster(browser, base_url):
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    ctx.add_init_script("HTMLCanvasElement.prototype.getContext = function(){ return null; }")
    page = ctx.new_page()
    page.goto(base_url + '/')
    page.wait_for_timeout(500)
    assert page.get_attribute('.identity', 'data-render') == 'poster'
    assert page.is_visible('.sw-poster')
    ctx.close()


def test_low_power_poster(browser, base_url):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844})
    ctx.add_init_script("Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 2})")
    page = ctx.new_page()
    page.goto(base_url + '/')
    page.wait_for_timeout(400)
    assert page.get_attribute('.identity', 'data-render') == 'poster'
    ctx.close()


def test_poster_is_eager_and_labelled(new_page):
    page = new_page('/', reduced=True)
    label = page.evaluate("document.getElementById('sw-poster-title').textContent")
    assert 'Swipas International logo' in label


# ── Deck input methods ───────────────────────────────────────────────────────

def _deck_state(page):
    return page.evaluate("""() => ({hash: location.hash, cw: document.documentElement.dataset.colorway,
      focus: document.activeElement && document.activeElement.textContent.trim().slice(0, 40),
      inert: [...document.querySelectorAll('.screen')].map(s => s.hasAttribute('inert'))})""")


def test_keyboard_moves_snaps_focuses_and_recolours(new_page):
    page = new_page('/creator')
    page.keyboard.press('ArrowRight')
    page.wait_for_timeout(1200)
    s = _deck_state(page)
    assert s['hash'] == '#specialties' and s['cw'] == 'aqua'
    assert s['focus'] == 'Specialties'                             # deterministic focus
    assert s['inert'] == [True, False, True, True]
    page.keyboard.press('End')
    page.wait_for_timeout(1500)
    assert _deck_state(page)['hash'] == '#contact'
    page.keyboard.press('Home')
    page.wait_for_timeout(1500)
    assert _deck_state(page)['hash'] == '#about'


def test_mouse_wheel_moves_one_screen_per_gesture(new_page):
    page = new_page('/creator')
    page.mouse.move(700, 450)
    for _ in range(4):                                            # one burst = one gesture
        page.mouse.wheel(0, 60)
        page.wait_for_timeout(40)
    page.wait_for_timeout(1400)
    assert _deck_state(page)['hash'] == '#specialties'


def test_trackpad_horizontal_swipe_snaps(new_page):
    page = new_page('/creator')
    page.mouse.move(700, 450)
    page.mouse.wheel(1440 * 0.7, 0)                          # a flick past the halfway point
    page.wait_for_timeout(1500)
    assert page.evaluate("Math.round(document.getElementById('creator-deck').scrollLeft / innerWidth)") == 1
    assert page.evaluate("document.getElementById('creator-deck').scrollLeft % innerWidth") == 0


def test_touch_swipe(new_page, browser):
    if browser.name_for_tests not in ('msedge', 'chrome', 'chromium'):
        pytest.skip('CDP touch gestures are Chromium-only')
    page = new_page('/creator', 390, 844)
    cdp = page.context.new_cdp_session(page)
    # Swipe starts on the text panel (an inner vertical scroller): it must still chain to the deck.
    assert 'panel' in page.evaluate("document.elementFromPoint(200, 300).closest('.panel').className")
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': 330, 'y': 300}]})
    for x in range(320, 60, -20):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x, 'y': 300}]})
        page.wait_for_timeout(16)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    page.wait_for_timeout(1500)
    assert _deck_state(page)['hash'] == '#specialties'
    assert page.evaluate("document.getElementById('creator-deck').scrollLeft") == 390


def test_controls_and_list_alternative(new_page):
    page = new_page('/projects')
    page.click('[data-deck-next]')
    page.wait_for_timeout(1300)
    assert _deck_state(page)['hash'] == '#p-divine-rock-of-refuge'
    assert page.text_content('.deck-count') == '2 / 7'
    page.click('[data-deck-list-open]')
    page.click('#live-deck-list button.item >> nth=6')
    page.wait_for_timeout(600)
    assert _deck_state(page)['hash'] == '#p-rock-paper-scissors'
    assert _deck_state(page)['focus'].startswith('Rock')


def test_menu_dialog_traps_and_returns_focus(new_page):
    page = new_page('/projects')
    page.click('#sw-menu-open')
    assert page.evaluate("document.getElementById('sw-menu').open") is True
    assert page.evaluate("document.getElementById('sw-menu').contains(document.activeElement)")
    page.keyboard.press('Escape')
    page.wait_for_function("document.activeElement.id === 'sw-menu-open'", timeout=3000)
    page.click('#sw-menu-open')
    page.click('.sw-menu-nav >> text=Poetry')
    page.wait_for_url('**/poetry')


# ── Checkpoint 4: contact ────────────────────────────────────────────────────

def test_email_link_is_assembled_client_side(new_page):
    page = new_page('/creator#contact')
    href = page.get_attribute('#contact a[data-email]', 'href')
    assert href == 'mailto:swipasint@gmail.com'
    assert 'swipasint@gmail.com' in page.text_content('#contact-email-text')


# ── Checkpoint 6: live previews ──────────────────────────────────────────────

def test_preview_fallback_on_timeout_and_interaction_toggle(new_page, base_url):
    page = new_page(None)
    page.route('https://ticket-leader.vercel.app/**', lambda route: None)   # never answers
    page.route('https://covidash.onrender.com/**', lambda route: None)
    page.route('https://theegreengenie.github.io/**', lambda route: route.fulfill(status=200, body='<h1>ok</h1>', content_type='text/html'))
    page.goto(base_url + '/projects#p-etch-a-sketch')
    page.wait_for_timeout(1500)
    frame = page.locator('#p-etch-a-sketch [data-preview]')
    assert frame.get_attribute('data-preview-state') == 'live'
    assert page.is_visible('#p-etch-a-sketch .frame-shield')
    page.click('#p-etch-a-sketch [data-interact]')
    assert 'is-interactive' in frame.get_attribute('class')
    # Focus is inside the (cross-origin) preview now; "Done" hands control back.
    # (dispatch: Playwright's own scroll-into-view would nudge the snap container.)
    page.locator('#p-etch-a-sketch [data-interact]').dispatch_event('click')
    assert 'is-interactive' not in frame.get_attribute('class')
    page.evaluate("document.getElementById('live-deck')._deck.go(3, {instant: true})")   # CoviDash
    page.wait_for_timeout(1000)
    assert 'Waking up' in page.text_content('#p-covidash .frame-state')    # cold-start message
    page.wait_for_timeout(10500)
    tl = page.locator('#p-ticket-leader [data-preview]')
    assert tl.get_attribute('data-preview-state') == 'fallback'
    assert 'too long' in page.text_content('#p-ticket-leader .frame-fallback')
    assert page.locator('#p-ticket-leader .project-info >> text=Open live site').count() == 1


def test_offline_preview_fallback(browser, base_url):
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    ctx.add_init_script("Object.defineProperty(navigator, 'onLine', {get: () => false})")
    page = ctx.new_page()
    page.goto(base_url + '/projects#p-ticket-leader')
    page.wait_for_timeout(800)
    assert page.locator('#p-ticket-leader [data-preview]').get_attribute('data-preview-state') == 'fallback'
    assert 'offline' in page.text_content('#p-ticket-leader .frame-fallback')
    ctx.close()


def test_only_nearby_previews_load(new_page, base_url):
    page = new_page(None)
    page.route('https://**', lambda route: route.fulfill(status=200, body='<p>x</p>', content_type='text/html'))
    page.goto(base_url + '/projects')
    page.wait_for_timeout(600)
    loaded = lambda: page.evaluate("[...document.querySelectorAll('#live-deck iframe')].map(f => !!f.getAttribute('src'))")
    assert loaded() == [True, False, False, False, False, False]   # screen 1 has no iframe; screen 2 preloads
    page.keyboard.press('ArrowRight'); page.wait_for_timeout(1400)
    page.keyboard.press('ArrowRight'); page.wait_for_timeout(1400)
    assert loaded() == [True, True, True, False, False, False]


# ── Checkpoint 7: More Projects archive ──────────────────────────────────────

def test_more_projects_reveal_scroll_and_return(new_page):
    page = new_page('/projects')
    assert page.is_hidden('#more')
    page.click('[data-more-toggle]')
    page.wait_for_timeout(1400)
    assert page.is_visible('#more')
    assert page.evaluate('location.pathname') == '/projects/more'
    assert page.evaluate('document.activeElement.id') == 'more-title'
    top = page.evaluate("document.getElementById('more').offsetTop")
    assert abs(page.evaluate("document.getElementById('projects-scroller').scrollTop") - top) <= 2
    # The archive scrolls freely to its very end (no snap trap)
    page.evaluate("const s=document.getElementById('projects-scroller'); s.scrollTo(0, s.scrollHeight)")
    page.wait_for_timeout(900)
    assert page.evaluate("const s=document.getElementById('projects-scroller'); s.scrollTop + s.clientHeight >= s.scrollHeight - 2")
    # Back to the top of the archive, then wheel up -> snaps to the live screen
    page.evaluate(f"document.getElementById('projects-scroller').scrollTo(0, {top})")
    page.wait_for_timeout(600)
    page.mouse.move(700, 500)
    page.mouse.wheel(0, -120)
    page.wait_for_timeout(1500)
    assert page.evaluate("document.getElementById('projects-scroller').scrollTop") == 0


def test_partial_scroll_settles_on_a_snap_point(new_page):
    page = new_page('/projects/more')
    page.wait_for_timeout(500)
    top = page.evaluate("document.getElementById('more').offsetTop")
    page.evaluate(f"document.getElementById('projects-scroller').scrollTo(0, {top})")
    page.wait_for_timeout(400)
    page.evaluate(f"document.getElementById('projects-scroller').scrollBy(0, -{top // 3})")   # upward drift
    page.wait_for_timeout(1500)
    assert page.evaluate("document.getElementById('projects-scroller').scrollTop") == 0


@pytest.mark.parametrize('w,h,per_row', [(390, 844, 1), (768, 1024, 2), (1440, 900, 3), (1920, 1080, 3)])
def test_archive_columns(new_page, w, h, per_row):
    page = new_page('/projects/more', w, h)
    tops = page.evaluate("[...document.querySelectorAll('.archive-grid > li')].slice(0, 4).map(li => Math.round(li.getBoundingClientRect().top))")
    assert len(set(tops[:per_row])) == 1 and tops[per_row] > tops[0]
    thumb = page.evaluate("document.querySelector('.mini-thumb').getBoundingClientRect().width")
    assert thumb <= 80                                                     # compact cards


def test_return_from_detail_restores_archive(new_page, base_url):
    page = new_page('/projects/more')
    page.wait_for_timeout(400)
    page.click('#card-vocalytics')
    page.wait_for_url('**/projects/vocalytics')
    page.click('text=More projects')
    page.wait_for_url('**/projects/more?from=vocalytics')
    page.wait_for_timeout(600)
    assert page.evaluate('document.activeElement.id') == 'card-vocalytics'
    assert 'is-target' in page.get_attribute('#card-vocalytics', 'class')


def test_live_detail_back_returns_to_its_screen(new_page):
    page = new_page('/projects/ticket-leader')
    page.click('text=Live projects')
    page.wait_for_timeout(800)
    assert page.evaluate("Math.round(document.getElementById('live-deck').scrollLeft / innerWidth)") == 2


# ── Checkpoint 5: poetry without a pointer ───────────────────────────────────

def test_poetry_flow_keyboard_only(new_page):
    page = new_page('/poetry/shitty-poetry-1/myself')
    key = page.text_content('#key-value').strip()
    for _ in range(80):
        page.keyboard.press('Tab')
        if page.evaluate('document.activeElement.id') == 'key-input':
            break
    assert page.evaluate('document.activeElement.id') == 'key-input'
    page.keyboard.type('nope!')
    page.keyboard.press('Enter')
    page.wait_for_url('**/myself#key-input')
    page.wait_for_load_state('load')
    assert page.get_attribute('#key-input', 'aria-invalid') == 'true'
    assert page.evaluate('document.activeElement.id') == 'key-input'     # autofocus after an error
    key = page.text_content('#key-value').strip()
    page.keyboard.type(key)
    page.keyboard.press('Enter')
    page.wait_for_url('**/poetry/shitty-poetry-1/demons-angels')
    assert 'Demons' in page.text_content('h1')


def test_copy_key_button(new_page, browser, base_url):
    if browser.name_for_tests not in ('msedge', 'chrome', 'chromium'):
        pytest.skip('clipboard permissions are Chromium-only in Playwright')
    page = new_page(None)
    page.context.grant_permissions(['clipboard-read', 'clipboard-write'])
    page.goto(base_url + '/poetry/shitty-poetry-1/myself')
    key = page.text_content('#key-value').strip()
    page.click('[data-copy="key-value"]')
    assert page.evaluate('navigator.clipboard.readText()') == key


def test_long_poem_scrolls_inside_the_page(new_page):
    page = new_page('/poetry/shitty-poetry-1/myself', 320, 568)
    assert page.evaluate("(() => { const b = document.querySelector('.reader-body'); return b.scrollHeight > b.clientHeight; })()")
    page.focus('.reader-body')
    page.keyboard.press('End')
    page.wait_for_timeout(300)
    assert page.evaluate("document.querySelector('.reader-body').scrollTop") > 0


# ── 2026-11-26 feedback: landing interactions & bookshelf ───────────────────

def _wait_3d(page):
    page.wait_for_function("document.getElementById('swipas').dataset.render !== 'loading-3d'", timeout=25000)
    if page.get_attribute('#swipas', 'data-render') != '3d':
        pytest.skip('3D unavailable in this engine; poster fallback is covered elsewhere')


def test_no_flat_logo_flash_before_3d(browser, base_url):
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    page.goto(base_url + '/', wait_until='domcontentloaded')
    opacity = page.evaluate("getComputedStyle(document.querySelector('.sw-poster')).opacity")
    pending = page.evaluate("document.documentElement.classList.contains('sw-3d-pending')")
    if pending:
        assert opacity == '0'
    ctx.close()


def test_globe_spins_in_the_swipe_direction(new_page):
    page = new_page('/')
    _wait_3d(page)
    assert page.evaluate('Swipas.scene3d.spinDirection') == 1
    page.mouse.move(900, 450); page.mouse.down()
    for x in range(900, 500, -40):
        page.mouse.move(x, 452); page.wait_for_timeout(16)
    page.mouse.up()
    page.wait_for_timeout(400)
    assert page.evaluate('Swipas.scene3d.spinDirection') == -1
    a = page.evaluate('Swipas.scene3d.angle'); page.wait_for_timeout(800)
    assert page.evaluate('Swipas.scene3d.angle') < a                     # keeps turning that way
    page.mouse.move(500, 450); page.mouse.down()
    for x in range(500, 900, 40):
        page.mouse.move(x, 452); page.wait_for_timeout(16)
    page.mouse.up(); page.wait_for_timeout(400)
    assert page.evaluate('Swipas.scene3d.spinDirection') == 1


def test_tapping_the_ink_redraws_it_after_2_5_seconds(new_page):
    page = new_page('/')
    _wait_3d(page)
    page.wait_for_function('Swipas.scene3d.progress > 1', timeout=8000)
    page.evaluate('Swipas.scene3d.redraw()')           # same call a tap on the ink makes
    page.wait_for_function('Swipas.scene3d.progress === 0', timeout=1000)
    page.wait_for_timeout(2000)
    assert page.evaluate('Swipas.scene3d.progress') == 0                # still gone before 2.5 s
    page.wait_for_function('Swipas.scene3d.progress > 0 && Swipas.scene3d.progress < 1', timeout=3000)  # writing again
    page.wait_for_function('Swipas.scene3d.progress > 1', timeout=6000)
    page.evaluate('Swipas.scene3d.redraw()')                              # repeatable
    page.wait_for_function('Swipas.scene3d.progress === 0', timeout=1000)


def test_poster_ink_tap_redraws(new_page):
    page = new_page('/', reduced=True)
    pt = page.evaluate("""() => {                     // a point that is really on the red ink
      const sig = document.querySelector('.sw-poster-signature'), r = sig.getBoundingClientRect();
      for (let y = r.top + 2; y < r.bottom; y += 4) for (let x = r.left + 2; x < r.right; x += 4)
        { const on = (px, py) => { const e = document.elementFromPoint(px, py);
            return e === sig || (e && e.classList.contains('sw-poster-hit')); };
          if ([[0,0],[3,3],[-3,-3],[3,-3],[-3,3]].every(([dx, dy]) => on(x + dx, y + dy))) return [Math.round(x), Math.round(y)]; }
      return null; }""")
    assert pt, 'ink not hit-testable (something covers the poster)'
    page.mouse.click(pt[0], pt[1])
    assert 'sw-ink-out' in page.get_attribute('#swipas', 'class')
    page.wait_for_timeout(2700)
    assert 'sw-ink-out' not in page.get_attribute('#swipas', 'class')


def test_bookshelf_lock_and_open(new_page):
    page = new_page('/poetry', 390, 844)
    assert page.locator('.shelf-item').count() == 2
    assert page.locator('.shelf-item.is-locked .book-lock').count() == 1
    widths = page.evaluate("[...document.querySelectorAll('.shelf-item .book-3d')].map(b => Math.round(b.getBoundingClientRect().width))")
    assert abs(widths[0] - widths[1]) <= 2                               # covers are the same size
    page.click('.shelf-item:not(.is-locked) .book')
    page.wait_for_url('**/poetry/shitty-poetry-1')


# ── 2026-11-28: logo animations (D-039 – D-043) ─────────────────────────────

def test_palette_shift_is_measured_from_the_originals(new_page):
    page = new_page('/', reduced=True)
    r = page.evaluate("""() => {
      const m = Swipas.colorMath, sh = m.makeShift('#9D0E0A', '#0F8841');
      const ink = m.applyShift('#D00300', sh);
      const once = Swipas.color.colorsFor('pink');
      Swipas.color.setShift(sh); const a = Swipas.color.colorsFor('pink').bg;
      Swipas.color.setShift(sh); const b = Swipas.color.colorsFor('pink').bg;   // not chained
      return { ink, inkHue: m.toOklch(ink)[2], black: m.applyShift('#000000', sh), a, b, raw: once.bg,
               inline: document.documentElement.style.getPropertyValue('--sw-bg').trim() };
    }""")
    assert r['black'] == '#000000'                           # no hue to shift
    assert 2.0 < r['inkHue'] < 3.0, r                        # red ink became green
    assert r['a'] == r['b'] and r['a'] != r['raw']
    assert r['inline'] == page.evaluate("Swipas.color.colorsFor(Swipas.color.current).bg")


def test_link_tabs_preview_their_true_colour_even_when_shifted(new_page):
    page = new_page('/', reduced=True)
    page.evaluate("Swipas.color.setShift(Swipas.colorMath.makeShift('#9D0E0A', '#0A2486'))")
    page.evaluate("document.querySelector('.link-tab[data-colorway]').dispatchEvent(new Event('pointerenter'))")
    cw = page.get_attribute('.link-tab[data-colorway]', 'data-colorway')
    assert page.evaluate("document.documentElement.style.getPropertyValue('--sw-bg')") == ''
    assert page.evaluate('Swipas.color.current') == cw


def test_disappearances_rotate_soak_dust_drip(new_page):
    page = new_page('/')
    _wait_3d(page)
    page.evaluate('Swipas.color.stopRotation()')
    seen = []
    for _ in range(4):
        page.wait_for_function('Swipas.scene3d.progress > 1', timeout=9000)
        seen.append(page.evaluate('Swipas.scene3d.redraw()'))
        assert page.evaluate('Swipas.scene3d.progress') == 0
    assert seen == ['soak', 'dust', 'drip', 'soak']
    assert not page.errors, page.errors


def test_one_globe_show_per_cycle_and_spinout_recolours_last(new_page):
    page = new_page('/')
    _wait_3d(page)
    page.evaluate('Swipas.color.stopRotation()')
    page.wait_for_function('Swipas.scene3d.progress > 1', timeout=9000)
    shows = []
    for _ in range(3):
        page.evaluate('window.__resumed = false; Swipas.color.beforeWrap(() => { window.__resumed = true; })')
        shows.append(page.evaluate('Swipas.scene3d.showing'))
        if shows[-1] == 'spinout':
            page.wait_for_timeout(5000)                                   # spinning, ink flung, letters thrown
            assert page.evaluate('Swipas.scene3d.inkHex') == '#D00300'     # colour has not changed yet
            assert page.evaluate('Swipas.color.shift') is None
        page.wait_for_function('window.__resumed', timeout=25000)
    assert shows == ['orbit', 'flythrough', 'spinout']
    assert page.evaluate('Swipas.scene3d.inkHex') != '#D00300'
    assert page.evaluate('Swipas.color.shift') is not None
    assert page.evaluate("document.documentElement.style.getPropertyValue('--sw-ink')") != ''
    assert page.evaluate('Swipas.scene3d.lettersPhase') == 'shown'
    assert not page.errors, page.errors


def test_scroll_hands_the_globe_to_explore(new_page):
    page = new_page('/')
    _wait_3d(page)
    page.keyboard.press('ArrowDown')
    page.wait_for_function("document.getElementById('landing-scroller').scrollTop === innerHeight", timeout=5000)
    page.wait_for_timeout(200)
    assert page.evaluate("getComputedStyle(document.getElementById('explore')).getPropertyValue('--handoff').trim()") == '1.0000'
    assert page.evaluate("document.querySelector('[data-identity]').style.transform") == 'translateY(%dpx)' % page.evaluate('innerHeight')
    # Explore stays on top: its tabs receive the click, not the pinned canvas
    tab = page.locator('.link-tab').first.bounding_box()
    hit = page.evaluate('([x, y]) => !!document.elementFromPoint(x, y).closest(".link-tab")', [tab['x'] + tab['width'] / 2, tab['y'] + tab['height'] / 2])
    assert hit
    assert not page.is_visible('.redraw-btn') or page.evaluate("getComputedStyle(document.querySelector('.redraw-btn')).opacity") == '0'
