/* The certificate studio (UPG-801): small tools every part of the editor uses.
 *
 * All parts live in one namespace, CertStudio, and are loaded in the order of
 * templates/certificates/studio.html. Nothing here knows about certificates:
 * building elements, telling the person something, asking a question, talking
 * to the server and keeping things in the browser.
 */
(function (root) {
  'use strict';

  const CS = root.CertStudio = root.CertStudio || {};

  CS.clamp = (n, low, high) => Math.min(high, Math.max(low, n));
  CS.round = (n, places) => { const k = Math.pow(10, places || 0); return Math.round(n * k) / k; };
  CS.uid = () => Math.random().toString(36).slice(2, 8) + Date.now().toString(36).slice(-3);
  CS.copy = value => JSON.parse(JSON.stringify(value));
  CS.same = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b);
  CS.mm = points => points * 25.4 / 72;
  CS.points = mm => mm * 72 / 25.4;
  CS.$ = (query, from) => (from || document).querySelector(query);
  CS.$$ = (query, from) => Array.from((from || document).querySelectorAll(query));
  CS.phone = () => root.matchMedia('(max-width: 767px)').matches;
  CS.calm = () => root.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // The light or dark look chosen for the portal (static/js/global.js keeps it)
  try {
    document.documentElement.dataset.theme = localStorage.getItem('ds-theme') === 'dark' ? 'dark' : 'light';
  } catch (error) { /* a browser that keeps nothing stays light */ }

  // ── Events between the parts ──────────────────────────────────────────────

  const heard = {};
  CS.on = (name, listener) => { (heard[name] = heard[name] || []).push(listener); };
  CS.emit = (name, detail) => { (heard[name] || []).forEach(listener => listener(detail)); };

  CS.later = function (wait, run) {
    let timer = 0;
    const call = () => { clearTimeout(timer); timer = setTimeout(() => { timer = 0; run(); }, wait); };
    call.now = () => { if (timer) { clearTimeout(timer); timer = 0; run(); } };
    call.stop = () => { clearTimeout(timer); timer = 0; };
    return call;
  };

  // ── Elements ──────────────────────────────────────────────────────────────

  /* h('button', {class: 'x', on: {click}, data: {act: 'undo'}, text: 'Undo'}, child, …): text is always text */
  CS.h = function (tag, attrs, ...children) {
    const el = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([key, value]) => {
      if (value === undefined || value === null || value === false) return;
      if (key === 'on') Object.entries(value).forEach(([name, listener]) => el.addEventListener(name, listener));
      else if (key === 'data') Object.assign(el.dataset, value);
      else if (key === 'text') el.textContent = value;
      else if (key === 'style') el.style.cssText = value;
      else if (key === 'value') el.value = value;
      else el.setAttribute(key, value === true ? '' : value);
    });
    children.flat(Infinity).forEach(child => { if (child !== null && child !== undefined && child !== false) el.append(child); });
    return el;
  };

  CS.svg = function (tag, attrs, ...children) {
    const el = document.createElementNS(CertDraw.SVG, tag);
    Object.entries(attrs || {}).forEach(([key, value]) => {
      if (value !== null && value !== undefined) el.setAttribute(key, value);
    });
    children.forEach(child => { if (child) el.append(child); });
    return el;
  };

  // Signs that the icon font lacks, drawn on a 20 × 20 grid with one line width
  const GLYPHS = {
    'align-l': 'M3 2.5v15M6 6h11M6 14h7', 'align-cx': 'M10 2.5V6M10 9v2M10 14v3.5M4 6h12v3H4zM6.5 11h7v3h-7z',
    'align-r': 'M17 2.5v15M3 6h11M7 14h7', 'align-t': 'M2.5 3h15M6 6v11M14 6v7',
    'align-cy': 'M2.5 10H6M9 10h2M14 10h3.5M6 4h3v12H6zM11 6.5h3v7h-3z', 'align-b': 'M2.5 17h15M6 3v11M14 7v7',
    'dist-x': 'M3 3v14M17 3v14M8 6h4v8H8z', 'dist-y': 'M3 3h14M3 17h14M6 8h8v4H6z',
    'front': 'M7 7h10v10H7zM3 13V3h10', 'back': 'M3 3h10v10H3zM7 17h10V7',
    'forward': 'M4 12l6-6 6 6', 'backward': 'M4 8l6 6 6-6',
    'letters': 'M4 4v12M16 4v12M7.5 14L10 6l2.5 8M8.4 11.5h3.2', 'lines': 'M9 4h8M9 10h8M9 16h8M4 5v10M2.5 6.5L4 5l1.5 1.5M2.5 13.5L4 15l1.5-1.5',
    'curve': 'M3 15c0-4.5 3-8 7-8s7 3.5 7 8M10 3v1.5M4.2 5.4l1 1.2M15.8 5.4l-1 1.2', 'radius': 'M4 16V10a6 6 0 0 1 6-6h6',
    'dash': 'M2.5 6h15M2.5 10h4M9 10h4M15.5 10h2M2.5 14h.1M6 14h.1M9.500 14h.1M13 14h.1M16.500 14h.1',
    'weight': 'M3 5h14M3 9.500h14M3 10.500h14M3 14h14M3 15h14M3 16h14', 'ends': 'M3 10h14M13 6l4 4-4 4M3 7v6',
    'flip-x': 'M10 2.500v15M7.500 5.500L3 14.500h4.500zM12.500 5.500L17 14.500h-4.500z',
    'flip-y': 'M2.500 10h15M5.500 7.500L14.500 3v4.500zM5.500 12.500L14.500 17v-4.500z',
    'one-line': 'M3 3v14M17 3v14M6 10h8M8 8l-2 2 2 2M12 8l2 2-2 2', 'va-t': 'M3 3h14M10 6v11M7 9l3-3 3 3',
    'va-m': 'M3 10h14M10 2v5M8 5l2 2 2-2M10 18v-5M8 15l2-2 2 2', 'va-b': 'M3 17h14M10 14V3M7 11l3 3 3-3',
    'landscape': 'M2.500 5h15v10h-15z', 'portrait': 'M5 2.500h10v15H5z', 'opacity': 'M10 3l4.500 6a5.500 5.500 0 1 1-9 0zM5 13h10',
    'effects': 'M4 16L9.500 4 15 16M6.200 11.500h6.600M17 9v8', 'position': 'M3 3h7v7H3zM10 10h7v7h-7zM13 3h4v4M7 17H3v-4',
    'tidy': 'M3 3h5.500v5.500H3zM11.500 3H17v5.500h-5.500zM3 11.500h5.500V17H3zM11.500 11.500H17V17h-5.500z',
    'same-size': 'M3 6h5v8H3zM12 6h5v8h-5zM8.500 10h3', 'case-as': 'M2.500 15L6 5l3.500 10M3.600 12h4.800M12 11.500a2.500 2.500 0 1 0 5 0 2.500 2.500 0 1 0-5 0M17 9v6',
    'details': 'M7 3C4.500 3 6 9 3 10c3 1 1.500 7 4 7M13 3c2.500 0 1 6 4 7-3 1-1.500 7-4 7', 'frame-lines': 'M3 3h14v14H3zM6 6h8v8H6z',
    'safe': 'M2.500 2.500h15v15h-15zM5.500 5.500h1M9.500 5.500h1M13.500 5.500h1M5.500 14.500h1M9.500 14.500h1M13.500 14.500h1M5.500 9.500v1M14.500 9.500v1',
    'mask': 'M10 3l2.200 4.600 5 .7-3.600 3.500.9 5L10 14.400 5.500 16.800l.9-5L2.800 8.300l5-.7z'
  };

  /* 'fa-bold' from the icon font, or one of the signs above */
  CS.icon = function (name) {
    if (name.startsWith('fa-')) return CS.h('i', {class: `fas ${name}`, 'aria-hidden': 'true'});
    const svg = CS.svg('svg', {viewBox: '0 0 20 20', class: 'cs-glyph', 'aria-hidden': 'true'});
    svg.append(CS.svg('path', {d: GLYPHS[name]}));
    return svg;
  };

  /* Icons written in the page as <span data-glyph="align-l"> */
  CS.glyphs = from => CS.$$('[data-glyph]', from).forEach(spot => {
    if (!spot.firstChild) spot.append(CS.icon(spot.dataset.glyph));
  });

  // ── Telling the person ────────────────────────────────────────────────────

  let toastTimer = 0;
  CS.hush = () => { clearTimeout(toastTimer); const box = CS.$('[data-toast]'); if (box) box.hidden = true; };

  /* A short message where the toolbar goes, read aloud too; `action` is [label, what to do].
   * It goes by itself, and at once when the person does the next thing. */
  CS.say = function (text, action) {
    const box = CS.$('[data-toast]');
    if (!box) return;
    clearTimeout(toastTimer);
    box.replaceChildren(CS.h('span', {text}));
    if (action) box.append(CS.h('button', {type: 'button', text: action[0], on: {click: () => { CS.hush(); action[1](); }}}));
    box.hidden = false;
    toastTimer = setTimeout(CS.hush, action ? 9000 : 4500);
  };

  const PASSING = ['Tab', 'Shift', 'Control', 'Alt', 'Meta'];                 // on the way to the button in it
  ['pointerdown', 'keydown'].forEach(kind => document.addEventListener(kind, e => {
    if (e.target.closest('[data-toast]') || PASSING.includes(e.key)) return;
    CS.hush();
  }, true));

  /* For screen readers only: what a key or a drag did */
  CS.tell = function (text) {
    const spot = CS.$('[data-live]');
    if (spot) spot.textContent = text;
  };

  /* A question in the middle of the screen. choices: [[value, label, 'main'|'danger'|undefined], …].
   * Gives the chosen value, or null when it was closed. `body` is an element under the text. */
  CS.ask = function ({title, text, body, choices, wide}) {
    return new Promise(resolve => {
      const back = document.activeElement;
      const box = CS.h('dialog', {class: 'cs-dialog' + (wide ? ' cs-dialog--wide' : ''), 'aria-labelledby': 'cs-ask'});
      let answer = null;
      const close = value => { answer = value; box.close(); };
      box.append(CS.h('div', {class: 'cs-dialog__head'}, CS.h('h2', {id: 'cs-ask', text: title}),
        CS.h('button', {type: 'button', class: 'cs-x', 'aria-label': 'Close', on: {click: () => close(null)}},
          CS.icon('fa-xmark'))));
      if (text) box.append(CS.h('p', {text}));
      if (body) box.append(body);
      box.append(CS.h('div', {class: 'cs-dialog__foot'}, choices.map(([value, label, look]) => CS.h('button', {
        type: 'button', class: `cs-btn${look ? ` cs-btn--${look}` : ''}`, text: label, data: {answer: String(value)},
        on: {click: () => close(value)}}))));
      box.addEventListener('close', () => {
        box.remove();
        if (back && back.isConnected) back.focus({preventScroll: true});
        resolve(answer);
      });
      box.addEventListener('pointerdown', e => { if (e.target === box) close(null); });
      (CS.$('.cs') || document.body).append(box);
      box.showModal();
      const first = CS.$('input, select, textarea', box) || CS.$('.cs-btn--main, .cs-btn--danger', box);
      // One that is longer than the screen opens at its top, not at the button at its end
      if (first && box.scrollHeight <= box.clientHeight + 1) first.focus();
      box.scrollTop = 0;
    });
  };

  // ── The server ────────────────────────────────────────────────────────────

  const token = () => (CS.$('meta[name="csrf-token"]') || {}).content || (CS.data && CS.data.csrf) || '';
  const OFFLINE = "The portal can't be reached. Check the connection and try again.";

  async function answered(asked) {
    let response, data = {};
    try {
      response = await asked;
    } catch (error) {
      return {ok: false, status: 0, data: {error: OFFLINE}};
    }
    try {
      data = await response.json();
    } catch (error) {
      data = {error: response.ok ? 'Something went wrong. Try again.' : `Something went wrong (${response.status}). Try again.`};
      return {ok: false, status: response.status, data};
    }
    return {ok: response.ok && data.ok !== false, status: response.status, data};
  }

  const headers = more => Object.assign({'X-CSRFToken': token(), Accept: 'application/json'}, more);
  CS.get = url => answered(fetch(url, {credentials: 'same-origin', headers: headers()}));
  CS.post = (url, body, more) => answered(fetch(url, Object.assign({method: 'POST', credentials: 'same-origin',
    headers: headers(body instanceof FormData ? {} : {'Content-Type': 'application/json'}),
    body: body instanceof FormData ? body : JSON.stringify(body || {})}, more)));
  CS.postFile = (url, body) => fetch(url, {method: 'POST', credentials: 'same-origin', body: JSON.stringify(body),
    headers: headers({'Content-Type': 'application/json'})});

  /* A file made here, given to the person */
  CS.download = function (blob, name) {
    const url = URL.createObjectURL(blob), link = CS.h('a', {href: url, download: name});
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  };

  // ── This browser's memory ─────────────────────────────────────────────────

  CS.memory = {
    get(key, otherwise) {
      try {
        const kept = localStorage.getItem(`certstudio:${key}`);
        return kept === null ? otherwise : JSON.parse(kept);
      } catch (error) { return otherwise; }
    },
    set(key, value) {
      try { localStorage.setItem(`certstudio:${key}`, JSON.stringify(value)); return true; } catch (error) { return false; }
    },
    drop(key) { try { localStorage.removeItem(`certstudio:${key}`); } catch (error) { /* nothing was kept */ } }
  };

  CS.clock = when => new Date(when).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
  CS.when = function (value) {
    const at = new Date(value);
    if (Number.isNaN(at.getTime())) return String(value || '');
    const today = new Date().toDateString() === at.toDateString();
    return today ? `today at ${CS.clock(at)}`
      : `${at.toLocaleDateString([], {day: 'numeric', month: 'short', year: 'numeric'})} at ${CS.clock(at)}`;
  };
}(typeof self !== 'undefined' ? self : this));
