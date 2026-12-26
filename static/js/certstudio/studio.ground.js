/* The certificate studio (UPG-801): what lies behind everything. The page's colour or blend,
 * a drawn background, a pattern and a picture; each can be there once, fainter or stronger.
 */
(function (CS) {
  'use strict';

  const {h} = CS;
  const S = CS.state, tint = CS.tint, two = CS.geo.two;

  // ── What is there ─────────────────────────────────────────────────────────
  const upright = () => S.doc.page === 'portrait';

  const drawing = () => S.doc.items.find(i => i.t === 'art' && i.art.startsWith('bg-'));
  const pattern = () => S.doc.items.slice(0, CS.groundOf(S.doc)).find(i => i.t === 'pattern');
  const picture = () => CS.groundPicture();

  /* Drawings that stand on the foot of the page keep standing there; the others turn with the page */
  const STANDS = ['bg-waves', 'bg-rays-foot', 'bg-skyline', 'bg-hills'];

  function spread(id) {
    const [w, high] = CS.doc.size(S.doc), [vw, vh] = CS.library.art[id].vb;
    if (!upright()) return {x: 0, y: 0, w, h: high, r: undefined};
    if (STANDS.includes(id)) { const wide = two(high * vw / vh); return {x: two((w - wide) / 2), y: 0, w: wide, h: high, r: undefined}; }
    return {x: two((w - high) / 2), y: two((high - w) / 2), w: high, h: w, r: 90};
  }

  /* One of a kind: another choice takes the place of the one there, with its strength */
  function lay(now, item, name) {
    if (now) {
      S.change(`${name} changed`, d => CS.doc.edit(d, [now.id], () => Object.assign({}, item, {id: now.id, o: now.o, lock: now.lock})));
    } else {
      const under = item.t === 'pattern' ? undefined : ['shape', 'path', 'image'];
      S.change(`${name} added`, d => CS.doc.add(d, [item], CS.groundOf(d, under)));
    }
    CS.tell(`${item.nm} is behind everything`);
  }

  const takeOff = (item, name) => { S.change(`${name} removed`, d => CS.doc.drop(d, [item.id])); };

  const draw = art => lay(drawing(), Object.assign(CS.make.art(art.id), spread(art.id), {lock: 1, nm: art.n}), 'Drawn background');
  const weave = art => lay(pattern(), Object.assign(CS.make.pattern(art.id), {lock: 1, o: 0.2, size: 40, nm: art.n}), 'Pattern');

  // ── The page's own colour ─────────────────────────────────────────────────

  const PAPERS = [['Paper', '@5'], ['Tint', '@6'], ['White', '#ffffff'], ['Cream', '#fbf5e6'], ['Parchment', '#f3e7cb'], ['Mist', '#eef2f7'],
    ['Paper to tint', {g: 'linear', a: 90, s: [[0, '@5'], [1, '@6']]}], ['Tint to paper', {g: 'linear', a: 90, s: [[0, '@6'], [1, '@5']]}],
    ['Light in the middle', {g: 'radial', a: 0, s: [[0, '@5'], [1, '@6']]}], ['Main', '@1']];

  const EDGE = 0.72;                                     // where the darker edge begins

  /* A page whose edges are a little darker, like an old print */
  const shaded = bg => Boolean(bg && bg.g === 'radial' && bg.s.length === 3 && bg.s[1][0] === EDGE);

  function shade(on) {
    S.change(on ? 'Darker edges added' : 'Darker edges removed', d => {
      const middle = d.bg && d.bg.g ? d.bg.s[0][1] : d.bg || '@5';
      if (!on) return Object.assign({}, d, {bg: middle});
      const edge = tint.light(CS.real(middle)) > 0.2 ? tint.mix(CS.real(middle), '#4a3820', 0.22) : tint.mix(CS.real(middle), '#000000', 0.45);
      return Object.assign({}, d, {bg: {g: 'radial', a: 0, s: [[0, middle], [EDGE, middle], [1, edge]]}});
    });
  }

  const paint = (d, bg) => Object.assign({}, d, {bg});

  const pageColour = () => [
    CS.ui.swatch(Object.assign({label: 'Page colour', text: 'Colour or blend', key: 'page-colour', paint: true, value: () => S.doc.bg},
      CS.tuneDoc('Page colour changed', paint))),
    h('div', {class: 'cs-blends', role: 'group', 'aria-label': 'Ready page colours'}, PAPERS.map(([name, bg]) => h('button', {type: 'button', title: name,
      'aria-label': name, 'aria-pressed': String(CS.same(bg, S.doc.bg)), style: `background:${CS.paintCss(bg)}`, data: {key: `paper-${name}`},
      on: {click: () => S.change('Page colour changed', d => paint(d, bg), 'paper')}}))),
    CS.ui.toggle({label: 'Darker edges', value: shaded(S.doc.bg), key: 'vignette', act: 'vignette', change: shade})];

  // ── The panel ─────────────────────────────────────────────────────────────

  let body = null, seen = null, drawn = '';

  /* What the panel shows: made anew only when some of this is different */
  const state = () => JSON.stringify([S.doc.page, S.doc.theme.c, S.doc.bg, [drawing(), pattern(), picture()].map(i => i && [i.id, i.o, i.size, i.art, i.c, i.src])]);

  const tuneItem = (item, label, recipe) => CS.tuneDoc(label, (d, value) => CS.doc.edit(d, [item.id], i => recipe(i, value)));

  const strength = (item, name) => CS.ui.slider(Object.assign({label: 'Strength', value: Math.round((item.o || 1) * 100), min: 5, max: 100, step: 1,
    unit: '%', places: 0, key: `strength-${name}`}, tuneItem(item, 'Strength changed', (i, value) => ({o: value >= 100 ? undefined : CS.round(value / 100, 2)}))));

  /* The colours of the drawing or the pattern that is there */
  const colours = (item, name) => h('div', {class: 'cs-theme'}, CS.library.art[item.art].c.map((own, n) => CS.ui.swatch(Object.assign({
    label: `Colour ${n + 1}`, text: `Colour ${n + 1}`, key: `ground-${name}-${n}`, value: () => { const i = CS.doc.item(S.doc, item.id); return (i && i.c[n]) || own; }},
  tuneItem(item, 'Colour changed', (i, value) => ({c: CS.library.art[i.art].c.map((c, m) => (m === n ? value : i.c[m] || null))}))))));

  const off = (item, name, key) => CS.ui.button({label: 'Take it off', icon: 'fa-xmark', look: 'quiet', key: `off-${key}`, run: () => takeOff(item, name)});

  function tile(art, now, choose, look, page) {
    const el = h('button', {type: 'button', class: `cs-tile${page ? ' cs-tile--page' : ''}`, title: art.n, 'aria-label': art.n,
      'aria-pressed': String(Boolean(now && now.art === art.id)), data: {ground: art.id, key: `ground-${art.id}`}, on: {click: () => choose(art)}});
    el.look = look;
    seen.observe(el);
    return el;
  }

  const drawingTile = now => art => tile(art, now, draw, () => {
    const [w, high] = CS.doc.size(S.doc);
    return CS.picture([Object.assign(CS.make.art(art.id), spread(art.id))], {w, h: high});
  }, true);
  const patternTile = now => art => tile(art, now, weave, () => CS.picture([CS.make.pattern(art.id, {w: 120, h: 120, size: 30})], {w: 120, h: 120}));

  const title = (text, more) => h('div', {class: 'cs-head'}, h('h3', {class: 'cs-gallery__title', text}), more);

  function pictures(now) {
    const list = CS.pictures.now();
    return [title('A picture', now ? off(now, 'Background picture', 'picture') : null),
      now ? strength(now, 'picture') : CS.ui.note('It fills the page and is faded, so that the words stay easy to read.'),
      CS.ui.button({label: now ? 'Another picture' : 'Choose a picture', icon: 'fa-image', look: 'wide', key: 'ground-upload', run: () =>
        CS.pictures.choose({then: asset => CS.asGround(asset)})}),
      list.length ? h('div', {class: 'cs-photos cs-photos--small'}, list.slice(0, 8).map(asset => h('button', {type: 'button', class: 'cs-photo__button',
        'aria-label': `${asset.name || 'Picture'} as the background`, title: asset.name, 'aria-pressed': String(Boolean(now && now.src === `asset:${asset.id}`)),
        data: {key: `ground-asset-${asset.id}`}, on: {click: () => CS.asGround(asset)}}, h('img', {src: asset.url, alt: '', loading: 'lazy', draggable: 'false'})))) : null];
  }

  function fill() {
    const art = CS.library.artList, a = drawing(), p = pattern(), of = cat => art.filter(one => one.cat === cat);
    drawn = state();
    if (seen) seen.disconnect();
    seen = CS.lazily(el => el.append(el.look()));
    body.style.setProperty('--tile', CS.real('@5'));
    CS.refill(body, [title('The page'), ...pageColour(), ...pictures(picture()),
      title('Drawn backgrounds', a ? off(a, 'Drawn background', 'drawing') : null), a ? [strength(a, 'drawing'), colours(a, 'drawing')] : null,
      h('div', {class: 'cs-grid cs-grid--pages'}, of('Backgrounds').map(drawingTile(a))),
      title('Patterns', p ? off(p, 'Pattern', 'pattern') : null), p ? [strength(p, 'pattern'), colours(p, 'pattern'),
        CS.ui.slider(Object.assign({label: 'Size', value: p.size, min: 8, max: 200, step: 1, places: 0, unit: 'pt', key: 'ground-size'},
          tuneItem(p, 'Pattern size changed', (i, size) => ({size}))))] : null,
      h('div', {class: 'cs-grid'}, of('Patterns').map(patternTile(p)))]);
    CS.pop.settle();
  }

  const again = () => { if (drawn !== state()) fill(); };

  CS.panel.add('background', {build(box) { body = box; fill(); CS.pictures.list().then(fill); }, shown: again, changed: again});
}(CertStudio));
