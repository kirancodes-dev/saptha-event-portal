/* The certificate studio (UPG-801): the design being edited, what is chosen, and undo.
 *
 * An item is never changed in place: a change makes a new object for it and a
 * new list around the old ones. So a step of the history costs next to nothing,
 * and the page sees at a glance which items to draw again (the object differs).
 *
 *   CS.state.change('Made bold', doc => CS.doc.edit(doc, ids, () => ({b: 1})));
 *
 * A gesture (a drag, a slider) is one step: begin(), live(…) as often as needed, end('Moved').
 */
(function (CS) {
  'use strict';

  const STEPS = 200, GROUPED = 1200;

  // ── A design with one thing different: plain functions, nothing on the screen ─

  /* The item with some settings changed; undefined takes a setting away */
  function patched(item, patch) {
    if (!patch) return item;
    const out = Object.assign({}, item, patch);
    Object.keys(patch).forEach(key => { if (patch[key] === undefined) delete out[key]; });
    return out;
  }

  const doc = CS.doc = {
    patched,

    blank: page => ({v: 2, page: page || 'landscape', bg: '@5', theme: {c: ['#0c1240', '#c9a020', '#1a1a1a', '#5b6275',
      '#ffffff', '#f6f1e3'], f: {head: 'playfair', body: 'montserrat', script: 'greatvibes'}}, items: []}),

    size: d => CertDraw.PAGES[d.page],
    item: (d, id) => d.items.find(item => item.id === id),

    /* recipe(item) gives the settings to change */
    edit(d, ids, recipe) {
      const wanted = new Set(ids);
      let touched = false;
      const items = d.items.map(item => {
        if (!wanted.has(item.id)) return item;
        const next = patched(item, recipe(item));
        if (next !== item) touched = true;
        return next;
      });
      return touched ? Object.assign({}, d, {items}) : d;
    },

    add: (d, items, at) => {
      const list = d.items.slice();
      list.splice(at === undefined ? list.length : at, 0, ...items);
      return Object.assign({}, d, {items: list});
    },

    drop: (d, ids) => Object.assign({}, d, {items: d.items.filter(item => !ids.includes(item.id))}),

    /* front, back, forward or backward; the chosen ones keep their order among themselves */
    order(d, ids, how) {
      const wanted = new Set(ids), picked = d.items.filter(i => wanted.has(i.id));
      const rest = d.items.filter(i => !wanted.has(i.id));
      if (!picked.length) return d;
      let at = how === 'front' ? rest.length : 0;
      if (how === 'forward' || how === 'backward') {
        const edge = d.items.indexOf(how === 'forward' ? picked[picked.length - 1] : picked[0]);
        const next = how === 'forward' ? d.items.slice(edge + 1).find(i => !wanted.has(i.id))
          : d.items.slice(0, edge).reverse().find(i => !wanted.has(i.id));
        if (!next) return d;
        at = rest.indexOf(next) + (how === 'forward' ? 1 : 0);
      }
      const items = rest.slice();
      items.splice(at, 0, ...picked);
      return items.every((item, n) => item === d.items[n]) ? d : Object.assign({}, d, {items});
    },

    /* The items at this place in the list (0 is the lowest), as dragging a layer does */
    place(d, ids, before) {
      const wanted = new Set(ids), picked = d.items.filter(i => wanted.has(i.id));
      const rest = d.items.filter(i => !wanted.has(i.id));
      const at = before === null ? rest.length : rest.findIndex(i => i.id === before);
      const items = rest.slice();
      items.splice(at < 0 ? rest.length : at, 0, ...picked);
      return Object.assign({}, d, {items});
    },

    /* Together from now on, at the height of the highest of them */
    group(d, ids, id) {
      const wanted = new Set(ids), picked = d.items.filter(i => wanted.has(i.id)).map(i => patched(i, {g: id}));
      const top = d.items.map(i => wanted.has(i.id)).lastIndexOf(true);
      const below = d.items.slice(0, top + 1).filter(i => !wanted.has(i.id));
      return Object.assign({}, d, {items: [...below, ...picked, ...d.items.slice(top + 1)]});
    },

    ungroup: (d, ids) => doc.edit(d, ids, item => (item.g ? {g: undefined} : null)),

    /* Everything that belongs with these: whole groups */
    whole(d, ids) {
      const groups = new Set(d.items.filter(i => ids.includes(i.id) && i.g).map(i => i.g));
      return d.items.filter(i => ids.includes(i.id) || (i.g && groups.has(i.g))).map(i => i.id);
    },

    /* Copies with ids (and groups) of their own */
    fresh(items) {
      const groups = {};
      return items.map(item => {
        const out = Object.assign({}, item, {id: CS.uid()});
        if (item.g) out.g = groups[item.g] = groups[item.g] || CS.uid();
        return out;
      });
    },

    /* What the layers and messages call an item */
    nameOf(item) {
      if (item.nm) return item.nm;
      if (item.t === 'text') {
        const labels = {};
        (CS.data ? CS.data.fields : []).forEach(([key, label]) => { labels[key] = label; });
        const words = item.text.replace(/\{\{\s*([a-z_]+)\s*\}\}/g, (all, key) => labels[key] || key)
          .replace(/\*\*|[[\]]/g, '').replace(/\s+/g, ' ').trim();
        return words.slice(0, 40) || 'Empty text';
      }
      const lib = CS.library || {}, named = map => map && (map[item.art] || map[item.shape] || {}).n;
      return {line: 'Line', frame: 'Frame', qr: 'QR code', signs: item.n ? `Signature ${item.n}` : 'Signatures',
        path: 'Drawing', image: {logo: 'Logo', 'logo-light': 'Logo, light', crest: 'Shield'}[item.src] || 'Picture',
        shape: {rect: 'Rectangle', ellipse: 'Circle'}[item.shape] || named(lib.shapes) || 'Shape',
        art: named(lib.art) || 'Artwork', pattern: named(lib.art) || 'Pattern'}[item.t];
    }
  };

  // ── The design on the screen ──────────────────────────────────────────────

  const past = [], future = [];
  let base = null;                       // the design before the gesture that is going on
  let lastKey = null, lastTime = 0;

  const state = CS.state = {
    doc: null,
    chosen: [],
    inside: null,                        // the group that was opened with a double click

    start(design) {
      state.doc = design;
      state.chosen = [];
      state.inside = null;
      past.length = future.length = 0;
      base = lastKey = null;
      CS.emit('doc', {before: null, after: design, live: false, start: true});
      CS.emit('pick');
      CS.emit('history');
    },

    // Choosing
    pick(ids, inside) {
      const known = new Set(state.doc.items.map(i => i.id));
      const next = Array.from(new Set(ids)).filter(id => known.has(id));
      state.inside = inside || null;
      if (next.length === state.chosen.length && next.every((id, n) => id === state.chosen[n])) return;
      state.chosen = next;
      lastKey = null;
      CS.emit('pick');
    },
    picked: () => state.doc.items.filter(item => state.chosen.includes(item.id)),
    free: () => state.picked().filter(item => !item.lock),
    one: () => (state.chosen.length === 1 ? doc.item(state.doc, state.chosen[0]) : null),

    /* One step. The same `key` shortly after joins the step before it, as with typing or an arrow held down. */
    change(label, recipe, key) {
      const before = state.doc, after = recipe(before);
      if (!after || after === before) return false;
      const now = Date.now(), joins = key && key === lastKey && now - lastTime < GROUPED && past.length;
      if (!joins) remember(label, before);
      lastKey = key || null;
      lastTime = now;
      show(after, before, false);
      return true;
    },
    seal() { lastKey = null; },

    begin() { base = {doc: state.doc, chosen: state.chosen.slice()}; },
    live(recipe) {
      const before = state.doc, after = recipe(base.doc);
      if (after !== before) show(after, before, true);
    },
    end(label) {
      if (!base) return false;
      const start = base;
      base = null;
      if (start.doc === state.doc) return false;
      remember(label, start.doc, start.chosen);
      lastKey = null;
      show(state.doc, state.doc, false);
      return true;
    },
    cancel() {
      if (!base) return;
      const start = base, before = state.doc;
      base = null;
      state.chosen = start.chosen;
      show(start.doc, before, false, true);
      CS.emit('pick');
    },
    busy: () => Boolean(base),

    undo: () => step(past, future),
    redo: () => step(future, past),
    canUndo: () => past.length > 0,
    canRedo: () => future.length > 0,
    steps: () => past.length
  };

  function remember(label, before, chosen) {
    past.push({doc: before, chosen: chosen || state.chosen.slice(), label});
    if (past.length > STEPS) past.shift();
    future.length = 0;
  }

  function show(after, before, live, quiet) {
    state.doc = after;
    const known = new Set(after.items.map(i => i.id)), kept = state.chosen.filter(id => known.has(id));
    const lost = kept.length !== state.chosen.length;
    state.chosen = kept;
    CS.emit('doc', {before, after, live, quiet: Boolean(quiet)});
    if (lost) CS.emit('pick');
    if (!live) CS.emit('history');
  }

  function step(from, to) {
    if (base) state.cancel();
    const entry = from.pop();
    if (!entry) return null;
    const before = state.doc;
    to.push({doc: before, chosen: state.chosen.slice(), label: entry.label});
    lastKey = null;
    state.doc = entry.doc;
    const known = new Set(entry.doc.items.map(i => i.id));
    state.chosen = entry.chosen.filter(id => known.has(id));
    CS.emit('doc', {before, after: entry.doc, live: false, history: true});
    CS.emit('pick');
    CS.emit('history');
    return entry.label;
  }
}(CertStudio));
