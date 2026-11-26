/* Projects: live showcase deck (Checkpoint 6) + More Projects archive (Checkpoint 7). */
(function () {
  'use strict';
  var S = window.Swipas, $ = S.$, $$ = S.$$;
  var scroller = document.getElementById('projects-scroller');
  var showcase = document.getElementById('showcase');
  var deckEl = document.getElementById('live-deck');
  var archive = document.getElementById('more');
  var toggle = $('[data-more-toggle]');
  var IFRAME_TIMEOUT = 10000;

  /* ── Live previews ─────────────────────────────────────────────────── */
  function fitFrame(frame) {
    var view = $('.frame-view', frame), box = $('.frame-scale', frame);
    if (!view || !box) return;
    var w = view.clientWidth, h = view.clientHeight;
    if (!w || !h) return;
    var scale = w / 1280;                         // desktop layout, scaled to fit any width
    box.style.transform = 'scale(' + scale + ')';
    box.style.height = Math.ceil(h / scale) + 'px';
  }
  function showFallback(frame, reason) {
    var state = $('.frame-state', frame), fb = $('.frame-fallback', frame), sc = $('.frame-scale', frame);
    var shield = $('.frame-shield', frame), interact = $('[data-interact]', frame);
    if (state) state.hidden = true;
    if (sc) sc.hidden = true;
    if (shield) shield.hidden = true;
    if (interact) interact.hidden = true;
    if (fb) {
      fb.hidden = false;
      var why = $('[data-fallback-reason]', fb);
      if (why && reason) why.textContent = reason;
    }
    frame.setAttribute('data-preview-state', 'fallback');
  }
  function loadFrame(frame) {
    if (frame.getAttribute('data-mode') !== 'iframe' || frame._loading) return;
    var iframe = $('iframe', frame);
    if (!iframe) return;
    frame._loading = true;
    if (navigator.onLine === false) { showFallback(frame, 'You appear to be offline — the live preview can’t load.'); return; }
    var timer = setTimeout(function () {
      showFallback(frame, 'The live site took too long to respond.');
    }, parseInt(frame.getAttribute('data-timeout'), 10) || IFRAME_TIMEOUT);
    iframe.addEventListener('load', function () {
      clearTimeout(timer);
      if (frame.getAttribute('data-preview-state') === 'fallback') return;
      var state = $('.frame-state', frame);
      if (state) state.hidden = true;
      var interact = $('[data-interact]', frame);
      if (interact) interact.hidden = false;
      frame.setAttribute('data-preview-state', 'live');
    });
    iframe.addEventListener('error', function () { clearTimeout(timer); showFallback(frame, 'The live preview failed to load.'); });
    fitFrame(frame);
    iframe.src = iframe.getAttribute('data-src');
  }
  function setInteractive(frame, on) {
    var btn = $('[data-interact]', frame), iframe = $('iframe', frame);
    frame.classList.toggle('is-interactive', on);
    if (btn) { btn.setAttribute('aria-pressed', on ? 'true' : 'false'); btn.textContent = on ? 'Done' : 'Interact'; }
    if (iframe) iframe.tabIndex = on ? 0 : -1;
    if (on && iframe) iframe.focus({ preventScroll: true });   // never let focus scroll the deck
  }
  var frames = $$('[data-preview]', deckEl);
  frames.forEach(function (frame) {
    var btn = $('[data-interact]', frame);
    if (btn) btn.addEventListener('click', function () { setInteractive(frame, !frame.classList.contains('is-interactive')); });
  });
  window.addEventListener('resize', function () { frames.forEach(fitFrame); });
  if (window.ResizeObserver) {
    var ro = new ResizeObserver(function (entries) { entries.forEach(function (e) { fitFrame(e.target.closest('[data-preview]')); }); });
    frames.forEach(function (f) { var v = $('.frame-view', f); if (v) ro.observe(v); });
  }

  /* Only the active screen and its neighbours load (lazy, battery-friendly).
     Leaving a screen ends "interact" mode so previews never hijack navigation. */
  var screens = $$(':scope > .screen', deckEl);
  // Previews start only after the page itself has loaded, so a slow live site
  // never delays this page's load event.
  function afterLoad(fn) {
    if (document.readyState === 'complete') fn();
    else window.addEventListener('load', fn, { once: true });
  }
  function onChange(i) {
    screens.forEach(function (s, k) {
      var f = $('[data-preview]', s);
      if (!f) return;
      if (Math.abs(k - i) <= 1) afterLoad(function () { loadFrame(f); });
      if (k !== i) setInteractive(f, false);
    });
  }
  var deck = new S.Deck(deckEl, {
    onChange: onChange,
    active: function () { return scroller.scrollTop < showcase.offsetHeight / 2; }
  });
  deckEl._deck = deck;
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    frames.forEach(function (f) { if (f.classList.contains('is-interactive')) { setInteractive(f, false); $('[data-interact]', f).focus({ preventScroll: true }); } });
  });

  /* ── More Projects reveal & return snap ────────────────────────────── */
  if (!archive || !toggle) return;
  var smooth = function () { return S.motion.reduced ? 'auto' : 'smooth'; };
  var archiveTop = function () { return archive.offsetTop; };

  function openArchive(opts) {
    opts = opts || {};
    archive.hidden = false;
    scroller.classList.remove('is-locked');
    toggle.setAttribute('aria-expanded', 'true');
    if (history.replaceState && location.pathname !== toggle.getAttribute('href')) {
      history.replaceState(null, '', toggle.getAttribute('href'));
    }
    if (opts.scroll !== false) {
      scroller.scrollTo({ top: archiveTop(), behavior: opts.instant ? 'auto' : smooth() });
    }
    if (opts.focus) $('#more-title').focus({ preventScroll: true });
  }
  function backToLive() {
    scroller.scrollTo({ top: 0, behavior: smooth() });
    var heading = $('.screen-heading', screens[deck.index] || screens[0]);
    if (heading) { if (!heading.hasAttribute('tabindex')) heading.setAttribute('tabindex', '-1'); heading.focus({ preventScroll: true }); }
  }
  toggle.addEventListener('click', function (e) {
    e.preventDefault();
    openArchive({ focus: true });
  });
  var back = $('[data-back-to-live]');
  if (back) back.addEventListener('click', function (e) { e.preventDefault(); backToLive(); });

  // Settle any position between the two snap points: upward motion returns to the
  // live screen, downward motion lands on the archive. Inside the archive, scrolling
  // is free (no snap trap) so its full length and end are reachable.
  var lastY = scroller.scrollTop, settleTimer = null, dir = 0;
  function settle() {
    var y = scroller.scrollTop, top = archiveTop();
    if (archive.hidden || y <= 1 || y >= top - 1) return;
    scroller.scrollTo({ top: dir < 0 ? 0 : top, behavior: smooth() });
  }
  scroller.addEventListener('scroll', function () {
    var y = scroller.scrollTop;
    if (y !== lastY) dir = y < lastY ? -1 : 1;
    lastY = y;
    clearTimeout(settleTimer);
    settleTimer = setTimeout(settle, 140);
  }, { passive: true });
  if ('onscrollend' in window) scroller.addEventListener('scrollend', function () { clearTimeout(settleTimer); settle(); });

  // Wheel/trackpad up at the very top of the archive -> snap back to the live screen.
  scroller.addEventListener('wheel', function (e) {
    if (archive.hidden || e.deltaY >= 0 || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    var y = scroller.scrollTop, top = archiveTop();
    if (y > top + 2 || y <= 1) return;
    e.preventDefault();
    dir = -1;
    scroller.scrollTo({ top: 0, behavior: smooth() });
  }, { passive: false });
  // Keyboard: PageUp / Home at the archive top also returns.
  scroller.addEventListener('keydown', function (e) {
    if (archive.hidden || (e.key !== 'PageUp' && e.key !== 'ArrowUp')) return;
    if (Math.abs(scroller.scrollTop - archiveTop()) > 2) return;
    e.preventDefault(); backToLive();
  });

  // Returning from a project detail page: restore the archive + the selected card.
  var params = new URLSearchParams(location.search);
  var from = params.get('from');
  var saved = null;
  try { saved = JSON.parse(sessionStorage.getItem('sw-projects') || 'null'); } catch (e) {}
  if (!archive.hidden || from) {
    openArchive({ scroll: false });
    var card = from && document.getElementById('card-' + from);
    requestAnimationFrame(function () {
      if (card) {
        scroller.scrollTop = archiveTop();
        card.scrollIntoView({ block: 'center' });
        card.classList.add('is-target');
        card.focus({ preventScroll: true });
      } else if (saved && saved.path === location.pathname && saved.y > 0) {
        scroller.scrollTop = saved.y;
      } else {
        scroller.scrollTop = archiveTop();
        $('#more-title').focus({ preventScroll: true });
      }
    });
  }
  $$('.mini-card', archive).forEach(function (a) {
    a.addEventListener('click', function () {
      try { sessionStorage.setItem('sw-projects', JSON.stringify({ path: location.pathname, y: scroller.scrollTop })); } catch (e) {}
    });
  });
})();
