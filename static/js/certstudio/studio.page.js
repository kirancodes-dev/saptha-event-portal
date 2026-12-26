/* The certificate studio (UPG-801): the page in the middle.
 *
 * CertDraw draws every item as one <g> of one SVG. A change draws again only the
 * items that differ; an item that only moved or turned gets a new transform. This
 * part also knows zoom and place (page points ⇄ screen pixels) and which item is
 * under a point.
 */
(function (CS) {
  'use strict';

  const LOW = 0.1 * 96 / 72, HIGH = 4 * 96 / 72;         // 10 to 400 % of the real size
  const SAFE = CS.points(6);                             // 6 mm: what office printers may leave white
  const SHEETS = '[data-panel]:not([hidden]), [data-side]:not([hidden]), [data-pop]';
  const MOVING = ['x', 'y', 'r', 'fx', 'fy', 'lock', 'nm', 'g'];
  const drawn = new Map();                               // id → {g, item}
  let paper, sheet, stage, backdrop = null, shown = null, frame = 0, stale = false;

  const page = CS.page = {
    zoom: 1, left: 0, top: 0, engine: null, context: {values: {}, people: [], qr: []}, SAFE, limits: [LOW, HIGH],

    start(engine, context) {
      stage = CS.$('[data-stage]');
      sheet = CS.$('[data-sheet]');
      paper = CS.$('[data-paper]');
      page.engine = engine;
      page.context = context;
      CS.on('doc', change => {
        if (change.before && change.before.page !== change.after.page) page.fit();
        ask();
        if (!change.live) fonts();
      });
      new ResizeObserver(CS.later(60, () => {
        if (page.fitted) page.fit(); else place();
        CS.emit('room');                                 // the keyboard of a phone came or went
      })).observe(stage);
      ['panel', 'sheet'].forEach(name => CS.on(name, () => { if (CS.phone() && page.fitted) page.fit(); }));
    },

    // ── Screen and page ─────────────────────────────────────────────────────

    toPage(clientX, clientY) {
      const box = stage.getBoundingClientRect();
      return [(clientX - box.left - page.left) / page.zoom, (clientY - box.top - page.top) / page.zoom];
    },
    toStage: (x, y) => [page.left + x * page.zoom, page.top + y * page.zoom],

    /* The part of the stage that nothing covers, in its own pixels. On a phone the toolbar is at
     * the foot, and a panel or a window lies over it as a sheet. */
    room() {
      const box = stage.getBoundingClientRect(), ruler = CS.settings.rulers ? 20 : 0;
      const top = (CS.phone() ? 14 : 64) + ruler, sheets = CS.phone() ? CS.$$(SHEETS) : [];
      const foot = Math.max(CS.phone() ? 68 : 28, ...sheets.map(el => box.bottom - el.getBoundingClientRect().top + 12));
      return {x: 24 + ruler, y: top, w: Math.max(80, box.width - 48 - ruler), h: Math.max(80, box.height - top - foot)};
    },

    fit() {
      const room = page.room(), [w, h] = CS.doc.size(CS.state.doc), more = CS.phone() ? 14 : 0;
      const x = room.x - more, wide = room.w + 2 * more;
      page.zoom = CS.clamp(Math.min(wide / w, room.h / h), LOW, HIGH);
      page.left = x + (wide - w * page.zoom) / 2;
      page.top = room.y + (room.h - h * page.zoom) / 2;
      page.fitted = true;
      place();
    },

    /* The same point of the page stays under the pointer */
    zoomTo(zoom, clientX, clientY) {
      const box = stage.getBoundingClientRect(), next = CS.clamp(zoom, LOW, HIGH);
      const px = clientX === undefined ? box.width / 2 : clientX - box.left;
      const py = clientY === undefined ? box.height / 2 : clientY - box.top;
      const k = next / page.zoom;
      page.left = px - (px - page.left) * k;
      page.top = py - (py - page.top) * k;
      page.zoom = next;
      page.fitted = false;
      place();
    },
    zoomBy: (k, x, y) => page.zoomTo(page.zoom * k, x, y),
    panBy(dx, dy) { page.left += dx; page.top += dy; page.fitted = false; place(); },

    /* Brings a box of the page into the free part of the stage, as when a text is edited on a phone */
    reveal(box, room) {
      const space = room || page.room(), [x, y] = page.toStage(box.x, box.y);
      const w = box.w * page.zoom, h = box.h * page.zoom;
      const dx = w > space.w ? space.x - x + (space.w - w) / 2
        : x < space.x ? space.x - x : Math.min(0, space.x + space.w - x - w);
      const dy = h > space.h || y < space.y ? space.y - y : Math.min(0, space.y + space.h - y - h);
      if (dx || dy) page.panBy(dx, dy);
    },

    // ── Drawing ─────────────────────────────────────────────────────────────

    flush() { if (stale) { cancelAnimationFrame(frame); paint(); } },
    again() { shown = null; ask(); },
    fonts,
    nodeOf: id => (drawn.get(id) || {}).g,

    /* Other values on the page: a long name, somebody else */
    show(context) { Object.assign(page.context, context); fonts(); page.again(); CS.emit('context'); },

    hit
  };

  function ask() {
    if (stale) return;
    stale = true;
    frame = requestAnimationFrame(paint);
  }

  /* Loads what the design's letters need, and draws again when something new came */
  function fonts() {
    const before = document.fonts.size;
    return page.engine.loadFonts(CS.state.doc, page.context.values).then(() => {
      if (document.fonts.size !== before) page.again();
    });
  }

  const onlyMoved = (a, b) => {
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    for (const key of keys) if (a[key] !== b[key] && !MOVING.includes(key)) return false;
    return true;
  };

  function paint() {
    stale = false;
    const d = CS.state.doc, context = page.context;
    const all = !shown || shown.theme !== d.theme || shown.page !== d.page || shown.lib !== d.lib;
    if (all || shown.bg !== d.bg) {
      const next = CertDraw.dom(page.engine.background(d));
      if (backdrop) backdrop.replaceWith(next); else paper.prepend(next);
      backdrop = next;
    }
    if (all) {
      const [w, h] = CS.doc.size(d);
      paper.setAttribute('viewBox', `0 0 ${w} ${h}`);
    }
    let last = backdrop;
    const seen = new Set();
    d.items.forEach(item => {
      if (item.hide) return;
      seen.add(item.id);
      let entry = drawn.get(item.id);
      if (!entry || all || entry.item !== item) {
        if (entry && !all && onlyMoved(entry.item, item)) {
          entry.g.setAttribute('transform', page.engine.transform(item));
          entry.item = item;
        } else {
          const g = CertDraw.dom(page.engine.draw(item, d, context));
          if (entry) entry.g.replaceWith(g);
          entry = {g, item};
          drawn.set(item.id, entry);
        }
      }
      if (last.nextSibling !== entry.g) last.after(entry.g);
      last = entry.g;
    });
    drawn.forEach((entry, id) => { if (!seen.has(id)) { entry.g.remove(); drawn.delete(id); } });
    shown = d;
    CS.emit('painted');
  }

  function place() {
    const d = CS.state.doc, [w, h] = CS.doc.size(d), box = stage.getBoundingClientRect(), kept = 60;
    page.left = CS.clamp(page.left, kept - w * page.zoom, box.width - kept);
    page.top = CS.clamp(page.top, kept - h * page.zoom, box.height - kept);
    sheet.style.transform = `translate(${CS.round(page.left, 2)}px, ${CS.round(page.top, 2)}px)`;
    paper.setAttribute('width', w * page.zoom);
    paper.setAttribute('height', h * page.zoom);
    CS.emit('view');
  }

  // ── Which item is under a point ───────────────────────────────────────────

  /* Near the lines of a border, not in the empty middle of it */
  function onBorder(item, x, y, slack) {
    const lines = item.lines.map(line => line.in + line.sw);
    const motif = item.motif ? item.motif.in + (item.motif.edge ? item.motif.es || item.motif.size : 0) : 0;
    const deep = Math.max(4, motif, ...lines) + slack;
    const edge = Math.min(x, y, item.w - x, item.h - y);
    if (edge >= -slack && edge <= deep) return true;
    const corner = item.motif && item.motif.corner ? item.motif.in + item.motif.size : 0;
    return corner > 0 && Math.min(x, item.w - x) <= corner && Math.min(y, item.h - y) <= corner && edge >= 0;
  }

  function onText(item, x, y, slack) {
    const block = page.engine.text(item, page.context.values, CS.state.doc.theme);
    if (!block.lines.length && !block.glyphs.length) return x >= 0 && y >= 0 && x <= item.w && y <= item.h;
    return x >= block.left - slack && x <= block.left + block.width + slack && y >= block.top - slack
      && y <= block.top + block.height + slack;
  }

  /* Ids from the top down, as the eye sees them. `slack` is in screen pixels. The block of signatures keeps
   * room for four people: where nothing of it is drawn, whatever else is there goes before it. */
  function hit(clientX, clientY, slack) {
    const [px, py] = page.toPage(clientX, clientY), near = (slack || 5) / page.zoom, d = CS.state.doc;
    const [pw, ph] = CS.doc.size(d);
    const painted = new Set(document.elementsFromPoint(clientX, clientY).map(el => el.closest && el.closest('[data-id]'))
      .filter(g => g && paper.contains(g)).map(g => g.dataset.id));
    const empty = item => item.t === 'signs' && !painted.has(item.id);
    const found = d.items.slice().reverse().filter(item => {
      if (item.hide || !CS.geo.holds(item, px, py, near)) return false;
      const [x, y] = CS.geo.inside(item, px, py);
      if (item.t === 'text') {
        return CS.state.chosen.includes(item.id) ? CS.geo.holds(item, px, py, 0) : onText(item, x, y, near);
      }
      if (item.t === 'frame') return onBorder(item, x, y, near);
      if (item.t === 'line') return Math.abs(y - item.h / 2) <= Math.max(item.sw / 2, near * 1.6);
      if (item.t === 'qr' || item.t === 'signs' || item.t === 'image') return true;
      // A thin or open drawing is easy to miss, so its whole box counts, unless it covers most of the page
      const large = item.w * item.h > pw * ph * 0.5, drawing = item.t === 'shape' || item.t === 'path';
      return painted.has(item.id) || (!large && !drawing) || (drawing && !item.fill && !large
        && Math.min(x, y, item.w - x, item.h - y) <= near + item.sw);
    });
    return [...found.filter(item => !empty(item)), ...found.filter(empty)].map(item => item.id);
  }
}(CertStudio));
