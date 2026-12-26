/* The certificate studio (UPG-801): two panels. Layers lists what is on the page from the front
 * to the back, to choose, name, lock, hide and put in another order. Versions lists the earlier
 * saves of the design, to look at one and to bring it back.
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS;
  const S = CS.state;

  // ── Layers: what the list shows ───────────────────────────────────────────

  let list = null, several = false, model = [], anchor = null, naming = null;
  const folded = new Set(), rows = new Map();            // groups that are closed; the rows made so far, by item

  /* From the front to the back. Things of a group that lie together stand under one heading. */
  function modelOf(d) {
    const out = [];
    let head = null;
    d.items.slice().reverse().forEach(item => {
      if (!item.g) head = null;
      else if (!head || head.g !== item.g) { head = {head: true, g: item.g, items: [], folded: folded.has(item.g)}; out.push(head); }
      if (head) head.items.push(item);
      if (!head || !head.folded) out.push({item});
    });
    return out;
  }

  const idsOf = row => (row.item ? [row.item.id] : row.items.map(i => i.id));
  const nameOf = row => (row.item ? CS.doc.nameOf(row.item) : `Group of ${row.items.length}`);
  const SIGNS = {text: 'fa-font', line: 'fa-minus', signs: 'fa-signature'};

  /* Letters, lines and signatures are too fine for a small picture: they get a sign */
  function pictureOf(item) {
    if (SIGNS[item.t]) return icon(SIGNS[item.t]);
    const box = CS.geo.bounds(item), room = Math.max(box.w, box.h) * 0.06 + 1;
    return CS.picture([CS.doc.patched(item, {hide: undefined, o: undefined})],
      {x: box.x - room, y: box.y - room, w: box.w + 2 * room, h: box.h + 2 * room});
  }

  const drawn = CS.lazily(spot => { if (!spot.firstChild) spot.append(pictureOf(spot.item)); });

  function switches(row) {
    const items = row.item ? [row.item] : row.items, name = nameOf(row), locked = items.every(i => i.lock), hidden = items.every(i => i.hide);
    const button = (key, on, sign, label, run) => h('button', {type: 'button', class: `cs-layer__do${on ? ' is-set' : ''}`, 'aria-label': label,
      title: label, data: {key: `layer-${key}-${items[0].id}`}, on: {click: run}}, icon(sign));
    return [button('lock', locked, locked ? 'fa-lock' : 'fa-lock-open', `${locked ? 'Unlock' : 'Lock'} ${name}`, () => setAll(row, 'lock', !locked)),
      button('hide', hidden, hidden ? 'fa-eye-slash' : 'fa-eye', `${hidden ? 'Show' : 'Hide'} ${name}`, () => setAll(row, 'hide', !hidden))];
  }

  function setAll(row, key, on) {
    const ids = idsOf(row), words = {lock: ['Locked', 'Unlocked'], hide: ['Hidden', 'Shown']}[key][on ? 0 : 1];
    S.change(words, d => CS.doc.edit(d, ids, () => ({[key]: on ? 1 : undefined})));
    if (key === 'hide' && on) S.pick(S.chosen.filter(id => !ids.includes(id)));
    CS.tell(`${nameOf(row)}: ${words.toLowerCase()}`);
  }

  function rowOf(row) {
    const name = nameOf(row), key = row.item ? row.item.id : `group-${row.items[0].id}`;
    const pic = h('span', {class: 'cs-layer__pic', 'aria-hidden': 'true'});
    if (row.item) { pic.item = row.item; drawn.observe(pic); } else pic.append(icon('fa-layer-group'));
    const main = h('button', {type: 'button', class: 'cs-layer__main', data: {key: `layer-${key}`}, title: name,
      on: {click: e => choose(row, e), dblclick: () => { if (row.item) rename(row.item.id); }}}, pic, h('span', {class: 'cs-layer__name', text: name}));
    const el = h('li', {class: `cs-layer${row.item ? '' : ' cs-layer--group'}${row.item && row.item.g ? ' cs-layer--in' : ''}`},
      h('span', {class: 'cs-layer__grip', 'aria-hidden': 'true', title: 'Drag to another place'}, icon('fa-grip-vertical')),
      row.item ? null : h('button', {type: 'button', class: 'cs-layer__fold', 'aria-expanded': String(!row.folded), 'aria-label': row.folded ? 'Open the group' : 'Close the group',
        data: {key: `fold-${row.g}`}, on: {click: () => { if (!folded.delete(row.g)) folded.add(row.g); draw(); }}}, icon(row.folded ? 'fa-chevron-right' : 'fa-chevron-down')),
      main, row.item ? h('button', {type: 'button', class: 'cs-layer__do cs-layer__pen', 'aria-label': `Name ${name}`, title: 'Give it a name',
        data: {key: `layer-name-${key}`}, on: {click: () => rename(row.item.id)}}, icon('fa-pen')) : null, ...switches(row));
    if (row.item ? row.item.hide : row.items.every(i => i.hide)) el.classList.add('is-off');
    return el;
  }

  /* Only the rows whose item is another one than before are made again */
  function draw() {
    if (!list || naming) return;
    const d = S.doc, held = list.contains(document.activeElement) && document.activeElement.dataset.key;
    model = modelOf(d);
    const used = new Set();
    const made = model.map(row => {
      if (!row.item) { row.el = rowOf(row); return row.el; }
      const was = rows.get(row.item.id);
      row.el = was && was.item === row.item && was.theme === d.theme ? was.el : rowOf(row);
      rows.set(row.item.id, {item: row.item, theme: d.theme, el: row.el});
      used.add(row.item.id);
      return row.el;
    });
    Array.from(rows.keys()).forEach(id => { if (!used.has(id)) rows.delete(id); });
    list.replaceChildren(...made);
    list.parentNode.classList.toggle('is-empty', !model.length);
    mark();
    const again = held && CS.$(`[data-key="${CSS.escape(held)}"]`, list);
    if (again) again.focus({preventScroll: true});
  }

  function mark(reveal) {
    const chosen = new Set(S.chosen);
    let first = null;
    model.forEach(row => {
      const on = idsOf(row).every(id => chosen.has(id));
      row.el.classList.toggle('is-on', on);
      CS.$('.cs-layer__main', row.el).setAttribute('aria-pressed', String(on));
      if (on && !first) first = row.el;
    });
    CS.$$('[data-needs]', list.parentNode).forEach(b => { b.disabled = S.chosen.length < Number(b.dataset.needs); });
    if (reveal && first && !list.contains(document.activeElement)) first.scrollIntoView({block: 'nearest'});
  }

  // ── Layers: choosing and naming ───────────────────────────────────────────

  let dragged = false;

  function choose(row, e) {
    if (dragged) { dragged = false; return; }
    const ids = idsOf(row), at = model.findIndex(one => one.el === row.el), from = model.findIndex(one => one.el === anchor);
    let next = ids;
    if (e.shiftKey && from >= 0) next = model.slice(Math.min(at, from), Math.max(at, from) + 1).flatMap(idsOf);
    else if (several || e.ctrlKey || e.metaKey) next = ids.every(id => S.chosen.includes(id)) ? S.chosen.filter(id => !ids.includes(id)) : [...S.chosen, ...ids];
    if (!e.shiftKey) anchor = row.el;
    CS.text.close();
    const groups = new Set(next.map(id => (CS.doc.item(S.doc, id) || {}).g));
    S.pick(next, row.item && groups.size === 1 ? row.item.g : null);
    if (next.length) CS.page.reveal(CS.geo.union(S.picked().map(CS.geo.bounds)));
  }

  function rename(id) {
    const row = model.find(one => one.item && one.item.id === id);
    if (!row || naming) return;
    const spot = CS.$('.cs-layer__name', row.el), item = row.item;
    const box = h('input', {type: 'text', class: 'cs-layer__input', value: CS.doc.nameOf(item), maxlength: '60', 'aria-label': 'Name of this layer', autocomplete: 'off', spellcheck: 'false'});
    naming = id;
    const main = CS.$('.cs-layer__main', row.el);
    main.hidden = true;
    main.after(box);
    box.focus();
    box.select();
    const done = keep => {
      if (!naming) return;
      naming = null;
      const name = box.value.trim(), back = document.activeElement === box;
      box.remove();
      main.hidden = false;
      // Without a name of its own a layer is called after what it shows
      const next = name && name !== CS.doc.nameOf(CS.doc.patched(item, {nm: undefined})) ? name : undefined;
      if (keep && next !== item.nm) S.change('Named', d => CS.doc.edit(d, [id], () => ({nm: next})));
      draw();
      const now = back && rows.get(id);
      if (now) CS.$('.cs-layer__main', now.el).focus({preventScroll: true});
      if (spot.isConnected) spot.textContent = CS.doc.nameOf(CS.doc.item(S.doc, id) || item);
    };
    box.addEventListener('blur', () => done(true));
    box.addEventListener('keydown', e => {
      if (e.key !== 'Enter' && e.key !== 'Escape') return;
      e.preventDefault();
      e.stopPropagation();
      done(e.key === 'Enter');
    });
  }

  // ── Layers: another order ─────────────────────────────────────────────────

  /* Where things land that are let go above row k: above which item of the design, and in which group.
   * Whole groups don't go into another group: they land above or below it (way: 'up', 'down' or the nearer side). */
  function landing(k, ids, way) {
    const moving = new Set(ids), all = S.doc.items, whole = new Set();
    new Set(all.filter(i => i.g && moving.has(i.id)).map(i => i.g)).forEach(g => {
      if (all.filter(i => i.g === g).every(i => moving.has(i.id))) whole.add(g);
    });
    const loose = all.filter(i => moving.has(i.id) && !whole.has(i.g));
    const still = row => !idsOf(row).every(id => moving.has(id));
    const lower = n => {                                 // the item that ends up right in front of them
      for (let at = n; at >= 0; at -= 1) {
        const row = model[at];
        if (!still(row)) continue;
        if (row.item) return row.item.id;
        if (row.folded) return row.items[row.items.length - 1].id;
      }
      return null;
    };
    let up = k - 1, down = k;
    while (up >= 0 && !still(model[up])) up -= 1;
    while (down < model.length && !still(model[down])) down += 1;
    const above = model[up], below = model[down];
    let g = null;
    if (above && above.head) g = above.folded ? null : above.g;
    else if (above && above.item.g && ((below && below.item && below.item.g === above.item.g)
      || (loose.length && loose.every(i => i.g === above.item.g)))) g = above.item.g;
    if (g && whole.size) {
      let head = up, end = up;
      while (!model[head].head) head -= 1;
      while (model[end + 1] && model[end + 1].item && model[end + 1].item.g === g) end += 1;
      const under = way === 'down' || (way !== 'up' && k - head > (end - head + 1) / 2);
      return {before: lower(under ? end : head - 1), g: null, whole};
    }
    return {before: lower(up), g, whole};
  }

  function move(ids, k, way) {
    const {before, g, whole} = landing(k, ids, way);
    const done = S.change('Order changed', d => {
      let next = CS.doc.place(d, ids, before);
      next = CS.doc.edit(next, ids, i => (whole.has(i.g) || (i.g || null) === g ? null : {g: g || undefined}));
      // One thing alone is no group
      const count = {};
      next.items.forEach(i => { if (i.g) count[i.g] = (count[i.g] || 0) + 1; });
      next = CS.doc.edit(next, next.items.filter(i => count[i.g] === 1).map(i => i.id), () => ({g: undefined}));
      return next.items.every((item, n) => item === d.items[n]) ? d : next;
    });
    if (done) CS.emit('pick');
    return done;
  }

  function dragging(box) {
    let from = null, on = false, to = null, roll = 0, y = 0;
    const line = h('div', {class: 'cs-layers__line', 'aria-hidden': 'true'});
    const scroller = box.closest('.cs-panel__body');

    const target = () => {
      to = model.findIndex(row => { const r = row.el.getBoundingClientRect(); return y < r.top + r.height / 2; });
      if (to < 0) to = model.length;
      const near = model[Math.min(to, model.length - 1)].el;
      line.style.top = `${near.offsetTop + (to === model.length ? near.offsetHeight : 0)}px`;
    };
    /* Near the end of the panel the list goes on by itself */
    const rolling = () => {
      const r = scroller.getBoundingClientRect(), by = y < r.top + 36 ? -7 : y > r.bottom - 36 ? 7 : 0;
      if (by) { scroller.scrollTop += by; target(); }
      roll = requestAnimationFrame(rolling);
    };
    const end = drop => {
      if (!from) return;
      const {ids} = from;
      from = null;
      if (!on) return;
      on = false;
      cancelAnimationFrame(roll);
      line.remove();
      model.forEach(row => row.el.classList.remove('is-moving'));
      box.classList.remove('is-dragging');
      if (drop && to !== null) move(ids, to);
      setTimeout(() => { dragged = false; }, 0);
    };

    box.addEventListener('pointerdown', e => {
      const el = e.target.closest('.cs-layer'), row = el && model.find(one => one.el === el);
      if (!row || e.button || naming || e.target.closest('.cs-layer__do, .cs-layer__fold')) return;
      if (e.pointerType === 'touch' && !e.target.closest('.cs-layer__grip')) return;       // a finger on the name scrolls the list
      // What is chosen moves together. Of a whole group that is chosen a member moves alone: its heading moves all of it
      const own = idsOf(row), group = row.item && row.item.g, chosen = id => S.chosen.includes(id);
      const held = own.every(chosen) && !(group && S.doc.items.every(i => i.g !== group || chosen(i.id)));
      from = {y: e.clientY, id: e.pointerId, ids: held ? S.chosen.slice() : own};
      dragged = false;
    });
    box.addEventListener('pointermove', e => {
      if (!from || e.pointerId !== from.id) return;
      y = e.clientY;
      if (!on) {
        if (Math.abs(y - from.y) < 5) return;
        on = dragged = true;
        box.setPointerCapture(e.pointerId);
        box.classList.add('is-dragging');
        model.forEach(row => row.el.classList.toggle('is-moving', idsOf(row).every(id => from.ids.includes(id))));
        box.parentNode.append(line);
        rolling();
      }
      target();
    });
    box.addEventListener('pointerup', () => end(true));
    box.addEventListener('pointercancel', () => end(false));
    // A finger is held by the grip first: that it goes over to the list isn't the end
    box.addEventListener('lostpointercapture', e => { if (e.target === box) end(false); });
  }

  function keyed(e) {
    const at = model.findIndex(row => row.el.contains(e.target)), row = model[at];
    if (!row || e.target.tagName === 'INPUT') return;
    if (e.key === 'F2' && row.item) { e.preventDefault(); rename(row.item.id); return; }
    const by = {ArrowUp: -1, ArrowDown: 1}[e.key], to = {Home: 0, End: model.length - 1}[e.key];
    if (by === undefined && to === undefined) return;
    e.preventDefault();
    if (e.altKey && by) {
      const ids = idsOf(row), size = row.item || row.folded ? 1 : row.items.length + 1;
      if (at + by < 0 || (by > 0 && at + size >= model.length)) return;
      if (move(ids, by < 0 ? at - 1 : at + size + 1, by < 0 ? 'up' : 'down')) CS.tell(`${nameOf(row)} moved ${by < 0 ? 'forward' : 'backward'}`);
      return;
    }
    const next = model[to !== undefined ? to : CS.clamp(at + by, 0, model.length - 1)];
    CS.$('.cs-layer__main', next.el).focus();
  }

  // ── Layers: the panel ─────────────────────────────────────────────────────

  function ground() {
    const spot = CS.$('.cs-layer__ground', list.parentNode);
    if (spot) spot.style.background = CS.paintCss(S.doc.bg);
  }

  function layers(body) {
    const tool = (label, act, sign, needs) => {
      const button = CS.ui.button({label, act, icon: sign, text: false});
      button.dataset.needs = needs;
      return button;
    };
    const pick = h('button', {type: 'button', class: 'cs-chip-btn', 'aria-pressed': 'false', text: 'Choose several', on: {click: () => {
      several = !several;
      pick.setAttribute('aria-pressed', String(several));
    }}});
    list = h('ul', {class: 'cs-layers', 'aria-label': 'What is on the page, from the front to the back'});
    body.replaceChildren(
      h('div', {class: 'cs-layers__top'}, CS.ui.note('The top of the list is in front. Drag a layer to move it.'), pick),
      h('div', {class: 'cs-layers__tools', role: 'group', 'aria-label': 'Order and groups'},
        tool('Bring to the front', 'front', 'front', 1), tool('Bring forward', 'forward', 'forward', 1),
        tool('Send backward', 'backward', 'backward', 1), tool('Send to the back', 'back', 'back', 1),
        h('span', {class: 'cs-layers__gap'}), tool('Group', 'group', 'fa-object-group', 2), tool('Ungroup', 'ungroup', 'fa-object-ungroup', 1)),
      h('div', {class: 'cs-layers__box'}, list, h('div', {class: 'cs-none'}, icon('fa-layer-group'), h('p', {text: 'Nothing is on the page yet.'}))),
      h('button', {type: 'button', class: 'cs-layer cs-layer--page', data: {key: 'layer-page'}, on: {click: () => CS.panel.open('background', true)}},
        h('span', {class: 'cs-layer__pic cs-layer__ground', 'aria-hidden': 'true'}), h('span', {class: 'cs-layer__name', text: 'Background'}),
        icon('fa-chevron-right')));
    list.addEventListener('keydown', keyed);
    dragging(list);
  }

  const redraw = () => { draw(); ground(); };
  CS.panel.add('layers', {build: layers, shown: redraw, changed: redraw, picked: () => mark(true)});

  // ── Versions ──────────────────────────────────────────────────────────────

  const kept = new Map();                                // the designs of versions, by design and number
  let entries = null, shownFor = null, trouble = '', asking = null;

  const address = more => `${CS.data.urls.designs}/${CS.save.id}/versions${more || ''}`;

  function versionDoc(n) {
    const key = `${CS.save.id}:${n}`;
    if (!kept.has(key)) {
      kept.set(key, CS.get(address(`/${n}`)).then(async ({ok, data}) => {
        if (!ok) { kept.delete(key); throw new Error(data.error); }
        await CS.page.engine.loadFonts(data.doc, CS.page.context.values).catch(() => {});
        return data.doc;
      }));
    }
    return kept.get(key);
  }

  const small = CS.lazily(spot => {
    versionDoc(spot.number).then(d => { spot.replaceChildren(CS.pictureOf(d, null, '')); spot.classList.toggle('is-tall', d.page === 'portrait'); })
      .catch(() => spot.replaceChildren(icon('fa-image')));
  });

  /* A version as large as the window allows, before it takes the place of the page */
  async function look(entry) {
    let d;
    try { d = await versionDoc(entry.n); } catch (error) { CS.say(error.message || "That version couldn't load. Try again."); return; }
    const when = CS.when(entry.at);
    const picture = h('div', {class: `cs-look${d.page === 'portrait' ? ' is-tall' : ''}`}, CS.pictureOf(d, null, `The design ${when}`));
    const answer = await CS.ask({title: `Saved ${when}`, text: entry.by ? `By ${entry.by}. The page as it is now is kept as a version too.`
      : 'The page as it is now is kept as a version too.', body: picture, wide: true, choices: [['', 'Close'], ['back', 'Bring it back', 'main']]});
    if (answer === 'back') await back(entry);
  }

  async function back(entry) {
    CS.text.close();
    // The page of now has to be with the server first: it becomes a version of its own there
    if (!await CS.save.now({keep: true})) { CS.say("The page couldn't be saved first, so nothing was brought back. Try again."); return; }
    const {ok, data} = await CS.post(address(`/${entry.n}/restore`));
    if (!ok) { CS.say(data.error || "That version couldn't be brought back. Try again."); return; }
    CS.save.took(data, data.doc);
    S.pick([]);
    S.change('Version brought back', () => data.doc);
    CS.page.fit();
    CS.page.fonts();
    CS.say(`The version from ${CS.when(entry.at)} is back.`, ['Undo', () => CS.act.undo()]);
    load();
  }

  function versions(body) {
    const id = CS.save.id, keep = CS.ui.button({label: 'Keep this version', icon: 'fa-bookmark', look: 'wide', key: 'version-keep', run: async () => {
      await CS.act.save();
      load();
    }});
    const told = text => h('div', {class: 'cs-none'}, icon('fa-clock-rotate-left'), h('p', {text}));
    let content;
    if (!id) content = told('This design has no earlier versions yet. They appear here once it is saved.');
    else if (trouble) content = h('div', {class: 'cs-none'}, h('p', {text: trouble}), CS.ui.button({label: 'Try again', run: load}));
    else if (!entries) content = h('div', {class: 'cs-none', role: 'status'}, h('span', {class: 'cs-spin', 'aria-hidden': 'true'}), h('p', {text: 'Looking for earlier versions'}));
    else if (!entries.length) content = told('No earlier versions yet. The portal keeps one after every pause, and whenever you press Save.');
    else {
      content = h('ul', {class: 'cs-versions', 'aria-label': 'Earlier versions, the newest first'}, entries.map(entry => {
        const pic = h('span', {class: 'cs-version__pic', 'aria-hidden': 'true'});
        pic.number = entry.n;
        small.observe(pic);
        return h('li', {}, h('button', {type: 'button', class: 'cs-version', data: {key: `version-${entry.n}`, version: String(entry.n)}, on: {click: () => look(entry)}}, pic,
          h('span', {class: 'cs-version__words'}, h('strong', {text: CS.when(entry.at).replace(/^t/, 'T')}), entry.by ? h('small', {text: entry.by}) : null)));
      }));
    }
    const top = body.scrollTop;
    body.replaceChildren(h('div', {class: 'cs-versions__top'}, CS.ui.note(`Look at an earlier save and bring it back. The last ${(CS.data.limits || {}).versions || 30} are kept.`), keep), content);
    body.scrollTop = top;
  }

  async function load() {
    if (CS.save.id !== shownFor) { entries = null; shownFor = CS.save.id; }
    if (CS.panel.now !== 'versions') return;
    trouble = '';
    versions(CS.panel.body('versions'));
    if (!CS.save.id) return;
    const mine = asking = {}, {ok, data} = await CS.get(address());
    if (mine !== asking) return;                         // a later question is on its way
    if (ok) entries = data.versions; else trouble = data.error || "The earlier versions couldn't load.";
    if (CS.panel.now === 'versions') versions(CS.panel.body('versions'));
  }

  CS.panel.add('versions', {build: () => {}, shown: load});
  CS.on('saved', CS.later(400, () => { if (CS.panel.now === 'versions') load(); }));
}(CertStudio));
