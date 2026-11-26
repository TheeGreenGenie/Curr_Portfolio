/* Landing page (two vertical screens): the moving Swipas identity, then three link tabs.
   Handles colorway auto-rotation, motion control, signature redraw, the 3D upgrade
   (the flat poster is only shown when 3D is not used), and keyboard screen stepping. */
(function () {
  'use strict';
  var S = window.Swipas, root = document.documentElement;
  var scroller = document.getElementById('landing-scroller');
  var identity = document.getElementById('swipas');
  var explore = document.getElementById('explore');
  var stage = identity && identity.querySelector('[data-identity]');
  var toggle = document.querySelector('[data-motion-toggle]');
  var redrawBtn = document.querySelector('[data-redraw]');
  var scene = null;
  var onIdentity = true;
  var REDRAW_DELAY = 2500;            // ink vanishes, then is rewritten 2.5 s later

  function smooth() { return S.motion.reduced ? 'auto' : 'smooth'; }

  /* ── Which screen is showing ──────────────────────────────────────── */
  function setOnIdentity(v) {
    onIdentity = v;
    if (v && !S.motion.reduced) S.color.startRotation(); else S.color.stopRotation();
    if (scene) scene.setVisible(v);
  }
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { setOnIdentity(e.intersectionRatio >= 0.5); });
    }, { root: scroller, threshold: [0, 0.5, 1] }).observe(identity);
  }

  /* Keyboard: step between the two screens (the page itself never scrolls). */
  document.addEventListener('keydown', function (e) {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || document.querySelector('dialog[open]')) return;
    var t = e.target.tagName;
    if (t === 'INPUT' || t === 'TEXTAREA') return;
    var down = e.key === 'ArrowDown' || e.key === 'PageDown' || (e.key === ' ' && t !== 'BUTTON' && t !== 'A');
    var up = e.key === 'ArrowUp' || e.key === 'PageUp';
    if (down && onIdentity) {
      e.preventDefault();
      scroller.scrollTo({ top: explore.offsetTop, behavior: smooth() });
      document.getElementById('explore-title').focus({ preventScroll: true });
    } else if (up && !onIdentity) {
      e.preventDefault();
      scroller.scrollTo({ top: 0, behavior: smooth() });
    }
  });
  var cue = identity.querySelector('.scroll-cue');
  if (cue) cue.addEventListener('click', function (e) {
    e.preventDefault();
    scroller.scrollTo({ top: explore.offsetTop, behavior: smooth() });
    document.getElementById('explore-title').focus({ preventScroll: true });
  });

  /* Link tabs preview their destination's colour. */
  S.$$('.link-tab', explore).forEach(function (a) {
    var cw = a.getAttribute('data-colorway');
    a.addEventListener('pointerenter', function () { S.color.set(cw); });
    a.addEventListener('focus', function () { S.color.set(cw); });
  });

  /* ── Motion control ───────────────────────────────────────────────── */
  function syncMotion() {
    if (toggle) {
      toggle.hidden = S.motion.systemReduced;
      toggle.setAttribute('aria-pressed', S.motion.paused ? 'true' : 'false');
      toggle.textContent = S.motion.paused ? 'Play motion' : 'Pause motion';
    }
    setOnIdentity(onIdentity);
    if (scene) scene.setAnimated(!S.motion.reduced);
  }
  if (toggle) toggle.addEventListener('click', function () { S.motion.setPaused(!S.motion.paused); });
  document.addEventListener('swipas:motion', syncMotion);
  syncMotion();

  /* ── Poster (fallback) signature: tap to make the ink vanish and rewrite ── */
  var ink = stage.querySelector('.sw-poster-ink');
  var posterTimer = null;
  function redrawPoster() {
    clearTimeout(posterTimer);
    identity.classList.remove('sw-writing');
    identity.classList.add('sw-ink-out');
    posterTimer = setTimeout(function () {
      identity.classList.remove('sw-ink-out');
      void identity.offsetWidth;                      // restart the CSS writing animation
      if (!S.motion.reduced) identity.classList.add('sw-writing');
    }, REDRAW_DELAY);
  }
  if (ink) ink.addEventListener('click', function () { if (!scene) redrawPoster(); });
  if (redrawBtn) redrawBtn.addEventListener('click', function () { if (scene) scene.redraw(); else redrawPoster(); });

  /* ── 3D upgrade ───────────────────────────────────────────────────── */
  function usePoster(reason) {
    root.classList.remove('sw-3d-pending');
    identity.setAttribute('data-render', reason || 'poster');
    if (!S.motion.reduced) identity.classList.add('sw-writing');
  }
  if (!root.classList.contains('sw-3d-pending')) { usePoster('poster'); return; }
  identity.setAttribute('data-render', 'loading-3d');
  // Never leave the stage empty: if 3D isn't up within 10 s (slow CDN/GPU), show the poster;
  // a late 3D start still takes over afterwards.
  var giveUp = setTimeout(function () { if (!scene) usePoster('poster-timeout'); }, 10000);

  import(stage.getAttribute('data-module')).then(function (mod) {
    return mod.start(stage, {
      signature: stage.getAttribute('data-signature'),
      timeMap: stage.getAttribute('data-time-map'),
      lettering: stage.getAttribute('data-lettering'),
      colorway: S.color.current,
      redrawDelay: REDRAW_DELAY,
      onFallback: function (reason) { scene = null; usePoster('poster-' + reason); }
    });
  }).then(function (ctrl) {
    clearTimeout(giveUp);
    scene = ctrl;
    identity.classList.remove('sw-writing');
    root.classList.remove('sw-3d-pending');
    identity.classList.add('is-3d');
    identity.setAttribute('data-render', '3d');
    scene.setVisible(onIdentity);
    scene.setAnimated(!S.motion.reduced);
  }).catch(function (err) {
    usePoster('poster');
    if (window.console) console.warn('Swipas 3D unavailable, showing poster:', err && err.message);
  });
})();
