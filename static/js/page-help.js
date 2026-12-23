/* "How this page works" (UPG-561): open on someone's first visit to a page,
   folded after that; on a phone it starts folded when it is above the page. Remembers per page in this browser only. */
(function () {
  var box = document.querySelector('details.page-help[data-page-help]');
  if (!box) return;
  var key = 'se-help-seen:' + box.getAttribute('data-page-help');
  var seen = null;
  try { seen = window.localStorage.getItem(key); } catch (e) { seen = '1'; }
  if (!seen) {
    // At the top of a page on a phone it stays folded, so the page's own work is
    // what opens first (UPG-774). Under the work, as on the scoring pages, it opens.
    box.open = !!box.closest('[data-help-below]') || !window.matchMedia('(max-width: 767.98px)').matches;
    try { window.localStorage.setItem(key, '1'); } catch (e) { /* private mode */ }
  }
})();
