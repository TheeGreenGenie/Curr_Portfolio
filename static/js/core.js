/* ==========================================================================
   Swipas core — loaded on every page.
     Swipas.color   colorway engine (one 2.5 s transition; events feed the 3D scene)
     Swipas.motion  reduced-motion / user pause state
     Swipas.Deck    horizontal snap-deck (touch, trackpad, wheel, keyboard, focus)
   ========================================================================== */
(function () {
  'use strict';

  var root = document.documentElement;
  var DURATION = 2500;                                   // must match --dur-color
  var Swipas = window.Swipas = window.Swipas || {};

  function $(sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); }
  function store(key, val) {
    try { if (val === undefined) return localStorage.getItem(key); localStorage.setItem(key, val); } catch (e) { return null; }
  }
  Swipas.$ = $; Swipas.$$ = $$;

  /* easeInOutCubic — identical curve to CSS cubic-bezier(.65,0,.35,1) used by --ease-color */
  Swipas.ease = function (t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };

  /* ── Motion preference ─────────────────────────────────────────────── */
  var mq = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : null;
  Swipas.motion = {
    get systemReduced() { return !!(mq && mq.matches); },
    get paused() { return store('sw-motion') === 'paused'; },
    get reduced() { return this.systemReduced || this.paused; },
    get lowPower() { return root.classList.contains('sw-low-power'); },
    setPaused: function (p) {
      store('sw-motion', p ? 'paused' : 'playing');
      root.classList.toggle('sw-reduce-motion', this.reduced);
      document.dispatchEvent(new CustomEvent('swipas:motion', { detail: { reduced: this.reduced } }));
    }
  };
  if (mq && mq.addEventListener) mq.addEventListener('change', function () {
    root.classList.toggle('sw-reduce-motion', Swipas.motion.reduced);
    document.dispatchEvent(new CustomEvent('swipas:motion', { detail: { reduced: Swipas.motion.reduced } }));
  });

  /* ── Colorways ─────────────────────────────────────────────────────── */
  var palette = {};
  try { palette = JSON.parse($('#sw-colorways').textContent); } catch (e) {}
  var order = Object.keys(palette);
  var themeMeta = $('meta[name="theme-color"]');
  var rotateTimer = null;

  Swipas.color = {
    duration: DURATION,
    palette: palette,
    order: order,
    current: root.getAttribute('data-colorway') || 'black',
    set: function (name) {
      if (!palette[name] || name === this.current) return;
      var from = this.current;
      this.current = name;
      root.setAttribute('data-colorway', name);
      if (themeMeta) themeMeta.setAttribute('content', palette[name].bg);
      document.dispatchEvent(new CustomEvent('swipas:colorway', {
        detail: { from: from, to: name, fromColors: palette[from], toColors: palette[name],
                  duration: DURATION, start: performance.now() }
      }));
    },
    next: function () {
      var i = order.indexOf(this.current);
      this.set(order[(i + 1) % order.length]);
    },
    /* Landing auto-rotation: hold 5 s, then a 2.5 s transition. Off for reduced motion. */
    startRotation: function () {
      this.stopRotation();
      if (Swipas.motion.reduced) return;
      var self = this;
      rotateTimer = setInterval(function () {
        if (!document.hidden) self.next();
      }, 5000 + DURATION);
    },
    stopRotation: function () { clearInterval(rotateTimer); rotateTimer = null; },
    get rotating() { return !!rotateTimer; }
  };

  /* ── Dialogs (menu, lists, lightbox) ───────────────────────────────── */
  var lastOpener = null;
  Swipas.openDialog = function (dlg, opener) {
    if (!dlg) return;
    lastOpener = opener || document.activeElement;
    if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    var first = $('[autofocus], [data-close-dialog], a, button', dlg);
    if (first) first.focus();
  };
  function closeDialog(dlg) {
    if (typeof dlg.close === 'function') dlg.close(); else dlg.removeAttribute('open');
  }
  document.addEventListener('click', function (e) {
    var closer = e.target.closest('[data-close-dialog]');
    if (closer) { closeDialog(closer.closest('dialog')); return; }
    var dlg = e.target.tagName === 'DIALOG' ? e.target : null;
    if (dlg) closeDialog(dlg);                       // click on the backdrop
  });
  document.addEventListener('close', function (e) {
    if (e.target.tagName === 'DIALOG' && lastOpener && document.contains(lastOpener)) {
      lastOpener.focus({ preventScroll: true });
    }
    lastOpener = null;
  }, true);
  /* Close without returning focus to the opener (the caller moves focus itself). */
  Swipas.closeDialogTo = function (dlg, then) {
    lastOpener = null;
    var done = function () { dlg.removeEventListener('close', done); then(); };
    dlg.addEventListener('close', done);
    closeDialog(dlg);
  };

  var menuBtn = $('#sw-menu-open');
  if (menuBtn) menuBtn.addEventListener('click', function () { Swipas.openDialog($('#sw-menu'), menuBtn); });

  /* ── Flash messages ────────────────────────────────────────────────── */
  $$('[data-dismiss-flash]').forEach(function (b) {
    b.addEventListener('click', function () { b.closest('.flash').remove(); });
  });

  /* ── Contact: build mailto: only in the browser (anti-scrape) ──────── */
  $$('[data-email]').forEach(function (a) {
    var addr = a.getAttribute('data-email-user') + '@' + a.getAttribute('data-email-domain');
    a.href = 'mailto:' + addr;
    a.setAttribute('aria-label', 'Email ' + addr + ' (opens your email app)');
    var out = a.getAttribute('data-email-show');
    if (out) { var el = document.getElementById(out); if (el) el.textContent = addr; }
  });

  /* ── Copy buttons ──────────────────────────────────────────────────── */
  $$('[data-copy]').forEach(function (btn) {
    btn.hidden = false;
    btn.addEventListener('click', function () {
      var src = document.getElementById(btn.getAttribute('data-copy'));
      var text = src ? src.textContent.trim() : '';
      var done = function () {
        var label = btn.textContent; btn.textContent = 'Copied';
        setTimeout(function () { btn.textContent = label; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () {});
    });
  });

  /* ── Deck ──────────────────────────────────────────────────────────── */
  function isTyping(el) {
    if (!el) return false;
    var tag = el.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || tag === 'IFRAME' || el.isContentEditable;
  }
  function canScrollY(el, stop, dy) {
    for (; el && el !== stop && el !== document.body; el = el.parentElement) {
      var cs = getComputedStyle(el);
      if (!/(auto|scroll)/.test(cs.overflowY) || el.scrollHeight <= el.clientHeight + 1) continue;
      if (dy > 0 && el.scrollTop + el.clientHeight < el.scrollHeight - 1) return true;
      if (dy < 0 && el.scrollTop > 0) return true;
    }
    return false;
  }

  function Deck(el, opts) {
    this.el = el;
    this.opts = opts || {};
    this.screens = $$(':scope > .screen', el);
    this.controls = this.opts.controls || (el.id ? $('[data-deck-controls="' + el.id + '"]') : null);
    this.status = this.controls ? $('[data-deck-status]', this.controls.parentNode) : null;
    this.index = -1;
    this.pendingFocus = false;
    this.wheelLockUntil = 0;
    this.wheelAcc = 0;
    this.init();
  }
  Deck.prototype.init = function () {
    var self = this, el = this.el;
    var n = this.screens.length;
    // The deck is a keyboard-reachable region even when a screen has no links of its own.
    if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
    el.setAttribute('role', 'region');
    if (!el.hasAttribute('aria-label')) el.setAttribute('aria-label', (this.controls && this.controls.getAttribute('aria-label') || 'Screens') + ' — use the left and right arrow keys');
    this.screens.forEach(function (s, i) {
      s.setAttribute('role', 'group');
      s.setAttribute('aria-roledescription', 'screen');
      if (!s.getAttribute('aria-label')) {
        var h = $('.screen-heading', s);
        s.setAttribute('aria-label', (i + 1) + ' of ' + n + (h ? ': ' + h.textContent.trim() : ''));
      }
    });
    if (this.controls) this.buildControls();

    // Settle only when the deck rests exactly on a snap point (mandatory snapping
    // guarantees it will); a pause mid-animation on a slow device is not a stop.
    var settle = null;
    function trySettle() {
      var i = self.measure();
      if (Math.abs(el.scrollLeft - self.pos(i)) > 1.5) { settle = setTimeout(trySettle, 120); return; }
      self.commit(i);
    }
    el.addEventListener('scroll', function () {
      clearTimeout(settle);
      settle = setTimeout(trySettle, 90);
    }, { passive: true });
    if ('onscrollend' in window) el.addEventListener('scrollend', function () { clearTimeout(settle); trySettle(); });

    el.addEventListener('wheel', function (e) { self.onWheel(e); }, { passive: false });
    if (this.opts.keyboard !== false) document.addEventListener('keydown', function (e) { self.onKey(e); });

    var lastW = el.getBoundingClientRect().width;
    window.addEventListener('resize', function () {
      var w = el.getBoundingClientRect().width;
      if (w === lastW) return;
      lastW = w;
      el.scrollTo({ left: self.pos(self.index), behavior: 'auto' });
    });

    // In-page links to another screen (#id) move the deck deterministically.
    window.addEventListener('hashchange', function () {
      var id = decodeURIComponent(location.hash.slice(1));
      var k = self.screens.findIndex(function (s) { return s.id === id; });
      if (k >= 0 && k !== self.index) self.go(k, { focus: true, instant: true });
    });

    // Initial screen: #hash (screen id) > data-initial > 0
    var start = 0;
    var hash = decodeURIComponent((location.hash || '').slice(1));
    var byHash = hash ? this.screens.findIndex(function (s) { return s.id === hash; }) : -1;
    if (byHash >= 0) start = byHash;
    else if (el.hasAttribute('data-initial')) start = parseInt(el.getAttribute('data-initial'), 10) || 0;
    el.scrollLeft = this.pos(start);
    this.commit(start, true);
  };
  // A screen's true scroll position. Screens can be fractional pixels wide (browser
  // zoom, Windows display scaling, a browser sidebar), so index × clientWidth (an
  // integer) drifts a little further off with every screen.
  Deck.prototype.pos = function (i) {
    var s = this.screens[i];
    if (!s) return 0;
    return s.getBoundingClientRect().left - this.el.getBoundingClientRect().left + this.el.scrollLeft;
  };
  Deck.prototype.measure = function () {
    var x = this.el.scrollLeft, best = 0, bestD = Infinity;
    for (var k = 0; k < this.screens.length; k++) {
      var d = Math.abs(this.pos(k) - x);
      if (d < bestD) { bestD = d; best = k; }
    }
    return best;
  };
  Deck.prototype.go = function (i, opts) {
    opts = opts || {};
    i = Math.max(0, Math.min(this.screens.length - 1, i));
    this.pendingFocus = !!opts.focus;
    this.pending = i;                                         // target while a smooth scroll runs
    var behavior = Swipas.motion.reduced || opts.instant ? 'auto' : 'smooth';
    this.el.scrollTo({ left: this.pos(i), behavior: behavior });
    if (behavior === 'auto' || i === this.index) { this.commit(i); return; }
    // Clicks never depend on the browser reporting that scrolling settled: the
    // controls show the target at once, and the move is committed regardless.
    if (this.controls) this.syncControls(i);
    // Backstop: once the scroll has visibly stopped (or after 3 s), finish the move
    // even if the browser never reports that scrolling settled.
    var self = this, lastX = NaN, started = performance.now();
    clearTimeout(this.goTimer);
    (function check() {
      self.goTimer = setTimeout(function () {
        if (self.pending !== i) return;                     // already committed, or re-targeted
        var x = self.el.scrollLeft;
        if (x !== lastX && performance.now() - started < 3000) { lastX = x; check(); return; }
        if (Math.abs(x - self.pos(i)) > 1.5) self.el.scrollTo({ left: self.pos(i), behavior: 'auto' });
        self.commit(i);
      }, 250);
    })();
  };
  Deck.prototype.commit = function (i, initial) {
    var self = this;
    // Commits happen once scrolling has settled, so any in-flight target is resolved.
    this.pending = null;
    var changed = i !== this.index;
    var prev = this.index;
    this.index = i;
    var screen = this.screens[i];
    var active = document.activeElement;
    var focusWasInside = active && this.el.contains(active) && !screen.contains(active);
    this.screens.forEach(function (s, k) {
      if (k === i) { s.removeAttribute('inert'); s.removeAttribute('aria-hidden'); }
      else { s.setAttribute('inert', ''); }
    });
    if (this.controls) this.syncControls();
    if (changed) {
      if (!initial && screen.id && history.replaceState) history.replaceState(null, '', '#' + screen.id);
      var cw = screen.getAttribute('data-colorway');
      if (cw && cw !== 'auto') Swipas.color.set(cw);
      if (this.status && !initial) this.status.textContent = screen.getAttribute('aria-label');
      if (this.opts.onChange) this.opts.onChange(i, screen, prev, !!initial);
    }
    // Deterministic focus: keyboard/controls navigation, or focus stranded in an inert screen.
    if (!initial && (this.pendingFocus || focusWasInside)) {
      var target = $('.screen-heading', screen) || screen;
      if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
      target.focus({ preventScroll: true });
    }
    this.pendingFocus = false;
  };
  Deck.prototype.onWheel = function (e) {
    if (e.ctrlKey) return;                                   // pinch-zoom
    var dx = e.deltaX, dy = e.deltaY;
    if (Math.abs(dx) >= Math.abs(dy)) return;                // horizontal trackpad: native snap
    if (canScrollY(e.target, this.el, dy)) return;           // let inner panels scroll first
    var last = this.screens.length - 1;
    if ((dy > 0 && this.index >= last) || (dy < 0 && this.index <= 0)) return;  // pass through (e.g. to archive)
    e.preventDefault();
    var now = performance.now();
    var moving = this.pending !== null && this.pending !== undefined;
    if (moving || now < this.wheelLockUntil) {               // absorb inertia until the snap settles
      this.wheelLockUntil = moving ? now + 200 : Math.min(now + 260, this.wheelLockStart + 1100);
      return;
    }
    this.wheelAcc += dy * (e.deltaMode === 1 ? 32 : 1);
    if (Math.abs(this.wheelAcc) < 30) return;
    var base = (this.pending !== null && this.pending !== undefined) ? this.pending : this.index;
    this.go(base + (this.wheelAcc > 0 ? 1 : -1));
    this.wheelAcc = 0;
    this.wheelLockStart = now;
    this.wheelLockUntil = now + 650;
  };
  Deck.prototype.onKey = function (e) {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
    if (isTyping(e.target) || $('dialog[open]')) return;
    if (this.opts.active && !this.opts.active()) return;
    var map = { ArrowRight: 1, ArrowLeft: -1, PageDown: 1, PageUp: -1 };
    if (this.opts.pageKeys === false) { delete map.PageDown; delete map.PageUp; }
    var i = null;
    var base = (this.pending !== null && this.pending !== undefined) ? this.pending : this.index;
    if (e.key in map) i = base + map[e.key];
    else if (e.key === 'Home' && !canScrollY(e.target, this.el, -1)) i = 0;
    else if (e.key === 'End' && !canScrollY(e.target, this.el, 1)) i = this.screens.length - 1;
    if (i === null) return;
    if (i < 0 || i >= this.screens.length) return;
    e.preventDefault();
    this.go(i, { focus: true });
  };
  Deck.prototype.buildControls = function () {
    var self = this, c = this.controls;
    var prev = $('[data-deck-prev]', c), next = $('[data-deck-next]', c);
    var dots = $('.deck-dots', c);
    // Step from the screen already being moved to, so fast repeated clicks all count.
    function base() { return (self.pending !== null && self.pending !== undefined) ? self.pending : self.index; }
    if (prev) prev.addEventListener('click', function () { self.go(base() - 1, { focus: false }); });
    if (next) next.addEventListener('click', function () { self.go(base() + 1, { focus: false }); });
    if (dots) {
      dots.innerHTML = '';
      this.screens.forEach(function (s, i) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'deck-dot';
        var h = $('.screen-heading', s);
        b.setAttribute('aria-label', 'Go to screen ' + (i + 1) + (h ? ': ' + h.textContent.trim() : ''));
        b.addEventListener('click', function () { self.go(i, { focus: true }); });
        dots.appendChild(b);
      });
    }
    var listBtn = $('[data-deck-list-open]', c);
    var dlg = listBtn ? document.getElementById(listBtn.getAttribute('aria-controls')) : null;
    if (listBtn && dlg) {
      var ol = $('ol', dlg);
      this.screens.forEach(function (s, i) {
        var li = document.createElement('li');
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'item';
        var h = $('.screen-heading', s);
        b.innerHTML = '<span></span><span class="mono t-xs muted"></span>';
        b.firstChild.textContent = h ? h.textContent.trim() : 'Screen ' + (i + 1);
        b.lastChild.textContent = (i + 1) + ' / ' + self.screens.length;
        b.addEventListener('click', function () {
          Swipas.closeDialogTo(dlg, function () { self.go(i, { focus: true, instant: true }); });
        });
        li.appendChild(b); ol.appendChild(li);
      });
      listBtn.addEventListener('click', function () { Swipas.openDialog(dlg, listBtn); });
    }
  };
  Deck.prototype.syncControls = function (target) {
    var c = this.controls, i = target === undefined ? this.index : target, n = this.screens.length;
    var prev = $('[data-deck-prev]', c), next = $('[data-deck-next]', c);
    if (prev) prev.disabled = i <= 0;
    if (next) next.disabled = i >= n - 1;
    $$('.deck-dot', c).forEach(function (d, k) { d.setAttribute('aria-current', k === i ? 'true' : 'false'); });
    var count = $('.deck-count', c);
    if (count) count.textContent = (i + 1) + ' / ' + n;
  };
  Swipas.Deck = Deck;

  /* Auto-init decks that don't need page-specific wiring. */
  document.addEventListener('DOMContentLoaded', function () {
    $$('[data-deck="auto"]').forEach(function (el) { el._deck = new Deck(el); });
  });
})();
