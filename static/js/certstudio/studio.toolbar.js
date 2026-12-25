/* The certificate studio (UPG-801): the bar above the page. It shows what can be changed on
 * the chosen item: fonts and size for a text, colours for artwork, lines for a border.
 * Larger windows (effects, borders, position) are in studio.looks.js, pictures in studio.pictures.js.
 */
(function (CS) {
  'use strict';

  const {h, icon, $, $$} = CS;
  const S = CS.state, two = CS.geo.two;

  const free = () => S.free(), lead = () => S.free()[0];
  const line = () => h('span', {class: 'cs-bar__line', 'aria-hidden': 'true'});
  const btn = (label, sign, run, more) => CS.ui.button(Object.assign({label, icon: sign, run, text: false}, more));
  /* A button that opens a window with settings; pressing it again closes it */
  const opens = (label, sign, build, more) => CS.ui.button(Object.assign({label, icon: sign, text: false, key: `bar-${label}`,
    run: e => CS.pop.open(e.currentTarget, {title: (more && more.head) || label, sticky: true, look: more && more.wide ? 'cs-pop--wide' : '', build})}, more));

  /* A colour of the chosen items: read from the first, set on all */
  const colour = (label, read, recipe, more) => CS.ui.swatch(Object.assign({label, key: `bar-${label}`,
    value: () => (lead() ? read(lead()) : null)}, CS.tune(`${label} changed`, recipe), more));
  CS.colourOf = colour;

  /* A slider for a setting of the chosen items */
  const slide = CS.slideOf = (label, read, recipe, more) => CS.ui.slider(Object.assign({label, value: lead() ? read(lead()) : 0, key: `set-${label}`},
    CS.tune(`${label} changed`, recipe), more));
  const pick = (label, options, read, recipe, more) => CS.ui.choice(Object.assign({label, options, value: lead() ? read(lead()) : null,
    key: `set-${label}`, change: value => CS.apply(`${label} changed`, i => recipe(i, value))}, more));

  // ── Text ──────────────────────────────────────────────────────────────────

  function fontButton() {
    const same = free().every(i => i.font === lead().font), font = CS.fontOf(lead().font);
    const button = CS.fontButton({title: 'Font', key: 'bar-font', value: () => (lead() || {}).font,
      choose: key => CS.apply('Font changed', i => (i.t === 'text' ? CS.size.text(i, {font: key}) : null))});
    if (!same) button.firstChild.textContent = 'Several fonts';
    else CS.page.engine.loadFace(font, false).then(() => { button.firstChild.style.fontFamily = `"${font.family}"`; }).catch(() => {});
    return button;
  }

  const setSize = (value, byButton) => {
    const by = value - lead().size;
    CS.apply('Size changed', i => CS.size.text(i, {size: two(CS.clamp(byButton ? i.size + by : value, 3, 400))}), 'size');
  };

  const CASES = [[undefined, 'As written'], ['upper', 'CAPITALS'], ['lower', 'small letters'], ['title', 'Every Word']];
  const textAligns = () => [CS.ui.row('Across', pick('Across', CS.SIDES, i => i.al, (i, al) => ({al}))), CS.ui.row('Up and down', pick('Up and down', [['t', 'Top', 'va-t'], ['m', 'Middle', 'va-m'], ['b', 'Foot', 'va-b']], i => i.va, (i, va) => ({va})))];

  const spacing = () => [
    slide('Between letters', i => i.ls / 10, (i, n) => CS.size.text(i, {ls: Math.round(n * 10)}), {min: -10, max: 80, step: 0.5, middle: 0, places: 1}),
    slide('Between lines', i => i.lh, (i, n) => CS.size.text(i, {lh: two(n)}), {min: 0.7, max: 3, step: 0.05}),
    CS.ui.toggle({label: 'Keep on one line', value: lead().one, key: 'one-line', note: 'A long name gets smaller instead of taking a second line',
      change: on => CS.apply(on ? 'Kept on one line' : 'Several lines allowed', i => CS.size.text(i, {one: on ? 1 : undefined}))})];

  function textBar(items) {
    const heavy = items.some(i => CS.fontOf(i.font).bold);
    return [fontButton(),
      CS.ui.stepper({label: 'Size', value: lead().size, min: 3, max: 400, step: 1, places: 1, key: 'bar-size', change: setSize,
        mixed: items.some(i => i.size !== lead().size)}),
      colour('Colour', i => i.fill, (i, fill) => ({fill}), {paint: true, ring: true}), line(),
      btn('Bold', 'fa-bold', () => CS.text.style('b'), {on: CS.text.id ? CS.text.bold() : items.every(i => i.b), key: 'bar-bold', off: !heavy,
        title: heavy ? CS.keysText('Bold (mod+B)') : 'This font has no bold letters'}),
      btn('Italic', 'fa-italic', () => CS.text.style('i'), {on: items.every(i => i.i), key: 'bar-italic', title: CS.keysText('Italic (mod+I)')}),
      btn('Underline', 'fa-underline', () => CS.text.style('u'), {on: items.every(i => i.u), key: 'bar-underline', title: CS.keysText('Underline (mod+U)')}),
      opens('Capital letters', 'case-as', () => pick('Capital letters', CASES, i => i.case, (i, value) => CS.size.text(i, {case: value}), {look: 'list'})),
      opens('Side of the text', CS.SIDES.find(([key]) => key === lead().al)[2], textAligns),
      opens('Spacing', 'lines', spacing), line(),
      opens('Effects', 'effects', CS.looks.effects, {text: true, wide: true}),
      items.some(i => /\{\{|\[/.test(i.text)) ? opens('Details', 'details', CS.looks.details, {text: true, head: 'How the details look'}) : null];
  }

  // ── Shapes, lines and artwork ─────────────────────────────────────────────

  const DASHES = [['solid', 'Unbroken', 'M1 6h38'], ['long', 'Long dashes', 'M1 6h11m4 0h11m4 0h8'], ['dash', 'Dashes', 'M1 6h6m3 0h6m3 0h6m3 0h6m3 0h1'],
    ['dot', 'Dots', 'M3 6h1.8m4.2 0h1.8m4.2 0h1.8m4.2 0h1.8m4.2 0h1.8m4.2 0h1.8']];
  const stroke = d => CS.svg('svg', {viewBox: '0 0 40 12', class: 'cs-stroke', 'aria-hidden': 'true'}, CS.svg('path', {d}));
  const dashes = CS.dashes = () => DASHES.map(([key, name, d]) => [key, name, stroke(d)]);

  const border = () => [CS.ui.row('Colour', colour('Border colour', i => i.stroke, (i, c) => ({stroke: c, sw: c && !i.sw ? 1.5 : i.sw}), {none: true})),
    slide('Thickness', i => i.sw || 0, (i, sw) => ({sw: two(sw), stroke: i.stroke || '@1'}), {min: 0, max: 20, step: 0.25, places: 2}),
    pick('Kind of line', dashes(), i => i.dash || 'solid', (i, dash) => ({dash: dash === 'solid' ? undefined : dash}))];

  function shapeBar(items) {
    const boxes = items.every(i => i.t === 'shape' && ['rect', 'round'].includes(i.shape));
    return [colour('Colour', i => i.fill, (i, fill) => ({fill}), {paint: true, none: true, text: 'Colour'}),
      opens('Border', 'weight', border, {text: true}),
      boxes ? opens('Round corners', 'radius', () => slide('Round corners', i => i.rad || 0, (i, rad) => ({shape: 'rect', rad: two(rad)}),
        {min: 0, max: 100, step: 1})) : null];
  }

  const ENDS = [['none', 'Plain'], ['arrow', 'Arrow'], ['dot', 'Dot'], ['bar', 'Bar'], ['diamond', 'Diamond']];
  const lineBar = () => [colour('Colour', i => i.stroke, (i, c) => ({stroke: c}), {text: 'Colour'}),
    opens('Thickness', 'weight', () => [slide('Thickness', i => i.sw, (i, sw) => ({sw: two(sw)}), {min: 0.25, max: 20, step: 0.25, places: 2}),
      pick('Kind of line', dashes(), i => i.dash || 'solid', (i, dash) => ({dash: dash === 'solid' ? undefined : dash}))]),
    opens('Ends', 'ends', () => [CS.ui.part('Start', pick('Start', ENDS, i => i.a, (i, a) => ({a}))),
      CS.ui.part('End', pick('End', ENDS, i => i.b, (i, b) => ({b})))])];

  /* One button for each colour of an artwork: null means its own */
  const slots = function (art, read, write, label) {
    const own = CS.library.art[art];
    if (!own) return [];
    return own.c.map((c, n) => CS.ui.swatch(Object.assign({label: own.c.length > 1 ? `${label || 'Colour'} ${n + 1}` : label || 'Colour', key: `slot-${label || ''}${n}`,
      value: () => (lead() ? (read(lead()) || [])[n] || c : c)}, CS.tune('Colour changed', (i, value) => {
      const next = own.c.map((old, m) => (read(i) || [])[m] || null);
      next[n] = value;
      return write(i, next);
    }))));
  };

  function artBar(items) {
    const same = items.every(i => i.art === lead().art), own = CS.library.art[lead().art];
    return [...(same ? slots(lead().art, i => i.c, (i, c) => ({c})) : []),
      opens('Ready colours', 'fa-palette', () => [CS.ui.button({label: "The design's colours", look: 'wide', key: 'art-theme',
        run: () => CS.apply('Colours of the design', i => ({c: CS.make.slots(i.art)}))}),
      CS.ui.button({label: 'As it was drawn', look: 'wide', key: 'art-own', run: () => CS.apply('Its own colours', i => ({c: CS.library.art[i.art].c.map(() => null)}))}),
      ...[['@1', 'Main only'], ['@2', 'Accent only']].map(([c, name]) => CS.ui.button({label: name, look: 'wide', key: `art-${c}`,
        run: () => CS.apply(name, i => ({c: CS.library.art[i.art].c.map(() => c)}))}))], {head: 'Ready colours'}),
      lead().t === 'pattern' ? opens('Pattern size', 'tidy', () => slide('Pattern size', i => i.size, (i, size) => ({size: two(size)}), {min: 6, max: 300, step: 1}), {text: true}) : null,
      own ? null : CS.ui.note('This artwork is missing.')];
  }

  // ── Pictures, the QR code, signatures ─────────────────────────────────────

  const LOGOS = [['logo', 'Logo'], ['logo-light', 'Light logo'], ['crest', 'Shield']];

  function imageBar(items) {
    const one = items.length === 1 ? lead() : null, logo = one && CertDraw.LOGOS && CS.data.logos[one.src];
    const swap = src => {
      const ar = CS.data.logos[src].ar;
      CS.apply('Logo changed', i => ({src, h: two(i.w / ar), y: two(i.y + (i.h - i.w / ar) / 2)}));
    };
    return [logo ? CS.ui.choice({label: 'Version of the logo', value: one.src, options: LOGOS, key: 'bar-logo', change: swap}) : null,
      one && !logo ? btn('Crop', 'fa-crop-simple', () => CS.pictures.crop(one.id), {text: true, act: 'crop', key: 'bar-crop'}) : null,
      logo ? null : opens('Cut to a shape', 'mask', CS.pictures.masks, {wide: true}),
      logo ? null : opens('Filters', 'fa-wand-magic-sparkles', CS.pictures.filters, {text: true, wide: true}),
      logo ? null : opens('Border', 'weight', border),
      one && !logo ? btn('Remove background', 'fa-eraser', () => CS.pictures.clean(one.id), {text: true, act: 'remove-bg', key: 'bar-clean'}) : null,
      one && !logo ? btn('Another picture', 'fa-arrows-rotate', () => CS.pictures.replace(one.id), {key: 'bar-replace'}) : null];
  }

  const qrBar = () => [colour('Colour of the code', i => i.fg, (i, fg) => ({fg}), {text: 'Code'}), colour('Colour behind it', i => i.bg, (i, bg) => ({bg}), {none: true, text: 'Behind it'}),
    opens('Dots', 'fa-qrcode', () => [pick('Dots', [['square', 'Squares'], ['round', 'Soft'], ['dots', 'Round']], i => i.style, (i, style) => ({style})),
      slide('Empty edge', i => i.pad, (i, pad) => ({pad}), {min: 0, max: 8, step: 1}),
      slide('Round corners', i => i.rad, (i, rad) => ({rad: two(rad)}), {min: 0, max: 30, step: 1})], {text: true, head: 'How the code looks'}),
    ...(CS.qrTrouble(lead()) ? [h('span', {class: 'cs-bar__warn', role: 'status', title: CS.qrTrouble(lead())}, icon('fa-triangle-exclamation'), h('span', {text: 'Phones may not read it'})),
      btn('Put it right', 'fa-wrench', () => CS.mendQr(lead().id), {text: true, key: 'bar-mend'})] : [])];

  /* Why a phone may not read the code, or nothing */
  CS.qrTrouble = function (item) {
    if (!item || item.t !== 'qr') return '';
    if (Math.min(item.w, item.h) < CS.geo.qrSide(0, 0)) return 'It is too small. Make it at least 20 mm.';
    if ((item.r || 0) % 90) return 'It is turned. Keep it straight.';
    const ground = item.bg ? CS.real(item.bg) : '#ffffff', ink = CS.real(item.fg);
    if (CS.tint.contrast(ink, ground) < 3) return 'Its colours are too much alike.';
    if (CS.tint.light(ink) > CS.tint.light(ground)) return 'A light code on a dark ground is hard to read. Use a dark code.';
    if (item.o !== undefined && item.o < 1) return 'It is see-through.';
    return item.pad < 2 ? 'It needs an empty edge around it.' : !item.bg ? 'Things behind it show through.' : '';
  };

  const commonBar = items => [line(),
    items.length > 1 ? btn('Group', 'fa-object-group', () => CS.act.group(), {act: 'group', key: 'bar-group', off: items.every(i => i.g && i.g === items[0].g)}) : null,
    items.some(i => i.g) ? btn('Ungroup', 'fa-object-ungroup', () => CS.act.ungroup(), {act: 'ungroup', key: 'bar-ungroup'}) : null,
    items.every(i => i.t === 'qr') ? null : opens('See-through', 'opacity', () => slide('Strength', i => (i.o === undefined ? 1 : i.o) * 100, (i, n) => ({o: n >= 100 ? undefined : two(n / 100)}),
      {min: 5, max: 100, step: 1, unit: '%'})),
    opens('Position', 'position', CS.looks.position, {text: true, wide: true}),
    items.length === 1 ? btn('Copy style', 'fa-paint-roller', () => CS.act['copy-style'](), {act: 'copy-style', key: 'bar-copy-style'}) : null,
    CS.act.hasStyle() ? btn('Paste style', 'fa-fill-drip', () => CS.act['paste-style'](), {act: 'paste-style', key: 'bar-paste-style'}) : null];

  // ── Putting it together ───────────────────────────────────────────────────

  const BARS = {text: textBar, shape: shapeBar, path: shapeBar, line: lineBar, art: artBar, pattern: artBar, image: imageBar, qr: qrBar,
    frame: () => CS.looks.frameBar({opens, slots}), signs: () => CS.looks.signsBar({opens, colour, slide, pick})};

  let shown = '', pressed = false, waiting = false;

  /* What the bar depends on; moving and typing don't change it */
  function state(items) {
    return JSON.stringify([items.map(i => Object.assign({}, i, {x: 0, y: 0, w: 0, h: 0, r: 0, text: i.t === 'text' ? /\{\{|\[/.test(i.text) : 0})),
      CS.state.doc.theme, CS.act.hasStyle(), CS.text.id]);
  }

  function build() {
    waiting = false;
    const bar = $('[data-toolbar]'), items = free(), now = items.length ? state(items) : '';
    if (now === shown) return;
    shown = now;
    bar.hidden = !items.length;
    if (!items.length) { bar.replaceChildren(); CS.pop.settle(); return; }
    const held = bar.contains(document.activeElement) && document.activeElement.dataset.key, from = bar.scrollLeft;
    const kinds = new Set(items.map(i => (i.t === 'path' ? 'shape' : i.t))), own = kinds.size === 1 && BARS[items[0].t];
    bar.replaceChildren(...[...(own ? own(items) : [h('span', {class: 'cs-bar__many', text: `${items.length} items`})]), ...commonBar(items)].filter(Boolean));
    bar.scrollLeft = from;
    bar.classList.toggle('is-long', bar.scrollWidth > bar.clientWidth + 2);
    const again = held && $(`[data-key="${CSS.escape(held)}"]`, bar);
    if (again) again.focus({preventScroll: true});
    CS.pop.settle();
  }

  /* Not while a button is pressed: the click would land on a button that is gone */
  function ask() {
    if (waiting) return;
    waiting = true;
    if (!pressed) requestAnimationFrame(build);
  }

  CS.on('start', () => {
    const bar = $('[data-toolbar]');
    addEventListener('pointerdown', e => { pressed = bar.contains(e.target); }, true);
    ['pointerup', 'pointercancel'].forEach(name => addEventListener(name, () => {
      if (pressed) setTimeout(() => { pressed = false; if (waiting) build(); }, 0);
    }, true));
    bar.addEventListener('keydown', e => {
      const all = $$('button:not(:disabled), input', bar), at = all.indexOf(document.activeElement), to = {ArrowRight: at + 1, ArrowLeft: at - 1}[e.key];
      if (to === undefined || document.activeElement.tagName === 'INPUT') return;
      e.preventDefault();
      e.stopPropagation();
      if (all[to]) { all[to].focus(); all[to].scrollIntoView({block: 'nearest', inline: 'nearest'}); }
    });
    // A wheel moves a bar that is wider than the page sideways
    bar.addEventListener('wheel', e => { if (bar.scrollWidth > bar.clientWidth) { bar.scrollLeft += e.deltaY + e.deltaX; e.preventDefault(); } e.stopPropagation(); }, {passive: false});
    // After a press with the mouse the keys go on moving the item; by keyboard the button keeps the focus
    ['[data-toolbar]', '[data-quick]'].forEach(name => $(name).addEventListener('click', e => {
      if (e.detail && e.target.closest('button') && e.currentTarget.contains(document.activeElement)) $('[data-stage]').focus({preventScroll: true});
    }));
    let type = '';
    CS.on('pick', () => {
      const next = Array.from(new Set(free().map(i => i.t))).join();
      if (next !== type || !next) CS.pop.closeAll();
      type = next;
      ask();
      if (CS.pop.any()) CS.pop.refresh();
    });
    CS.on('doc', change => {
      if (change.live) return;
      ask();
      if (CS.pop.any() && !CS.pop.has(document.activeElement)) CS.pop.refresh();
    });
    ['editing', 'settings'].forEach(name => CS.on(name, ask));
    CS.on('caret', () => { const b = $('[data-key="bar-bold"]', bar); if (b) b.setAttribute('aria-pressed', String(CS.text.bold())); });
  });
}(CertStudio));
