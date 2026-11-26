/* Project detail: gallery lightbox (keyboard: ←/→ to step, Esc to close). */
(function () {
  'use strict';
  var S = window.Swipas;
  var dlg = document.getElementById('lightbox');
  var triggers = S.$$('[data-lightbox]');
  if (!dlg || !triggers.length) return;
  var img = document.getElementById('lightbox-img');
  var count = document.getElementById('lightbox-count');
  var idx = 0;

  function show(i) {
    idx = (i + triggers.length) % triggers.length;
    var t = triggers[idx];
    img.src = t.getAttribute('data-lightbox');
    img.alt = (t.querySelector('img') || {}).alt || '';
    count.textContent = 'Image ' + (idx + 1) + ' of ' + triggers.length;
  }
  triggers.forEach(function (t, i) {
    t.addEventListener('click', function () { show(i); S.openDialog(dlg, t); });
  });
  S.$$('[data-lb-step]', dlg).forEach(function (b) {
    b.addEventListener('click', function () { show(idx + parseInt(b.getAttribute('data-lb-step'), 10)); });
  });
  dlg.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') { e.preventDefault(); show(idx + 1); }
    if (e.key === 'ArrowLeft') { e.preventDefault(); show(idx - 1); }
  });
})();
