/* A page that shows something live brings itself up to date without loading again
   (UPG-795): every few seconds it asks for itself and puts in what changed. What
   someone opened, typed into a filter or moved sideways stays as they left it, and
   nothing changes under them while they type or select text. Hidden tabs wait.
   <meta name="page-refresh" content="20"> says how often; when the fresh page has
   none, nothing is live any more and it stops (services_website.py, direct.js). */
(function () {
  'use strict';
  var meta = document.querySelector('meta[name="page-refresh"]');
  var main = document.getElementById('main-content');
  if (!meta || !main || !window.SEDirect || !window.DOMParser) { return; }
  var every = Math.max(5, parseInt(meta.getAttribute('content'), 10) || 20) * 1000;
  var path = window.location.pathname + window.location.search;
  var KEEP = ['details.page-help', '.share-strip-wrap'];      // other scripts hold on to these
  var last = '', timer = null, busy = false, askedAt = Date.now(), over = false;

  function all(root, selector) { return Array.prototype.slice.call(root.querySelectorAll(selector)); }

  function inUse() {
    var at = document.activeElement;
    if (at && main.contains(at) && /^(INPUT|SELECT|TEXTAREA)$/.test(at.tagName)) { return true; }
    var picked = window.getSelection && window.getSelection();
    return !!picked && !picked.isCollapsed && main.contains(picked.anchorNode);
  }

  function foldKey(el, i) { return el.getAttribute('data-team-player-list') || el.id || 'no-' + i; }

  function show(fresh) {
    var kept = {};
    KEEP.forEach(function (what) { kept[what] = all(main, what); });
    var open = {}, typed = [], sideways = [];
    all(main, 'details').forEach(function (el, i) { open[foldKey(el, i)] = el.open; });
    all(main, '.table-filter input').forEach(function (el) { typed.push(el.value); });
    all(main, '.table-responsive').forEach(function (el) { sideways.push(el.scrollLeft); });
    var focus = document.activeElement && main.contains(document.activeElement) ? document.activeElement.getAttribute('href') : null;

    main.innerHTML = fresh.innerHTML;

    KEEP.forEach(function (what) {
      all(main, what).forEach(function (el, i) { if (kept[what][i]) { el.replaceWith(kept[what][i]); } });
    });
    all(main, 'details').forEach(function (el, i) { var k = foldKey(el, i); if (k in open) { el.open = open[k]; } });
    if (window.SE_LiveFilter) { window.SE_LiveFilter.setupTables(main); }
    all(main, '.table-filter input').forEach(function (el, i) {
      if (typed[i]) { el.value = typed[i]; el.dispatchEvent(new Event('input')); }
    });
    all(main, '.table-responsive').forEach(function (el, i) { if (sideways[i]) { el.scrollLeft = sideways[i]; } });
    if (focus) {
      var same = all(main, 'a[href]').filter(function (a) { return a.getAttribute('href') === focus; })[0];
      if (same) { same.focus({ preventScroll: true }); }
    }
  }

  function page(r) {
    if (!r.ok) { throw new Error(r.status); }
    return r.text();
  }

  function round() {
    clearTimeout(timer);
    if (over || busy) { return; }
    if (document.hidden || inUse()) { timer = setTimeout(round, document.hidden ? every : 3000); return; }
    busy = true;
    askedAt = Date.now();
    window.SEDirect.fetch(path, { credentials: 'same-origin', headers: { Accept: 'text/html' } })
      .then(page)
      // A page only its organisers can see yet: ask as the person who is signed in
      .catch(function () { return window.fetch(path, { credentials: 'same-origin' }).then(page); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        var fresh = doc.getElementById('main-content');
        if (!fresh) { return; }
        over = !doc.querySelector('meta[name="page-refresh"]');
        if (inUse()) { over = false; return; }
        if (fresh.innerHTML !== last) { last = fresh.innerHTML; show(fresh); }
        document.dispatchEvent(new CustomEvent('se:kept-fresh'));
      })
      .catch(function () { /* what is shown stays; the next round asks again */ })
      .then(function () { busy = false; if (!over) { timer = setTimeout(round, every); } });
  }

  document.addEventListener('visibilitychange', function () {
    if (!document.hidden && Date.now() - askedAt >= every) { round(); }
  });
  timer = setTimeout(round, every);
})();
