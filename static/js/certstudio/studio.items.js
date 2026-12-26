/* The certificate studio (UPG-801): making items, putting them on the page, and keeping
 * a text's box right for its words. Also small pictures of items for the panels, drawn
 * by the same engine as the page.
 */
(function (CS) {
  'use strict';

  const {two} = CS.geo;

  // ── New items, with every setting the engine reads ────────────────────────

  const base = (t, w, h, more) => Object.assign({id: CS.uid(), t, x: 0, y: 0, w, h}, more);

  const make = CS.make = {
    text: (text, more) => base('text', 420, 30, Object.assign({text, font: '@body', size: 16, fill: '@3', al: 'c', va: 'm',
      lh: 1.25, ls: 0}, more)),
    shape(key, more) {
      const known = CS.library.shapes[key] || {}, ar = known.ar || (key === 'rect' ? 1.4 : 1);
      const w = ar >= 1 ? Math.min(300, 110 * Math.sqrt(ar) * Math.min(1.6, Math.sqrt(ar))) : 110 * Math.sqrt(ar);
      return base('shape', two(w), two(w / ar), Object.assign({shape: key, fill: '@2', stroke: null, sw: 0}, more));
    },
    line: more => base('line', 220, 14, Object.assign({stroke: '@2', sw: 1.5, cap: 'b', a: 'none', b: 'none'}, more)),
    frame(look) {
      const [w, h] = CS.doc.size(CS.state.doc);
      return base('frame', w, h, Object.assign({lines: []}, CS.copy(look)));
    },
    art(id, more) {
      const [vw, vh] = CS.library.art[id].vb, ar = vw / vh, wide = ar > 3 ? 260 : ar >= 1 ? 130 : 130 * ar;
      return base('art', two(wide), two(wide / ar), Object.assign({art: id, c: make.slots(id)}, more));
    },
    pattern(id, more) {
      const [w, h] = CS.doc.size(CS.state.doc);
      return base('pattern', w, h, Object.assign({art: id, size: 48, c: make.slots(id)}, more));
    },
    /* The first two colours of an artwork follow the design's theme; stickers and gold, silver and bronze keep their own */
    slots: id => CS.library.art[id].c.map((own, n) => (n < 2 && CS.library.art[id].cat !== 'Stickers' && !/-(gold|silver|bronze)$/.test(id) ? `@${n + 1}` : null)),
    image(src, ar, more) {
      const area = 170 * 110, w = Math.min(380, Math.sqrt(area * ar)), image = base('image', two(w), two(w / ar), {src});
      if (src.startsWith('asset:')) image.ar = CS.round(ar, 5);
      return Object.assign(image, more);
    },
    qr: more => base('qr', 68, 68, Object.assign({fg: '#000000', bg: '#ffffff', pad: 4, style: 'square', rad: 0}, more)),
    signs: more => base('signs', 520, 96, Object.assign({n: 0, line: '@3', lw: 0.8, al: 'c', gap: 36, font: '@body', size: 11,
      c: '@3', b: 1, font2: '@body', size2: 8.5, c2: '@4'}, more))
  };

  // ── Onto the page ─────────────────────────────────────────────────────────

  /* How many items at the bottom are the page's ground: as large as the page, and of these kinds */
  CS.groundOf = function (d, kinds = ['shape', 'pattern', 'image', 'path', 'art', 'frame']) {
    const [w, h] = CS.doc.size(d);
    const covers = box => box.w >= w * 0.92 && box.h >= h * 0.92;
    const n = d.items.findIndex(i => !kinds.includes(i.t) || !covers(CS.geo.bounds(i)));
    return n < 0 ? d.items.length : n;
  };

  /* Adds items around the middle of the page, or around `at` (a place on the page), and chooses them.
   * `low` puts them just above the page's ground; `stay` leaves them where they are. */
  CS.insert = function (items, {at, low, stay, label} = {}) {
    const d = CS.state.doc, [pw, ph] = CS.doc.size(d), box = CS.geo.union(items);
    if (d.items.length + items.length > ((CS.data.limits || {}).items || 400)) {
      CS.say('This design has as many items as it can hold. Delete some first.');
      return null;
    }
    let dx = 0, dy = 0;
    if (!stay) {
      const [cx, cy] = at || [pw / 2, ph / 2];
      dx = cx - box.x - box.w / 2;
      dy = cy - box.y - box.h / 2;
      // Not exactly over something added before
      const taken = () => d.items.some(i => Math.abs(i.x + i.w / 2 - box.x - dx - box.w / 2) < 3
        && Math.abs(i.y + i.h / 2 - box.y - dy - box.h / 2) < 3);
      for (let n = 0; !at && n < 12 && taken(); n++) { dx += 14; dy += 14; }
    }
    const put = items.map(i => Object.assign({}, i, {x: two(i.x + dx), y: two(i.y + dy)}));
    CS.state.change(label || 'Added', doc => CS.doc.add(doc, put, low ? CS.groundOf(doc) : undefined));
    CS.state.pick(put.map(i => i.id));
    CS.tell(`${put.length === 1 ? CS.doc.nameOf(put[0]) : `${put.length} items`} added`);
    CS.emit('added', put);
    return put;
  };

  // ── The QR code and its place ─────────────────────────────────────────────

  const MARGIN = 40;

  /* A free place for a box in the row of the signatures: at the foot in the middle, then right, then left.
   * Free: no text, signatures or other code there. Without any, the one with the least in the way. */
  CS.freeSpot = function (d, w, h, except) {
    const [pw, ph] = CS.doc.size(d), others = d.items.filter(i => !i.hide && ['text', 'signs', 'qr'].includes(i.t) && !(except || []).includes(i.id));
    const row = others.find(i => i.t === 'signs'), foot = row ? row.y + row.h : ph - MARGIN;
    const y = two(CS.clamp(row ? row.y + row.h / 2 - h / 2 : foot - h, MARGIN, ph - MARGIN - h));
    const spots = [(pw - w) / 2, pw - MARGIN - w, MARGIN].map(x => ({x: two(x), y, w, h}));
    const areas = others.map(i => (i.t === 'text' ? inkOf(i) : CS.geo.bounds(i))).filter(Boolean);
    const inWay = spot => areas.reduce((sum, a) => sum + Math.max(0, Math.min(a.x + a.w, spot.x + w) - Math.max(a.x, spot.x))
      * Math.max(0, Math.min(a.y + a.h, spot.y + h) - Math.max(a.y, spot.y)), 0);
    return spots.find(spot => !inWay(spot)) || spots.slice().sort((a, b) => inWay(a) - inWay(b))[0];
  };

  /* Where the letters of a text really are, not its whole box */
  function inkOf(item) {
    const b = CS.page.engine.text(item, CS.page.context.values, CS.state.doc.theme);
    if (!b.lines.length && !b.glyphs.length) return null;
    const [dx, dy] = CS.geo.turn(b.left + b.width / 2 - item.w / 2, b.top + b.height / 2 - item.h / 2, item.r || 0);
    return CS.geo.bounds({x: item.x + item.w / 2 + dx - b.width / 2, y: item.y + item.h / 2 + dy - b.height / 2, w: b.width, h: b.height, r: item.r});
  }

  /* The code with "Scan to verify" and the certificate's number under it, together, in its proper place */
  CS.addQr = function () {
    const g = CS.uid(), wide = 124, words = {size: 7.5, fill: '@4', g, va: 't'};
    const box = CS.freeSpot(CS.state.doc, wide, 91), x = box.x, y = box.y;
    return CS.insert([make.qr({x: two(x + (wide - 68) / 2), y, g}), make.text('Scan to verify', Object.assign({x, y: two(y + 71), w: wide, h: 10, b: 1}, words)),
      make.text('{{number}}', Object.assign({x, y: two(y + 81), w: wide, h: 10, one: 1}, words, {size: 7}))], {stay: true, label: 'QR code added'});
  };

  /* A code that phones read: the right size, colours and margin, upright, and nothing on it */
  CS.mendQr = function (id) {
    const d = CS.state.doc, item = CS.doc.item(d, id), side = Math.max(68, CS.geo.qrSide(item.w, item.h));
    const ids = item.g ? d.items.filter(i => i.g === item.g).map(i => i.id) : [id], box = CS.geo.union(d.items.filter(i => ids.includes(i.id)));
    const mended = {w: side, h: side, r: undefined, fx: undefined, fy: undefined, o: undefined, fg: '#000000', bg: '#ffffff', pad: 4, style: 'square', rad: 0};
    // The words under it move down as it grows; then all of it goes to the free place together
    const grown = side - item.h, wide = Math.max(box.w, side), tall = box.h + Math.max(0, grown), to = CS.freeSpot(d, wide, tall, ids);
    CS.state.change('QR code put right', doc => CS.doc.edit(doc, ids, i => (i.id === id
      ? Object.assign({}, mended, {x: two(to.x + (wide - side) / 2), y: two(to.y + item.y - box.y)})
      : {x: two(to.x + i.x - box.x + (wide - box.w) / 2), y: two(to.y + i.y - box.y + (i.y >= item.y + item.h / 2 ? grown : 0))})));
    CS.state.pick(ids);
  };

  /* The empty edge a code needs around it, four of its dots wide */
  CS.quietZone = function (item) {
    const n = CS.page.context.qr.length || 37, out = Math.max(0, 4 - item.pad) * item.w / (n + 2 * item.pad);
    return {x: item.x - out, y: item.y - out, w: item.w + 2 * out, h: item.h + 2 * out, r: item.r};
  };

  // ── A text and its box ────────────────────────────────────────────────────

  const block = item => CS.page.engine.text(item, CS.page.context.values, CS.state.doc.theme);

  /* The height the words need at their full size in this width */
  function natural(item) {
    if (item.curve) return Math.max(item.size * 1.3, block(Object.assign({}, item, {w: 5000, h: 5000})).height + 1);
    const lines = block(Object.assign({}, item, {h: 9000})).lines.length || 1;
    return two(lines * item.size * item.lh);
  }

  const snug = item => Math.abs(item.h - natural(item)) <= Math.max(2, item.size * 0.45);

  /* The box with another height, held where its words are: at the top, the middle or the foot */
  function taller(item, h) {
    const way = {t: 1, m: 0, b: -1}[item.va], [dx, dy] = CS.geo.turn(0, way * (h - item.h) / 2, item.r || 0);
    const cx = item.x + item.w / 2 + dx, cy = item.y + item.h / 2 + dy;
    return {x: two(cx - item.w / 2), y: two(cy - h / 2), h: two(h)};
  }

  function wider(item, w) {
    const way = {l: 1, c: 0, r: -1}[item.al], [dx, dy] = CS.geo.turn(way * (w - item.w) / 2, 0, item.r || 0);
    const cx = item.x + item.w / 2 + dx, cy = item.y + item.h / 2 + dy;
    return {x: two(cx - w / 2), y: two(cy - item.h / 2), w: two(w)};
  }

  // Words that stand on a circle with other things, as in a club's logo: how far round they may run, above and below
  const ROUND = [62, 36];

  /* Other words, or other letters, on the same circle: they take more or less of it, and get smaller when it is full */
  function round(item, patch) {
    const was = block(item).hub, next = CS.doc.patched(item, patch), whole = {w: 9000, h: 9000}, wide = block(Object.assign({}, next, whole)).hub;
    if (!was || !wide) return null;
    const most = Math.max(Math.abs(item.curve), ROUND[item.curve > 0 ? 0 : 1]), needs = Math.abs(next.curve) * wide.r / was.r;
    const size = two(needs > most ? next.size * most / needs : next.size);
    const made = Object.assign({}, next, {curve: two(Math.sign(item.curve) * Math.min(most, needs)), size, w: two(Math.max(item.w, 2 * (was.r + size) + 2))});
    made.h = two(block(Object.assign({}, made, whole)).height + 1);
    const [ox, oy] = CS.geo.turn(0, was.y - item.h / 2, item.r || 0), [nx, ny] = CS.geo.turn(0, block(made).hub.y - made.h / 2, item.r || 0);
    return Object.assign({}, patch, {curve: made.curve, size, w: made.w, h: made.h,
      x: two(item.x + item.w / 2 + ox - nx - made.w / 2), y: two(item.y + item.h / 2 + oy - ny - made.h / 2)});
  }

  /* Words on a circle: `r` from its middle (cx, cy), above it or, with `under`, below it */
  CS.make.round = function (words, cx, cy, r, {under, size, ...more}) {
    const item = make.text(words, Object.assign({size, b: 1, ls: 60, curve: under ? -30 : 50, va: under ? 'b' : 't', w: 9000, h: 9000}, more));
    const needs = Math.abs(item.curve) * block(item).hub.r / r, most = ROUND[under ? 1 : 0];
    Object.assign(item, {curve: two((under ? -1 : 1) * Math.min(needs, most)), size: two(needs > most ? size * most / needs : size)});
    item.h = two(block(item).height + 1);
    item.w = two(2 * (r + item.size) + 2);
    return Object.assign(item, {x: two(cx - item.w / 2), y: two(cy - block(item).hub.y)});
  };

  const SHAPING = ['text', 'font', 'size', 'b', 'lh', 'ls', 'case', 'curve', 'one'];

  CS.size = {
    natural,
    snug,
    wider,
    taller,

    /* A text with other settings, and a box that has room for it, so that a larger size really is larger */
    text(item, patch) {
      if (item.t !== 'text' || !SHAPING.some(key => key in patch)) return patch;
      if (item.g && item.curve && item.al === 'c' && !('curve' in patch)) { const kept = round(item, patch); if (kept) return kept; }
      const fitted = snug(item), out = Object.assign({}, patch);
      let next = CS.doc.patched(item, out);
      if (next.one || next.curve) {
        const need = block(Object.assign({}, next, {w: 9000, h: 9000})).width + 2, most = CS.doc.size(CS.state.doc)[0] - 24;
        if (need > next.w && next.w < most) { Object.assign(out, wider(next, Math.min(most, need))); next = CS.doc.patched(item, out); }
      }
      const h = natural(next);
      if (h > next.h + 0.5 || (fitted && Math.abs(h - next.h) > 0.5)) Object.assign(out, taller(next, h));
      return out;
    },

    /* The item in the box a handle made: letters grow from a corner, and run on in a wider box from a side */
    fit(item, to, key, middle) {
      if (item.t === 'qr') {
        const side = two(Math.max(CS.geo.qrSide(0, 0), key === 'e' || key === 'w' ? to.w : key === 'n' || key === 's' ? to.h : Math.min(to.w, to.h)));
        const at = (from, long, low) => two(middle ? from + (long - side) / 2 : key.includes(low) ? from + long - side : from);
        return {x: at(to.x, to.w, 'w'), y: at(to.y, to.h, 'n'), w: side, h: side};
      }
      const corner = key.length === 2, k = to.w / item.w, even = Math.abs(k - to.h / item.h) < 0.02;
      if (item.t === 'text') {
        if (corner && even) return Object.assign(CS.geo.scaled(item, k), to);
        if (key === 'n' || key === 's' || item.one || item.curve || corner) return to;
        const next = Object.assign({}, item, to), h = natural(next);
        return Object.assign({}, to, snug(item) || h > item.h ? taller(next, h) : {});
      }
      if (item.t === 'signs' && corner && even) return Object.assign(CS.geo.scaled(item, k), to);
      if (item.t === 'image' && !corner && item.ar) {
        return Object.assign({}, to, {crop: CS.geo.covering(item.ar, to.w / to.h, item.crop)});
      }
      return to;
    }
  };

  // ── Small pictures ────────────────────────────────────────────────────────

  /* Items as a small SVG; box is what it shows, in points. Uses the design's own colours and fonts. */
  CS.picture = function (items, box, {theme, bg, label} = {}) {
    const d = {page: 'landscape', theme: theme || CS.state.doc.theme, items};
    const svg = CS.svg('svg', {viewBox: `${box.x || 0} ${box.y || 0} ${box.w} ${box.h}`, class: 'cs-picture',
      'aria-hidden': label ? null : 'true', role: label ? 'img' : null, 'aria-label': label || null});
    if (bg) svg.append(CS.svg('rect', {x: box.x || 0, y: box.y || 0, width: box.w, height: box.h, fill: bg}));
    svg.append(...items.map(item => CertDraw.dom(CS.page.engine.draw(item, d, CS.page.context))));
    return svg;
  };

  /* A whole design as a small picture */
  CS.pictureOf = function (d, context, label) {
    const [w, h] = CS.doc.size(d);
    const svg = CS.svg('svg', {viewBox: `0 0 ${w} ${h}`, class: 'cs-picture', role: 'img', 'aria-label': label || 'The design'});
    const page = CS.svg('svg', {width: w, height: h, overflow: 'hidden'});         // what runs over the edge isn't printed
    page.append(...CS.page.engine.page(d, context || CS.page.context).map(CertDraw.dom));
    svg.append(page);
    return svg;
  };

  // ── Ready borders ─────────────────────────────────────────────────────────

  const line = (gap, sw, c, k, r, dash) => Object.assign({in: gap, sw, c, k: k || 'square', r: r || 0}, dash ? {dash} : {});
  const FRAMES = [
    ['One line', 'simple plain thin', [line(22, 1.5, '@1')]],
    ['Bold and fine', 'classic double', [line(18, 5, '@1'), line(28, 1, '@2')]],
    ['Double line', 'classic', [line(20, 1.2, '@2'), line(26, 1.2, '@2')]],
    ['Rounded', 'soft modern', [line(20, 2.5, '@1', 'round', 22)]],
    ['Rounded pair', 'soft', [line(16, 1, '@2', 'round', 26), line(23, 3, '@1', 'round', 20)]],
    ['Cut corners', 'art deco', [line(18, 2, '@1', 'cut', 28), line(26, 0.8, '@2', 'cut', 25)]],
    ['Scooped corners', 'ticket elegant', [line(18, 2, '@2', 'scoop', 30), line(27, 0.8, '@1', 'scoop', 30)]],
    ['Notched corners', 'formal', [line(18, 1.6, '@1', 'notch', 20), line(26, 0.8, '@2', 'notch', 20)]],
    ['Stepped corners', 'art deco formal', [line(18, 1.6, '@2', 'step', 26), line(25, 0.8, '@1', 'step', 26)]],
    ['Page edge', 'solid thick band', [line(0, 14, '@1'), line(20, 1.2, '@2')]],
    ['Gold band', 'solid thick rich', [line(0, 10, '@1'), line(10, 4, '@2'), line(22, 0.8, '@1')]],
    ['Dashed', 'coupon light', [line(22, 1.4, '@2', 'round', 14, 'dash')]],
    ['Dots', 'light playful', [line(22, 2.4, '@2', 'round', 14, 'dot')]]
  ];

  CS.borders = () => {
    const out = FRAMES.map(([n, k, lines]) => ({n, k, look: {lines}}));
    CS.library.artList.forEach(art => {
      const c = make.slots(art.id);
      if (art.cat === 'Corners') {
        out.push({n: art.n, k: `${art.k} corners`, look: {lines: [line(16, 1, '@2')], motif: {corner: art.id, size: 92, in: 22, c}}});
      } else if (art.cat === 'Edges') {
        out.push({n: art.n, k: `${art.k} edge`, look: {lines: [], motif: {edge: art.id, size: 22, in: 14, c}}});
      }
    });
    return out;
  };

  /* One border to a page: another choice changes the one that is there */
  CS.setBorder = function (look) {
    const chosen = CS.state.one(), all = CS.state.doc.items.filter(i => i.t === 'frame' && !i.lock);
    const now = chosen && chosen.t === 'frame' ? chosen : all.length === 1 ? all[0] : null;
    if (!now) { CS.insert([make.frame(look)], {low: true, stay: true, label: 'Border added'}); return; }
    CS.state.change('Border changed', d => CS.doc.edit(d, [now.id], () => Object.assign({motif: undefined}, CS.copy(look))));
    CS.state.pick([now.id]);
  };
}(CertStudio));
