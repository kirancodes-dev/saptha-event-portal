/* The certificate studio (UPG-801): what surrounds the page. The tabs and their panels, the
 * top bar's states and menus, zoom, tips, the long name, the first hint for a newcomer, and
 * pictures dropped on the page. The panels themselves register here with CS.panel.add().
 */
(function (CS) {
  'use strict';

  const {h, icon, $, $$} = CS;
  const REAL = 96 / 72;                                  // screen pixels in a point at real size
  const LONG_NAME = 'Venkatanarasimharajuvaripeta Lakshminarayana Subramanyam';

  // ── Tabs and panels ───────────────────────────────────────────────────────

  const parts = {}, built = new Set();
  let now = null;

  const tabs = () => $$('[data-tab]');
  const bodyOf = name => $(`[data-fill="${name}"]`);

  const panel = CS.panel = {
    /* parts: {build(body), shown(body), changed(change, body), picked(body)}; only build is needed */
    add(name, given) { parts[name] = given; },
    get now() { return now; },
    body: bodyOf,

    open(name, focus) {
      const part = parts[name];
      if (!part) return;
      now = name;
      $('[data-panel]').hidden = false;
      $$('[data-tab-panel]').forEach(one => { one.hidden = one.dataset.tabPanel !== name; });
      mark();
      const body = bodyOf(name);
      if (!built.has(name)) { built.add(name); part.build(body); }
      if (part.shown) part.shown(body);
      if (!CS.phone()) CS.memory.set('panel', name);
      if (focus) { const first = $('input, button', body); if (first) first.focus({preventScroll: true}); }
      CS.emit('panel', name);
    },
    close() {
      if (!now) return;
      const tab = $(`[data-tab="${now}"]`), held = $('[data-panel]').contains(document.activeElement);
      now = null;
      $('[data-panel]').hidden = true;
      mark();
      if (held) tab.focus({preventScroll: true});
      if (!CS.phone()) CS.memory.set('panel', '');
      CS.emit('panel', null);
    },
    toggle(name) { if (now === name) panel.close(); else panel.open(name); }
  };

  function mark() {
    const all = tabs();
    all.forEach((tab, n) => {
      const on = tab.dataset.tab === now;
      tab.setAttribute('aria-selected', String(on));
      tab.tabIndex = on || (!now && n === 0) ? 0 : -1;
    });
  }

  function rail() {
    const box = $('[data-rail]');
    box.addEventListener('click', e => { const tab = e.target.closest('[data-tab]'); if (tab) panel.toggle(tab.dataset.tab); });
    box.addEventListener('keydown', e => {
      const all = tabs(), at = all.indexOf(document.activeElement);
      const to = {ArrowDown: at + 1, ArrowRight: at + 1, ArrowUp: at - 1, ArrowLeft: at - 1, Home: 0, End: all.length - 1}[e.key];
      if (at < 0 || to === undefined) return;
      e.preventDefault();
      const next = all[(to + all.length) % all.length];
      all.forEach(tab => { tab.tabIndex = tab === next ? 0 : -1; });
      next.focus();
      if (now) panel.open(next.dataset.tab);
    });
    CS.on('doc', change => {
      if (change.live || !now || !parts[now].changed) return;
      parts[now].changed(change, bodyOf(now));
    });
    CS.on('pick', () => { if (now && parts[now].picked) parts[now].picked(bodyOf(now)); });
    // On a phone the panel covers half the page: it goes away once it has done its work
    CS.on('added', () => { if (CS.phone()) panel.close(); });
    CS.on('ground', () => { if (CS.phone()) panel.close(); });
  }

  // ── Dragging something out of a panel ─────────────────────────────────────

  /* A click adds what make() gives to the middle; a drag with the mouse or a pen puts it where it is let go.
   * how.stay: it has a place of its own; how.free: only when it is clicked, not when it is dragged there */
  CS.dragOut = function (el, make, how) {
    let from = null, ghost = null, dragged = false;
    const put = more => { const items = make(); if (items) CS.insert([items].flat(), Object.assign({}, how, more)); };
    el.addEventListener('pointerdown', e => {
      dragged = false;
      if (e.button || e.pointerType === 'touch') return;
      from = [e.clientX, e.clientY];
    });
    el.addEventListener('pointermove', e => {
      if (!from) return;
      if (!ghost) {
        if (Math.hypot(e.clientX - from[0], e.clientY - from[1]) < 6) return;
        dragged = true;
        el.setPointerCapture(e.pointerId);
        ghost = h('div', {class: 'cs-ghost'}, (el.querySelector('svg, img') || el).cloneNode(true));
        $('[data-studio]').append(ghost);
      }
      ghost.style.transform = `translate(${e.clientX}px, ${e.clientY}px) translate(-50%, -50%)`;
    });
    const end = e => {
      const was = ghost;
      from = ghost = null;
      if (!was) return;
      was.remove();
      const box = $('[data-stage]').getBoundingClientRect();
      const over = e.clientX > box.left && e.clientX < box.right && e.clientY > box.top && e.clientY < box.bottom;
      if (e.type === 'pointerup' && over) put(how && how.stay && !how.free ? {} : {at: CS.page.toPage(e.clientX, e.clientY), stay: false});
    };
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
    el.addEventListener('dragstart', e => e.preventDefault());
    el.addEventListener('click', () => { if (dragged) { dragged = false; return; } put(); });
    return el;
  };

  // ── The top bar ───────────────────────────────────────────────────────────

  const PAGES = {landscape: 'A4 landscape', portrait: 'A4 portrait'};

  function top() {
    const name = $('[data-name]');
    name.addEventListener('change', () => { name.value = CS.save.rename(name.value); });
    name.addEventListener('focus', () => name.select());
    name.addEventListener('keydown', e => {
      if (e.key === 'Enter') name.blur();
      if (e.key === 'Escape') { name.value = CS.save.name; name.blur(); e.stopPropagation(); }
    });
    CS.on('history', steps);
    CS.on('doc', change => { if (!change.before || change.before.page !== change.after.page) pageName(); });
    steps();
    pageName();
  }

  function steps() {
    $$('[data-act="undo"]').forEach(b => { b.disabled = !CS.state.canUndo(); });
    $$('[data-act="redo"]').forEach(b => { b.disabled = !CS.state.canRedo(); });
  }

  function pageName() {
    $('[data-page-name]').textContent = PAGES[CS.state.doc.page];
    $('[data-page-glyph]').replaceChildren(icon(CS.state.doc.page));
  }

  const pages = () => Object.entries(PAGES).map(([key, label]) => ({label, on: CS.state.doc.page === key,
    run: () => { if (CS.state.doc.page !== key) CS.act.page(key); }}));

  // ── Zoom and the foot ─────────────────────────────────────────────────────

  const share = zoom => { const [a, b] = CS.page.limits; return 100 * Math.log(zoom / a) / Math.log(b / a); };
  const zoomAt = place => { const [a, b] = CS.page.limits; return a * Math.pow(b / a, place / 100); };

  function foot() {
    const range = $('[data-zoom]');
    range.addEventListener('input', () => CS.page.zoomTo(zoomAt(Number(range.value))));
    CS.on('view', () => {
      const place = share(CS.page.zoom);
      if (document.activeElement !== range || Math.abs(place - range.value) > 1) range.value = String(place);
      range.style.setProperty('--to', `${place}%`);
      const text = `${Math.round(CS.page.zoom / REAL * 100)}%`;
      range.setAttribute('aria-valuetext', text);
      $('[data-zoom-name]').textContent = text;
    });
    CS.on('settings', switches);
    switches();
    CS.on('pick', tip);
    tip();
  }

  function switches() {
    const {snap, rulers, safe} = CS.settings;
    [['snap', snap], ['grid', CS.grid.on], ['rulers', rulers], ['guides', safe]].forEach(([act, on]) => $$(`[data-act="${act}"]`)
      .forEach(b => b.setAttribute('aria-pressed', String(Boolean(on)))));
    $('[data-studio]').classList.toggle('has-rulers', Boolean(rulers));
  }

  /* One useful sentence for what is chosen now */
  function tip() {
    const items = CS.state.picked(), one = items.length === 1 ? items[0] : null, k = CS.keysText;
    let text = 'Click something to change it. Double-click words to write.';
    if (items.length > 1) text = items[0].g && items.every(i => i.g === items[0].g) ? 'A group. Double-click to reach one thing in it.'
      : `${items.length} chosen. ${k('mod+G')} keeps them together.`;
    else if (one && one.lock) text = 'This is locked, so it stays where it is.';
    else if (one) {
      text = {text: 'Double-click to write. A corner makes the letters larger, a side makes the lines longer.',
        image: one.ar ? 'Double-click to crop. Drag a corner to change the size.' : 'Drag a corner to change the size.',
        line: 'Drag an end to make it longer or to turn it. Shift keeps it straight.',
        frame: 'The border follows the page. Choose other lines and corners above.',
        qr: 'The code opens the page that proves the certificate is real.',
        signs: 'The names and signatures come from the event.'}[one.t] || `Drag to move, or use the arrow keys. ${k('alt+')} and drag makes a copy.`;
    }
    $('[data-hints]').textContent = text;
  }

  // ── The small bar's buttons ───────────────────────────────────────────────

  function quick() {
    const box = $('[data-quick]'), button = act => $(`[data-act="${act}"]`, box);
    const show = () => {
      const items = CS.state.picked(), one = items.length === 1 ? items[0] : null, locked = items.length > 0 && items.every(i => i.lock);
      button('edit').hidden = locked || !one || !(one.t === 'text' || (one.t === 'image' && one.ar));
      button('duplicate').hidden = button('delete').hidden = locked;
      const lock = button('lock'), name = locked ? 'Unlock' : 'Lock';
      if (lock.title === name && lock.dataset.on) return;
      lock.dataset.on = '1';
      lock.title = name;
      lock.setAttribute('aria-label', name);
      lock.replaceChildren(icon(locked ? 'fa-lock' : 'fa-lock-open'));
    };
    CS.on('pick', show);
    CS.on('doc', change => { if (!change.live) show(); });
  }

  // ── A long name on the page ───────────────────────────────────────────────

  /* The longest name of this event, or one that is as long as names get */
  CS.longest = function () {
    const real = (CS.data.people.find(one => one.longest) || {values: {}}).values.name || '';
    return real.length > 34 ? real : LONG_NAME;
  };

  function longName(on) {
    CS.page.show({values: Object.assign({}, CS.data.values, on ? {name: CS.longest()} : {})});
    $$('[data-act="long-name"]').forEach(b => b.setAttribute('aria-pressed', String(on)));
    CS.say(on ? 'The page shows a very long name now, to see that it fits.' : 'The page shows the example name again.');
  }

  // ── The first visit ───────────────────────────────────────────────────────

  function welcome() {
    const card = $('[data-start]');
    if (CS.state.doc.items.length || CS.memory.get('welcomed') || CS.phone()) return;
    const last = CS.data.event ? 'Press “Use this design” when it looks right.' : 'It saves itself. Use it later at any event.';
    const leave = () => { card.hidden = true; CS.memory.set('welcomed', true); $('[data-stage]').focus({preventScroll: true}); };
    card.replaceChildren(h('h2', {text: 'Make a certificate in three steps'}), h('ol', {},
      h('li', {text: 'Choose a template on the left, or start with the empty page.'}),
      h('li', {text: 'Click any words, colour or picture to change it.'}), h('li', {text: last})),
    CS.ui.button({label: 'Got it', look: 'main', run: leave}));
    card.hidden = false;
    CS.on('doc', change => { if (change.after.items.length) card.hidden = true; });
  }

  // ── Pictures dropped on the page ──────────────────────────────────────────

  function drops() {
    const root = $('[data-studio]'), sign = $('[data-drop]'), stage = $('[data-stage]');
    const files = e => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files');
    let deep = 0;
    root.addEventListener('dragenter', e => { if (files(e)) { deep += 1; sign.hidden = false; } });
    root.addEventListener('dragleave', e => { if (files(e) && --deep <= 0) { deep = 0; sign.hidden = true; } });
    root.addEventListener('dragover', e => { if (files(e)) e.preventDefault(); });
    root.addEventListener('drop', e => {
      if (!files(e)) return;
      e.preventDefault();
      deep = 0;
      sign.hidden = true;
      const box = stage.getBoundingClientRect(), over = e.clientX > box.left && e.clientY > box.top;
      const all = Array.from(e.dataTransfer.files), design = all.find(CS.bring.isDesign);
      if (design) { CS.bring.open(design); return; }
      CS.pictures.upload(all, {insert: true, at: over ? CS.page.toPage(e.clientX, e.clientY) : null}).then(made => {
        // A drawing comes in as one picture; its parts can be had too
        if (made.length === 1 && all[0].type === 'image/svg+xml') CS.say('Added as a picture.', ['Open its parts instead', () => CS.bring.open(all[0])]);
      });
    });
  }

  // ── By name ───────────────────────────────────────────────────────────────

  Object.assign(CS.act, {
    'close-panel': () => panel.close(),
    'page-menu': el => CS.menu.at(el, 'Page', pages()),
    'long-name': () => longName(CS.page.context.values.name === CS.data.values.name),
    'new-text'() {
      const item = CS.make.text('Write here', {w: 300, size: 20});
      item.h = CS.size.natural(item);
      const put = CS.insert([item]);
      if (put) CS.text.open(put[0].id, null, true);
    },
    'zoom-menu': el => CS.menu.at(el, 'Zoom', [{label: 'The whole page', keys: CS.keysText('mod+0'), run: () => CS.page.fit()}, null,
      ...[50, 75, 100, 150, 200, 400].map(n => ({label: n === 100 ? '100% (real size)' : `${n}%`, run: () => CS.page.zoomTo(n / 100 * REAL)}))],
    {side: 'end'}),
    'top-menu'(el) {
      const row = (label, act, sign) => ({label, icon: sign, run: () => CS.act[act](el)});
      const {snap, safe} = CS.settings;
      CS.menu.at(el, 'More', [row('Check for problems', 'check', 'fa-list-check'), row('Download', 'download-menu', 'fa-download'),
        row('Save now', 'save', 'fa-floppy-disk'), null, ...pages(), null,
        {label: 'Line things up with each other', on: snap, run: () => CS.act.snap()},
        {label: 'Grid', on: CS.grid.on, run: () => CS.act.grid()}, {label: 'Size of the grid', icon: 'fa-sliders', run: () => CS.act['grid-menu'](el)},
        {label: 'Print edge', on: safe, run: () => CS.act.guides()},
        {label: 'Try with a long name', on: CS.page.context.values.name !== CS.data.values.name, run: () => CS.act['long-name']()}],
      {side: 'end'});
    }
  });

  CS.on('start', () => { rail(); top(); foot(); quick(); drops(); });
  CS.on('ready', () => {
    const empty = !CS.state.doc.items.length, kept = CS.memory.get('panel');
    if (empty) panel.open('templates');
    else if (!CS.phone() && innerWidth >= 1180 && kept !== '') panel.open(parts[kept] ? kept : 'elements');
    welcome();
  });
}(CertStudio));
