/*
 * side-menu.js — the three-bar menu (UPG-501, templates/includes/side_menu.html).
 * ☰ opens it over the page; Esc, the ✕ or a tap outside closes it. On a wide
 * screen the pin keeps it open beside the page (remembered on this device).
 */
(function () {
  'use strict';
  var KEY = 'se-menu-pinned';
  var WIDE = '(min-width: 1200px)';

  function els() {
    return {
      menu: document.getElementById('side-menu'),
      backdrop: document.getElementById('side-menu-backdrop'),
      toggle: document.getElementById('side-menu-toggle'),
      pin: document.getElementById('side-menu-pin')
    };
  }
  function isWide() { return window.matchMedia && window.matchMedia(WIDE).matches; }
  function pinned() {
    try { return window.localStorage.getItem(KEY) === '1'; } catch (e) { return false; }
  }
  function setExpanded(open) {
    var e = els();
    if (!e.menu) return;
    e.menu.classList.toggle('is-open', open);
    e.menu.setAttribute('aria-hidden', open ? 'false' : 'true');
    document.querySelectorAll('[aria-controls="side-menu"]').forEach(function (b) {
      b.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  function isPinnedNow() { return document.body.classList.contains('menu-pinned'); }

  function open() {
    var e = els();
    if (!e.menu) return;
    setExpanded(true);
    if (!isPinnedNow() && e.backdrop) { e.backdrop.hidden = false; document.body.classList.add('menu-open'); }
    var first = e.menu.querySelector('.side-menu__item.is-current') || e.menu.querySelector('.side-menu__item');
    if (first && !isPinnedNow()) first.focus();
  }
  function close() {
    var e = els();
    if (!e.menu) return;
    if (isPinnedNow()) return;
    setExpanded(false);
    if (e.backdrop) e.backdrop.hidden = true;
    document.body.classList.remove('menu-open');
    if (e.toggle) e.toggle.focus();
  }
  function applyPin(on) {
    var e = els();
    document.body.classList.toggle('menu-pinned', on);
    if (e.pin) e.pin.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (on) {
      setExpanded(true);
      if (e.backdrop) e.backdrop.hidden = true;
      document.body.classList.remove('menu-open');
    } else {
      setExpanded(false);
    }
  }

  window.SE_H = window.SE_H || {};
  Object.assign(window.SE_H, {
    'menu:toggle': function () {
      var e = els();
      if (!e.menu) return false;
      if (isPinnedNow()) {             // pinned: the button unpins
        try { window.localStorage.removeItem(KEY); } catch (err) { /* private mode */ }
        applyPin(false);
        return false;
      }
      if (e.menu.classList.contains('is-open')) close(); else open();
      return false;
    },
    'menu:close': function () {
      if (isPinnedNow()) {
        try { window.localStorage.removeItem(KEY); } catch (err) { /* private mode */ }
        applyPin(false);
        return false;
      }
      close();
      return false;
    },
    'menu:pin': function () {
      var on = !isPinnedNow();
      try {
        if (on) window.localStorage.setItem(KEY, '1'); else window.localStorage.removeItem(KEY);
      } catch (err) { /* private mode: pin for this page only */ }
      applyPin(on);
      if (!on) close();
      return false;
    },
    // A Print button on any page (OD letters and lists, UPG-506)
    'page:print': function () { window.print(); return false; }
  });

  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') {
      var e = els();
      if (e.menu && e.menu.classList.contains('is-open') && !isPinnedNow()) close();
    }
  });
  document.addEventListener('DOMContentLoaded', function () {
    if (pinned() && isWide()) applyPin(true);
  });
  if (window.matchMedia) {
    var mq = window.matchMedia(WIDE);
    var onChange = function () { if (!mq.matches && isPinnedNow()) { applyPin(false); } else if (mq.matches && pinned()) { applyPin(true); } };
    if (mq.addEventListener) mq.addEventListener('change', onChange); else if (mq.addListener) mq.addListener(onChange);
  }
})();
