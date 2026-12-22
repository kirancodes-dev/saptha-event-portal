/* "How this page works" (UPG-561): open on someone's first visit to a page,
   folded after that. Remembers per page in this browser only. */
(function () {
  var box = document.querySelector('details.page-help[data-page-help]');
  if (!box) return;
  var key = 'se-help-seen:' + box.getAttribute('data-page-help');
  var seen = null;
  try { seen = window.localStorage.getItem(key); } catch (e) { seen = '1'; }
  if (!seen) {
    box.open = true;
    try { window.localStorage.setItem(key, '1'); } catch (e) { /* private mode */ }
  }
})();
