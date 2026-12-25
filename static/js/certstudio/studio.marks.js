/* The certificate studio (UPG-801): what lies over the page while working on it: the
 * outline and handles of what is chosen, guides, grid, rulers, the safe edge and the small bar
 * beside the chosen item. Drawn in screen pixels, so it is as sharp and as large at any zoom.
 */
(function (CS) {
  'use strict';

  const CURSORS = ['ns-resize', 'nesw-resize', 'ew-resize', 'nwse-resize'];
  const SPOTS = {n: [0, -1, 0], ne: [1, -1, 1], e: [1, 0, 2], se: [1, 1, 3], s: [0, 1, 4], sw: [-1, 1, 5], w: [-1, 0, 6],
    nw: [-1, -1, 7]};
  const RULER = 20;
  let over, quick, frame = 0;

  const marks = CS.marks = {
    hover: null, marquee: null, guides: [], gaps: [], label: null, busy: false, hidden: false,

    start() {
      over = CS.$('[data-over]');
      quick = CS.$('[data-quick]');
      ['painted', 'view', 'pick', 'settings', 'marks'].forEach(name => CS.on(name, ask));
    },
    ask,

    /* The box around what is chosen: one item with its turn, or an upright one around several */
    frame() {
      const items = CS.state.picked().filter(item => !item.hide);
      if (!items.length) return null;
      if (items.length === 1) return Object.assign({r: 0}, items[0], {one: items[0]});
      return Object.assign(CS.geo.union(items), {r: 0, one: null});
    },

    /* [{key, x, y, cursor}] in stage pixels */
    handles() {
      const box = marks.frame();
      if (!box || marks.hidden || CS.state.picked().every(item => item.lock)) return [];
      const zoom = CS.page.zoom, w = box.w * zoom, h = box.h * zoom, item = box.one, middle = at(box, 0, 0);
      let keys = ['nw', 'ne', 'se', 'sw'];
      if (item && item.t === 'line') keys = ['w', 'e'];
      else if (item && !(item.t === 'qr' || (item.t === 'image' && !item.src.startsWith('asset:')))) {
        if (h > 26 || item.t === 'text') keys.push('e', 'w');
        if (w > 40 && h > 40) keys.push('n', 's');
      }
      const out = keys.map(key => {
        const [sx, sy, eighth] = SPOTS[key], [x, y] = at(box, sx * w / 2, sy * h / 2);
        return {key, x, y, r: box.r, cursor: CURSORS[Math.round(eighth + box.r / 45) % 4]};
      });
      if (CS.state.picked().every(one => one.t === 'qr')) return out;                // a code stays upright
      const low = middle[1] + h / 2 + 60 > over.clientHeight && !box.r;
      const [x, y] = at(box, 0, (low ? -1 : 1) * (h / 2 + 26));
      out.push({key: 'turn', x, y, r: box.r, cursor: 'grab'});
      return out;
    }
  };

  /* A place measured in pixels from the middle of a box, on the stage */
  function at(box, dx, dy) {
    const [mx, my] = CS.page.toStage(box.x + box.w / 2, box.y + box.h / 2), [x, y] = CS.geo.turn(dx, dy, box.r || 0);
    return [mx + x, my + y];
  }

  function ask() { if (!frame) frame = requestAnimationFrame(() => { frame = 0; draw(); }); }

  const outline = (box, look) => CS.svg('polygon', {class: look, points: CS.geo.corners(box)
    .map(([x, y]) => CS.page.toStage(x, y).map(n => CS.round(n, 1)).join(',')).join(' ')});

  function draw() {
    const parts = [], state = CS.state, picked = state.picked().filter(item => !item.hide);
    parts.push(...CS.grid.marks());
    if (CS.settings.safe) parts.push(edges());
    const hover = marks.hover && !state.chosen.includes(marks.hover) && CS.doc.item(state.doc, marks.hover);
    if (hover && !marks.busy) {
      const all = hover.g && state.inside !== hover.g ? state.doc.items.filter(i => i.g === hover.g) : [hover];
      parts.push(outline(all.length > 1 ? CS.geo.union(all) : hover, 'cs-m-hover'));
    }
    if (state.inside) {
      const members = state.doc.items.filter(i => i.g === state.inside);
      if (members.length) parts.push(outline(CS.geo.union(members), 'cs-m-group'));
    }
    parts.push(...quiet(picked));
    if (!marks.hidden) {
      if (picked.length > 1) picked.forEach(item => parts.push(outline(item, 'cs-m-part')));
      const box = marks.frame();
      if (box) parts.push(outline(box, picked.every(i => i.lock) ? 'cs-m-box cs-m-box--locked' : 'cs-m-box'));
    }
    parts.push(...marks.guides.map(guide), ...marks.gaps.flatMap(gap));
    if (!marks.busy) parts.push(...marks.handles().map(handle));
    if (marks.marquee) {
      const {x, y, w, h} = marks.marquee;
      parts.push(CS.svg('rect', {class: 'cs-m-marquee', x, y, width: w, height: h}));
    }
    if (marks.label) parts.push(label(marks.label));
    over.replaceChildren(...parts);
    if (CS.settings.rulers) rulers();
    bar();
  }

  /* The empty edge around a QR code: while the code is chosen, or when something is dragged near it.
   * Pink says that something is in it. */
  function quiet(picked) {
    const moving = marks.busy ? CS.geo.union(picked.filter(i => i.t !== 'qr')) : null;
    return CS.state.doc.items.filter(i => i.t === 'qr' && !i.hide).map(code => {
      const zone = CS.quietZone(code), chosen = CS.state.chosen.includes(code.id);
      const near = {x: zone.x - 14, y: zone.y - 14, w: zone.w + 28, h: zone.h + 28};
      if (!chosen && !(moving && CS.geo.meets(moving, near))) return null;
      return outline(zone, `cs-m-quiet${!chosen && CS.geo.meets(moving, zone) ? ' cs-m-quiet--hit' : ''}`);
    }).filter(Boolean);
  }

  function handle({key, x, y, r}) {
    if (key === 'turn') {
      return CS.svg('g', {class: 'cs-m-turn', transform: `translate(${x} ${y})`, 'data-handle': key},
        CS.svg('circle', {r: 11}), CS.svg('path', {d: 'M4.5 -2.5A5 5 0 1 0 5 1.5M5 -5.5v3.2H1.8'}));
    }
    if (key.length === 2) return CS.svg('circle', {class: 'cs-m-handle', cx: x, cy: y, r: CS.phone() ? 8 : 6, 'data-handle': key});
    const [w, h] = key === 'n' || key === 's' ? [18, 7] : [7, 18];
    return CS.svg('rect', {class: 'cs-m-handle', x: -w / 2, y: -h / 2, width: w, height: h, rx: 3.5,
      transform: `translate(${x} ${y}) rotate(${r})`, 'data-handle': key});
  }

  function guide({axis, at: place, from, to}) {
    const [x1, y1] = axis === 'x' ? CS.page.toStage(place, from) : CS.page.toStage(from, place);
    const [x2, y2] = axis === 'x' ? CS.page.toStage(place, to) : CS.page.toStage(to, place);
    return CS.svg('line', {class: 'cs-m-guide', x1, y1, x2, y2});
  }

  /* An equal gap: its line with two ends and the distance in millimetres */
  function gap({axis, from, to, at: across, size}) {
    const [x1, y1] = axis === 'x' ? CS.page.toStage(from, across) : CS.page.toStage(across, from);
    const [x2, y2] = axis === 'x' ? CS.page.toStage(to, across) : CS.page.toStage(across, to);
    const ticks = axis === 'x' ? `M${x1} ${y1 - 5}v10M${x2} ${y2 - 5}v10` : `M${x1 - 5} ${y1}h10M${x2 - 5} ${y2}h10`;
    return [CS.svg('path', {class: 'cs-m-guide', d: `M${x1} ${y1}L${x2} ${y2}${ticks}`}),
      pill(String(CS.round(CS.mm(size), 1)), (x1 + x2) / 2, (y1 + y2) / 2 - (axis === 'x' ? 14 : 0),
        'cs-m-pill cs-m-pill--gap')];
  }

  function label({text, box}) {
    const low = CS.geo.bounds(box), [x, y] = CS.page.toStage(low.x + low.w / 2, low.y + low.h);
    return pill(text, CS.clamp(x, 60, over.clientWidth - 60), CS.clamp(y + 20, 20, over.clientHeight - 16), 'cs-m-pill');
  }

  function pill(text, x, y, look) {
    const words = CS.svg('text', {x, y: y + 4, 'text-anchor': 'middle'}), wide = text.length * 6.6 + 16;
    words.textContent = text;
    return CS.svg('g', {class: look}, CS.svg('rect', {x: x - wide / 2, y: y - 10, width: wide, height: 20, rx: 6}), words);
  }

  function edges() {
    const [w, h] = CS.doc.size(CS.state.doc), safe = CS.page.SAFE, [x, y] = CS.page.toStage(safe, safe);
    return CS.svg('rect', {class: 'cs-m-safe', x, y, width: (w - 2 * safe) * CS.page.zoom,
      height: (h - 2 * safe) * CS.page.zoom});
  }

  // ── Rulers in millimetres ─────────────────────────────────────────────────

  function rulers() {
    const zoom = CS.page.zoom, step = [1, 2, 5, 10, 20, 50, 100].find(mm => CS.points(mm) * zoom >= 7) || 100;
    const frameBox = marks.frame(), box = frameBox && CS.geo.bounds(frameBox), dense = window.devicePixelRatio || 1;
    CS.$$('[data-ruler]').forEach(canvas => {
      const flat = canvas.dataset.ruler === 'x', long = flat ? over.clientWidth : over.clientHeight;
      canvas.width = (flat ? long : RULER) * dense;
      canvas.height = (flat ? RULER : long) * dense;
      const pen = canvas.getContext('2d'), look = getComputedStyle(canvas), start = flat ? CS.page.left : CS.page.top;
      pen.scale(dense, dense);
      if (!flat) pen.transform(0, 1, 1, 0, 0, 0);         // the upright ruler is the flat one, seen in a mirror
      if (box) {
        pen.fillStyle = look.getPropertyValue('--cs-pick-soft');
        pen.fillRect(start + (flat ? box.x : box.y) * zoom, 0, (flat ? box.w : box.h) * zoom, RULER);
      }
      pen.fillStyle = pen.strokeStyle = look.color;
      pen.font = '9px Inter, sans-serif';
      pen.beginPath();
      for (let n = Math.ceil(-start / zoom / CS.points(step)); ; n++) {
        const spot = Math.round(start + CS.points(n * step) * zoom) + 0.5, big = n % 5 === 0;
        if (spot > long) break;
        pen.moveTo(spot, RULER);
        pen.lineTo(spot, RULER - (big ? 9 : 5));
        if (!big) continue;
        pen.save();
        pen.translate(spot + 3, 2);
        if (!flat) { pen.transform(0, 1, 1, 0, 0, 0); pen.rotate(-Math.PI / 2); pen.translate(-18, 0); }
        pen.fillText(String(n * step), 0, 7);
        pen.restore();
      }
      pen.stroke();
    });
  }

  // ── The small bar beside what is chosen ───────────────────────────────────

  function bar() {
    const box = marks.frame(), show = box && !marks.busy && !marks.hidden && !CS.state.busy();
    quick.hidden = !show;
    if (!show) return;
    const low = CS.geo.bounds(box), [left, top] = CS.page.toStage(low.x, low.y), wide = quick.offsetWidth, tall = quick.offsetHeight;
    const phone = CS.phone(), room = phone ? 6 : 58, gap = 14, bottom = top + low.h * CS.page.zoom, below = bottom + 50;
    const x = CS.clamp(left + low.w * CS.page.zoom / 2 - wide / 2, 6, over.clientWidth - wide - 6);
    const above = CS.page.toStage(0, 0)[1] - tall - 10;            // on a phone the page itself stays free, if it can
    let y = phone && above >= room ? above : top - tall - gap;
    if (y < room) y = below + tall < over.clientHeight - (phone ? 66 : 6) ? below : Math.max(room, top + 10);
    quick.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
  }
}(CertStudio));
