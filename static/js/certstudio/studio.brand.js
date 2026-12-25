/* The certificate studio (UPG-801): the design's six colours and three fonts. A press on a set
 * changes the whole design at once, since its items name the colours and fonts of the design.
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS;
  const S = CS.state, tint = CS.tint;

  // ── Sets of colours ───────────────────────────────────────────────────────

  /* Main, accent, text, soft text, paper, tint: each readable on its paper */
  const PALETTES = [
    ['University', '#00185e', '#b3833c', '#1b2340', '#565f78', '#ffffff', '#e9eef8'],
    ['Royal blue', '#1d3f9c', '#b8791b', '#1a2036', '#58617a', '#ffffff', '#e6ecfb'],
    ['Midnight and gold', '#101935', '#a97e2f', '#1c2233', '#5a6072', '#fbf8f1', '#eee6d3'],
    ['Harbour', '#14506b', '#c8662b', '#16303c', '#51656e', '#ffffff', '#e0eef4'],
    ['Slate', '#2f3e52', '#3f7cac', '#222b38', '#5a6574', '#ffffff', '#e8edf3'],
    ['Ice', '#155e8a', '#2a8fa8', '#17303f', '#4f6573', '#f7fbfd', '#dceef5'],
    ['Peacock', '#0b5c5e', '#b07a1f', '#123133', '#4b6465', '#ffffff', '#dceeed'],
    ['Lagoon', '#0f7173', '#d1495b', '#173234', '#4d6768', '#fbfdfc', '#d9efec'],
    ['Forest', '#1d4d34', '#a87c2c', '#1c2b22', '#546259', '#fdfcf7', '#e4ece0'],
    ['Fern', '#2c6b3f', '#5f8f2b', '#1f2f24', '#54645a', '#ffffff', '#e4f1e2'],
    ['Olive', '#55591f', '#b0702a', '#2b2d17', '#626450', '#fcfaf2', '#ecead4'],
    ['Neem and marigold', '#2a5a2e', '#c97a00', '#212d20', '#566153', '#fffdf6', '#f6ebcd'],
    ['Maroon and gold', '#6b1423', '#a97c2b', '#2e171b', '#6d585b', '#fffdf8', '#f4e8d8'],
    ['Crimson', '#9c1c2e', '#3b4252', '#2a1a1d', '#695a5d', '#ffffff', '#f9e4e6'],
    ['Brick', '#8f3a22', '#2f6f73', '#2f1f1a', '#6c5a53', '#fdf9f5', '#f4e3d9'],
    ['Terracotta', '#a5472a', '#8a6d3b', '#33231c', '#6f5d55', '#fbf5ee', '#f3e0d0'],
    ['Sunrise', '#b5402a', '#c77700', '#33211c', '#705b54', '#fffcf7', '#fde9cf'],
    ['Saffron and green', '#1f6b3a', '#c96a10', '#22301f', '#58644f', '#ffffff', '#fdebd6'],
    ['Rose', '#96355c', '#a8772e', '#321f28', '#6f5a64', '#fffbfb', '#f8e3ea'],
    ['Plum', '#5c2751', '#b1762f', '#2c1c29', '#685a65', '#ffffff', '#f1e5ef'],
    ['Violet', '#4a2f8f', '#c2497f', '#251f38', '#5f5a74', '#ffffff', '#ebe6f8'],
    ['Lavender', '#5b4a9e', '#7a6bb8', '#28243d', '#625e78', '#fcfbff', '#ebe8f8'],
    ['Coffee', '#4d3222', '#a5763a', '#2b1f18', '#695a50', '#fbf6ee', '#eee0cd'],
    ['Old paper', '#5a4420', '#8d2f23', '#33291a', '#6b5f4c', '#f8f0dd', '#ebdcb9'],
    ['Graphite', '#23272e', '#7a828e', '#23272e', '#5d6470', '#ffffff', '#eceef1'],
    ['Black and gold', '#17181b', '#a37a2a', '#1d1e22', '#5c5e66', '#ffffff', '#f3ecdc'],
    ['Night sky', '#f0cf8a', '#8fb4ff', '#f3f5fb', '#b4bdd4', '#101a3a', '#24315c'],
    ['Emerald night', '#ecd08f', '#7fd1a5', '#f1f6f2', '#b0c4b8', '#0e2f24', '#1f4d3c'],
    ['Wine cellar', '#f2cd93', '#f0a0a8', '#fbf2ee', '#d3b6b4', '#3a0f1c', '#5c2130'],
    ['Carbon', '#ffc857', '#5ad1e6', '#f4f6f8', '#b3bac4', '#181b20', '#30363f']
  ];

  /* A set for this design. Some designs draw with their sixth colour as well: then it stays a strong
   * one, between the main colour and the accent, or parts of a drawing would fade into the paper. */
  function suited(colours) {
    const now = S.doc.theme.c;
    return tint.contrast(now[5], now[4]) < 1.6 ? colours : [...colours.slice(0, 5), tint.mix(colours[0], colours[1], 0.5)];
  }

  const themed = (d, part) => Object.assign({}, d, {theme: Object.assign({}, d.theme, part)});
  const withColours = (d, colours) => themed(d, {c: suited(colours)});

  function recolour(colours, name) {
    if (!wears(colours)) S.change('Colours of the design changed', d => withColours(d, colours));
    CS.tell(`${name}: the design has these colours now`);
  }

  /* Darker until it can be read on white */
  function readable(hex, least) {
    let out = hex;
    for (let n = 0; n < 12 && tint.contrast(out, '#ffffff') < least; n++) out = tint.mix(out, '#0c0f18', 0.12);
    return out;
  }

  /* A whole set from the colours of a picture: the strongest leads, the one least like it is the accent */
  function setFrom(found) {
    const strong = found.map(hex => [hex, tint.hsv(hex)]), vivid = ([, [, s, v]]) => s * (0.4 + 0.6 * v);
    const main = strong.find(one => vivid(one) > 0.25) || strong[0];
    const apart = one => { const by = Math.abs(one[1][0] - main[1][0]); return Math.min(by, 360 - by) / 180 + vivid(one); };
    const rest = strong.filter(one => one !== main && vivid(one) > 0.2).sort((a, b) => apart(b) - apart(a));
    const lead = readable(main[0], 5), accent = readable(rest.length ? rest[0][0] : tint.mix(main[0], '#ffffff', 0.35), 3);
    const words = tint.mix(lead, '#14161c', 0.75);
    return [lead, accent, words, readable(tint.mix(words, '#ffffff', 0.38), 5), '#ffffff', tint.mix(lead, '#ffffff', 0.9)];
  }

  let found = [];                                        // the colours of the picture asked for last

  CS.coloursFrom = async function (url, name) {
    let colours = [];
    try { colours = await CS.picturePalette(url); } catch (error) { CS.say("The picture couldn't be read."); return; }
    if (!colours.length) { CS.say('That picture has no colours to use, only white or see-through.'); return; }
    found = colours;
    recolour(setFrom(colours), name || 'The picture');
    CS.panel.open('brand');
    fill();
    CS.say(`The design has the colours of ${name ? name.toLowerCase() : 'the picture'} now.`, ['Undo', () => CS.act.undo()]);
  };

  const withOne = (d, n, hex) => themed(d, {c: d.theme.c.map((old, i) => (i === n ? hex : old))});

  // ── Fonts ─────────────────────────────────────────────────────────────────

  const TRIOS = [
    ['Classic', 'playfair', 'montserrat', 'greatvibes'], ['Roman', 'cinzel', 'tinos', 'greatvibes'],
    ['University', 'tinos', 'noto', 'dancing'], ['Modern', 'montserrat', 'montserrat', 'dancing'],
    ['Friendly', 'poppins', 'poppins', 'dancing'], ['Clear', 'noto', 'noto', 'homemade'],
    ['Poster', 'condensed', 'noto', 'homemade'], ['Headline', 'condensed', 'poppins', 'dancing'],
    ['Carved in stone', 'cinzel', 'montserrat', 'greatvibes'], ['Book', 'playfair', 'tinos', 'greatvibes'],
    ['Lecture', 'playfair', 'noto', 'homemade'], ['Workshop', 'poppins', 'noto', 'homemade'],
    ['Code', 'jetbrains', 'noto', 'homemade'], ['Laboratory', 'montserrat', 'jetbrains', 'homemade'],
    ['Ceremony', 'cinzel', 'poppins', 'dancing'], ['Journal', 'tinos', 'tinos', 'greatvibes'],
    ['Sport', 'condensed', 'montserrat', 'homemade'], ['Story', 'dancing', 'poppins', 'dancing']
  ];
  const ROLES = [['head', 'Headings'], ['body', 'Words'], ['script', 'Handwriting']];

  /* Other fonts are wider or narrower: the boxes of the texts that use them are fitted again */
  function withFonts(d, fonts) {
    const old = d.theme.f, f = Object.assign({}, old, fonts), role = i => i.font.slice(1);
    const touched = d.items.filter(i => i.t === 'text' && i.font[0] === '@' && f[role(i)] !== old[role(i)]);
    const fitted = new Map(touched.map(i => [i.id, Object.assign(CS.size.text(i, {font: f[role(i)]}), {font: i.font})]));
    return themed(CS.doc.edit(d, Array.from(fitted.keys()), i => fitted.get(i.id)), {f});
  }

  function refont(fonts) {
    if (CS.same(Object.assign({}, S.doc.theme.f, fonts), S.doc.theme.f)) return;
    S.change('Fonts of the design changed', d => withFonts(d, fonts));
    CS.page.fonts();
  }

  const trio = ([, head, body, script]) => ({head, body, script});

  // ── The panel ─────────────────────────────────────────────────────────────

  let body = null, seen = null;

  const another = (list, now) => { const rest = list.filter(one => !now(one)); return rest[Math.floor(Math.random() * rest.length)]; };
  const colourSet = one => one.slice(1);
  const wears = colours => CS.same(suited(colours), S.doc.theme.c);

  function mixUp() {
    const colours = another(PALETTES, one => wears(colourSet(one))), fonts = another(TRIOS, one => CS.same(trio(one), S.doc.theme.f));
    S.change('Colours and fonts mixed', d => withFonts(withColours(d, colourSet(colours)), trio(fonts)));
    CS.page.fonts();
    CS.tell(`${colours[0]} colours with ${fonts[0]} fonts`);
  }

  const title = (text, ...more) => h('div', {class: 'cs-head'}, h('h3', {class: 'cs-gallery__title', text}), ...more);

  const themeRow = () => h('div', {class: 'cs-theme', role: 'group', 'aria-label': 'Colours of the design'}, tint.names.map((name, n) =>
    CS.ui.swatch(Object.assign({label: name, text: name, key: `theme-${n + 1}`, value: () => S.doc.theme.c[n]},
      CS.tuneDoc(`${name} colour changed`, (d, value) => withOne(d, n, CS.real(value)))))));

  function foundRow() {
    if (!found.length) return null;
    return h('div', {class: 'cs-found', data: {logoPalette: ''}}, h('h4', {text: 'Found in the picture: press one to make it the main colour'}),
      h('div', {class: 'cs-found__row'}, found.map(hex => h('button', {type: 'button', class: 'cs-dot', style: `--dot:${hex}`, title: hex,
        'aria-label': `Main colour ${hex}`, 'aria-pressed': String(readable(hex, 3) === S.doc.theme.c[0]), data: {key: `found-${hex}`},
        on: {click: () => S.change('Main colour changed', d => withOne(d, 0, readable(hex, 3)))}}))));
  }

  function paletteCard(one) {
    const [name, ...c] = one, order = [c[0], c[1], c[2], c[5], c[4]];
    const strip = order.map((hex, n) => `${hex} ${n * 20}% ${(n + 1) * 20}%`).join(', ');
    return h('button', {type: 'button', class: 'cs-palette', 'aria-pressed': String(wears(c)), data: {act: 'theme-apply', palette: name, key: `palette-${name}`},
      on: {click: e => { e.stopPropagation(); recolour(c, name); }}},
    h('span', {class: 'cs-palette__strip', style: `background:linear-gradient(90deg, ${strip})`}), h('span', {class: 'cs-palette__name', text: name}));
  }

  const faceOf = key => CS.page.engine.fontOf(key, S.doc.theme);

  function trioCard(one) {
    const [name, head, words] = one, fonts = trio(one);
    const card = h('button', {type: 'button', class: 'cs-trio', 'aria-label': `${name}: ${faceOf(head).name} with ${faceOf(words).name}`,
      'aria-pressed': String(CS.same(fonts, S.doc.theme.f)), data: {trio: name, key: `trio-${name}`}, on: {click: () => refont(fonts)}},
    h('span', {class: 'cs-trio__head', style: `font-family:"${faceOf(head).family}"`, text: name}),
    h('span', {class: 'cs-trio__words', style: `font-family:"${faceOf(words).family}"`, text: `${faceOf(head).name}, ${faceOf(words).name}`}));
    card.fonts = [head, words];
    seen.observe(card);
    return card;
  }

  const fontRow = ([key, name]) => CS.ui.row(name, CS.fontButton({title: name, key: `theme-font-${key}`, empty: '',
    value: () => S.doc.theme.f[key], choose: font => refont({[key]: faceOf(font).key})}));

  const LOGOS = [['logo', 'Logo', 'for light paper'], ['logo-light', 'Light logo', 'for dark paper'], ['crest', 'Shield', 'without the name']];

  function logoTile([src, name, note]) {
    const tile = h('button', {type: 'button', class: `cs-logo${src === 'logo-light' ? ' cs-logo--dark' : ''}`, 'aria-label': `Add the ${name.toLowerCase()}, ${note}`,
      title: `${name}, ${note}`, data: {act: 'logo', logo: src, key: `logo-${src}`}},
    h('img', {src: CS.data.logos[src].url, alt: '', draggable: 'false'}), h('span', {text: name}));
    tile.addEventListener('click', e => e.stopPropagation());
    return CS.dragOut(tile, () => {
      const item = CS.make.image(src, CS.data.logos[src].ar, {nm: 'Logo'}), [w] = CS.doc.size(S.doc);
      return Object.assign(item, {x: CS.geo.two((w - item.w) / 2), y: 44});
    }, {stay: true, free: true, label: 'Logo added'});
  }

  function fill() {
    if (!body) return;
    if (seen) seen.disconnect();
    seen = CS.lazily(card => Promise.all(card.fonts.map(key => CS.page.engine.loadFace(faceOf(key), false))).catch(() => {}));
    const logo = CS.data.logos.logo;
    CS.refill(body, [
      title('Colours of this design', CS.ui.button({label: 'Mix them up', icon: 'fa-shuffle', look: 'quiet', act: 'shuffle', key: 'shuffle', title: 'Other colours and fonts at once', run: mixUp})),
      themeRow(),
      CS.ui.button({label: 'Colours from the logo', icon: 'fa-shield-halved', look: 'wide', act: 'theme-from-logo', key: 'theme-from-logo', run: () => CS.coloursFrom(logo.url, 'The logo')}),
      foundRow(),
      title('Ready colours'), h('div', {class: 'cs-palettes', data: {swatches: ''}}, PALETTES.map(paletteCard)),
      title('Fonts of this design'), h('div', {}, ROLES.map(fontRow)),
      title('Fonts that go together'), h('div', {class: 'cs-trios'}, TRIOS.map(trioCard)),
      title("The university's logo"), h('div', {class: 'cs-logos'}, LOGOS.filter(([src]) => CS.data.logos[src]).map(logoTile))
    ].filter(Boolean));
    drawn = S.doc.theme;
    CS.pop.settle();
  }

  let drawn = null;

  CS.panel.add('brand', {
    build(box) { body = box; fill(); },
    shown() { if (drawn !== S.doc.theme) fill(); },
    changed(change) { if (!change.live && drawn !== S.doc.theme) fill(); }
  });
}(CertStudio));
