/* The certificate studio (UPG-801): the check. The server looks for what would go wrong on
 * paper (certstudio/checks.py); here the problems are listed at the side, a press shows the
 * item, and most of them can be put right with one more press.
 */
(function (CS) {
  'use strict';

  const {h, icon, $} = CS;
  const S = CS.state;
  const READABLE = 4.5, GOOD_SIZE = 8, ROOMY = 0.72;     // a long name may shrink to about three quarters

  const known = problem => (problem.item ? CS.doc.item(S.doc, problem.item) : null);
  const step = (label, item, patch) => {
    S.change(label, d => CS.doc.edit(d, [item.id], () => patch));
    S.pick(CS.doc.whole(S.doc, [item.id]));
  };

  // ── Putting things right ──────────────────────────────────────────────────

  /* Room for the words of the longest name: first wider, then higher, and only then smaller letters */
  function roomier(item, enough) {
    const [pw, ph] = CS.doc.size(S.doc), values = Object.assign({}, CS.page.context.values, {name: CS.longest()});
    let next = item;
    const patch = {}, take = more => { Object.assign(patch, more); next = CS.doc.patched(item, patch); };
    const fits = () => {
      const block = CS.page.engine.text(next, values, S.doc.theme);
      return !block.over && block.scale >= enough;
    };
    for (let n = 0; n < 40 && !fits(); n++) {
      if (next.w < pw - 80.5) take(CS.size.wider(next, Math.min(pw - 80, next.w * 1.1)));
      else if (next.h < Math.min(ph * 0.45, item.h * 1.6)) take(CS.size.taller(next, next.h * 1.08));
      else take({size: CS.round(next.size * 0.94, 1)});
    }
    return Object.assign(patch, inside(next));
  }

  /* Back onto the page, with a small margin */
  function inside(item) {
    const [pw, ph] = CS.doc.size(S.doc), box = CS.geo.bounds(item), gap = 14;
    const back = (at, long, most) => (long > most - 2 * gap ? (most - long) / 2 - at
      : CS.clamp(at, gap, most - gap - long) - at);
    return {x: CS.geo.two(item.x + back(box.x, box.w, pw)), y: CS.geo.two(item.y + back(box.y, box.h, ph))};
  }

  function readable(item) {
    const larger = item.size < GOOD_SIZE ? CS.size.text(item, {size: GOOD_SIZE}) : {}, next = CS.doc.patched(item, larger);
    return Object.assign(larger, roomier(next, Math.min(1, GOOD_SIZE / next.size)));
  }

  /* The colour of the page behind an item, without the words */
  async function behind(item) {
    if (item.box && typeof item.box.c === 'string') return CS.real(item.box.c);
    const bare = Object.assign({}, S.doc, {items: S.doc.items.filter(i => !['text', 'signs', 'qr'].includes(i.t))});
    const canvas = await CS.canvasOf(bare, CS.page.context, 1), box = CS.geo.bounds(item);
    const x = CS.clamp(Math.floor(box.x), 0, canvas.width - 1), y = CS.clamp(Math.floor(box.y), 0, canvas.height - 1);
    const {data} = canvas.getContext('2d').getImageData(x, y, Math.max(1, Math.min(canvas.width - x, Math.ceil(box.w))),
      Math.max(1, Math.min(canvas.height - y, Math.ceil(box.h))));
    const sum = [0, 0, 0];
    for (let i = 0; i < data.length; i += 4) { sum[0] += data[i]; sum[1] += data[i + 1]; sum[2] += data[i + 2]; }
    return CS.tint.hexOf(sum.map(n => n / (data.length / 4)));
  }

  CS.behind = behind;

  /* The first of the design's colours that can be read there, else black or white */
  async function legible(item) {
    const ground = await behind(item), clear = c => CS.tint.contrast(CS.real(c), ground);
    const colour = ['@1', '@3', '@5', '#111111', '#ffffff'].find(c => clear(c) >= READABLE)
      || ['#111111', '#ffffff'].sort((a, b) => clear(b) - clear(a))[0];
    const outline = item.outline && item.outline.hollow ? {outline: Object.assign({}, item.outline, {c: colour})} : {};
    step('Colour put right', item, item.t === 'signs' ? {c: colour, c2: colour, line: colour} : Object.assign({fill: colour}, outline));
  }

  /* [what the button says, what it does], or null when only the person can decide */
  function repair(problem) {
    const {text} = problem, item = known(problem), add = need => ['Add it', () => CS.addNeed(need)];
    if (/^There is no QR code/.test(text)) return add('QR code');
    if (/^The person's name isn't/.test(text)) return add('Name');
    if (/^The certificate number isn't/.test(text)) return add('Number');
    if (/^The event's name isn't/.test(text)) return add('Event name');
    if (/^There is no place for signatures/.test(text)) return add('Signatures');
    if (item && /partly covered/.test(text)) return ['Fix it', () => S.change('Brought to the front', d => CS.doc.order(d, [item.id], 'front'))];
    if (/QR code/.test(text)) {
      const code = item && item.t === 'qr' ? item : S.doc.items.find(i => i.t === 'qr' && !i.hide);
      return code ? ['Fix it', () => CS.mendQr(code.id)] : null;
    }
    if (!item) return null;
    if (/doesn't fit its box/.test(text)) return ['Fix it', () => step('Box made larger', item, roomier(item, 0.6))];
    if (/becomes very small/.test(text)) return ['Fix it', () => step('Box made wider', item, roomier(item, ROOMY))];
    if (/too small to read/.test(text)) return ['Fix it', () => step('Words made larger', item, readable(item))];
    if (/goes over the edge/.test(text)) return ['Fix it', () => step('Moved onto the page', item, inside(item))];
    if (/^The signature of/.test(text)) return CS.data.event ? ['Change it', () => CS.signers.fix(text)] : null;
    if (item && item.t === 'image' && /can hardly be seen/.test(text)) {
      const other = {logo: 'logo-light', 'logo-light': 'logo'}[item.src];
      return other ? ['Fix it', () => step('The other logo', item, {src: other, ar: CS.data.logos[other].ar})] : null;
    }
    if (/can hardly be seen/.test(text)) return ['Fix it', () => legible(item)];
    if (/no longer in the library/.test(text)) return ['Remove it', () => S.change('Removed', d => CS.doc.drop(d, [item.id]))];
    if (/signatories don't fit/.test(text)) {
      const w = Math.min(CS.doc.size(S.doc)[0] - 80, item.w * 1.3), next = CS.doc.patched(item, CS.size.wider(item, w));
      return ['Fix it', () => step('Signatures made wider', item, Object.assign({w: next.w, h: CS.geo.two(item.h * 1.12),
        size: CS.round(item.size * 0.92, 1), size2: CS.round(item.size2 * 0.92, 1)}, inside(next)))];
    }
    return null;
  }

  // ── Asking the server ─────────────────────────────────────────────────────

  let found = null, failed = '', looking = false, turn = 0;

  /* The problems of the design as it is now, or null when the server didn't answer */
  async function look() {
    const mine = ++turn, event = CS.data.event;
    looking = true;
    draw();
    const {ok, data} = await CS.post(CS.data.urls.check, Object.assign({doc: S.doc}, event ? {event: event.id, kind: CS.data.kind} : {}));
    if (mine !== turn) return ok ? data.problems : null; // the design changed meanwhile: a newer answer is on its way
    looking = false;
    failed = ok ? '' : data.error;
    if (ok) found = data.problems;
    draw();
    count();
    return ok ? found : null;
  }

  function count() {
    const spot = $('[data-check-count]'), n = (found || []).length, stops = (found || []).some(p => p.level === 'stop');
    spot.hidden = !n;
    spot.textContent = String(n);
    spot.dataset.level = stops ? 'stop' : 'warn';
    spot.closest('button').setAttribute('aria-label', n ? `Check: ${n} ${n === 1 ? 'thing' : 'things'} to look at` : 'Check');
  }

  // ── The list at the side ──────────────────────────────────────────────────

  const side = () => $('[data-side]');
  const isOpen = () => !side().hidden;

  function show(item) {
    S.pick(CS.doc.whole(S.doc, [item.id]));
    CS.page.reveal(CS.geo.bounds(item));
    if (CS.phone()) close();
  }

  function row(problem) {
    const item = known(problem), mend = repair(problem), stop = problem.level === 'stop';
    const words = [icon(stop ? 'fa-circle-exclamation' : 'fa-triangle-exclamation'), h('span', {text: problem.text})];
    return h('li', {class: 'cs-problem', data: {level: problem.level}},
      item ? h('button', {type: 'button', class: 'cs-problem__text', title: 'Show it on the page', on: {click: () => show(item)}}, words)
        : h('p', {class: 'cs-problem__text'}, words),
      mend ? CS.ui.button({label: mend[0], act: 'mend', run: async () => { await mend[1](); again.now(); }}) : null);
  }

  const heading = (title, list) => (list.length ? [h('h3', {text: title}), h('ul', {class: 'cs-problems'}, list.map(row))] : []);

  function contents() {
    if (failed) return [CS.ui.note(failed), CS.ui.button({label: 'Try again', look: 'main', run: look})];
    if (!found) return [h('div', {class: 'cs-none'}, h('span', {class: 'cs-spin', 'aria-hidden': 'true'}), h('p', {text: 'Looking at the design'}))];
    if (!found.length) {
      return [h('div', {class: 'cs-none cs-none--good'}, icon('fa-circle-check'), h('p', {}, h('strong', {text: 'Ready to print.'}),
        ' The QR code can be scanned and a very long name fits.'))];
    }
    return [...heading('Put right first', found.filter(p => p.level === 'stop')), ...heading('Worth a look', found.filter(p => p.level !== 'stop'))];
  }

  function draw() {
    if (!isOpen()) return;
    const box = $('[data-side-list]', side()), top = box.scrollTop;
    box.setAttribute('aria-busy', String(looking));
    box.replaceChildren(...contents());
    box.scrollTop = top;
  }

  function open() {
    const box = side();
    if (!box.firstChild) {
      box.append(h('header', {class: 'cs-panel__head'}, h('h2', {text: 'Check'}), h('button', {type: 'button', class: 'cs-x',
        'aria-label': 'Close check', on: {click: close}}, icon('fa-xmark'))), h('div', {class: 'cs-panel__body', data: {sideList: ''}, 'aria-live': 'polite'}));
      box.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } });
    }
    if (innerWidth < 1240) CS.panel.close();
    CS.text.close();
    box.hidden = false;
    CS.emit('sheet');
    $('.cs-x', box).focus({preventScroll: true});
  }

  function close() {
    const held = side().contains(document.activeElement);
    side().hidden = true;
    CS.emit('sheet');
    if (held) $('[data-stage]').focus({preventScroll: true});
  }

  const again = CS.later(900, look);
  const quiet = CS.later(1200, () => { if (!document.hidden) look(); });

  CS.check = {look, open, close, repair, get problems() { return found; }};
  CS.act.check = () => { if (isOpen()) { close(); return; } open(); look(); };

  CS.on('doc', change => { if (!change.live && isOpen()) again(); });
  CS.on('panel', name => { if (name && innerWidth < 1240) close(); });
  CS.on('saved', () => { if (!isOpen()) quiet(); });
  CS.on('ready', () => { if (S.doc.items.length) quiet(); });
}(CertStudio));
