/* The certificate studio (UPG-816): the grid over the page. Squares, dots, or columns and
 * rows; it is only on the screen and never part of the design, so it can't be printed.
 *
 * Squares and dots start from the middle of the page, so that what is left of the middle
 * mirrors what is right of it. Items stop at the lines while the grid is shown
 * (studio.geometry.js), unless lining up is switched off or Alt is held.
 */
(function (CS) {
  'use strict';

  const BASE = {on: false, kind: 'squares', size: 10, columns: 6, rows: 4, gap: 5, edge: 15, hold: true};
  const TIGHT = 9;                                       // lines nearer than this many pixels aren't all drawn
  let last = null;

  const now = () => Object.assign({}, BASE, CS.settings.grid);
  const change = part => { CS.set('grid', Object.assign(now(), part)); CS.pop.refresh(); };

  /* Both sides of each column: [[from, to], …] in points, inside the margin */
  function bands(long, count, gap, edge) {
    if (!count) return [[edge, long - edge]];
    const wide = Math.max(1, (long - 2 * edge - (count - 1) * gap) / count);
    return Array.from({length: count}, (_, n) => [edge + n * (wide + gap), edge + n * (wide + gap) + wide]);
  }

  function evenly(long, step) {
    const out = [];
    for (let at = (long / 2) % step; at <= long + 0.01; at += step) out.push(at);
    return out;
  }

  /* Where the lines lie: {xs, ys} in points of the page */
  function lines([w, h]) {
    const {kind, size, columns, rows, gap, edge} = now();
    if (kind !== 'columns') return {xs: evenly(w, CS.points(size)), ys: evenly(h, CS.points(size))};
    const sides = (long, count) => Array.from(new Set(bands(long, count, CS.points(gap), CS.points(edge)).flat().map(CS.geo.two)));
    return {xs: sides(w, columns), ys: sides(h, rows)};
  }

  /* The marks to draw, in pixels of the stage. Made again only when the view or the grid changed. */
  function marks() {
    const set = now();
    if (!set.on) return [];
    const {zoom, left, top} = CS.page, size = CS.doc.size(CS.state.doc), over = CS.$('[data-over]');
    const key = JSON.stringify([set, size, zoom, left, top, over.clientWidth, over.clientHeight]);
    if (!last || last.key !== key) last = {key, parts: draw(set, size, zoom, over)};
    return last.parts;
  }

  function draw(set, [w, h], zoom, over) {
    const [x0, y0] = CS.page.toStage(0, 0), [x1, y1] = CS.page.toStage(w, h);
    if (set.kind === 'columns') {
      const gap = CS.points(set.gap), edge = CS.points(set.edge), out = [];
      const add = (x, y, wide, high) => out.push(CS.svg('rect', {class: 'cs-m-band', x: CS.round(x0 + x * zoom, 1),
        y: CS.round(y0 + y * zoom, 1), width: CS.round(wide * zoom, 1), height: CS.round(high * zoom, 1)}));
      if (set.columns) bands(w, set.columns, gap, edge).forEach(([a, b]) => add(a, edge, b - a, Math.max(1, h - 2 * edge)));
      if (set.rows) bands(h, set.rows, gap, edge).forEach(([a, b]) => add(edge, a, Math.max(1, w - 2 * edge), b - a));
      return out;
    }
    const step = CS.points(set.size), {xs, ys} = lines([w, h]);
    const every = Math.ceil(TIGHT / (step * zoom));      // far away only every second, third … line
    const seen = (list, from, long, start) => list.map((at, n) => [Math.round(from + at * zoom) + 0.5, Math.round((at - start) / step), n])
      .filter(([at, n]) => at > -2 && at < long + 2 && n % every === 0);
    const across = seen(xs, x0, over.clientWidth, w / 2), down = seen(ys, y0, over.clientHeight, h / 2);
    if (set.kind === 'dots') {
      const d = across.map(([x]) => down.map(([y]) => `M${x} ${y}h0`).join('')).join('');
      return [CS.svg('path', {class: 'cs-m-dots cs-m-dots--light', d}), CS.svg('path', {class: 'cs-m-dots', d})];
    }
    const path = pick => across.filter(pick).map(([x]) => `M${x} ${CS.round(y0, 1)}V${CS.round(y1, 1)}`).join('')
      + down.filter(pick).map(([y]) => `M${CS.round(x0, 1)} ${y}H${CS.round(x1, 1)}`).join('');
    const all = path(() => true);
    return [CS.svg('path', {class: 'cs-m-grid cs-m-grid--light', d: all, transform: 'translate(1 1)'}),
      CS.svg('path', {class: 'cs-m-grid', d: all}),
      CS.svg('path', {class: 'cs-m-grid cs-m-grid--main', d: path(([, n]) => n === 0)})];      // the middle of the page
  }

  /* The small window with everything about the grid */
  function build() {
    const set = now(), ui = CS.ui, count = (label, name, low, high) => ui.row(label, ui.stepper({label, value: set[name], min: low,
      max: high, step: 1, places: 0, key: `grid-${name}`, change: n => change({[name]: Math.round(n), on: true})}));
    const long = (label, name, low, high) => ui.number({label, value: set[name], unit: 'mm', places: 1, min: low, max: high,
      key: `grid-${name}`, change: n => change({[name]: n, on: true})});
    return [
      ui.toggle({label: 'Show the grid', value: set.on, key: 'grid-on', change: on => change({on}),
        note: 'Only on the screen. It is never printed.'}),
      ui.choice({label: 'Kind of grid', key: 'grid-kind', value: set.kind, change: kind => change({kind, on: true}),
        options: [['squares', 'Squares'], ['dots', 'Dots'], ['columns', 'Columns']]}),
      set.kind === 'columns' ? CS.h('div', {class: 'cs-grid__set'}, count('Columns', 'columns', 0, 12), count('Rows', 'rows', 0, 12),
        long('Space between', 'gap', 0, 30), long('From the edge', 'edge', 0, 60))
        : CS.h('div', {class: 'cs-grid__set'}, ui.choice({label: 'Size', key: 'grid-sizes', value: set.size, change: size => change({size, on: true}),
          options: [[2.5, '2.5'], [5, '5'], [10, '10'], [15, '15'], [20, '20']]}),
        long('Own size', 'size', 1, 100)),
      ui.toggle({label: 'Items stop at the grid', value: set.hold, key: 'grid-hold', change: hold => change({hold}),
        note: CS.settings.snap ? (CS.phone() ? null : `Hold ${CS.keysText('alt+').replace('+', '')} to place something freely.`)
          : 'Switch on Guides too: lining up is off now.'})
    ];
  }

  CS.grid = {
    now, lines, marks,
    get on() { return Boolean(now().on); },
    /* What a drag stops at, or null */
    stops: size => { const set = now(); return set.on && set.hold ? lines(size) : null; }
  };

  Object.assign(CS.act, {
    grid() { const on = !CS.grid.on; change({on}); CS.tell(on ? 'The grid is shown.' : 'The grid is hidden.'); },
    'grid-menu': el => CS.pop.open(el, {title: 'Grid', build, side: 'end', look: 'cs-pop--grid'})
  });
}(CertStudio));
