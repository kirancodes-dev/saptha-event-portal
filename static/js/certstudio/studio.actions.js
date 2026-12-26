/* The certificate studio (UPG-801): everything a button, a menu or a key can do to the
 * chosen items, by name. A button says it with data-act="name"; the menus and the
 * shortcuts use the same names, so each action exists once.
 */
(function (CS) {
  'use strict';

  const S = () => CS.state;
  const DEFAULTS = {snap: true, rulers: false, safe: false, grid: null};

  CS.settings = Object.assign({}, DEFAULTS, CS.memory.get('settings', {}));
  CS.set = function (name, value) {
    CS.settings[name] = value;
    CS.memory.set('settings', CS.settings);
    CS.emit('settings');
    if (name === 'rulers' && CS.page.fitted) CS.page.fit();
  };

  // ── Changes to what is chosen ─────────────────────────────────────────────

  /* CS.apply('Made bold', item => ({b: 1})): one step for every chosen item that isn't locked */
  CS.apply = function (label, recipe, key) {
    const ids = S().free().map(i => i.id);
    if (!ids.length) { if (S().chosen.length) CS.say('This item is locked.', ['Unlock', () => act.lock(false)]); return false; }
    return S().change(label, d => CS.doc.edit(d, ids, recipe), key);
  };

  const many = (n, one) => (n === 1 ? one : `${n} items`);

  function nudge(dx, dy) {
    CS.apply('Moved', i => ({x: CS.geo.two(i.x + dx), y: CS.geo.two(i.y + dy)}), 'nudge');
  }

  /* To the page when one thing is chosen, to each other when there are several */
  function align(side, toPage) {
    const units = CS.geo.units(S().free()), [w, h] = CS.doc.size(S().doc);
    if (!units.length) return;
    const page = toPage || units.length < 2;
    const to = page ? {x: 0, y: 0, w, h} : CS.geo.union(units.map(u => u.box));
    // Against an edge of the page things keep the margin, as a printer needs
    if (page && 'ltrb'.includes(side) && side.length === 1) Object.assign(to, {x: 40, y: 40, w: w - 80, h: h - 80});
    S().change('Lined up', d => CS.geo.moved(d, CS.geo.aligned(units, to, side)));
  }

  function sameSize(which) {
    const items = S().free(), lead = items[items.length - 1];
    if (items.length < 2) return;
    CS.apply('Made the same size', i => {
      if (i === lead || i.t === 'qr') return null;
      const w = which === 'h' ? i.w : lead.w, h = which === 'w' ? i.h : lead.h;
      return {w, h, x: CS.geo.two(i.x + (i.w - w) / 2), y: CS.geo.two(i.y + (i.h - h) / 2)};
    });
  }

  // ── Copying ───────────────────────────────────────────────────────────────

  const LOOKS = {
    text: ['font', 'size', 'fill', 'lh', 'ls', 'b', 'i', 'u', 'case', 'merge', 'shadow', 'outline', 'box', 'o'],
    shape: ['fill', 'stroke', 'sw', 'dash', 'rad', 'o'], path: ['fill', 'stroke', 'sw', 'dash', 'o'],
    line: ['stroke', 'sw', 'dash', 'cap', 'a', 'b', 'o'], frame: ['lines', 'motif', 'o'], art: ['c', 'o'],
    pattern: ['c', 'size', 'o'], image: ['flt', 'rad', 'mask', 'stroke', 'sw', 'o'], qr: ['fg', 'bg', 'pad', 'style', 'rad'],
    signs: ['line', 'lw', 'al', 'gap', 'font', 'size', 'c', 'b', 'font2', 'size2', 'c2', 'o']
  };
  let look = null;

  const wordsOf = items => items.filter(i => i.t === 'text').map(i => i.text.replace(/\*\*/g, '')).join('\n');

  const clip = CS.clip = {
    /* Kept in the browser too, so that another design in another tab can paste it */
    copy(event) {
      const items = S().picked();
      if (!items.length) return false;
      const words = wordsOf(items) || items.map(CS.doc.nameOf).join(', ');
      CS.memory.set('clip', {items, words, at: Date.now()});
      if (event && event.clipboardData) { event.clipboardData.setData('text/plain', words); event.preventDefault(); }
      else if (navigator.clipboard) navigator.clipboard.writeText(words).catch(() => {});
      clip.times = 0;
      CS.tell(`${many(items.length, CS.doc.nameOf(items[0]))} copied`);
      return true;
    },
    times: 0,

    paste(at) {
      const kept = CS.memory.get('clip');
      if (!kept || !kept.items || !kept.items.length) { CS.say('Nothing is copied yet. Choose something and copy it first.'); return; }
      const box = CS.geo.union(kept.items), fresh = CS.doc.fresh(kept.items).map(i => CS.doc.patched(i, {lock: undefined, hide: undefined}));
      if (at) { CS.insert(fresh, {at, label: 'Pasted'}); return; }
      clip.times += 1;
      const [w, h] = CS.doc.size(S().doc), by = 12 * clip.times;
      const x = CS.clamp(box.x + by, 0, Math.max(0, w - box.w)), y = CS.clamp(box.y + by, 0, Math.max(0, h - box.h));
      CS.insert(fresh.map(i => Object.assign(i, {x: CS.geo.two(i.x + x - box.x), y: CS.geo.two(i.y + y - box.y)})),
        {stay: true, label: 'Pasted'});
    },

    /* From the keyboard: pictures and words from elsewhere come in too */
    pasted(event) {
      const files = Array.from(event.clipboardData.files || []).filter(f => f.type.startsWith('image/'));
      const words = event.clipboardData.getData('text/plain').replace(/\r/g, '').trim(), kept = CS.memory.get('clip');
      event.preventDefault();
      if (files.length) { CS.pictures.upload(files, {insert: true}); return; }
      if (words && (!kept || kept.words !== words)) {
        const item = CS.make.text(words.slice(0, 2000), {w: 420, size: 16});
        item.h = CS.size.natural(item);
        CS.insert([item], {label: 'Text pasted'});
      } else clip.paste();
    }
  };

  function duplicate() {
    const items = S().picked();
    if (!items.length) return;
    const fresh = CS.doc.fresh(items).map(i => CS.doc.patched(i, {lock: undefined, x: CS.geo.two(i.x + 12), y: CS.geo.two(i.y + 12)}));
    S().change('Duplicated', d => CS.doc.add(d, fresh, d.items.lastIndexOf(items[items.length - 1]) + 1));
    S().pick(fresh.map(i => i.id));
  }

  function pasteStyle() {
    if (!look) { CS.say('Copy a style first: choose something and press Copy style.'); return; }
    const {t, style} = look;
    CS.apply('Style pasted', i => {
      const keys = i.t === t ? LOOKS[t] : ['fill', 'stroke', 'sw', 'dash', 'o'].filter(k => LOOKS[t].includes(k) && LOOKS[i.t].includes(k));
      const patch = {};
      keys.forEach(k => { patch[k] = style[k]; });
      if (i.t !== t && !patch.fill) delete patch.fill;
      return CS.size.text(i, patch);
    });
  }

  function remove() {
    const free = S().free();
    if (!free.length) { if (S().chosen.length) CS.say('This item is locked. Unlock it to delete it.', ['Unlock', () => act.lock(false)]); return; }
    const text = `${many(free.length, CS.doc.nameOf(free[0]))} deleted`;
    S().change('Deleted', d => CS.doc.drop(d, free.map(i => i.id)));
    CS.tell(text);
  }

  function step(by) {
    const label = by < 0 ? S().undo() : S().redo();
    if (label) CS.tell(`${by < 0 ? 'Undone' : 'Done again'}: ${label}`);
    if (CS.pop.any()) CS.pop.refresh();
  }

  /* Tab goes from the lowest item to the highest, then on to the rest of the screen */
  function walk(by) {
    const all = S().doc.items.filter(i => !i.hide).map(i => i.id), now = S().chosen;
    const at = now.length ? all.indexOf(by > 0 ? now[now.length - 1] : now[0]) + by : by > 0 ? 0 : all.length - 1;
    if (at < 0 || at >= all.length) { S().pick([]); return false; }
    S().pick([all[at]]);
    const item = CS.doc.item(S().doc, all[at]);
    CS.page.reveal(CS.geo.bounds(item));
    CS.tell(`${CS.doc.nameOf(item)}, ${at + 1} of ${all.length}${item.lock ? ', locked' : ''}`);
    return true;
  }

  function turnPage(page) {
    const to = page || (S().doc.page === 'landscape' ? 'portrait' : 'landscape');
    S().change(to === 'portrait' ? 'Turned to portrait' : 'Turned to landscape', d => CS.geo.turnedPage(d, to));
    CS.say(`The page is ${to} now. Everything was moved to fit it.`, ['Undo', () => step(-1)]);
  }

  // ── By name ───────────────────────────────────────────────────────────────

  const act = CS.act = {
    undo: () => step(-1), redo: () => step(1),
    copy: () => { if (clip.copy()) CS.say('Copied. You can paste it here or in another design.'); },
    cut: () => { if (clip.copy()) remove(); },
    paste: at => clip.paste(Array.isArray(at) ? at : null),
    duplicate, delete: remove, nudge, walk,
    'copy-style'() {
      const item = S().picked()[0];
      if (!item) return;
      look = {t: item.t, style: CS.copy(item)};
      CS.say('Style copied. Choose something else and press Paste style.');
      CS.emit('pick');
    },
    'paste-style': pasteStyle,
    hasStyle: () => Boolean(look),
    lock(on) {
      const items = S().picked(), to = typeof on === 'boolean' ? on : !items.every(i => i.lock);
      S().change(to ? 'Locked' : 'Unlocked', d => CS.doc.edit(d, S().chosen, () => ({lock: to ? 1 : undefined})));
      CS.tell(to ? 'Locked' : 'Unlocked');
    },
    hide() {
      const items = S().picked(), to = !items.every(i => i.hide);
      S().change(to ? 'Hidden' : 'Shown', d => CS.doc.edit(d, S().chosen, () => ({hide: to ? 1 : undefined})));
      if (to) { S().pick([]); CS.say('Hidden. It is still in the layers.', ['Undo', () => step(-1)]); }
    },
    group() {
      if (S().chosen.length < 2) return;
      const id = CS.uid();
      S().change('Grouped', d => CS.doc.group(d, S().chosen, id));
      CS.emit('pick');
      CS.tell('Grouped');
    },
    ungroup() {
      S().change('Ungrouped', d => CS.doc.ungroup(d, S().chosen));
      CS.emit('pick');
      CS.tell('Ungrouped');
    },
    front: () => S().change('Brought to the front', d => CS.doc.order(d, S().chosen, 'front')),
    back: () => S().change('Sent to the back', d => CS.doc.order(d, S().chosen, 'back')),
    forward: () => S().change('Brought forward', d => CS.doc.order(d, S().chosen, 'forward')),
    backward: () => S().change('Sent backward', d => CS.doc.order(d, S().chosen, 'backward')),
    align: el => align(el.dataset ? el.dataset.side : el, el.dataset && el.dataset.to === 'page'),
    distribute(el) {
      const axis = el.dataset ? el.dataset.axis : el, units = CS.geo.units(S().free());
      S().change('Spread out evenly', d => CS.geo.moved(d, CS.geo.spread(units, axis)));
    },
    tidy: () => S().change('Tidied up', d => CS.geo.moved(d, CS.geo.tidied(CS.geo.units(S().free())))),
    'same-size': el => sameSize(el && el.dataset ? el.dataset.which : undefined),
    // A mirrored code can't be read
    'flip-x': () => CS.apply('Mirrored', i => (i.t === 'qr' ? null : {fx: i.fx ? undefined : 1})),
    'flip-y': () => CS.apply('Turned upside down', i => (i.t === 'qr' ? null : {fy: i.fy ? undefined : 1})),
    all: () => S().pick(S().doc.items.filter(i => !i.hide && !i.lock).map(i => i.id)),
    none: () => S().pick([]),
    edit() {
      const item = S().one();
      if (!item) return;
      if (item.lock) act.lock(false);
      if (item.t === 'text') CS.text.open(item.id); else if (item.t === 'image' && item.ar) CS.pictures.crop(item.id);
    },
    bold: () => CS.text.style('b'), italic: () => CS.text.style('i'), underline: () => CS.text.style('u'),
    'fill-page'() {
      const [w, h] = CS.doc.size(S().doc);
      CS.apply('Made as large as the page', i => Object.assign(CS.size.fit(i, {x: 0, y: 0, w, h}, 'e'), {r: undefined}));
      act.back();
    },
    page: el => turnPage(el && el.dataset ? el.dataset.page : el),
    'zoom-in': () => CS.page.zoomBy(1.2), 'zoom-out': () => CS.page.zoomBy(1 / 1.2),
    'zoom-fit': () => CS.page.fit(), 'zoom-100': () => CS.page.zoomTo(96 / 72),
    snap: () => CS.set('snap', !CS.settings.snap), guides: () => CS.set('safe', !CS.settings.safe),
    rulers: () => CS.set('rulers', !CS.settings.rulers),
    more(el) { CS.menu.at(el, 'More', CS.commands(), {side: 'end'}); }
  };

  document.addEventListener('click', e => {
    const el = e.target.closest('[data-act]');
    if (!el || !el.closest('.cs') || el.disabled || el.closest('[role="menu"]')) return;
    const run = act[el.dataset.act];
    if (run) run(el, e);
  });

  // ── The menu of a right click ─────────────────────────────────────────────

  const MAC = /Mac|iPhone|iPad/.test(navigator.platform), KEYS = {mod: MAC ? '⌘' : 'Ctrl+', shift: MAC ? '⇧' : 'Shift+', alt: MAC ? '⌥' : 'Alt+'};
  CS.keysText = text => text.replace(/mod\+/g, KEYS.mod).replace(/shift\+/g, KEYS.shift).replace(/alt\+/g, KEYS.alt);

  CS.commands = function () {
    const items = S().picked(), n = items.length, one = n === 1 ? items[0] : null, k = CS.keysText;
    const row = (label, name, icon, keys, more) => Object.assign({label, act: name, icon, keys: keys && k(keys), run: () => act[name]()}, more);
    if (!n) {
      return [row('Paste', 'paste', 'fa-paste', 'mod+V'), row('Choose everything', 'all', 'fa-object-group', 'mod+A'), null,
        row('Line things up with each other', 'snap', null, '', {on: CS.settings.snap}),
        row('Grid', 'grid', null, 'G', {on: CS.grid.on}),
        row('Rulers', 'rulers', null, 'R', {on: CS.settings.rulers}),
        row('Print edge', 'guides', null, '', {on: CS.settings.safe}), null,
        row(S().doc.page === 'landscape' ? 'Turn the page to portrait' : 'Turn the page to landscape', 'page',
          S().doc.page === 'landscape' ? 'portrait' : 'landscape')];
    }
    const locked = items.every(i => i.lock), grouped = items.some(i => i.g);
    return [
      one && one.t === 'text' ? row('Edit the text', 'edit', 'fa-pen', 'Enter') : one && one.t === 'image' && one.ar
        ? row('Crop', 'edit', 'fa-crop-simple', 'Enter') : {off: true}, null,
      row('Copy', 'copy', 'fa-copy', 'mod+C'), row('Cut', 'cut', 'fa-scissors', 'mod+X', {off: locked}),
      row('Paste', 'paste', 'fa-paste', 'mod+V'), row('Duplicate', 'duplicate', 'fa-clone', 'mod+D'), null,
      row('Copy style', 'copy-style', 'fa-paint-roller', 'mod+alt+C', {off: !one}),
      row('Paste style', 'paste-style', 'fa-fill-drip', 'mod+alt+V', {off: !act.hasStyle()}), null,
      row('Group', 'group', 'fa-object-group', 'mod+G', {off: n < 2 || (grouped && new Set(items.map(i => i.g)).size === 1)}),
      row('Ungroup', 'ungroup', 'fa-object-ungroup', 'mod+shift+G', {off: !grouped}), null,
      row('Bring to the front', 'front', 'front', ']'), row('Bring forward', 'forward', 'forward', 'mod+]'),
      row('Send backward', 'backward', 'backward', 'mod+['), row('Send to the back', 'back', 'back', '['), null,
      row('Fill the page', 'fill-page', 'fa-expand', '', {off: !one || !['image', 'shape', 'pattern'].includes(one.t)}),
      row(locked ? 'Unlock' : 'Lock', 'lock', locked ? 'fa-lock-open' : 'fa-lock', 'mod+L'), row('Hide', 'hide', 'fa-eye-slash'),
      row('Delete', 'delete', 'fa-trash', 'Del', {danger: true, off: locked})];
  };
}(CertStudio));
