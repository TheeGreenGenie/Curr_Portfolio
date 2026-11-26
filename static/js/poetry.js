/* Poetry pages: restart confirmation and key-form niceties. All rules are
   enforced on the server; nothing here is needed for the flow to work. */
(function () {
  'use strict';
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (!window.confirm(form.getAttribute('data-confirm'))) e.preventDefault();
    });
  });

  var input = document.getElementById('key-input');
  if (!input) return;
  var form = input.form;
  input.addEventListener('input', function () {
    if (input.getAttribute('aria-invalid') === 'true') input.removeAttribute('aria-invalid');
  });
  form.addEventListener('submit', function (e) {
    if (!input.value.trim()) { e.preventDefault(); input.setAttribute('aria-invalid', 'true'); input.focus(); return; }
    var btn = form.querySelector('[type="submit"]');
    if (form.dataset.sent) { e.preventDefault(); return; }   // no double submits
    form.dataset.sent = '1';
    if (btn) btn.setAttribute('aria-disabled', 'true');
  });
  // After a failed attempt the server redirects to #key-input, which browsers focus
  // natively. Reinforce it once everything has loaded (fragment focus can be lost to
  // late layout); the error itself is announced via role="alert".
  if (input.getAttribute('aria-invalid') === 'true') {
    window.addEventListener('load', function () {
      // blur() first: WebKit can report fragment focus without accepting typing.
      input.blur();
      input.focus();
    }, { once: true });
  }
})();

/* Bookshelf: hovering or focusing a book previews its Swipas colour. */
(function () {
  'use strict';
  if (!window.Swipas) return;
  document.querySelectorAll('.shelf-item').forEach(function (item) {
    var cw = item.getAttribute('data-colorway');
    var target = item.querySelector('.book');
    ['pointerenter', 'focusin'].forEach(function (ev) {
      item.addEventListener(ev, function () { window.Swipas.color.set(cw); });
    });
    if (target && item.classList.contains('is-locked')) {
      target.addEventListener('click', function () { item.querySelector('.book-meta .state').animate(
        [{ transform: 'translateX(0)' }, { transform: 'translateX(-4px)' }, { transform: 'translateX(4px)' }, { transform: 'translateX(0)' }],
        { duration: 300 }); });
    }
  });
})();
