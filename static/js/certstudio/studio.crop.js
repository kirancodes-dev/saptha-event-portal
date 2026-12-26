/* The certificate studio (UPG-801): cropping a picture on the page. The whole picture shows
 * faintly around the part that stays; the frame and the picture under it can both be moved.
 *
 * All sizes are counted in the item's own directions, from its upper left corner at the
 * start: `frame` is the part that stays, `whole` the picture. A turned or mirrored item is
 * cropped as it lies on the page.
 */
(function (CS) {
  'use strict';

  const {h, icon, $} = CS;
  const S = CS.state, two = CS.geo.two, LEAST = 12;
  const RATIOS = [['free', 'Free'], [1, '1:1'], [4 / 3, '4:3'], [3 / 4, '3:4'], [16 / 9, '16:9']];
  const HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];

  let now = null;                                        // {id, item, frame, whole, ratio, layer, bar, …} while cropping

  /* The smallest width of the picture that still covers the frame */
  const covers = () => Math.max(now.frame.w, now.frame.h * now.item.ar);

  function hold() {
    const {frame, whole, item} = now;
    whole.w = CS.clamp(whole.w, covers(), covers() * 12);
    whole.h = whole.w / item.ar;
    whole.x = CS.clamp(whole.x, frame.x + frame.w - whole.w, frame.x);
    whole.y = CS.clamp(whole.y, frame.y + frame.h - whole.h, frame.y);
  }

  /* From the frame to the item: its new box on the page, and the part of the picture in it */
  function result() {
    const {frame, whole, item} = now, sx = item.fx ? -1 : 1, sy = item.fy ? -1 : 1;
    const [dx, dy] = CS.geo.turn(sx * (frame.x + frame.w / 2 - item.w / 2), sy * (frame.y + frame.h / 2 - item.h / 2), item.r || 0);
    const cx = item.x + item.w / 2 + dx, cy = item.y + item.h / 2 + dy, part = n => CS.round(CS.clamp(n, 0, 1), 5);
    const all = frame.w >= whole.w - 0.05 && frame.h >= whole.h - 0.05;
    return {x: two(cx - frame.w / 2), y: two(cy - frame.h / 2), w: two(frame.w), h: two(frame.h),
      crop: all ? undefined : [part((frame.x - whole.x) / whole.w), part((frame.y - whole.y) / whole.h), part(frame.w / whole.w), part(frame.h / whole.h)]};
  }

  function change() {
    hold();
    const to = result();
    S.live(d => CS.doc.edit(d, [now.id], () => to));
    place();
  }

  // ── What is seen ──────────────────────────────────────────────────────────

  function place() {
    if (!now) return;
    const {item, frame, whole, layer} = now, z = CS.page.zoom, [x, y] = CS.page.toStage(item.x + item.w / 2, item.y + item.h / 2);
    const put = (el, box) => {
      el.style.cssText = `left:${(box.x - item.w / 2) * z}px;top:${(box.y - item.h / 2) * z}px;width:${box.w * z}px;height:${box.h * z}px`;
    };
    layer.style.transform = `translate(${x}px, ${y}px) rotate(${item.r || 0}deg) scale(${item.fx ? -1 : 1}, ${item.fy ? -1 : 1})`;
    put(now.picture, whole);
    put(now.window, frame);
    const a = (frame.x - whole.x) / whole.w * 100, b = (frame.y - whole.y) / whole.h * 100;
    const c = a + frame.w / whole.w * 100, d = b + frame.h / whole.h * 100;
    now.picture.style.clipPath = `polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${a}% ${b}%, ${c}% ${b}%, ${c}% ${d}%, ${a}% ${d}%, ${a}% ${b}%)`;
    const range = $('input[type="range"]', now.bar);
    if (range && document.activeElement !== range) range.value = String(closeness());
    if (range) range.style.setProperty('--to', `${range.value}%`);
  }

  /* How close up it is, 0 to 100, each step the same growth */
  const closeness = () => CS.clamp(100 * Math.log(now.whole.w / covers()) / Math.log(6), 0, 100);

  function closer(k, about) {
    const {frame, whole} = now, [ax, ay] = about || [frame.x + frame.w / 2, frame.y + frame.h / 2];
    const w = CS.clamp(whole.w * k, covers(), covers() * 6), real = w / whole.w;
    Object.assign(whole, {x: ax - (ax - whole.x) * real, y: ay - (ay - whole.y) * real, w, h: whole.h * real});
    change();
  }

  // ── Moving ────────────────────────────────────────────────────────────────

  /* How far the pointer went, in the item's own directions */
  function travelled(e, from) {
    const [dx, dy] = CS.geo.turn((e.clientX - from[0]) / CS.page.zoom, (e.clientY - from[1]) / CS.page.zoom, -(now.item.r || 0));
    return [dx * (now.item.fx ? -1 : 1), dy * (now.item.fy ? -1 : 1)];
  }

  /* The frame with one side or corner moved, inside the picture and in the chosen proportions */
  function pulled(start, key, dx, dy) {
    const {whole, ratio} = now;
    let left = start.x, top = start.y, right = start.x + start.w, foot = start.y + start.h;
    if (key.includes('w')) left = CS.clamp(left + dx, whole.x, right - LEAST);
    if (key.includes('e')) right = CS.clamp(right + dx, left + LEAST, whole.x + whole.w);
    if (key.includes('n')) top = CS.clamp(top + dy, whole.y, foot - LEAST);
    if (key.includes('s')) foot = CS.clamp(foot + dy, top + LEAST, whole.y + whole.h);
    if (ratio === 'free') return {x: left, y: top, w: right - left, h: foot - top};
    // In proportions: as large as the pointer asks for and the picture allows, from the opposite side
    const wide = {w: key.includes('w') ? start.x + start.w - whole.x : whole.x + whole.w - start.x,
      h: key.includes('n') ? start.y + start.h - whole.y : whole.y + whole.h - start.y};
    const asked = key === 'n' || key === 's' ? (foot - top) * ratio : right - left;
    const w = CS.clamp(asked, LEAST, Math.min(wide.w, wide.h * ratio)), high = w / ratio;
    return {x: key.includes('w') ? start.x + start.w - w : start.x, y: key.includes('n') ? start.y + start.h - high : start.y, w, h: high};
  }

  function grab(e) {
    if (e.button) return;
    e.preventDefault();
    e.stopPropagation();
    now.touches.set(e.pointerId, [e.clientX, e.clientY]);
    now.window.setPointerCapture(e.pointerId);
    now.drag = {from: [e.clientX, e.clientY], key: e.target.dataset.pull || '', frame: Object.assign({}, now.frame), whole: Object.assign({}, now.whole)};
  }

  function drag(e) {
    if (!now || !now.touches.has(e.pointerId)) return;
    const before = Array.from(now.touches.values());
    now.touches.set(e.pointerId, [e.clientX, e.clientY]);
    if (now.touches.size === 2) {
      const after = Array.from(now.touches.values()), wide = two => Math.hypot(two[0][0] - two[1][0], two[0][1] - two[1][1]);
      closer(wide(after) / Math.max(1, wide(before)));
      now.drag = null;
      return;
    }
    if (!now.drag) return;
    const [dx, dy] = travelled(e, now.drag.from);
    if (now.drag.key) now.frame = pulled(now.drag.frame, now.drag.key, dx, dy);
    else Object.assign(now.whole, {x: now.drag.whole.x + dx, y: now.drag.whole.y + dy});
    change();
  }

  const release = e => { if (now) { now.touches.delete(e.pointerId); now.drag = null; } };

  function keys(e) {
    const step = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key], by = e.shiftKey ? 10 : 1;
    if (e.key === 'Enter') { e.preventDefault(); end(true); return; }
    if (step) Object.assign(now.whole, {x: now.whole.x + step[0] * by, y: now.whole.y + step[1] * by});
    else if (e.key === '+' || e.key === '=') { closer(1.05); e.preventDefault(); return; } else if (e.key === '-') { closer(1 / 1.05); e.preventDefault(); return; } else return;
    e.preventDefault();
    change();
  }

  // ── Beginning and end ─────────────────────────────────────────────────────

  function proportions(ratio) {
    now.ratio = ratio;
    if (ratio !== 'free') {
      const {frame} = now, area = frame.w * frame.h, w = Math.min(Math.sqrt(area * ratio), now.whole.w, now.whole.h * ratio), high = w / ratio;
      now.frame = {x: frame.x + (frame.w - w) / 2, y: frame.y + (frame.h - high) / 2, w, h: high};
      // A frame that hangs over the picture comes back in
      now.frame.x = CS.clamp(now.frame.x, now.whole.x, now.whole.x + now.whole.w - w);
      now.frame.y = CS.clamp(now.frame.y, now.whole.y, now.whole.y + now.whole.h - high);
    }
    change();
  }

  function whole() {
    now.ratio = 'free';
    now.frame = Object.assign({}, now.whole);
    CS.$$('[data-key^="crop-ratio"]', now.bar).forEach((b, n) => b.setAttribute('aria-pressed', String(!n)));
    change();
  }

  function toolbar() {
    const range = h('input', {type: 'range', class: 'cs-range', min: '0', max: '100', step: '0.5', 'aria-label': 'Closer', data: {key: 'crop-zoom'}});
    range.addEventListener('input', () => closer(covers() * Math.pow(6, Number(range.value) / 100) / now.whole.w));
    return h('div', {class: 'cs-bar cs-bar--crop', role: 'toolbar', 'aria-label': 'Crop', data: {editing: 'crop'}},
      CS.ui.choice({label: 'Proportions', options: RATIOS, value: 'free', key: 'crop-ratio', change: proportions}),
      h('span', {class: 'cs-bar__zoom'}, icon('fa-magnifying-glass-plus'), range),
      CS.ui.button({label: 'Whole picture', run: whole, key: 'crop-all'}),
      h('span', {class: 'cs-bar__end'}, CS.ui.button({label: 'Cancel', key: 'crop-cancel', run: () => end(false)}),
        CS.ui.button({label: 'Done', look: 'main', key: 'crop-done', act: 'tool-done', run: () => end(true)})));
  }

  function outside(e) {
    if (now && !e.target.closest('[data-editing]')) end(true);
  }

  function crop(id) {
    const item = CS.doc.item(S.doc, id);
    if (now || !item || !item.ar) return;
    CS.text.close();
    CS.pop.closeAll();
    S.pick([id]);
    const [cx, cy, cw, ch] = item.crop || [0, 0, 1, 1], w = item.w / cw, high = item.h / ch;
    const picture = h('img', {class: 'cs-crop__picture', alt: '', draggable: 'false', src: CS.pictures.assetOf(item).url});
    const frame = h('div', {class: 'cs-crop__frame', tabindex: '0', role: 'group',
      'aria-label': 'Crop. The arrow keys move the picture, plus and minus bring it closer or further, Enter keeps it.'},
    h('span', {class: 'cs-crop__thirds', 'aria-hidden': 'true'}), HANDLES.map(key => h('span', {class: `cs-crop__pull cs-crop__pull--${key}`, data: {pull: key}})));
    const layer = h('div', {class: 'cs-crop', data: {editing: 'crop'}}, picture, frame);
    now = {id, item, ratio: 'free', frame: {x: 0, y: 0, w: item.w, h: item.h}, whole: {x: -cx * w, y: -cy * high, w, h: high}, touches: new Map(),
      drag: null, picture, window: frame, layer, bar: null};
    now.bar = toolbar();
    S.begin();
    $('[data-stage]').append(layer, now.bar);
    $('[data-studio]').classList.add('is-cropping');
    frame.addEventListener('pointerdown', grab);
    frame.addEventListener('pointermove', drag);
    frame.addEventListener('pointerup', release);
    frame.addEventListener('pointercancel', release);
    frame.addEventListener('keydown', keys);
    layer.addEventListener('wheel', e => { e.preventDefault(); e.stopPropagation(); closer(Math.exp(-e.deltaY * 0.002)); }, {passive: false});
    document.addEventListener('pointerdown', outside, true);
    CS.mode = {down: () => ({move() {}, done() {}, stop() {}}), cursor: () => 'default', leave: () => end(false)};
    place();
    CS.page.reveal(CS.geo.bounds(item));
    frame.focus({preventScroll: true});
    CS.tell('Cropping. The arrow keys move the picture. Enter keeps it, Escape leaves it as it was.');
  }

  function end(keep) {
    if (!now) return;
    const {layer, bar} = now;
    now = null;
    CS.mode = null;
    layer.remove();
    bar.remove();
    document.removeEventListener('pointerdown', outside, true);
    $('[data-studio]').classList.remove('is-cropping');
    if (keep) S.end('Cropped'); else S.cancel();
    $('[data-stage]').focus({preventScroll: true});
    CS.emit('pick');
  }

  CS.on('view', place);
  CS.on('doc', change => { if (now && change.history) end(false); });
  CS.pictures.crop = crop;
  CS.act.crop = () => { const item = S.one(); if (item && item.t === 'image' && item.ar) crop(item.id); };
}(CertStudio));
