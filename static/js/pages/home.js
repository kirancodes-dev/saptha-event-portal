/* Home page refresh (UPG-604).
   1. "Coming up" items say how soon each event is: Today, Tomorrow, In 5 days.
   2. While a match is live, the "Live now" strip re-reads the home page every
      30 seconds and swaps in the new scores. No polling when nothing is live,
      when the tab is hidden, or once the strip is gone; failures stay quiet. */
(function () {
  'use strict';

  function dayDiff(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
    if (!m) return null;
    var then = new Date(+m[1], +m[2] - 1, +m[3]);
    var now = new Date();
    var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.round((then - today) / 86400000);
  }

  function countdownText(days) {
    if (days === null || days < 0) return '';
    if (days === 0) return 'Today';
    if (days === 1) return 'Tomorrow';
    if (days < 14) return 'In ' + days + ' days';      // the same words as the event's own page
    return '';
  }

  function initStartChips(root) {
    (root || document).querySelectorAll('[data-starts]').forEach(function (el) {
      var text = countdownText(dayDiff(el.getAttribute('data-starts')));
      el.textContent = text;
      el.classList.toggle('is-soon', text === 'Today' || text === 'Tomorrow');
      el.hidden = !text;
    });
  }

  var REFRESH_MS = 30000;
  var timer = null;

  function refreshLive() {
    var strip = document.getElementById('live-now');
    if (!strip || strip.getAttribute('data-live') !== 'true' || !window.fetch || !window.DOMParser) return;
    if (document.hidden) { schedule(); return; }
    var ask = window.SEDirect ? window.SEDirect.fetch : window.fetch.bind(window);   // UPG-795
    ask('/?part=live', { credentials: 'same-origin', headers: { 'Accept': 'text/html' } })
      .then(function (r) { return r.ok ? r.text() : null; })
      .then(function (html) {
        if (!html) return schedule();
        var doc = new DOMParser().parseFromString(html, 'text/html');
        var fresh = doc.getElementById('live-now');
        if (!fresh) {                       // nothing live or on court today any more
          strip.setAttribute('data-live', 'false');
          var note = document.getElementById('live-now-note');
          if (note) note.textContent = 'Nothing is live right now.';
          return;
        }
        var list = strip.querySelector('.live-strip__list');
        var freshList = fresh.querySelector('.live-strip__list');
        if (list && freshList) list.innerHTML = freshList.innerHTML;
        strip.setAttribute('data-live', fresh.getAttribute('data-live') || 'false');
        schedule();
      })
      .catch(function () { schedule(); });
  }

  function schedule() {
    clearTimeout(timer);
    var strip = document.getElementById('live-now');
    if (strip && strip.getAttribute('data-live') === 'true') timer = setTimeout(refreshLive, REFRESH_MS);
  }

  document.addEventListener('DOMContentLoaded', function () {
    initStartChips();
    schedule();
  });
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) { clearTimeout(timer); refreshLive(); }
  });

  window.SE_HOME = { dayDiff: dayDiff, countdownText: countdownText };
})();
