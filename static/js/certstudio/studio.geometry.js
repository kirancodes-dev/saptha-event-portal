/* The certificate studio (UPG-801): where things are, and where they go when they are
 * moved, sized, turned, lined up or put on a page of the other shape. Plain sums on
 * boxes {x, y, w, h, r} in points; nothing here touches the screen.
 */
(function (CS) {
  'use strict';

  const LEAST = 4;                        // points: the smallest side a handle leaves
  const turn = (x, y, degrees) => {
    const a = degrees * Math.PI / 180, cos = Math.cos(a), sin = Math.sin(a);
    return [x * cos - y * sin, x * sin + y * cos];
  };
  const two = n => Math.round(n * 100) / 100;

  function corners(box) {
    const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
    return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([sx, sy]) => {
      const [dx, dy] = turn(sx * box.w / 2, sy * box.h / 2, box.r || 0);
      return [cx + dx, cy + dy];
    });
  }

  /* The upright box around a turned one */
  function bounds(box) {
    if (!box.r) return {x: box.x, y: box.y, w: box.w, h: box.h};
    const points = corners(box), xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    return {x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y};
  }

  function union(boxes) {
    const all = boxes.map(bounds);
    if (!all.length) return null;
    const x = Math.min(...all.map(b => b.x)), y = Math.min(...all.map(b => b.y));
    return {x, y, w: Math.max(...all.map(b => b.x + b.w)) - x, h: Math.max(...all.map(b => b.y + b.h)) - y};
  }

  /* A point of the page in the item's own box, before it was turned */
  function inside(box, px, py) {
    const cx = box.x + box.w / 2, cy = box.y + box.h / 2, [dx, dy] = turn(px - cx, py - cy, -(box.r || 0));
    return [dx + box.w / 2, dy + box.h / 2];
  }

  const holds = (box, px, py, slack) => {
    const [x, y] = inside(box, px, py), s = slack || 0;
    return x >= -s && y >= -s && x <= box.w + s && y <= box.h + s;
  };

  const meets = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

  // ── Sizing ────────────────────────────────────────────────────────────────

  /* The box after its handle ('e', 'nw', …) moved by dx, dy on the page. `keep` holds the proportions,
   * `middle` sizes both ways from the middle. The opposite side stays where it was, turned or not. */
  function resized(box, handle, dx, dy, {keep, middle} = {}) {
    const [lx, ly] = turn(dx, dy, -(box.r || 0)), by = middle ? 2 : 1;
    const sx = handle.includes('e') ? 1 : handle.includes('w') ? -1 : 0;
    const sy = handle.includes('s') ? 1 : handle.includes('n') ? -1 : 0;
    let w = Math.max(LEAST, box.w + sx * lx * by), h = Math.max(LEAST, box.h + sy * ly * by);
    if (keep) {
      const kx = w / box.w, ky = h / box.h;
      const k = Math.max(LEAST / Math.max(box.w, box.h), sx && sy ? (Math.abs(kx - 1) > Math.abs(ky - 1) ? kx : ky)
        : sx ? kx : ky);
      w = box.w * k;
      h = box.h * k;
    }
    const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
    const [mx, my] = middle ? [0, 0] : turn(sx * (w - box.w) / 2, sy * (h - box.h) / 2, box.r || 0);
    return {x: two(cx + mx - w / 2), y: two(cy + my - h / 2), w: two(w), h: two(h)};
  }

  /* An item k times as large, with everything inside it: letters, lines, gaps */
  function scaled(item, k) {
    const out = Object.assign({}, item, {w: two(item.w * k), h: two(item.h * k)});
    const times = (from, keys, places) => {
      const copy = Object.assign({}, from);
      keys.forEach(key => { if (typeof copy[key] === 'number') copy[key] = CS.round(copy[key] * k, places || 2); });
      return copy;
    };
    if (item.t === 'text') {
      out.size = CS.clamp(CS.round(item.size * k, 2), 3, 400);
      if (item.box) out.box = times(item.box, ['px', 'py', 'r']);
      if (item.shadow) out.shadow = times(item.shadow, ['x', 'y']);
      if (item.outline) out.outline = times(item.outline, ['w']);
    } else if (item.t === 'signs') {
      Object.assign(out, times({size: item.size, size2: item.size2, lw: item.lw, gap: item.gap},
        ['size', 'size2', 'lw', 'gap']));
    } else if (item.t === 'frame') {
      out.lines = item.lines.map(line => times(line, ['in', 'sw', 'r']));
      if (item.motif) out.motif = times(item.motif, ['size', 'es', 'in']);
    } else if (item.t === 'pattern') {
      out.size = CS.clamp(two(item.size * k), 4, 800);
    }
    if (item.sw) out.sw = Math.max(0.1, two(item.sw * k));
    if (item.rad) out.rad = two(item.rad * k);
    return out;
  }

  /* A QR code is always square, upright and at least 20 mm, or phones can't read it from paper */
  const QR_LEAST = 57;
  const qrSide = (w, h) => two(Math.max(QR_LEAST, Math.min(w, h)));

  /* An item that is part of several, when the box around them goes `from` → `to` with the same proportions */
  function scaledWith(item, from, to) {
    const k = to.w / from.w, out = scaled(item, k);
    const cx = to.x + (item.x + item.w / 2 - from.x) * k, cy = to.y + (item.y + item.h / 2 - from.y) * k;
    if (item.t === 'qr') out.w = out.h = qrSide(out.w, out.h);
    return Object.assign(out, {x: two(cx - out.w / 2), y: two(cy - out.h / 2)});
  }

  /* An item turned with others about a point */
  function turnedAbout(item, cx, cy, degrees) {
    const [dx, dy] = turn(item.x + item.w / 2 - cx, item.y + item.h / 2 - cy, degrees);
    if (item.t === 'qr') return {x: two(cx + dx - item.w / 2), y: two(cy + dy - item.h / 2), r: undefined};
    return {x: two(cx + dx - item.w / 2), y: two(cy + dy - item.h / 2), r: angle((item.r || 0) + degrees) || undefined};
  }

  const angle = degrees => CS.round(((degrees % 360) + 360) % 360, 1) % 360;

  // ── Snapping ──────────────────────────────────────────────────────────────

  /* What a drag can snap to, worked out once when it starts. Each line: [place, from, to].
   * `grid` is {xs, ys}, the lines of the grid that is shown, or null. */
  function snapLines(others, [pw, ph], margin, grid) {
    const xs = [[0, 0, ph], [pw / 2, 0, ph], [pw, 0, ph], [margin, 0, ph], [pw - margin, 0, ph]];
    const ys = [[0, 0, pw], [ph / 2, 0, pw], [ph, 0, pw], [margin, 0, pw], [ph - margin, 0, pw]];
    others.forEach(b => {
      [b.x, b.x + b.w / 2, b.x + b.w].forEach(x => xs.push([x, b.y, b.y + b.h]));
      [b.y, b.y + b.h / 2, b.y + b.h].forEach(y => ys.push([y, b.x, b.x + b.w]));
    });
    const cells = list => (list || []).map(at => [at]);
    return {xs, ys, others, grid: {xs: cells(grid && grid.xs), ys: cells(grid && grid.ys)}};
  }

  function nearest(places, lines, within) {
    let best = null;
    places.forEach(place => lines.forEach(line => {
      const by = line[0] - place;
      if (Math.abs(by) <= within && (!best || Math.abs(by) < Math.abs(best) - 0.001)) best = by;
    }));
    return best;
  }

  /* The nearer of two ways: an item to line up with, or a line of the grid */
  const nearer = (by, cell) => (cell !== null && (by === null || Math.abs(cell) < Math.abs(by) - 0.5) ? cell : by);

  /* Pink lines for every place that now lines up */
  function guidesFor(places, lines, across, axis) {
    const found = {};
    places.forEach(place => lines.forEach(([at, from, to]) => {
      if (Math.abs(at - place) > 0.05) return;
      const key = CS.round(at, 1), known = found[key];
      const low = Math.min(from, across[0]), high = Math.max(to, across[1]);
      if (known) { known.from = Math.min(known.from, low); known.to = Math.max(known.to, high); }
      else found[key] = {axis, at, from: low, to: high};
    }));
    return Object.values(found);
  }

  /* Equal gaps in a row (axis x) or a column (axis y): {by, gaps: [{axis, from, to, at}]} or null */
  function equalGaps(box, others, axis, within) {
    const [p, s, q, t] = axis === 'x' ? ['x', 'w', 'y', 'h'] : ['y', 'h', 'x', 'w'];
    const row = others.filter(b => b[q] < box[q] + box[t] && box[q] < b[q] + b[t])
      .sort((a, b) => a[p] - b[p]);
    const before = row.filter(b => b[p] + b[s] <= box[p] + within).sort((a, b) => b[p] + b[s] - a[p] - a[s]);
    const after = row.filter(b => b[p] >= box[p] + box[s] - within);
    const tries = [];
    const end = b => b[p] + b[s];
    if (before[0] && after[0]) {
      const room = after[0][p] - end(before[0]) - box[s];
      if (room > 0) tries.push([end(before[0]) + room / 2, [[before[0], null], [null, after[0]]], room / 2]);
    }
    if (before[0] && before[1] && before[0][p] > end(before[1])) {
      const gap = before[0][p] - end(before[1]);
      tries.push([end(before[0]) + gap, [[before[1], before[0]], [before[0], null]], gap]);
    }
    if (after[0] && after[1] && after[1][p] > end(after[0])) {
      const gap = after[1][p] - end(after[0]);
      tries.push([after[0][p] - gap - box[s], [[null, after[0]], [after[0], after[1]]], gap]);
    }
    const best = tries.filter(one => one[2] > 0.5 && Math.abs(one[0] - box[p]) <= within)
      .sort((a, b) => Math.abs(a[0] - box[p]) - Math.abs(b[0] - box[p]))[0];
    if (!best) return null;
    const moved = Object.assign({}, box, {[p]: best[0]});
    return {by: best[0] - box[p], gaps: best[1].map(([a, b]) => {
      const one = a || moved, two_ = b || moved;
      const low = Math.max(one[q], two_[q]), high = Math.min(one[q] + one[t], two_[q] + two_[t]);
      return {axis, from: end(one), to: two_[p], at: (low + high) / 2, size: best[2]};
    })};
  }

  const dropGaps = (gaps, axis) => gaps.splice(0, gaps.length, ...gaps.filter(gap => gap.axis !== axis));

  /* How a moving box snaps: {dx, dy, guides, gaps} */
  function snapMove(box, lines, within) {
    const placesX = b => [b.x, b.x + b.w / 2, b.x + b.w], placesY = b => [b.y, b.y + b.h / 2, b.y + b.h];
    const gaps = [];
    let dx = nearest(placesX(box), lines.xs, within), dy = nearest(placesY(box), lines.ys, within);
    if (dx === null) {
      const equal = equalGaps(box, lines.others, 'x', within);
      if (equal) { dx = equal.by; gaps.push(...equal.gaps); }
    }
    if (dy === null) {
      const equal = equalGaps(box, lines.others, 'y', within);
      if (equal) { dy = equal.by; gaps.push(...equal.gaps); }
    }
    const byX = nearer(dx, nearest([box.x, box.x + box.w], lines.grid.xs, within));
    const byY = nearer(dy, nearest([box.y, box.y + box.h], lines.grid.ys, within));
    if (byX !== dx) { dx = byX; dropGaps(gaps, 'x'); }
    if (byY !== dy) { dy = byY; dropGaps(gaps, 'y'); }
    const at = Object.assign({}, box, {x: box.x + (dx || 0), y: box.y + (dy || 0)});
    return {dx: dx || 0, dy: dy || 0, gaps, guides: [
      ...guidesFor(placesX(at), lines.xs, [at.y, at.y + at.h], 'x'),
      ...guidesFor(placesY(at), lines.ys, [at.x, at.x + at.w], 'y')]};
  }

  /* How the edges a handle moves snap: {dx, dy, guides}, for boxes that aren't turned */
  function snapEdges(box, handle, lines, within) {
    const xs = handle.includes('e') ? [box.x + box.w] : handle.includes('w') ? [box.x] : [];
    const ys = handle.includes('s') ? [box.y + box.h] : handle.includes('n') ? [box.y] : [];
    const dx = nearer(nearest(xs, lines.xs, within), nearest(xs, lines.grid.xs, within)) || 0;
    const dy = nearer(nearest(ys, lines.ys, within), nearest(ys, lines.grid.ys, within)) || 0;
    return {dx, dy, gaps: [], guides: [
      ...guidesFor(xs.map(x => x + dx), lines.xs, [box.y, box.y + box.h], 'x'),
      ...guidesFor(ys.map(y => y + dy), lines.ys, [box.x, box.x + box.w], 'y')]};
  }

  // ── Lining up. A unit is {ids, box}: one item, or a whole group ───────────

  function units(items) {
    const groups = {}, out = [];
    items.forEach(item => {
      if (item.g && groups[item.g]) groups[item.g].push(item);
      else if (item.g) out.push(groups[item.g] = [item]);
      else out.push([item]);
    });
    return out.map(members => ({ids: members.map(i => i.id), box: union(members)}));
  }

  /* [{ids, dx, dy}] that puts each unit at a side ('l', 'cx', 'r', 't', 'cy', 'b') of `to` */
  function aligned(list, to, side) {
    return list.map(({ids, box}) => ({ids,
      dx: {l: to.x - box.x, cx: to.x + to.w / 2 - box.x - box.w / 2, r: to.x + to.w - box.x - box.w}[side] || 0,
      dy: {t: to.y - box.y, cy: to.y + to.h / 2 - box.y - box.h / 2, b: to.y + to.h - box.y - box.h}[side] || 0}));
  }

  /* The same gap between neighbours; the first and the last stay */
  function spread(list, axis) {
    const [p, s] = axis === 'x' ? ['x', 'w'] : ['y', 'h'];
    const row = list.slice().sort((a, b) => a.box[p] + a.box[s] / 2 - b.box[p] - b.box[s] / 2);
    if (row.length < 3) return row.map(({ids}) => ({ids, dx: 0, dy: 0}));
    const last = row[row.length - 1].box, room = last[p] + last[s] - row[0].box[p];
    const gap = (room - row.reduce((sum, u) => sum + u.box[s], 0)) / (row.length - 1);
    let at = row[0].box[p];
    return row.map(({ids, box}) => {
      const by = at - box[p];
      at += box[s] + gap;
      return {ids, dx: axis === 'x' ? by : 0, dy: axis === 'y' ? by : 0};
    });
  }

  /* Rows and columns out of a rough heap: one line up when they overlap in height, with equal gaps in between */
  function tidied(list) {
    const rows = [];
    list.slice().sort((a, b) => a.box.y - b.box.y).forEach(unit => {
      const middle = unit.box.y + unit.box.h / 2;
      const row = rows.find(r => r.some(u => middle > u.box.y && middle < u.box.y + u.box.h));
      if (row) row.push(unit); else rows.push([unit]);
    });
    const moves = [], add = (u, dx, dy) => moves.push({ids: u.ids, dx, dy});
    if (rows.length === 1) {
      const middle = rows[0].reduce((sum, u) => sum + u.box.y + u.box.h / 2, 0) / rows[0].length;
      spread(rows[0], 'x').forEach(({ids, dx}) => {
        const u = rows[0].find(one => one.ids === ids);
        add(u, dx, middle - u.box.y - u.box.h / 2);
      });
      return moves;
    }
    const all = union(list.map(u => u.box)), tall = rows.map(r => Math.max(...r.map(u => u.box.h)));
    const gap = Math.max(0, (all.h - tall.reduce((a, b) => a + b, 0)) / (rows.length - 1));
    let y = all.y;
    rows.forEach((row, n) => {
      const line = row.sort((a, b) => a.box.x - b.box.x);
      const wide = line.reduce((sum, u) => sum + u.box.w, 0);
      const between = line.length > 1 ? Math.max(4, (union(line.map(u => u.box)).w - wide) / (line.length - 1)) : 0;
      let x = all.x + (all.w - wide - between * (line.length - 1)) / 2;
      line.forEach(u => {
        add(u, x - u.box.x, y + (tall[n] - u.box.h) / 2 - u.box.y);
        x += u.box.w + between;
      });
      y += tall[n] + gap;
    });
    return moves;
  }

  const moved = (d, moves) => {
    const by = {};
    moves.forEach(({ids, dx, dy}) => ids.forEach(id => { by[id] = [dx, dy]; }));
    return CS.doc.edit(d, Object.keys(by), item => (item.lock || (Math.abs(by[item.id][0]) < 0.005
      && Math.abs(by[item.id][1]) < 0.005) ? null : {x: two(item.x + by[item.id][0]), y: two(item.y + by[item.id][1])}));
  };

  // ── Portrait and landscape ────────────────────────────────────────────────

  /* The design on a page of the other shape. Backgrounds and borders fill the page again with the gaps they
   * had; pictures in a corner stay in it; the rest keeps its place in the page's own proportions. */
  function turnedPage(d, page) {
    if (d.page === page) return d;
    const [w, h] = CertDraw.PAGES[d.page], [nw, nh] = CertDraw.PAGES[page], wider = nw > w, k = Math.min(nw / w, nh / h);
    const fresh = {};
    units(d.items).forEach(({ids, box}) => {
      const members = d.items.filter(i => ids.includes(i.id)), alone = members.length === 1 ? members[0] : null;
      const right = w - box.x - box.w, below = h - box.y - box.h;
      const fullWide = box.w >= w * 0.9, fullTall = box.h >= h * 0.9;
      if (alone && !alone.r && (fullWide || fullTall) && ['shape', 'frame', 'pattern', 'image', 'line', 'path', 'art']
        .includes(alone.t)) {
        const out = {x: alone.x, y: alone.y, w: alone.w, h: alone.h};
        if (fullWide) out.w = nw - box.x - right; else Object.assign(out, across(box.x, box.w, right, w, nw, k));
        if (fullTall) out.h = nh - box.y - below; else Object.assign(out, down(box.y, box.h, below, h, nh, k));
        fresh[alone.id] = refitted(alone, out);
        return;
      }
      if (alone && alone.t === 'text' && !alone.r) {
        const nextW = Math.min(alone.w * nw / w, nw - 40), nextH = wider ? alone.h * 0.8 : alone.h;
        fresh[alone.id] = {x: two((alone.x + alone.w / 2) / w * nw - nextW / 2), w: two(nextW),
          y: two((alone.y + alone.h / 2) / h * nh - nextH / 2), h: two(nextH), size: two(alone.size * (wider ? 0.8 : 0.86))};
        return;
      }
      const cornerX = box.x < w * 0.06 ? 'l' : right < w * 0.06 ? 'r' : '', cornerY = box.y < h * 0.06 ? 't'
        : below < h * 0.06 ? 'b' : '';
      const size = Math.min(1, k * 1.08), nw_ = box.w * size, nh_ = box.h * size;
      const x = cornerX && cornerY ? (cornerX === 'l' ? box.x : nw - right - nw_)
        : (box.x + box.w / 2) / w * nw - nw_ / 2;
      const y = cornerX && cornerY ? (cornerY === 't' ? box.y : nh - below - nh_)
        : (box.y + box.h / 2) / h * nh - nh_ / 2;
      members.forEach(item => { fresh[item.id] = scaledWith(item, box, {x, y, w: nw_, h: nh_}); });
    });
    return Object.assign({}, d, {page, items: d.items.map(item => CS.doc.patched(item, fresh[item.id]))});
  }

  const across = (x, w, right, from, to, k) => {
    const next = w * k;
    return {w: two(next), x: two(x < from * 0.06 ? x : right < from * 0.06 ? to - right - next
      : (x + w / 2) / from * to - next / 2)};
  };
  const down = (...all) => { const got = across(...all); return {h: got.w, y: got.x}; };

  /* A picture that fills another box keeps its proportions: more of it is cut away instead */
  function refitted(item, box) {
    if (item.t !== 'image' || !item.ar || !item.src.startsWith('asset:')) return box;
    return Object.assign({}, box, {crop: covering(item.ar, box.w / box.h, item.crop)});
  }

  /* The part [x, y, w, h] of a picture with this width/height that covers a box: about the middle of the part
   * shown now, and as close up as it was */
  function covering(picture, box, crop) {
    const [x, y, cw, ch] = crop || [0, 0, 1, 1], before = cw * picture / ch;
    const close = Math.min(1, cw / Math.min(1, before / picture));
    const w = Math.min(1, box / picture) * close, h = Math.min(1, picture / box) * close;
    return [CS.round(CS.clamp(x + cw / 2 - w / 2, 0, 1 - w), 5), CS.round(CS.clamp(y + ch / 2 - h / 2, 0, 1 - h), 5),
      CS.round(w, 5), CS.round(h, 5)];
  }

  CS.geo = {turn, corners, bounds, union, inside, holds, meets, resized, scaled, scaledWith, turnedAbout, angle, snapLines,
    snapMove, snapEdges, units, aligned, spread, tidied, moved, turnedPage, covering, qrSide, two};
}(CertStudio));
