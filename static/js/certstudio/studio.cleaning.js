/* The certificate studio (UPG-801): taking the background out of a logo, a photo or a scanned
 * signature. By itself, by pressing a colour, or with an eraser; a brush brings parts back.
 * It works on a copy: the picture that was added stays as it is.
 */
(function (CS) {
  'use strict';

  const {h, clamp} = CS;
  const LONG = 1600, STEPS = 10;

  // ── Counting pixels ───────────────────────────────────────────────────────

  /* The colour most of the picture's edge has; null when most of the edge is see-through already */
  function edgeColour(d, w, high) {
    const count = new Map();
    let best = null, solid = 0, all = 0;
    const look = (x, y) => {
      const i = (y * w + x) * 4;
      all += 1;
      if (d[i + 3] < 200) return;
      solid += 1;
      const key = (d[i] >> 3) << 10 | (d[i + 1] >> 3) << 5 | d[i + 2] >> 3, one = count.get(key) || [0, 0, 0, 0];
      count.set(key, one);
      one[0] += d[i]; one[1] += d[i + 1]; one[2] += d[i + 2]; one[3] += 1;
      if (!best || one[3] > best[3]) best = one;
    };
    for (let x = 0; x < w; x++) { look(x, 0); look(x, high - 1); }
    for (let y = 1; y < high - 1; y++) { look(0, y); look(w - 1, y); }
    return !best || solid < all * 0.3 ? null : best.slice(0, 3).map(n => n / best[3]);
  }

  /* Takes a colour out, from the seeds outwards or everywhere. What is only nearly that colour fades, so edges stay soft. */
  function keyOut(d, w, high, seeds, colour, reach, everywhere) {
    const hard = reach * 0.55;
    let gone = 0;
    const far = i => Math.hypot(d[i] - colour[0], d[i + 1] - colour[1], d[i + 2] - colour[2]);
    const fade = (i, by) => {
      const next = by <= hard ? 0 : Math.round(d[i + 3] * (by - hard) / Math.max(1, reach - hard));
      if (next < d[i + 3]) { d[i + 3] = next; gone += 1; }
    };
    if (everywhere) {
      for (let i = 0; i < d.length; i += 4) { const by = far(i); if (by <= reach) fade(i, by); }
      return gone;
    }
    const seen = new Uint8Array(w * high), todo = [];
    const visit = k => { if (!seen[k]) { seen[k] = 1; todo.push(k); } };
    seeds.forEach(visit);
    while (todo.length) {
      const k = todo.pop(), i = k * 4, x = k % w;
      if (d[i + 3]) {                                    // see-through already: on through it
        const by = far(i);
        if (by > reach) continue;
        fade(i, by);
      }
      if (x > 0) visit(k - 1);
      if (x < w - 1) visit(k + 1);
      if (k >= w) visit(k - w);
      if (k < w * (high - 1)) visit(k + w);
    }
    return gone;
  }

  function border(w, high) {
    const out = [];
    for (let x = 0; x < w; x++) out.push(x, (high - 1) * w + x);
    for (let y = 0; y < high; y++) out.push(y * w, y * w + w - 1);
    return out;
  }

  // ── The brushes ───────────────────────────────────────────────────────────

  function round(ctx, x, y, r, soft) {
    const paint = ctx.createRadialGradient(x, y, 0, x, y, r);
    paint.addColorStop(0, 'rgba(0,0,0,1)');
    paint.addColorStop(clamp(1 - soft, 0.02, 1), 'rgba(0,0,0,1)');
    paint.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = paint;
    ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
  }

  function dab(now, x, y, r, soft) {
    const {ctx, first, tool} = now;
    if (tool === 'erase') {
      ctx.globalCompositeOperation = 'destination-out';
      round(ctx, x, y, r, soft);
      ctx.globalCompositeOperation = 'source-over';
      return;
    }
    const side = Math.ceil(2 * r), left = Math.floor(x - r), top = Math.floor(y - r);
    const spot = h('canvas', {width: side, height: side}), on = spot.getContext('2d');
    round(on, x - left, y - top, r, soft);
    on.globalCompositeOperation = 'source-in';
    on.drawImage(first, -left, -top);
    ctx.drawImage(spot, left, top);
  }

  // ── The window ────────────────────────────────────────────────────────────

  let now = null;

  const NOTES = {tap: 'Press a colour in the picture to take it away there.', erase: 'Draw over what should go.',
    restore: 'Draw over what should come back.'};
  const isBrush = tool => tool === 'erase' || tool === 'restore';

  const note = text => { now.note.textContent = text; };
  const pixels = () => now.ctx.getImageData(0, 0, now.canvas.width, now.canvas.height);

  function keepStep() {
    now.steps.push(pixels());
    if (now.steps.length > STEPS) now.steps.shift();
    now.changes += 1;
    buttons();
  }

  function buttons() {
    now.undo.disabled = !now.steps.length;
    Object.entries(now.tools).forEach(([key, button]) => button.setAttribute('aria-pressed', String(key === now.tool)));
    now.brush.hidden = !isBrush(now.tool);
    now.ring.hidden = !isBrush(now.tool);
    now.box.dataset.tool = now.tool;
  }

  /* The last removal can be done again with another strength, from where it started */
  function remove(seeds, colour, words) {
    keepStep();
    now.again = {from: now.steps[now.steps.length - 1], seeds, colour};
    note(redo() ? words : 'Nothing there has that colour. Move “How much” to the right.');
  }

  function redo() {
    const {from, seeds, colour} = now.again, {width, height} = now.canvas;
    const data = new ImageData(new Uint8ClampedArray(from.data), width, height);
    const gone = keyOut(data.data, width, height, seeds, colour, now.reach * 1.6, now.inside);
    now.ctx.putImageData(data, 0, 0);
    return gone;
  }

  function removeGround() {
    const {width, height} = now.canvas, colour = edgeColour(pixels().data, width, height);
    if (!colour) { note('The edge of this picture is see-through already. Use the eraser for what is left.'); return; }
    remove(border(width, height), colour,
      'The background is gone. If something is left, move “How much”, press its colour, or use the eraser.');
  }

  function press([x, y]) {
    const {width, height} = now.canvas, left = Math.floor(x), top = Math.floor(y);
    if (left < 0 || top < 0 || left >= width || top >= height) return;
    const [r, g, b, a] = now.ctx.getImageData(left, top, 1, 1).data;
    if (!a) { note('That place is see-through already.'); return; }
    remove([top * width + left], [r, g, b], 'Gone. Press another colour, or press Done.');
  }

  function undo() {
    const back = now.steps.pop();
    if (!back) return;
    now.again = null;
    now.ctx.putImageData(back, 0, 0);
    note('One step back.');
    buttons();
  }

  function startOver() {
    keepStep();
    now.again = null;
    now.ctx.clearRect(0, 0, now.canvas.width, now.canvas.height);
    now.ctx.drawImage(now.first, 0, 0);
    note('The picture is as it was added.');
  }

  function choose(tool) {
    now.tool = now.tool === tool ? '' : tool;
    note(NOTES[now.tool] || '');
    buttons();
    aim(now.at || [now.canvas.width / 2, now.canvas.height / 2]);
  }

  // ── Drawing on it ─────────────────────────────────────────────────────────

  const shown = () => now.canvas.getBoundingClientRect();
  const reach = () => now.size / 2 * now.canvas.width / shown().width;

  function at(e) {
    const box = shown(), k = now.canvas.width / box.width;
    return [(e.clientX - box.left) * k, (e.clientY - box.top) * k];
  }

  function aim(place) {
    now.at = place;
    const {canvas, ring, size} = now, k = shown().width / canvas.width;
    Object.assign(ring.style, {width: `${size}px`, height: `${size}px`, left: `${canvas.offsetLeft + place[0] * k}px`,
      top: `${canvas.offsetTop + place[1] * k}px`});
  }

  function draw(to) {
    const from = now.last || to, r = reach(), apart = Math.hypot(to[0] - from[0], to[1] - from[1]);
    const n = Math.max(1, Math.ceil(apart / Math.max(1, r / 3)));
    for (let i = 1; i <= n; i++) {
      dab(now, from[0] + (to[0] - from[0]) * i / n, from[1] + (to[1] - from[1]) * i / n, r, now.soft);
    }
    now.last = to;
  }

  function fit() {
    const {view, canvas} = now, room = [view.clientWidth - 32, view.clientHeight - 32];
    const k = Math.min(room[0] / canvas.width, room[1] / canvas.height, 3) * now.zoom;
    canvas.style.width = `${Math.round(canvas.width * k)}px`;
    canvas.style.height = `${Math.round(canvas.height * k)}px`;
  }

  function zoom(to) {
    const {view} = now, old = now.zoom, half = [view.clientWidth / 2, view.clientHeight / 2];
    const middle = [view.scrollLeft + half[0], view.scrollTop + half[1]];
    now.zoom = clamp(to, 1, 8);
    fit();
    view.scrollLeft = middle[0] * now.zoom / old - half[0];
    view.scrollTop = middle[1] * now.zoom / old - half[1];
    if (now.at) aim(now.at);
  }

  /* Two fingers move the picture and bring it closer */
  function pinch(e) {
    const {view, touches} = now, before = Array.from(touches.values());
    touches.set(e.pointerId, [e.clientX, e.clientY]);
    const after = Array.from(touches.values()), apart = ([a, b]) => Math.hypot(a[0] - b[0], a[1] - b[1]) || 1;
    view.scrollLeft -= (after[0][0] + after[1][0] - before[0][0] - before[1][0]) / 2;
    view.scrollTop -= (after[0][1] + after[1][1] - before[0][1] - before[1][1]) / 2;
    zoom(now.zoom * apart(after) / apart(before));
  }

  function down(e) {
    if (e.button) return;
    now.touches.set(e.pointerId, [e.clientX, e.clientY]);
    now.canvas.setPointerCapture(e.pointerId);
    if (now.touches.size === 2 && now.last) { now.last = null; undo(); }   // the first finger had begun to draw
    if (now.touches.size > 1) return;
    if (now.tool === 'tap') press(at(e));
    else if (isBrush(now.tool)) { keepStep(); now.again = null; aim(at(e)); draw(at(e)); }
  }

  function move(e) {
    if (now.touches.size === 2 && now.touches.has(e.pointerId)) { pinch(e); return; }
    if (isBrush(now.tool)) aim(at(e));
    if (now.last) draw(at(e));
  }

  /* Without a mouse: the arrow keys move the tool, Space uses it */
  function keys(e) {
    if (!now.tool) return;
    const by = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key], step = reach() / 2;
    if (by) {
      aim([clamp(now.at[0] + by[0] * step, 0, now.canvas.width - 1), clamp(now.at[1] + by[1] * step, 0, now.canvas.height - 1)]);
    } else if (e.key === ' ') {
      if (now.tool === 'tap') press(now.at); else { keepStep(); now.again = null; draw(now.at); now.last = null; }
    } else return;
    e.preventDefault();
  }

  function listen(canvas) {
    const up = e => { if (now) { now.touches.delete(e.pointerId); now.last = null; } };
    Object.entries({pointerdown: down, pointermove: move, pointerup: up, pointercancel: up, keydown: keys})
      .forEach(([name, run]) => canvas.addEventListener(name, run));
  }

  // ── Opening and keeping ───────────────────────────────────────────────────

  async function keep(button) {
    button.setAttribute('aria-busy', 'true');
    note('Keeping the new picture.');
    let canvas = now.canvas, blob = await CS.blobOf(canvas, 'image/png');
    while (blob.size > CS.data.limits.pictureBytes) {
      canvas = CS.canvasFrom(canvas, canvas.width * 0.8, canvas.height * 0.8);
      blob = await CS.blobOf(canvas, 'image/png');
    }
    const form = new FormData();
    form.append('file', new File([blob], `${now.asset.name.replace(/\.\w+$/, '')} cut out.png`, {type: 'image/png'}));
    if (now.asset.use) form.append('use', now.asset.use);                    // beside the picture it was made from
    const {ok, data} = await CS.post(CS.data.urls.assets, form);
    button.removeAttribute('aria-busy');
    if (!ok) { note(data.error); return; }
    const {done} = now;
    CS.pictures.keep(data.asset);
    close();
    done(data.asset);
  }

  function close() {
    now.box.close();
    now.box.remove();
    now = null;
  }

  /* The first removal comes by itself, so only what was done after it is worth a question */
  async function leave() {
    const stay = now.changes > 1 && await CS.ask({title: 'Leave without keeping it?', text: 'The picture stays as it was before.',
      choices: [[true, 'Go on working', 'main'], [false, 'Leave']]});
    if (!stay && now) close();
  }

  function settings() {
    const slider = (label, key, hook, value, min, max, unit, input) => {
      const row = CS.ui.slider({label, value, min, max, step: 1, places: 0, unit, key, input, done() {}});
      CS.$('input[type="range"]', row).dataset[hook] = '';
      return row;
    };
    const tool = (key, act, label, sign) => {
      now.tools[key] = CS.ui.button({label, icon: sign, look: 'wide', act, on: false, run: () => choose(key)});
      return now.tools[key];
    };
    const again = CS.later(60, () => { if (now && now.again) redo(); });
    now.brush = h('div', {hidden: true},
      slider('Size', 'brush-size', 'eraserSize', now.size, 6, 160, '', value => { now.size = value; aim(now.at); }),
      slider('Softness', 'brush-soft', 'brushSoft', now.soft * 100, 0, 100, '%', value => { now.soft = value / 100; }));
    return h('div', {class: 'cs-clean__set'},
      CS.ui.button({label: 'Take it away by itself', icon: 'fa-wand-magic-sparkles', look: 'wide', act: 'clean-ground', run: removeGround}),
      slider('How much', 'clean-reach', 'bgTolerance', now.reach, 5, 90, '', value => { now.reach = value; again(); }),
      CS.ui.toggle({label: 'Also inside letters and rings', value: false, key: 'clean-inside',
        change: on => { now.inside = on; if (now.again) redo(); }}),
      tool('tap', 'tap-remove', 'Press a colour', 'fa-hand-pointer'), tool('erase', 'erase', 'Eraser', 'fa-eraser'),
      tool('restore', 'restore', 'Bring parts back', 'fa-paintbrush'), now.brush);
  }

  function windowOf(canvas) {
    now.ring = h('span', {class: 'cs-clean__ring', hidden: true, 'aria-hidden': 'true'});
    now.view = h('div', {class: 'cs-clean__view'}, canvas, now.ring);
    now.note = h('p', {class: 'cs-clean__note', role: 'status'});
    now.undo = CS.ui.button({label: 'Undo', icon: 'fa-rotate-left', act: 'clean-undo', run: undo});
    const done = CS.ui.button({label: 'Done', look: 'main', act: 'tool-done', run: () => keep(done)});
    return h('dialog', {class: 'cs-clean', 'aria-labelledby': 'cs-clean-title', data: {clean: ''},
      on: {cancel: e => { e.preventDefault(); leave(); }}},
    h('header', {class: 'cs-clean__head'}, h('h2', {id: 'cs-clean-title', text: 'Remove the background'}),
      CS.ui.button({label: 'Cancel', act: 'clean-cancel', run: leave}), done),
    now.view, settings(), h('footer', {class: 'cs-clean__foot'}, now.undo,
      CS.ui.button({label: 'Start over', icon: 'fa-arrow-rotate-left', act: 'erase-reset', run: startOver}), now.note,
      CS.ui.button({label: 'Further away', icon: 'fa-minus', text: false, act: 'clean-out', run: () => zoom(now.zoom / 1.5)}),
      CS.ui.button({label: 'Closer', icon: 'fa-plus', text: false, act: 'clean-in', run: () => zoom(now.zoom * 1.5)})));
  }

  async function open(asset, done) {
    let image;
    try { image = await CS.loadImage(asset.url); } catch (error) {
      CS.say("The picture couldn't be opened. Try again.");
      return;
    }
    const k = Math.min(1, LONG / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = CS.canvasFrom(image, image.naturalWidth * k, image.naturalHeight * k);
    canvas.className = 'cs-clean__canvas';
    canvas.tabIndex = 0;
    canvas.setAttribute('role', 'application');
    canvas.setAttribute('aria-label', 'The picture. Choose a tool; the arrow keys move it and Space uses it.');
    now = {asset, done, canvas, ctx: canvas.getContext('2d'), first: CS.canvasFrom(canvas, canvas.width, canvas.height),
      steps: [], changes: 0, tools: {}, tool: '', reach: 30, inside: false, size: 40, soft: 0.3, zoom: 1, touches: new Map(),
      at: [canvas.width / 2, canvas.height / 2], last: null, again: null};
    now.box = windowOf(canvas);
    CS.$('[data-studio]').append(now.box);
    now.box.showModal();
    listen(canvas);
    fit();
    buttons();
    removeGround();
  }

  addEventListener('resize', () => { if (now) fit(); });
  CS.cleaning = {open};
}(CertStudio));
