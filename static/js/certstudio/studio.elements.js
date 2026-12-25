/* The certificate studio (UPG-801, UPG-818): the panel with everything that can be put on the
 * page. Its first page has a tile for every kind of thing: logos, stickers, seals, shapes and
 * so on; a tile leads to all of that kind and "back" leads here again. One's own logos,
 * stickers, signatures and pictures stand among the ready ones, and the search finds both.
 */
(function (CS) {
  'use strict';

  const {h} = CS;
  const ROW = 4, LATELY = 16;

  /* One piece of artwork as a small picture, in the design's colours; an event picture comes a moment later */
  CS.artPicture = function (id, c) {
    const own = CS.library.art[id], [w, high] = own.vb;
    const drawn = () => CS.picture([Object.assign(CS.make.art(id), {w, h: high}, c ? {c} : {})], {w, h: high});
    return own.p ? drawn() : CS.need([id]).then(drawn);
  };

  // ── What there is ─────────────────────────────────────────────────────────

  const LINES = [['Line', 'plain straight', {}], ['Thick line', 'bold heavy', {sw: 4}], ['Dashed line', 'dash', {dash: 'dash'}],
    ['Dotted line', 'dots round', {dash: 'dot', sw: 2.5, cap: 'r'}], ['Arrow', 'point right', {b: 'arrow', sw: 2}],
    ['Double arrow', 'point both', {a: 'arrow', b: 'arrow', sw: 2}], ['Line with dots', 'round ends', {a: 'dot', b: 'dot'}],
    ['Line with diamonds', 'formal ends', {a: 'diamond', b: 'diamond'}]];
  const PLAIN = [['rect', 'Rectangle', 'box square'], ['round', 'Rounded box', 'box pill soft'], ['ellipse', 'Circle', 'round oval ring']];

  const ELSEWHERE = ['Backgrounds', 'Edges'];            // under Background and Borders

  const lineTile = ([n, k, more]) => ({id: `line:${n}`, n, k: `${k} line`, make: () => CS.make.line(more),
    look: () => CS.picture([CS.make.line(Object.assign({w: 72}, more))], {x: -4, y: -13, w: 80, h: 40})});

  function shapeTile(key, n, k) {
    return {id: `shape:${key}`, n, k, make: () => CS.make.shape(key), look: () => {
      const item = CS.make.shape(key), side = Math.max(item.w, item.h) + 8;
      return CS.picture([item], {x: (item.w - side) / 2, y: (item.h - side) / 2, w: side, h: side});
    }};
  }

  const borderTile = ({n, k, look}) => ({id: `border:${n}`, n, k: `${k} border frame`, wide: true, make: () => { CS.setBorder(look); return null; },
    look: () => { const [w, high] = CS.doc.size(CS.state.doc); return CS.picture([CS.make.frame(look)], {w, h: high}); }});

  /* Pressed again and again, a corner goes from one corner of the page to the next */
  function corner(id) {
    const d = CS.state.doc, [w, high] = CS.doc.size(d), item = CS.make.art(id);
    const n = d.items.filter(i => i.t === 'art' && i.art === id).length % 4, right = n === 1 || n === 2, foot = n > 1;
    return Object.assign(item, {x: right ? w - 16 - item.w : 16, y: foot ? high - 16 - item.h : 16}, right ? {fx: 1} : {}, foot ? {fy: 1} : {});
  }

  function artTile(art) {
    if (art.cat === 'Patterns') {
      return {id: `art:${art.id}`, n: art.n, k: `${art.k} pattern`, make: () => CS.make.pattern(art.id, {w: 300, h: 200}),
        look: () => CS.picture([CS.make.pattern(art.id, {w: 120, h: 120, size: 34})], {w: 120, h: 120})};
    }
    const own = art.cat === 'Corners';
    return {id: `art:${art.id}`, n: art.n, k: `${art.k} ${art.cat}`, make: () => (own ? corner(art.id) : CS.make.art(art.id)),
      how: own ? {stay: true, free: true} : null, look: () => CS.artPicture(art.id)};
  }

  // ── One's own things, the university's logo and the ready sets ────────────

  const GROUNDS = {'logo-light': '#14204a', logo: '#ffffff', crest: '#ffffff'};
  const LOGOS = [['logo', "The university's logo"], ['logo-light', "The university's logo in white"], ['crest', "The university's shield"]];

  const logoTile = ([src, n]) => ({id: `logo:${src}`, n, k: 'logo university emblem crest', ground: GROUNDS[src], how: {stay: true, free: true},
    make() { const item = CS.make.image(src, CS.data.logos[src].ar, {nm: 'Logo'}), [w] = CS.doc.size(CS.state.doc); return Object.assign(item, {x: CS.geo.two((w - item.w) / 2), y: 44}); },
    look: () => h('img', {src: CS.data.logos[src].url, alt: '', draggable: 'false'})});

  function ownTile(asset) {
    const [, , one] = CS.pictures.folders.find(([kind]) => kind === asset.use) || CS.pictures.folders[3];
    return {id: `own:${asset.id}`, n: CS.pictures.nameOf(asset), k: `${one} my own yours upload`, ground: 'chequered', make: () => CS.pictures.made(asset), look: () => CS.pictures.face(asset)};
  }

  /* Its letters can be measured once its fonts are here; pressed before that, it comes a moment later */
  function setTile(one) {
    return {id: one.id, n: one.n, k: one.k, look: () => CS.sets.ready(one).then(() => CS.sets.picture(one)), make() {
      if (one.here) return one.items();
      CS.sets.ready(one).then(() => CS.insert(one.items(), {label: `${one.n} added`}));
      return null;
    }};
  }

  const mine = kind => CS.pictures.now().filter(a => a.mine && (!kind || a.use === kind)).map(ownTile);
  const shared = kind => CS.pictures.now().filter(a => !a.mine && a.use === kind).map(ownTile);

  // ── The kinds ─────────────────────────────────────────────────────────────

  let ready = null;

  /* What never changes: the library by its categories, and the sets */
  function library() {
    if (ready) return ready;
    const {artList, shapeList} = CS.library, art = new Map(), sets = kind => CS.sets.of(kind).map(setTile);
    artList.forEach(one => art.set(one.cat, [...(art.get(one.cat) || []), artTile(one)]));
    const shapes = Array.from(new Set(shapeList.map(s => s.cat))).map(cat => [cat, [
      ...(cat === 'Basic' ? PLAIN.map(([key, n, k]) => shapeTile(key, n, k)) : []),
      ...shapeList.filter(s => s.cat === cat).map(s => shapeTile(s.id, s.n, `${s.k} ${cat}`))]]);
    ready = {art, shapes, lines: LINES.map(lineTile), borders: CS.borders().map(borderTile), clubs: sets('club'), words: sets('sticker'), stamps: sets('stamp'),
      logos: LOGOS.filter(([src]) => CS.data.logos[src]).map(logoTile)};
    return ready;
  }

  const drawing = (id, c) => () => CS.artPicture(id, c);
  const NAVY = '#14204a', GOLD = '#f2c14e', LIGHT = '#ffffff';
  const some = (...cats) => lib => cats.map(cat => [cat.replace(/ icons$/, ''), lib.art.get(cat) || []]);

  /* [key, name, colours of its tile, its picture, its parts, and the folder one's own go into] */
  const KINDS = [
    ['Yours', ['#5b6cf0', '#8e7bff'], () => CS.icon('fa-cloud-arrow-up'), () => CS.pictures.folders.map(([kind, name]) => [name, mine(kind), kind]), 'picture'],
    ['Logos', ['#dfe6f5', '#c3d0ec'], () => h('img', {src: (CS.data.logos.crest || CS.data.logos.logo).url, alt: '', draggable: 'false'}),
      lib => [['Your logos', mine('logo'), 'logo'], ["The university's", [...lib.logos, ...shared('logo')]], ['For a club: change the words', lib.clubs]], 'logo'],
    ['Stickers', ['#ffd9e4', '#ffb3c9'], drawing('sticker-rocket'),
      lib => [['Your stickers', mine('sticker'), 'sticker'], ['With your words', lib.words], ['Drawings', [...shared('sticker'), ...(lib.art.get('Stickers') || [])]]], 'sticker'],
    ['Seals and badges', ['#24408e', NAVY], drawing('seal-ribbons', [GOLD, '#c98f1b']),
      lib => [...some('Seals and medals', 'Badges', 'Trophies')(lib), ['Stamps', lib.stamps]]],
    ['Banners', ['#ffe3b8', '#ffc877'], drawing('banner-round', ['#a3162c', '#ffd77a']), some('Banners')],
    ['Flowers and leaves', ['#d6f2df', '#a5dfb9'], drawing('laurel-berries', ['#1f7a45', '#d9534f']), some('Laurels and flowers')],
    ['Corners', ['#efe2c4', '#dcc48c'], drawing('corner-scroll', ['#6b4a12', '#a87a1f']), some('Corners')],
    ['Borders', ['#f6ecd6', '#ead6a4'], () => CS.picture([Object.assign(CS.make.shape('rect'), {x: 3, y: 3, w: 104, h: 72, fill: LIGHT, stroke: NAVY, sw: 5}),
      Object.assign(CS.make.shape('rect'), {x: 10, y: 10, w: 90, h: 58, fill: null, stroke: '#c9a020', sw: 2})], {w: 110, h: 78}), lib => [['', lib.borders]]],
    ['Dividers', ['#e4defa', '#c4b8f2'], drawing('divider-laurel', ['#4a2f9b', '#4a2f9b']), some('Dividers')],
    ['Lines', ['#d7ecff', '#a9d3fb'], () => CS.picture([{y: 6, sw: 4}, {y: 24, sw: 4, dash: 'dash'}, {y: 42, sw: 4, b: 'arrow'}]
      .map(more => CS.make.line(Object.assign({x: 4, w: 82, h: 10, stroke: '#12508f'}, more))), {w: 90, h: 58}), lib => [['', lib.lines]]],
    ['Shapes', ['#ff9f7a', '#f2684a'], () => CS.picture([Object.assign(CS.make.shape('ellipse'), {x: 0, y: 20, w: 48, h: 48, fill: '#ffe0a3'}),
      Object.assign(CS.make.shape('rect'), {x: 40, y: 0, w: 44, h: 44, fill: LIGHT})], {x: -2, y: -2, w: 88, h: 72}), lib => lib.shapes],
    ['Icons', ['#1f9d8f', '#0d7469'], drawing('icon-megaphone', [LIGHT, '#ffd66b']),
      lib => Array.from(lib.art.keys()).filter(cat => / icons$/.test(cat) || cat === 'Signs').map(cat => [cat.replace(/ icons$/, ''), lib.art.get(cat)])],
    ['Event pictures', ['#f9d5c4', '#f0ab8c'], drawing('event-dancer'), lib => [
      ...Array.from(lib.art.keys()).filter(cat => / pictures$/.test(cat)).map(cat => [cat.replace(/ pictures$/, ''), lib.art.get(cat)]), ...some('Event ornaments')(lib)]],
    ['Patterns', ['#cfe0ff', '#9dbcf7'], () => CS.picture([CS.make.pattern('pattern-hexagons', {w: 120, h: 78, size: 24, c: ['#1d3f8f']})], {w: 120, h: 78}), some('Patterns')],
    ['Fine line work', ['#dcefe9', '#acd6c9'], drawing('guilloche-rose', ['#0d6b58', '#0d6b58']), some('Security patterns')]
  ].map(([n, ground, look, parts, folder]) => ({n, ground, look, parts, folder}));

  /* The parts of a kind that have something in them; artwork filed under a name nobody knows here comes at the end */
  function partsOf(kind) { return kind.parts(library()).filter(([, tiles]) => tiles.length); }

  const tilesOf = kind => partsOf(kind).flatMap(([, tiles]) => tiles);

  /* Every tile once: what is one's own stands under "Yours" and in its kind */
  function every() {
    const out = new Map();
    KINDS.forEach(kind => tilesOf(kind).forEach(tile => { if (!out.has(tile.id)) out.set(tile.id, tile); }));
    [...library().art].filter(([cat]) => !ELSEWHERE.includes(cat)).forEach(([, tiles]) => tiles.forEach(tile => { if (!out.has(tile.id)) out.set(tile.id, tile); }));
    return out;
  }

  // ── The panel ─────────────────────────────────────────────────────────────

  const asked = {q: '', kind: '', part: ''};
  let body = null, list = null, seen = null, box = null, stands = '';

  function button(tile) {
    const el = h('button', {type: 'button', class: `cs-tile${tile.wide ? ' cs-tile--page' : ''}${tile.ground === 'chequered' ? ' cs-tile--own' : ''}`, title: tile.n,
      'aria-label': tile.n, data: {element: tile.id}});
    if (tile.ground && tile.ground !== 'chequered') el.style.setProperty('--tile', tile.ground);
    CS.dragOut(el, () => {
      const made = tile.make();
      CS.memory.set('elements', [tile.id, ...CS.memory.get('elements', []).filter(id => id !== tile.id)].slice(0, LATELY));
      return made;
    }, Object.assign({label: `${tile.n} added`}, tile.how));
    el.tile = tile;
    seen.observe(el);
    return el;
  }

  const grid = tiles => h('div', {class: 'cs-grid'}, tiles.map(button));
  const title = (text, more) => h('div', {class: 'cs-head'}, h('h3', {class: 'cs-gallery__title', text}), more || null);

  /* The way to a kind: its picture on its colour, and its name */
  function shelf(kind) {
    const el = h('button', {type: 'button', class: 'cs-shelf', data: {shelf: kind.n, key: `shelf-${kind.n}`}, on: {click: () => go(kind.n, true)}},
      h('span', {class: 'cs-shelf__pic', 'aria-hidden': 'true'}, kind.look()), h('span', {class: 'cs-shelf__name', text: kind.n}));
    el.style.setProperty('--from', kind.ground[0]);
    el.style.setProperty('--to', kind.ground[1]);
    return el;
  }

  function first() {
    const all = every(), out = [], event = CS.data.event;
    const lately = CS.memory.get('elements', []).map(id => all.get(id)).filter(Boolean);
    if (lately.length) out.push(title('Used lately', more(lately, 'lately')), grid(lately.slice(0, asked.part === 'lately' ? LATELY : ROW)));
    const fits = event ? CS.forEvent(Array.from(all.values()).filter(tile => !tile.id.startsWith('own:')), event) : [];
    if (fits.length) out.push(title('For this event', more(fits, 'event')), grid(fits.slice(0, asked.part === 'event' ? 12 : ROW)));
    out.push(title('Browse by kind'), h('div', {class: 'cs-shelves'}, KINDS.map(shelf)));
    return out;
  }

  /* The rest of a row on the first page */
  function more(tiles, key) {
    if (tiles.length <= ROW) return null;
    const open = asked.part === key;
    return CS.ui.button({label: open ? 'Fewer' : 'See all', look: 'quiet', key: `more-${key}`, data: {more: key}, run: () => { asked.part = open ? '' : key; show(); CS.$(`[data-key="more-${key}"]`, list).focus({preventScroll: true}); }});
  }

  function add(kind) {
    const one = CS.pictures.folders.find(([key]) => key === kind.folder)[2];
    return CS.ui.button({label: `Add your own ${one}`, icon: 'fa-upload', look: 'wide', key: 'element-add', data: {act: 'element-add'},
      run: e => { e.stopPropagation(); CS.pictures.choose({insert: true, use: kind.folder}); }});
  }

  function whole(kind) {
    const parts = partsOf(kind), named = parts.filter(([name]) => name), out = [];
    if (!named.some(([name]) => name === asked.part)) asked.part = '';
    const back = CS.ui.button({label: 'All elements', icon: 'fa-arrow-left', look: 'quiet', key: 'element-back', data: {act: 'element-back'}, run: () => go('', true)});
    out.push(h('div', {class: 'cs-head cs-head--back'}, back, h('span', {class: 'cs-gallery__count', text: String(tilesOf(kind).length || '')})),
      h('h3', {class: 'cs-shelf-title', text: kind.n}));
    if (kind.folder) out.push(add(kind));
    if (named.length > 1) out.push(CS.chipRow(kind.n, [['', 'All'], ...named.map(([name]) => [name, name.split(':')[0]])], part => { asked.part = part; show(true); }, asked.part));
    parts.filter(([name]) => !asked.part || name === asked.part).forEach(([name, tiles, folder]) => out.push(name && parts.length > 1 || folder ? title(name, folder
      ? CS.ui.button({label: 'Rename or move', look: 'quiet', key: `sort-${folder}`, data: {sort: folder}, run: () => CS.pictures.open(folder)}) : null) : null, grid(tiles)));
    if (!parts.length) out.push(h('div', {class: 'cs-none'}, CS.icon('fa-cloud-arrow-up'), h('p', {text: 'Your logos, stickers, signatures and pictures stay here for every design you make.'})));
    return out;
  }

  function found(kind) {
    const fits = tile => CS.finds(`${tile.n} ${tile.k}`, asked.q), here = kind ? tilesOf(kind).filter(fits) : [], had = new Set(here.map(tile => tile.id));
    const rest = Array.from(every().values()).filter(tile => !had.has(tile.id) && fits(tile)), total = here.length + rest.length;
    if (!total) {
      return [h('p', {class: 'cs-gallery__count', role: 'status'}), h('div', {class: 'cs-none'}, CS.icon('fa-magnifying-glass'),
        h('p', {text: 'Nothing has that name. Try a simpler word, like star or music.'}))];
    }
    return [h('p', {class: 'cs-gallery__count', role: 'status', text: `${total} found`}), here.length && rest.length ? title(`In ${kind.n}`) : null, here.length ? grid(here) : null,
      here.length && rest.length ? title('Elsewhere') : null, rest.length ? grid(rest) : null];
  }

  /* What a view says and which tiles it has */
  const wordsOf = parts => JSON.stringify(parts.map(el => [el.textContent, CS.$$('[data-element]', el).map(one => [one.dataset.element, one.title])]));

  /* `calm`: tiles that would be the same stay, there may be a finger on one */
  function show(top, calm) {
    const kind = KINDS.find(one => one.n === asked.kind), chips = CS.$('.cs-chips', list), along = chips ? chips.scrollLeft : 0, held = document.activeElement;
    const key = held && list.contains(held) ? held.dataset.key || held.dataset.chip : null;
    const before = seen;
    seen = CS.lazily(el => Promise.resolve(el.tile.look()).then(look => el.replaceChildren(look)).catch(() => {}));
    const parts = (asked.q ? found(kind) : kind ? whole(kind) : first()).filter(Boolean), words = wordsOf(parts);
    if (calm && words === stands) { seen.disconnect(); seen = before; return; }
    if (before) before.disconnect();
    stands = words;
    list.replaceChildren(...parts);
    const row = CS.$('.cs-chips', list);
    if (row) row.scrollLeft = along;
    if (top) body.scrollTop = 0;
    // What had the focus keeps it, though it was made again
    if (key !== null && key !== undefined) { const again = CS.$$('[data-key], [data-chip]', list).find(el => (el.dataset.key || el.dataset.chip) === key); if (again) again.focus({preventScroll: true}); }
  }

  function go(name, focus) {
    const from = asked.kind;
    Object.assign(asked, {kind: name, part: '', q: ''});
    if (box) box.value = '';
    show(true);
    const next = focus && CS.$(name ? '[data-key="element-back"]' : `[data-shelf="${from}"]`, list);
    if (!next) return;
    next.focus({preventScroll: true});
    if (!name) next.scrollIntoView({block: 'nearest'});                       // back where one came from
  }

  let theme = null, page = '';

  CS.panel.add('elements', {
    build(panel) {
      body = panel;
      list = h('div', {class: 'cs-elements'});
      const find = CS.ui.search({label: 'Search elements', key: 'element-search', input: q => { asked.q = q.trim(); show(true); }});
      box = CS.$('input', find);
      panel.append(h('div', {class: 'cs-panel__find'}, find), list);
      CS.pictures.list();                                                       // one's own come a moment later
    },
    shown() { if (theme !== CS.state.doc.theme || page !== CS.state.doc.page) this.changed(); },
    /* The pictures have the design's colours */
    changed() {
      const d = CS.state.doc;
      if (theme === d.theme && page === d.page) return;
      theme = d.theme;
      page = d.page;
      body.style.setProperty('--tile', CS.real('@5'));
      const top = body.scrollTop;
      show();
      body.scrollTop = top;
    }
  });

  CS.on('pictures', () => { if (!list || !theme) return; const top = body.scrollTop; show(false, true); body.scrollTop = top; });
  CS.on('borders', () => go('Borders'));
}(CertStudio));
