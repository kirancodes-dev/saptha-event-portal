/* The certificate studio (UPG-801): choosing a colour or a blend, and choosing a font.
 * The design's own six colours come first: what uses one of them changes with the design.
 */
(function (CS) {
  'use strict';

  const {h, icon, round, clamp} = CS;
  const NAMES = ['Main', 'Accent', 'Text', 'Soft text', 'Paper', 'Tint'];
  const READY = ['#000000', '#33363d', '#5b6275', '#9aa3b5', '#d5dae4', '#f2f4f8', '#ffffff', '#5a1a22', '#b3232c', '#e4572e', '#d9691e', '#f2a541',
    '#c9a020', '#f7d774', '#1f5d3a', '#2a9d5c', '#a7d7a9', '#0f8a8a', '#0c1240', '#1f4fc4', '#4ea5d9', '#46244c', '#6a3fb5', '#d13d84'];

  // ── Counting with colours ─────────────────────────────────────────────────

  const parts = hex => [1, 3, 5].map(n => parseInt(hex.slice(n, n + 2), 16));
  const hexOf = rgb => `#${rgb.map(n => clamp(Math.round(n), 0, 255).toString(16).padStart(2, '0')).join('')}`;

  const tint = CS.tint = {
    names: NAMES,
    parts,
    hexOf,

    /* [hue 0…360, strength 0…1, brightness 0…1] */
    hsv(hex) {
      const [r, g, b] = parts(hex).map(n => n / 255), high = Math.max(r, g, b), span = high - Math.min(r, g, b);
      const turn = !span ? 0 : high === r ? ((g - b) / span + 6) % 6 : high === g ? (b - r) / span + 2 : (r - g) / span + 4;
      return [turn * 60, high ? span / high : 0, high];
    },
    hex([hue, s, v]) {
      const f = n => { const k = (n + hue / 60) % 6; return 255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1))); };
      return hexOf([f(5), f(3), f(1)]);
    },
    mix: (a, b, k) => { const to = parts(b); return hexOf(parts(a).map((n, i) => n + (to[i] - n) * k)); },
    light(hex) {
      const [r, g, b] = parts(hex).map(n => n / 255).map(n => (n <= 0.04045 ? n / 12.92 : Math.pow((n + 0.055) / 1.055, 2.4)));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    },
    contrast(a, b) { const [x, y] = [tint.light(a), tint.light(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); },

    /* What a person types: abc, #abc or #aabbcc */
    typed(text) {
      const m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(text.trim());
      return m ? `#${(m[1].length === 3 ? m[1].replace(/./g, '$&$&') : m[1]).toLowerCase()}` : null;
    }
  };

  const theme = () => CS.state.doc.theme;
  const real = CS.real = value => CS.page.engine.colourOf(value, theme());

  /* A colour or blend as the background of a button */
  CS.paintCss = function (paint) {
    if (!paint) return '';
    if (typeof paint === 'string') return real(paint);
    const stops = paint.s.map(([at, c]) => `${real(c)} ${round(at * 100, 1)}%`).join(', ');
    return paint.g === 'radial' ? `radial-gradient(circle, ${stops})` : `linear-gradient(${90 + paint.a}deg, ${stops})`;
  };

  CS.colourName = value => (!value ? 'none' : value.g ? 'blend' : value[0] === '@' ? NAMES[value[1] - 1] : value);

  /* The colours that are written out in the design, the ones used most first */
  function inDesign() {
    const count = new Map();
    (JSON.stringify([CS.state.doc.bg, CS.state.doc.items]).match(/#[0-9a-f]{6}/g) || []).forEach(c => count.set(c, (count.get(c) || 0) + 1));
    return Array.from(count).sort((a, b) => b[1] - a[1]).slice(0, 16).map(([c]) => c);
  }

  const recent = () => CS.memory.get('colours', []);
  const remember = hex => { if (hex[0] === '#') CS.memory.set('colours', [hex, ...recent().filter(c => c !== hex)].slice(0, 16)); };

  // ── The picker ────────────────────────────────────────────────────────────

  const dot = (value, now, choose, name) => h('button', {type: 'button', class: 'cs-dot', style: `--dot:${real(value)}`, title: name || value,
    'aria-label': name || value, 'aria-pressed': String(value === now), data: {key: `dot-${value}-${name ? 'own' : ''}`}, on: {click: () => choose(value)}});

  function dots(title, list, now, choose, named) {
    if (!list.length) return null;
    return h('section', {class: 'cs-dots', data: named ? {} : {swatches: ''}}, h('h4', {text: title}),
      h('div', {role: 'group', 'aria-label': title}, list.map((c, n) => dot(c, now, choose, named && `${named[n]}: ${real(c)}`))));
  }

  /* The square of strength and brightness, the hue under it, and the colour's number */
  function spectrum(value, input, done) {
    let [hue, s, v] = tint.hsv(real(value));
    const knob = h('span', {class: 'cs-sv__knob', 'aria-hidden': 'true'});
    const square = h('div', {class: 'cs-sv', role: 'slider', tabindex: '0', 'aria-label': 'Strength and brightness', data: {key: 'sv'}}, knob);
    const range = h('input', {type: 'range', class: 'cs-hue-range', min: '0', max: '360', step: '1', value: String(Math.round(hue)), 'aria-label': 'Hue', data: {key: 'hue'}});
    const box = h('input', {type: 'text', class: 'cs-hex', maxlength: '7', spellcheck: 'false', autocomplete: 'off', 'aria-label': 'Colour number', value: real(value), data: {key: 'hex'}});
    const show = () => {
      square.style.setProperty('--hue', tint.hex([hue, 1, 1]));
      knob.style.left = `${s * 100}%`;
      knob.style.top = `${(1 - v) * 100}%`;
      knob.style.background = tint.hex([hue, s, v]);
      square.setAttribute('aria-valuenow', String(Math.round(s * 100)));
      square.setAttribute('aria-valuetext', `strength ${Math.round(s * 100)}, brightness ${Math.round(v * 100)}`);
    };
    const go = () => { const hex = tint.hex([hue, s, v]); box.value = hex; show(); input(hex); };
    const at = e => {
      const area = square.getBoundingClientRect();
      s = clamp((e.clientX - area.left) / area.width, 0, 1);
      v = 1 - clamp((e.clientY - area.top) / area.height, 0, 1);
      go();
    };
    square.addEventListener('pointerdown', e => { square.setPointerCapture(e.pointerId); at(e); });
    square.addEventListener('pointermove', e => { if (square.hasPointerCapture(e.pointerId)) at(e); });
    square.addEventListener('pointerup', done);
    square.addEventListener('keydown', e => {
      const by = e.shiftKey ? 0.1 : 0.02, to = {ArrowLeft: [-by, 0], ArrowRight: [by, 0], ArrowUp: [0, by], ArrowDown: [0, -by]}[e.key];
      if (!to) return;
      e.preventDefault();
      s = clamp(s + to[0], 0, 1);
      v = clamp(v + to[1], 0, 1);
      go();
      done();
    });
    range.addEventListener('input', () => {
      hue = Number(range.value);
      if (s < 0.04) s = 0.7;                             // a grey has no hue to turn
      if (v < 0.08) v = 0.7;
      go();
    });
    range.addEventListener('change', done);
    box.addEventListener('focus', () => box.select());
    box.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); box.blur(); } });
    box.addEventListener('change', () => {
      const hex = tint.typed(box.value);
      if (!hex) { box.value = tint.hex([hue, s, v]); return; }
      [hue, s, v] = tint.hsv(hex);
      range.value = String(Math.round(hue));
      go();
      done();
    });
    show();
    return h('div', {class: 'cs-spectrum'}, square, h('div', {class: 'cs-spectrum__row'}, range, box,
      CS.ui.button({label: 'Take a colour from the page', icon: 'fa-eye-dropper', text: false, act: 'eyedropper', key: 'eyedropper', run: async () => {
        const hex = await CS.dropper();
        if (hex) { [hue, s, v] = tint.hsv(hex); range.value = String(Math.round(hue)); go(); done(); }
      }})));
  }

  // ── Blends ────────────────────────────────────────────────────────────────

  const BLENDS = [['Main to accent', [[0, '@1'], [1, '@2']]], ['Accent to main', [[0, '@2'], [1, '@1']]], ['Paper to tint', [[0, '@5'], [1, '@6']]],
    ['Gold', [[0, '#8a6420'], [0.3, '#f3dc97'], [0.55, '#b98a2e'], [0.8, '#f7e7b0'], [1, '#94701f']]],
    ['Silver', [[0, '#7d8794'], [0.35, '#eef1f5'], [0.6, '#a2acb8'], [1, '#f4f6f9']]],
    ['Bronze', [[0, '#6e3f1d'], [0.4, '#e2ab7c'], [0.65, '#95592c'], [1, '#e9bf98']]],
    ['Night', [[0, '#0b1030'], [1, '#3a2f7d']]], ['Sea', [[0, '#0f4c81'], [1, '#37b6a4']]], ['Dawn', [[0, '#f7b267'], [1, '#d94f70']]],
    ['Leaf', [[0, '#1f5d3a'], [1, '#a7cf6f']]], ['Plum', [[0, '#46244c'], [1, '#c0527f']]], ['Mist', [[0, '#ffffff'], [1, '#dfe6f2']]]];

  /* The bar with the blend's colours: drag them, press between them to add one, Delete takes one away */
  function stopsBar(blend, now, choose, input, done) {
    const bar = h('div', {class: 'cs-stops', role: 'group', 'aria-label': 'Colours of the blend'});
    const flat = () => { bar.style.background = CS.paintCss({g: 'linear', a: 0, s: blend.s}); };
    const put = (n, at) => {
      blend = Object.assign({}, blend, {s: blend.s.map((stop, i) => (i === n ? [round(at, 3), stop[1]] : stop))});
      flat();
      input(blend);
    };
    const drop = n => { if (blend.s.length > 2) { input(Object.assign({}, blend, {s: blend.s.filter((stop, i) => i !== n)})); choose(0); done(); } };
    blend.s.forEach(([at, c], n) => {
      const grip = h('button', {type: 'button', class: 'cs-stop', role: 'slider', style: `left:${at * 100}%;--dot:${real(c)}`, 'aria-label': `Colour ${n + 1} of the blend`,
        'aria-valuenow': String(Math.round(at * 100)), 'aria-pressed': null, data: {key: `stop-${n}`, on: String(n === now)}});
      const low = n ? blend.s[n - 1][0] : 0, high = n < blend.s.length - 1 ? blend.s[n + 1][0] : 1;
      const move = to => { const next = clamp(to, low, high); grip.style.left = `${next * 100}%`; put(n, next); };
      grip.addEventListener('pointerdown', e => { e.stopPropagation(); grip.setPointerCapture(e.pointerId); });
      grip.addEventListener('pointermove', e => {
        if (!grip.hasPointerCapture(e.pointerId)) return;
        const area = bar.getBoundingClientRect();
        move((e.clientX - area.left) / area.width);
      });
      grip.addEventListener('click', () => { done(); choose(n); });
      grip.addEventListener('dblclick', () => drop(n));
      grip.addEventListener('keydown', e => {
        const by = {ArrowLeft: -0.02, ArrowRight: 0.02}[e.key];
        if (by) { e.preventDefault(); move(blend.s[n][0] + by); done(); } else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); e.stopPropagation(); drop(n); }
      });
      bar.append(grip);
    });
    bar.addEventListener('click', e => {
      if (e.target !== bar || blend.s.length >= 8) return;
      const area = bar.getBoundingClientRect(), at = round((e.clientX - area.left) / area.width, 3), n = blend.s.findIndex(([place]) => place > at);
      const after = n < 0 ? blend.s.length : n, a = blend.s[Math.max(0, after - 1)], b = blend.s[Math.min(blend.s.length - 1, after)];
      const c = tint.mix(real(a[1]), real(b[1]), b[0] > a[0] ? clamp((at - a[0]) / (b[0] - a[0]), 0, 1) : 0);
      input(Object.assign({}, blend, {s: [...blend.s.slice(0, after), [at, c], ...blend.s.slice(after)]}));
      done();
      choose(after);
    });
    flat();
    return bar;
  }

  /* Opens the picker at a button. value() is read again after undo; input(value) as it changes, done() when it is settled.
   * paint: blends too; none: "no colour" too */
  CS.pickColour = function (anchor, {title, value, input, done, paint, none, more}) {
    let stop = 0;
    const settle = () => { done(); const now = value(), c = now && now.g ? (now.s[stop] || now.s[0])[1] : now; if (c) remember(c); };
    const again = () => { settle(); CS.pop.refresh(); };

    function build() {
      const now = value(), mode = !now ? 'none' : now.g ? 'blend' : 'plain';
      if (mode === 'blend') stop = Math.min(stop, now.s.length - 1);
      const colour = mode === 'blend' ? now.s[stop][1] : now || '@1', out = [];
      const put = c => input(mode === 'blend' ? Object.assign({}, value(), {s: value().s.map((one, n) => (n === stop ? [one[0], c] : one))}) : c);
      const choose = c => { put(c); again(); };
      if (paint || none) {
        const kinds = [['plain', 'One colour']].concat(paint ? [['blend', 'Blend']] : [], none ? [['none', 'None']] : []);
        out.push(h('div', {data: {fillMode: mode}}, CS.ui.choice({label: 'Kind of colour', options: kinds, value: mode, key: 'fill-mode', change: kind => {
          if (kind === mode) return;
          const base = mode === 'none' ? '@1' : colour;
          input(kind === 'none' ? null : kind === 'plain' ? base
            : {g: 'linear', a: 90, s: [[0, base], [1, tint.mix(real(base), tint.light(real(base)) > 0.45 ? '#1b2340' : '#ffffff', 0.55)]]});
          again();
        }})));
      }
      if (mode === 'none') return [...out, CS.ui.note('Nothing is painted here; what lies under it shows.'), ...(more ? [more()].flat() : [])];
      if (mode === 'blend') {
        out.push(h('div', {class: 'cs-blend', data: {pageGrad: ''}}, stopsBar(now, stop, n => { stop = n; CS.pop.refresh(); }, input, settle),
          CS.ui.row('', CS.ui.choice({label: 'Shape of the blend', options: [['linear', 'Straight'], ['radial', 'Round']], value: now.g, key: 'blend-shape',
            change: g => { input(Object.assign({}, value(), {g})); again(); }}), CS.ui.button({label: 'Turn the colours round', icon: 'fa-right-left', text: false, key: 'blend-turn', run: () => {
            input(Object.assign({}, value(), {s: value().s.map(([at, c]) => [round(1 - at, 3), c]).reverse()}));
            again();
          }})),
          now.g === 'linear' ? CS.ui.slider({label: 'Direction', value: ((now.a % 360) + 360) % 360, min: 0, max: 360, step: 5, unit: '°', places: 0, key: 'blend-angle',
            input: a => input(Object.assign({}, value(), {a})), done: settle}) : null,
          h('div', {class: 'cs-blends', role: 'group', 'aria-label': 'Ready blends'}, BLENDS.map(([name, s]) => h('button', {type: 'button', title: name, 'aria-label': name,
            style: `background:${CS.paintCss({g: 'linear', a: 0, s})}`, data: {key: `blend-${name}`}, on: {click: () => { input(Object.assign({}, value(), {s: CS.copy(s)})); stop = 0; again(); }}}))),
          h('h4', {text: `Colour ${stop + 1} of the blend`})));
      }
      out.push(dots("The design's colours", NAMES.map((name, n) => `@${n + 1}`), colour, choose, NAMES),
        spectrum(colour, put, settle), dots('In this design', inDesign(), colour, choose), dots('Used lately', recent(), colour, choose), dots('More', READY, colour, choose));
      if (more) out.push(...[more()].flat());
      return out;
    }
    return CS.pop.open(anchor, {title, look: 'cs-pop--colour', build});
  };

  /* A button that shows a colour and opens the picker */
  CS.ui.swatch = function (given) {
    const dot = h('span', {class: `cs-swatch__dot${given.ring ? ' cs-swatch__dot--ring' : ''}`});
    const button = h('button', {type: 'button', class: `cs-swatch${given.text ? ' cs-swatch--text' : ''}`, title: given.label, 'aria-expanded': 'false',
      data: {key: given.key || given.label}, on: {click: e => CS.pickColour(e.currentTarget, Object.assign({title: given.label}, given, {input: value => { given.input(value); show(); }}))}},
    dot, given.text ? h('span', {text: given.text}) : null);
    const show = () => {
      const now = given.value();
      dot.style.background = now ? CS.paintCss(now) : '';
      dot.classList.toggle('cs-swatch__dot--none', !now);
      button.setAttribute('aria-label', `${given.label}: ${CS.colourName(now)}`);
    };
    show();
    return button;
  };

  // ── Taking a colour from the page ─────────────────────────────────────────

  /* The browser's own dropper; without one, the colour is read from a picture of the page */
  CS.dropper = async function () {
    if (window.EyeDropper) {
      try { return (await new window.EyeDropper().open()).sRGBHex.toLowerCase(); } catch (error) { return null; }
    }
    CS.say('Press a colour on the page.', ['Never mind', () => { if (CS.mode) CS.mode.leave(); }]);
    const canvas = await CS.canvasOf(CS.state.doc, CS.page.context, 1), ink = canvas.getContext('2d', {willReadFrequently: true});
    return new Promise(resolve => {
      const end = hex => { CS.mode = null; CS.hush(); resolve(hex); };
      CS.mode = {cursor: () => 'crosshair', leave: () => end(null), down(e) {
        const [x, y] = CS.page.toPage(e.clientX, e.clientY), inside = x >= 0 && y >= 0 && x < canvas.width && y < canvas.height;
        end(inside ? hexOf(Array.from(ink.getImageData(Math.floor(x), Math.floor(y), 1, 1).data).slice(0, 3)) : null);
        return {move() {}, done() {}, stop() {}};
      }};
    });
  };

  // ── Fonts ─────────────────────────────────────────────────────────────────

  const ROLES = [['@head', 'Headings'], ['@body', 'Body text'], ['@script', 'Handwriting']];
  const fonts = CS.fonts = () => Object.values(CS.page.engine.table);
  CS.fontOf = key => CS.page.engine.fontOf(key, theme());

  const KINDS = ["University's own", 'Elegant', 'Simple', 'Bold', 'Script', 'Historic', 'Technical', 'Indian'];
  const kindOf = font => (font.own ? "University's own" : font.cat);

  /* The fonts to choose from, each in its own letters. roles: the design's three fonts come first. */
  CS.fontList = function ({value, choose, roles}) {
    const asked = {q: '', cat: ''}, list = h('div', {class: 'cs-fonts', role: 'listbox', 'aria-label': 'Fonts'});
    /* A ready font's name is a row of one picture (certstudio/build.py), so the list loads no font; an own font is loaded when its row is seen */
    const load = CS.lazily(row => {
      const font = CS.fontOf(row.dataset.font);
      CS.page.engine.loadFace(font, false).then(() => { row.lastChild.style.fontFamily = `"${font.family}"`; row.classList.add('is-ready'); }).catch(() => {});
    });
    const row = (key, name, note) => {
      const button = h('button', {type: 'button', role: 'option', 'aria-selected': String(key === value()), data: {font: key, key: `font-${key}`}, on: {click: () => {
        choose(key);
        CS.$$('button', list).forEach(b => b.setAttribute('aria-selected', String(b === button)));
      }}}, note ? h('small', {text: note}) : null);
      const shown = CS.fontOf(key);
      if (shown.row === undefined) button.append(h('span', {text: name}));
      else {
        const picture = h('i', {class: 'cs-fonts__name', 'aria-hidden': 'true'});
        picture.style.setProperty('--names', `url("${CS.data.files.names}")`);
        picture.style.setProperty('--row', shown.row);
        button.append(h('span', {class: 'visually-hidden', text: name}), picture);
      }
      return button;
    };
    const show = () => {
      const found = fonts().filter(font => (!asked.cat || kindOf(font) === asked.cat)
        && CS.finds(`${font.name} ${font.cat || ''} ${font.k || ''} ${font.own ? 'own ours university' : ''}`, asked.q));
      const groups = KINDS.map(cat => [cat, found.filter(font => kindOf(font) === cat).sort((a, b) => a.name.localeCompare(b.name))]);
      list.replaceChildren(...(roles && !asked.q && !asked.cat ? [h('h4', {text: "The design's fonts"}), ...ROLES.map(([key, name]) => row(key, CS.fontOf(key).name, name))] : []),
        ...groups.filter(([, some]) => some.length).flatMap(([cat, some]) => [h('h4', {text: cat}), ...some.map(font => row(font.key, font.name))]),
        ...(found.length ? [] : [CS.ui.note('No font has that name.')]));
      CS.$$('[data-font]', list).filter(one => !CS.$('.cs-fonts__name', one)).forEach(one => load.observe(one));
    };
    list.addEventListener('keydown', e => {
      const all = CS.$$('button', list), at = all.indexOf(document.activeElement), to = {ArrowDown: at + 1, ArrowUp: at - 1}[e.key];
      if (to === undefined || !all[to]) return;
      e.preventDefault();
      all[to].focus();
    });
    show();
    const chips = CS.chipRow('Kind of font', [['', 'All'], ...KINDS.filter(cat => fonts().some(font => kindOf(font) === cat)).map(cat => [cat, cat])],
      cat => { asked.cat = cat; show(); list.scrollTop = 0; });
    return [CS.ui.search({label: 'Search fonts', key: 'font-search', input: q => { asked.q = q; show(); }}), chips, list,
      CS.data.urls.fonts ? CS.ui.button({label: 'Add a font', icon: 'fa-plus', look: 'quiet', key: 'font-add', title: 'A TTF file', run: async () => {
        const font = await addFont();
        if (font) { show(); choose(font.key); }
      }}) : null];
  };

  const addFont = CS.addFont = function () {
    const input = CS.$('[data-font-file]');
    return new Promise(resolve => {
      input.value = '';
      input.onchange = async () => {
        const file = input.files[0];
        if (!file) { resolve(null); return; }
        const body = new FormData();
        body.append('file', file);
        CS.say('Adding the font.');
        const {ok, data} = await CS.post(CS.data.urls.fonts, body);
        if (!ok) { CS.say(data.error || "The font couldn't be added."); resolve(null); return; }
        CS.page.engine.addFonts([data.font]);
        CS.say(`${data.font.name} is added. Everybody who makes designs can use it.`);
        resolve(data.font);
      };
      input.click();
    });
  };
}(CertStudio));
