/*
 * page-loading.js — the next page's shape while it is on its way (UPG-619).
 *
 * A link or a search form that opens another page of the portal starts a
 * short wait. If the page is there within WAIT_MS nothing changes; if not,
 * grey shapes cover the content until it arrives, so a tap never looks lost.
 *
 * It never shows for a file, a new tab, a link within the page, another site
 * or a click a page script handles itself. Forms that save something already
 * say "Please wait…" on their button (forms.js, UPG-26).
 *
 * It goes away when the page arrives, on Back, on Escape and after
 * GIVE_UP_MS; after SLOW_MS it says so and offers the page back.
 * data-no-loading on a link or form opts it out.
 *
 * seSkeleton(rows, words) gives the same shapes for a panel that a request
 * fills; templates use loading_rows() in includes/ui.html.
 */
(function () {
  'use strict';
  var WAIT_MS = 300;
  var SLOW_MS = 8000;
  var GIVE_UP_MS = 30000;
  // Addresses that send a file instead of a page. tests/test_page_loading.py
  // checks every route that does so against this line.
  var FILE = /\.[a-z][a-z0-9]{1,6}$|\/(?:[a-z_]*export(?:_[a-z_]+)?|download|event_report|pdf|png|bill|files?|document|photo)(?:\/|$)/i;
  var FILE_ARG = /[?&](?:format|export|download)=(?!html)/i;

  var timers = [];
  var shown = null;

  function part(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text) el.textContent = text;
    return el;
  }

  function rows(count) {
    var box = part('div', 'skeleton-rows');
    for (var i = 0; i < count; i++) {
      var row = part('div', 'skeleton-row');
      var lines = part('div');
      row.appendChild(part('div', 'skeleton skeleton-avatar'));
      lines.appendChild(part('div', 'skeleton skeleton-text'));
      lines.appendChild(part('div', 'skeleton skeleton-text'));
      row.appendChild(lines);
      box.appendChild(row);
    }
    return box;
  }

  /* The panel's placeholder as an element: replaceChildren(seSkeleton(3, 'Loading the scores…')) */
  window.seSkeleton = function (count, words) {
    var box = part('div');
    box.setAttribute('role', 'status');
    box.setAttribute('data-skeleton', '');
    box.appendChild(part('span', 'page-loading__words', words || 'Loading…'));
    var shapes = rows(count || 3);
    shapes.setAttribute('aria-hidden', 'true');
    box.appendChild(shapes);
    return box;
  };

  function hide() {
    timers.forEach(clearTimeout);
    timers = [];
    if (shown) { shown.remove(); shown = null; }
  }

  function pageColour() {
    var from = [document.querySelector('main'), document.body, document.documentElement];
    for (var i = 0; i < from.length; i++) {
      var colour = from[i] && getComputedStyle(from[i]).backgroundColor;
      if (colour && colour !== 'transparent' && !/^rgba\(.*,\s*0\)$/.test(colour)) return colour;
    }
    return '#fff';
  }

  function show() {
    if (shown) return;
    // Over the content only: the bar at the top and the menu stay where they are
    var main = document.querySelector('main') || document.body;
    var area = main.getBoundingClientRect();
    var bar = document.querySelector('.app-bar');
    var under = bar ? bar.getBoundingClientRect().bottom : 0;
    shown = part('div', 'page-loading');
    shown.setAttribute('role', 'status');
    shown.style.top = Math.max(under, area.top, 0) + 'px';
    shown.style.left = Math.max(area.left, 0) + 'px';
    shown.style.width = Math.min(area.width, window.innerWidth) + 'px';
    shown.style.bottom = '0';
    shown.style.backgroundColor = pageColour();
    shown.appendChild(part('span', 'page-loading__words', 'Loading the page…'));

    var shapes = part('div');
    shapes.setAttribute('aria-hidden', 'true');
    shapes.appendChild(part('div', 'skeleton skeleton-title page-loading__title'));
    shapes.appendChild(part('div', 'skeleton skeleton-text page-loading__sub'));
    var cards = part('div', 'page-loading__cards');
    for (var i = 0; i < 3; i++) cards.appendChild(part('div', 'skeleton skeleton-card'));
    shapes.appendChild(cards);
    shapes.appendChild(rows(5));

    var slow = part('div', 'page-loading__slow');
    slow.hidden = true;
    slow.appendChild(part('span', '', 'This is taking longer than usual.'));
    var stay = part('button', '', 'Stay on this page');
    stay.type = 'button';
    stay.addEventListener('click', function () { window.stop(); hide(); });
    slow.appendChild(stay);

    shown.appendChild(slow);
    shown.appendChild(shapes);
    document.body.appendChild(shown);
    timers.push(setTimeout(function () { slow.hidden = false; }, SLOW_MS));
    timers.push(setTimeout(hide, GIVE_UP_MS));
  }

  function start() {
    hide();
    timers.push(setTimeout(show, WAIT_MS));
  }

  function opensAPage(url) {
    if (url.origin !== location.origin || !/^https?:$/.test(url.protocol)) return false;
    if (url.hash && url.pathname === location.pathname && url.search === location.search) return false;
    return !FILE.test(url.pathname) && !FILE_ARG.test(url.search);
  }

  function here(target) { return !target || target === '_self' || target === '_top'; }

  // On window, so a page script that handles the click itself has had its turn
  window.addEventListener('click', function (e) {
    if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest && e.target.closest('a[href]');
    if (!a || !here(a.target) || a.hasAttribute('download') || a.hasAttribute('data-no-loading')) return;
    var href = a.getAttribute('href');
    if (!href || href.charAt(0) === '#') return;
    if (opensAPage(new URL(a.href, location.href))) start();
  });

  window.addEventListener('submit', function (e) {
    var form = e.target;
    var by = e.submitter;
    if (e.defaultPrevented || form.hasAttribute('data-no-loading')) return;
    var method = (by && by.getAttribute('formmethod')) || form.getAttribute('method') || 'get';
    var target = (by && by.getAttribute('formtarget')) || form.getAttribute('target');
    if (method.toLowerCase() !== 'get' || !here(target)) return;
    var url = new URL((by && by.getAttribute('formaction')) || form.getAttribute('action') || location.href, location.href);
    url.hash = '';
    new FormData(form).forEach(function (value, key) {
      if (typeof value === 'string') url.searchParams.append(key, value);
    });
    if (by && by.name) url.searchParams.append(by.name, by.value);
    if (opensAPage(url)) start();
  });

  // "Leave this page?" was asked: the person may stay
  window.addEventListener('beforeunload', function (e) { if (e.defaultPrevented) hide(); });
  window.addEventListener('pagehide', hide);    // so Back never brings the shapes with it
  window.addEventListener('pageshow', hide);
  window.addEventListener('keydown', function (e) { if (e.key === 'Escape') hide(); });
})();
