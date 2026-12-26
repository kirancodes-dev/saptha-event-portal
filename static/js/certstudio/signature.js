/* Signing (UPG-814): the window that turns a photo of a signature, or one drawn with a pen,
 * into its ink alone. The event's certificate page and the studio both use it:
 *   SignaturePad.open({file, draw, page})   gives a PNG (Blob), or null when it was left
 *   SignaturePad.person({title, name, role, image, page, save})   asks who signs, and how
 *   SignaturePad.clean(file)   the ink of a photo without the window: {blob}, or {said} what is wrong
 * The server takes the paper away (services_signatories.clean_signature). Pen and eraser are
 * a list of strokes over its picture, so another strength of cleaning loses none of them.
 */
(function () {
  'use strict';

  const CLEAN = '/certificates/studio/signature';
  const LONG = 1600, SHEET = [1600, 600], OUT = [1200, 400], CREAM = '#f7efdc';
  const NO_PICTURE = 'This file could not be opened as a picture. Choose a PNG or JPG photo.';
  const INKS = [['', 'As it is'], ['#15161a', 'Black'], ['#16307d', 'Blue']];
  const TOOLS = {
    pen: ['Pen', 'fa-pen-nib', 'Sign on the line with a finger, a pen or the mouse.'],
    erase: ['Eraser', 'fa-eraser', 'Draw over what should go.'],
    back: ['Bring back', 'fa-paintbrush', 'Draw over what should come back.']};
  const clamp = (n, low, high) => Math.min(high, Math.max(low, n));

  function h(tag, given, ...children) {
    const made = document.createElement(tag);
    Object.entries(given || {}).forEach(([key, value]) => {
      if (key === 'text') made.textContent = value;
      else if (key === 'on') Object.entries(value).forEach(([event, does]) => made.addEventListener(event, does));
      else if (value !== null && value !== undefined && value !== false) made.setAttribute(key, value === true ? '' : value);
    });
    made.append(...children.flat().filter(Boolean));
    return made;
  }
  const icon = name => h('i', {class: `fas ${name}`, 'aria-hidden': 'true'});
  const button = (text, sign, look, run, more) => h('button', Object.assign({type: 'button', class: `btn ${look}`, on: {click: run}}, more),
    sign && icon(sign), sign && ' ', text);
  const sheet = (w, high) => h('canvas', {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(high))});
  const blobOf = (canvas, type, quality) => new Promise(done => { canvas.toBlob(done, type, quality); });
  const picture = src => new Promise((done, failed) => {
    const image = new Image();
    image.onload = () => done(image);
    image.onerror = failed;
    image.src = src;
  });
  const address = blob => new Promise(done => {          // blob: addresses are not allowed for pictures here
    const reader = new FileReader();
    reader.onload = () => done(reader.result);
    reader.readAsDataURL(blob);
  });

  let now = null, count = 0;
  const note = text => { now.note.textContent = text; };

  // ── The strokes ───────────────────────────────────────────────────────────

  function line(ctx, a, b, wide) {
    ctx.lineCap = ctx.lineJoin = 'round';
    ctx.lineWidth = wide;
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.stroke();
  }

  /* The next piece of a stroke: from the middle of the last two points to the middle of the newest two */
  function piece(mark, n) {
    const {ctx, base} = now, p = mark.points, b = p[n], a = p[Math.max(0, n - 1)], o = p[Math.max(0, n - 2)];
    if (mark.tool === 'pen') {
      const from = [(o[0] + a[0]) / 2, (o[1] + a[1]) / 2], to = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      ctx.strokeStyle = now.tint || INKS[2][0];
      ctx.lineCap = ctx.lineJoin = 'round';
      ctx.lineWidth = (a[2] + b[2]) / 2;
      ctx.beginPath();
      ctx.moveTo(...from);
      ctx.quadraticCurveTo(a[0], a[1], ...(n === p.length - 1 && mark.done ? b : to));
      ctx.stroke();
      return;
    }
    if (mark.tool === 'erase') {
      ctx.globalCompositeOperation = 'destination-out';
      ctx.strokeStyle = '#000';
      line(ctx, a, b, mark.size);
      ctx.globalCompositeOperation = 'source-over';
      return;
    }
    if (!base) return;
    const steps = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / (mark.size / 4))), area = new Path2D();
    for (let i = 0; i <= steps; i += 1) {
      const x = a[0] + (b[0] - a[0]) * i / steps, y = a[1] + (b[1] - a[1]) * i / steps;
      area.moveTo(x + mark.size / 2, y);
      area.arc(x, y, mark.size / 2, 0, 2 * Math.PI);
    }
    ctx.save();
    ctx.clip(area);
    ctx.clearRect(0, 0, now.work.width, now.work.height);
    ctx.drawImage(base, 0, 0);
    ctx.restore();
  }

  function redraw() {
    const {ctx, work, base, marks} = now;
    ctx.clearRect(0, 0, work.width, work.height);
    if (base) ctx.drawImage(base, 0, 0);
    marks.forEach(mark => mark.points.forEach((_, n) => piece(mark, n)));
    changed();
  }

  /* A quick hand draws a thinner line; a pen that feels pressure decides by itself */
  function add(mark, [x, y], e) {
    const last = mark.points[mark.points.length - 1];
    let wide = mark.size;
    if (mark.tool === 'pen') {
      if (e.pointerType === 'pen' && e.pressure) wide = mark.size * (0.35 + 1.3 * e.pressure);
      else if (last) wide = mark.size * clamp(1.3 - Math.hypot(x - last[0], y - last[1]) / Math.max(1, e.timeStamp - mark.at) * 0.16, 0.5, 1.3);
      if (last) wide = last[2] * 0.7 + wide * 0.3;
    }
    mark.at = e.timeStamp;
    mark.points.push([x, y, wide]);
    piece(mark, mark.points.length - 1);
  }

  // ── Showing it ────────────────────────────────────────────────────────────

  /* The box round everything that isn't see-through: [left, top, right, bottom] */
  function inkBox(canvas) {
    const {width, height} = canvas, d = canvas.getContext('2d').getImageData(0, 0, width, height).data;
    let box = null;
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        if (d[(y * width + x) * 4 + 3] <= 24) continue;
        if (!box) box = [x, y, x + 1, y + 1];
        box = [Math.min(box[0], x), box[1], Math.max(box[2], x + 1), y + 1];
      }
    }
    return box;
  }

  const angle = () => now.quarter * 90 + now.lean;
  function around(w, high, degrees) {
    const a = degrees * Math.PI / 180, c = Math.abs(Math.cos(a)), s = Math.abs(Math.sin(a));
    return [w * c + high * s, w * s + high * c];
  }

  /* From the sheet that is worked on to the window, and back */
  function matrix() {
    const {view, part, mid} = now, [w, high] = around(part[2] - part[0], part[3] - part[1], angle());
    const k = Math.min(view.clientWidth / (w * 1.16), view.clientHeight / (high * 1.3), 4) * now.zoom;
    return new DOMMatrix().translateSelf(view.clientWidth / 2, view.clientHeight / 2).rotateSelf(angle()).scaleSelf(k).translateSelf(-mid[0], -mid[1]);
  }
  const scale = m => Math.hypot(m.a, m.b);

  const waits = {};
  function once(name, run) {
    if (waits[name]) return;
    waits[name] = true;
    requestAnimationFrame(() => { waits[name] = false; if (now) run(); });
  }
  const paint = () => once('paint', () => {
    const {view, work} = now, dense = devicePixelRatio || 1, m = matrix(), c = view.getContext('2d');
    const [w, high] = [Math.round(view.clientWidth * dense), Math.round(view.clientHeight * dense)];
    if (view.width !== w || view.height !== high) Object.assign(view, {width: w, height: high});
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = now.page;
    c.fillRect(0, 0, w, high);
    c.setTransform(new DOMMatrix().scaleSelf(dense).multiplySelf(m));
    c.imageSmoothingQuality = 'high';
    if (!now.base) {                                   // the line to sign on; it is not kept
      c.strokeStyle = now.page === '#14234f' ? 'rgba(255,255,255,.45)' : 'rgba(20,30,60,.3)';
      c.setLineDash([14, 12]);
      const [x, y] = now.part, low = y + SHEET[1] * 0.74;
      line(c, [x + SHEET[0] * 0.06, low], [x + SHEET[0] * 0.94, low], 3);
      c.setLineDash([]);
    }
    c.drawImage(now.tint ? tinted(work) : work, 0, 0);
    c.fillStyle = 'rgba(120, 132, 160, .28)';          // where the sheet ends, nothing can be drawn: seen after coming closer or turning a phone
    c.beginPath();
    c.rect(-1e5, -1e5, 2e5, 2e5);
    c.rect(0, 0, work.width, work.height);
    c.fill('evenodd');
    if (now.at && now.tool) {
      const r = (now.tool === 'pen' ? now.pen : now.size) / 2, dark = now.page === '#14234f';
      c.lineWidth = 1.5 / scale(m);
      c.strokeStyle = dark ? '#fff' : '#131c35';
      c.beginPath();
      c.arc(now.at[0], now.at[1], Math.max(r, 2 / scale(m)), 0, 2 * Math.PI);
      c.stroke();
    }
  });

  function tinted(work) {
    const made = now.other || (now.other = sheet(1, 1)), c = made.getContext('2d');
    Object.assign(made, {width: work.width, height: work.height});
    c.drawImage(work, 0, 0);
    c.globalCompositeOperation = 'source-in';
    c.fillStyle = now.tint;
    c.fillRect(0, 0, made.width, made.height);
    return made;
  }

  const light = rgb => rgb.map(v => v / 255).map(v => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const colour = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));

  /* Can the ink be seen on the page? Told while there is still something to do about it */
  function seen() {
    const small = sheet(200, 200 * now.work.height / now.work.width), c = small.getContext('2d');
    c.drawImage(now.tint ? tinted(now.work) : now.work, 0, 0, small.width, small.height);
    const d = c.getImageData(0, 0, small.width, small.height).data, sum = [0, 0, 0, 0];
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] > 90) { sum[0] += d[i]; sum[1] += d[i + 1]; sum[2] += d[i + 2]; sum[3] += 1; }
    }
    now.empty = !sum[3] && !now.marks.some(mark => mark.tool === 'pen');
    now.done.disabled = now.empty;
    if (!sum[3]) { now.pale.hidden = true; return; }
    const [a, b] = [light(sum.slice(0, 3).map(v => v / sum[3])), light(colour(now.page))].sort((x, y) => y - x);
    now.pale.hidden = (a + 0.05) / (b + 0.05) >= 2.4;
  }

  function changed() {
    paint();
    once('seen', seen);
    now.undo.disabled = now.clear.disabled = !now.marks.length;
  }

  // ── A photo ───────────────────────────────────────────────────────────────

  const token = () => (document.querySelector('meta[name="csrf-token"]') || {}).content || '';

  /* The photo without its paper; made smaller first, so that it travels fast from a phone */
  async function small(file) {
    const image = await createImageBitmap(file), k = Math.min(1, LONG / Math.max(image.width, image.height));
    const canvas = sheet(image.width * k, image.height * k), c = canvas.getContext('2d');
    c.imageSmoothingQuality = 'high';
    c.drawImage(image, 0, 0, canvas.width, canvas.height);
    const {data} = c.getImageData(0, 0, canvas.width, canvas.height);
    let clear = false;
    for (let i = 3; i < data.length && !clear; i += 4) clear = data[i] < 250;
    return clear ? blobOf(canvas, 'image/png') : blobOf(canvas, 'image/jpeg', 0.92);
  }

  /* The server's answer: the picture without its paper, or what is wrong */
  async function asked(photo, strength) {
    const form = new FormData();
    form.append('file', photo, 'signature');
    form.append('strength', String(strength));
    try {
      const answer = await fetch(CLEAN, {method: 'POST', body: form, credentials: 'same-origin', headers: {'X-CSRFToken': token()}});
      if (answer.ok) return {made: await picture(await address(await answer.blob()))};
      return {said: ((await answer.json().catch(() => ({}))).error) || 'That did not work. Try again.'};
    } catch (error) {
      return {said: 'No connection. Check the internet and try again.'};
    }
  }

  async function clean(first) {
    const turn = now, my = now.asked = (now.asked || 0) + 1;
    now.box.setAttribute('aria-busy', 'true');
    const {made, said} = await asked(now.photo, now.strength);
    if (now !== turn || my !== now.asked) return;
    now.box.removeAttribute('aria-busy');
    if (!made) {
      if (first) choices(said); else note(said);
      return;
    }
    now.base = sheet(made.naturalWidth, made.naturalHeight);
    now.base.getContext('2d').drawImage(made, 0, 0);
    if (first) {
      ready(now.base.width, now.base.height);
      now.part = inkBox(now.base) || now.part;
      now.mid = [(now.part[0] + now.part[2]) / 2, (now.part[1] + now.part[3]) / 2];
      now.size = Math.round((now.part[2] - now.part[0]) / 14);
      now.pen = Math.max(4, Math.round((now.part[2] - now.part[0]) / 110));
      choose('');
      note('Only the ink is left. Rub out what does not belong to it, or press “Use it”.');
    }
    redraw();
  }

  async function take(file) {
    if (!file) return;
    const turn = now;
    wait('Taking the paper away…');
    try { now.photo = await small(file); } catch (error) {
      if (now === turn) choices(NO_PICTURE);
      return;
    }
    if (now === turn) clean(true);
  }

  // ── What is in the window ─────────────────────────────────────────────────

  function wait(text) {
    now.box.dataset.state = 'wait';
    now.start.replaceChildren(h('span', {class: 'sp-spin', 'aria-hidden': 'true'}), h('p', {role: 'status', text}));
  }

  function choices(problem) {
    now.box.dataset.state = 'start';
    const file = h('input', {type: 'file', accept: 'image/png,image/jpeg', class: 'sp-file', 'aria-label': 'A photo of the signature',
      on: {change: () => take(file.files[0])}});
    now.start.replaceChildren(problem ? h('p', {class: 'sp-problem', role: 'alert', text: problem}) : '',
      h('label', {class: 'sp-way'}, file, icon('fa-camera'), h('strong', {text: 'From a photo'}),
        h('span', {text: 'Sign on paper, take a photo. The paper is taken away by itself.'})),
      h('button', {type: 'button', class: 'sp-way', on: {click: draw}}, icon('fa-pen-nib'), h('strong', {text: 'Draw it here'}),
        h('span', {text: 'With a finger, a pen or the mouse.'})));
  }

  function ready(w, high) {
    now.box.dataset.state = now.base ? 'photo' : 'draw';
    now.work = sheet(w, high);
    now.ctx = now.work.getContext('2d');
    now.part = [0, 0, w, high];
    now.mid = [w / 2, high / 2];
    now.at = null;
    tint(now.base ? '' : INKS[2][0]);
  }

  function draw() {
    now.base = now.photo = null;
    // The sheet is as large as the window, so that no stroke is cut off; the line to sign on is in its middle
    now.box.dataset.state = 'draw';
    const {view} = now, [w, high] = SHEET, k = Math.min(view.clientWidth / (w * 1.16), view.clientHeight / (high * 1.3)) || 1;
    const [wide, tall] = [Math.max(w, view.clientWidth / k), Math.max(high, view.clientHeight / k)].map(Math.ceil), [x, y] = [(wide - w) / 2, (tall - high) / 2];
    ready(wide, tall);
    now.part = [x, y, x + w, y + high];
    choose('pen');
    changed();
    now.view.focus({preventScroll: true});
  }

  function choose(tool) {
    now.tool = tool;
    now.box.querySelectorAll('[data-tool]').forEach(one => one.setAttribute('aria-pressed', String(one.dataset.tool === tool)));
    now.wide.hidden = !tool;
    const range = now.wide.querySelector('input'), pen = tool === 'pen';
    Object.assign(range, {min: pen ? 2 : 6, max: pen ? 40 : 240, value: pen ? now.pen : now.size});
    if (tool) note(TOOLS[tool][2]);
    if (!now.at) now.at = now.mid.slice();
    paint();
  }

  function tint(value) {
    now.tint = value;
    now.box.querySelectorAll('[data-ink]').forEach(one => one.setAttribute('aria-pressed', String(one.dataset.ink === value)));
    if (now.marks.length) redraw(); else changed();
  }

  function ground(value) {
    now.page = value;
    now.box.querySelectorAll('[data-page]').forEach(one => one.setAttribute('aria-pressed', String(one.dataset.page === value)));
    if (now.ctx) changed();
  }

  // ── Fingers, mouse, keys ──────────────────────────────────────────────────

  function at(e) {
    const box = now.view.getBoundingClientRect(), p = matrix().inverse().transformPoint(new DOMPoint(e.clientX - box.left, e.clientY - box.top));
    return [p.x, p.y];
  }

  function begin(place, e) {
    const mark = {tool: now.tool, size: now.tool === 'pen' ? now.pen : now.size, points: [], at: e.timeStamp};
    now.marks.push(mark);
    now.mark = mark;
    add(mark, place, e);
    add(mark, [place[0] + 0.1, place[1]], e);
  }

  function end() {
    if (!now || !now.mark) return;
    now.mark.done = true;
    piece(now.mark, now.mark.points.length - 1);
    now.mark = null;
    changed();
  }

  function down(e) {
    if (e.button) return;
    now.fingers.set(e.pointerId, [e.clientX, e.clientY]);
    now.view.setPointerCapture(e.pointerId);
    if (now.fingers.size === 2 && now.mark) { now.marks.pop(); now.mark = null; redraw(); }   // it was the start of a pinch
    if (now.fingers.size > 1 || !now.tool) return;
    now.at = at(e);
    begin(now.at, e);
    changed();
  }

  function move(e) {
    const held = now.fingers.get(e.pointerId);
    if (held && (now.fingers.size === 2 || !now.tool)) { shift(e, held); return; }
    now.at = at(e);
    if (now.mark) (e.getCoalescedEvents ? e.getCoalescedEvents() : [e]).concat().forEach(one => add(now.mark, at(one), one));
    paint();
  }

  /* One finger without a tool moves the picture, two bring it closer */
  function shift(e, held) {
    const all = () => Array.from(now.fingers.values()), apart = l => (l[1] ? Math.hypot(l[0][0] - l[1][0], l[0][1] - l[1][1]) : 1) || 1;
    const before = apart(all()), back = matrix().inverse(), n = now.fingers.size;
    now.fingers.set(e.pointerId, [e.clientX, e.clientY]);
    const by = [(e.clientX - held[0]) / n, (e.clientY - held[1]) / n];
    now.mid = [now.mid[0] - back.a * by[0] - back.c * by[1], now.mid[1] - back.b * by[0] - back.d * by[1]];
    now.zoom = clamp(now.zoom * apart(all()) / before, 0.5, 8);
    paint();
  }

  function wheel(e) {
    e.preventDefault();
    const before = at(e);
    now.zoom = clamp(now.zoom * Math.exp(-e.deltaY / 400), 0.5, 8);
    const after = at(e);
    now.mid = [now.mid[0] + before[0] - after[0], now.mid[1] + before[1] - after[1]];
    paint();
  }

  /* Without a mouse: the arrow keys move the tool, Space puts it down and lifts it */
  function keys(e) {
    const by = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key];
    if (!now.tool || (!by && e.key !== ' ')) return;
    e.preventDefault();
    if (by) {
      const step = (e.shiftKey ? 40 : 10) / scale(matrix());
      now.at = [clamp(now.at[0] + by[0] * step, 0, now.work.width), clamp(now.at[1] + by[1] * step, 0, now.work.height)];
      if (now.mark) add(now.mark, now.at, e);
      paint();
    } else if (now.mark) end(); else begin(now.at, e);
  }

  // ── Keeping it ────────────────────────────────────────────────────────────

  /* The ink, coloured, straightened and trimmed */
  function result() {
    const from = now.tint ? tinted(now.work) : now.work, box = inkBox(from);
    if (!box) return null;
    const [w, high] = [box[2] - box[0], box[3] - box[1]], turned = sheet(...around(w, high, angle()).map(n => n + 4)), c = turned.getContext('2d');
    c.translate(turned.width / 2, turned.height / 2);
    c.rotate(angle() * Math.PI / 180);
    c.drawImage(from, box[0], box[1], w, high, -w / 2, -high / 2, w, high);
    return trimmed(turned);
  }

  /* The ink alone, as large as a certificate needs it */
  function trimmed(from) {
    const tight = inkBox(from) || [0, 0, from.width, from.height], size = [tight[2] - tight[0], tight[3] - tight[1]];
    const k = Math.min(1, OUT[0] / size[0], OUT[1] / size[1]), made = sheet(size[0] * k + 4, size[1] * k + 4), out = made.getContext('2d');
    out.imageSmoothingQuality = 'high';
    out.drawImage(from, tight[0], tight[1], ...size, 2, 2, size[0] * k, size[1] * k);
    return made;
  }

  async function plain(file) {
    let photo;
    try { photo = await small(file); } catch (error) { return {said: NO_PICTURE}; }
    const {made, said} = await asked(photo, 50);
    if (!made) return {said};
    const whole = sheet(made.naturalWidth, made.naturalHeight);
    whole.getContext('2d').drawImage(made, 0, 0);
    return {blob: await blobOf(trimmed(whole), 'image/png')};
  }

  async function keep() {
    end();
    const made = result();
    if (!made) { note('There is no signature yet.'); return; }
    leave(await blobOf(made, 'image/png'));
  }

  function leave(blob) {
    const {box, answer} = now;
    now = null;
    box.close();
    box.remove();
    answer(blob);
  }

  /* What was drawn is asked for once more before it is thrown away */
  function cancel() {
    if (now.marks.length && !now.sure) {
      now.sure = true;
      note('Press Cancel once more to leave without this signature.');
      return;
    }
    leave(null);
  }

  // ── The window ────────────────────────────────────────────────────────────

  function range(label, given, input) {
    const id = `sp-range-${count += 1}`;
    return h('div', {class: 'sp-range'}, h('label', {for: id, text: label}),
      h('input', Object.assign({type: 'range', id, class: 'form-range', on: {input: e => input(Number(e.target.value))}}, given)));
  }
  const group = (title, more, ...children) => h('div', Object.assign({class: 'sp-group', role: 'group', 'aria-label': title}, more), h('h3', {text: title}), children);
  const press = (text, more, run) => h('button', Object.assign({type: 'button', class: 'sp-press', 'aria-pressed': 'false', on: {click: run}}, more), text);

  function settings(page) {
    let later = 0;
    const again = value => { now.strength = value; clearTimeout(later); later = setTimeout(() => { if (now && now.photo) clean(); }, 180); };
    now.wide = range('Size', {min: 2, max: 40, value: 9}, value => { now[now.tool === 'pen' ? 'pen' : 'size'] = value; paint(); });
    const pages = [[page, 'Certificate'], ['#ffffff', 'White'], ['#14234f', 'Dark']].filter(([value], i) => !i || value !== page);
    return h('div', {class: 'sp-set'},
      group('Paper', {'data-only': 'photo'}, range('How much to take away', {min: 0, max: 100, value: now.strength}, again)),
      group('Tools', {}, h('div', {class: 'sp-row'}, Object.entries(TOOLS).map(([key, [text, sign]]) =>
        h('button', {type: 'button', class: 'sp-press', 'data-tool': key, 'data-only': key === 'back' ? 'photo' : null, 'aria-pressed': 'false',
          on: {click: () => choose(now.tool === key ? '' : key)}}, icon(sign), h('span', {text})))), now.wide),
      group('Ink', {}, h('div', {class: 'sp-row'}, INKS.map(([value, text]) => press(text, {'data-ink': value, 'data-only': value ? null : 'photo'}, () => tint(value)))),
        now.pale = h('p', {class: 'sp-pale', role: 'status', hidden: true, text: 'This ink can hardly be seen on this page. Press Black or Blue.'})),
      group('Straighten', {'data-only': 'photo'}, range('Tilt', {min: -20, max: 20, step: 0.5, value: 0}, value => { now.lean = value; paint(); }),
        button('Turn a quarter', 'fa-rotate-right', 'btn-sm btn-outline-primary', () => { now.quarter = (now.quarter + 1) % 4; paint(); })),
      group('See it on', {}, h('div', {class: 'sp-row'}, pages.map(([value, text]) => press(text, {'data-page': value}, () => ground(value))))));
  }

  function open(given) {
    const page = /^#[0-9a-f]{6}$/i.test((given || {}).page || '') ? given.page.toLowerCase() : CREAM;
    return new Promise(answer => {
      now = {answer, page, marks: [], tool: '', pen: 9, size: 60, tint: '', lean: 0, quarter: 0, strength: 50, zoom: 1, fingers: new Map(), part: [0, 0, 1, 1], mid: [0, 0]};
      now.view = h('canvas', {class: 'sp-view', tabindex: '0', role: 'application',
        'aria-label': 'The signature. Choose a tool; the arrow keys move it, Space puts it down and lifts it.'});
      now.start = h('div', {class: 'sp-start'});
      now.note = h('p', {class: 'sp-note', role: 'status'});
      now.undo = button('Undo', 'fa-rotate-left', 'btn-outline-primary', () => { now.marks.pop(); redraw(); }, {disabled: true});
      now.clear = button('Clear', 'fa-broom', 'btn-outline-primary', () => { now.marks = []; redraw(); }, {disabled: true});
      now.done = button('Use it', 'fa-check', 'btn-primary', keep, {disabled: true, 'data-act': 'signature-done'});
      now.box = h('dialog', {class: 'sp', tabindex: '-1', 'aria-labelledby': 'sp-title', on: {cancel: e => { e.preventDefault(); cancel(); }}},
        h('header', {class: 'sp-head'}, h('h2', {id: 'sp-title', text: 'Signature'}), button('Cancel', '', 'btn-secondary', cancel), now.done),
        h('div', {class: 'sp-main'}, now.view, now.start), settings(page),
        h('footer', {class: 'sp-foot'}, now.undo, now.clear, now.note,
          button('Another one', 'fa-arrows-rotate', 'btn-outline-primary', () => { now.marks = []; choices(); }, {class: 'btn btn-outline-primary sp-again'})));
      document.body.append(now.box);
      now.box.showModal();
      now.box.focus();                                    // not on Cancel, where the browser puts it
      Object.entries({pointerdown: down, pointermove: move, keydown: keys, wheel}).forEach(([name, run]) => now.view.addEventListener(name, e => { if (now && now.ctx) run(e); }, {passive: false}));
      ['pointerup', 'pointercancel'].forEach(name => now.view.addEventListener(name, e => { if (now) { now.fingers.delete(e.pointerId); end(); } }));
      now.view.addEventListener('pointerleave', () => { if (now && !now.mark) { now.at = null; if (now.ctx) paint(); } });
      ground(page);
      if (given && given.file) take(given.file);
      else if (given && given.draw) draw();
      else choices();
    });
  }
  addEventListener('resize', () => { if (now && now.ctx) paint(); });

  // ── Who signs ─────────────────────────────────────────────────────────────

  /* Name, title and signature of one person. `save` gets them and gives back what is wrong, if anything */
  function person(given) {
    const id = `sp-who-${count += 1}`, page = given.page || CREAM;
    let blob = null;
    return new Promise(answer => {
      const field = (key, label, value, example, max) => {
        const input = h('input', {class: 'form-control', id: `${id}-${key}`, value: value || '', placeholder: example, maxlength: max, required: true, autocomplete: 'off'});
        return [input, h('div', {class: 'sp-field'}, h('label', {class: 'form-label', for: input.id, text: label}), input)];
      };
      const [name, nameRow] = field('name', 'Name', given.name, 'Dr. A. Kumar', 120), [role, roleRow] = field('role', 'Title', given.role, 'Principal', 160);
      const look = h('div', {class: 'sp-look'}), wrong = h('p', {class: 'sp-problem', role: 'alert', hidden: true});
      look.style.backgroundColor = page;
      const show = src => look.replaceChildren(src ? h('img', {src, alt: 'The signature'}) : h('span', {text: 'No signature yet'}));
      show(given.image);
      const sign = async how => {
        const made = await open(Object.assign({page}, how));
        if (made) { blob = made; show(await address(made)); }
      };
      const file = h('input', {type: 'file', accept: 'image/png,image/jpeg', class: 'sp-file', 'aria-label': 'A photo of the signature',
        on: {change: async () => { const [one] = file.files; if (one) await sign({file: one}); file.value = ''; }}});
      const close = said => { box.close(); box.remove(); answer(said); };
      const save = h('button', {type: 'submit', class: 'btn btn-primary', text: 'Save'});
      const form = h('form', {class: 'sp-who', on: {submit: async e => {
        e.preventDefault();
        if (!blob && !given.image) { wrong.textContent = 'Add the signature: from a photo, or drawn here.'; wrong.hidden = false; return; }
        save.disabled = true;
        const problem = await given.save({name: name.value.trim(), title: role.value.trim(), blob});
        save.disabled = false;
        if (problem) { wrong.textContent = problem; wrong.hidden = false; } else close(true);
      }}}, h('h2', {id: `${id}-title`, text: given.title || 'Who signs'}), nameRow, roleRow, look,
      h('div', {class: 'sp-row'}, h('label', {class: 'btn btn-outline-primary sp-pick'}, file, icon('fa-camera'), ' From a photo'),
        button('Draw it here', 'fa-pen-nib', 'btn-outline-primary', () => sign({draw: true}))),
      wrong, h('div', {class: 'sp-ends'}, button('Cancel', '', 'btn-secondary', () => close(false)), save));
      const box = h('dialog', {class: 'sp-small', 'aria-labelledby': `${id}-title`, on: {cancel: e => { e.preventDefault(); close(false); }}}, form);
      document.body.append(box);
      box.showModal();
      if (!given.name) name.focus();
    });
  }

  window.SignaturePad = {open, person, clean: plain, address};
}());
