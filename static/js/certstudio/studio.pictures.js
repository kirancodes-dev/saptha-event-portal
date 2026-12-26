/* The certificate studio (UPG-801): pictures. Bringing them in, the panel that keeps them,
 * the shapes they can be cut to and their filters. Cropping is in studio.crop.js, taking
 * the background away in studio.cleaning.js. A picture stays in the folder it was put in
 * (UPG-818): logos, stickers, signatures or pictures; the panel Elements shows them too.
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS, two = CS.geo.two;
  const S = CS.state;
  const KINDS = ['image/png', 'image/jpeg', 'image/webp', 'image/svg+xml'];
  const MOST = 10 * 1024 * 1024, LONG = 3508, DRAWN = 2000;
  const FOLDERS = [['logo', 'Logos', 'logo', 'fa-shield-halved'], ['sticker', 'Stickers', 'sticker', 'fa-star'],
    ['signature', 'Signatures', 'signature', 'fa-signature'], ['picture', 'Pictures', 'picture', 'fa-image']];

  let list = null, body = null, instead = null, busy = 0, folder = '';

  const lead = () => S.free()[0];
  const srcOf = asset => `asset:${asset.id}`;

  // ── Reading a picture in the browser ──────────────────────────────────────

  CS.loadImage = url => new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('picture'));
    image.src = url;
  });

  CS.dataUrl = blob => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

  CS.canvasFrom = function (image, w, high) {
    const canvas = h('canvas', {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(high))});
    canvas.getContext('2d', {willReadFrequently: true}).drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas;
  };

  CS.blobOf = (canvas, type) => new Promise(resolve => { canvas.toBlob(resolve, type, 0.92); });

  /* What is sent: a drawing (SVG) becomes a picture, and a very large picture gets smaller first */
  async function ready(file) {
    const drawing = file.type === 'image/svg+xml';
    if (!drawing && file.size <= MOST) return file;
    const image = await CS.loadImage(await CS.dataUrl(file));
    const w = image.naturalWidth || 1000, high = image.naturalHeight || 1000;
    const k = drawing ? DRAWN / Math.max(w, high) : Math.min(1, LONG / Math.max(w, high));
    const type = drawing || file.type === 'image/png' ? 'image/png' : 'image/jpeg';
    const blob = await CS.blobOf(CS.canvasFrom(image, w * k, high * k), type);
    return new File([blob], file.name.replace(/\.\w+$/, type === 'image/png' ? '.png' : '.jpg'), {type});
  }

  async function send(file, kind) {
    if (!KINDS.includes(file.type)) return {ok: false, data: {error: `${file.name} isn't a picture. Use a PNG, JPG, WebP or SVG file.`}};
    let part;
    try { part = await ready(file); } catch (error) {
      return {ok: false, data: {error: `${file.name} couldn't be opened as a picture.`}};
    }
    const form = new FormData();
    form.append('file', part, part.name || 'picture.png');
    if (kind) form.append('use', kind);
    return CS.post(CS.data.urls.assets, form);
  }

  // ── Onto the page ─────────────────────────────────────────────────────────

  const nameOf = asset => (asset.name || 'Picture').slice(0, 60);

  function put(asset, at) {
    const ar = asset.w / asset.h, [w, high] = CS.doc.size(S.doc), item = CS.make.image(srcOf(asset), ar, {nm: nameOf(asset)});
    const k = Math.min(1, w * 0.5 / item.w, high * 0.5 / item.h);
    return CS.insert([Object.assign(item, {w: two(item.w * k), h: two(item.h * k)})], {at, label: 'Picture added'});
  }

  /* Another picture in the same place: the box stays, the part shown is taken from the middle */
  function swap(id, asset) {
    const ar = CS.round(asset.w / asset.h, 5);
    S.change('Picture changed', d => CS.doc.edit(d, [id], i => ({src: srcOf(asset), ar,
      crop: CS.geo.covering(ar, i.w / i.h), nm: nameOf(asset)})));
    S.pick([id]);
    instead = null;
    show();
    if (CS.phone()) CS.panel.close();
  }

  const use = (asset, at) => { if (instead) swap(instead, asset); else put(asset, at); };

  /* The list is another one now: every panel that shows it does so again */
  function has(next) { list = next; show(); CS.emit('pictures'); }

  /* `kind`: the folder they go into */
  async function upload(files, {insert, at, then, use: kind} = {}) {
    if (!files.length) return [];
    const made = [];
    busy += 1;
    show();
    CS.say(files.length === 1 ? 'Adding the picture.' : `Adding ${files.length} pictures.`);
    for (const file of files.slice(0, 20)) {
      const {ok, data} = await send(file, kind);
      if (ok) { made.push(data.asset); has([data.asset, ...(list || []).filter(a => a.id !== data.asset.id)]); } else CS.say(data.error);
    }
    busy -= 1;
    show();
    if (made.length === files.length) CS.hush();
    if (made.length && then) then(made[0]);
    else if (made.length && (insert || instead)) made.forEach((asset, n) => use(asset, at ? at.map(place => place + n * 14) : null));
    return made;
  }

  /* The window of the computer or the phone for choosing files */
  function choose(more) {
    const input = CS.$('[data-file]');
    input.value = '';
    input.multiple = !instead && !(more && more.then);
    input.onchange = () => upload(Array.from(input.files), more);
    input.click();
  }

  /* As the ground of the page: behind everything, cut to the page */
  CS.asGround = function (asset) {
    const [w, high] = CS.doc.size(S.doc), ar = CS.round(asset.w / asset.h, 5), ground = CS.groundPicture();
    const look = {src: srcOf(asset), ar, crop: CS.geo.covering(ar, w / high), x: 0, y: 0, w, h: high, nm: 'Background picture'};
    if (ground) { S.change('Background picture changed', d => CS.doc.edit(d, [ground.id], () => look)); return ground.id; }
    const item = Object.assign(CS.make.image(srcOf(asset), ar), look, {lock: 1, o: 0.35});
    S.change('Background picture added', d => CS.doc.add(d, [item], CS.groundOf(d, ['shape', 'path'])));
    return item.id;
  };

  CS.groundPicture = function () {
    return S.doc.items.slice(0, CS.groundOf(S.doc)).find(i => i.t === 'image');
  };

  // ── The panel ─────────────────────────────────────────────────────────────

  async function load() {
    const {ok, data} = await CS.get(CS.data.urls.assets);
    has(ok ? data.assets : list || []);
    return list;
  }

  /* The pictures there are, asked for once */
  const pictures = async () => list || load();

  async function forget(asset) {
    const used = S.doc.items.some(i => i.src === srcOf(asset));
    const answer = await CS.ask({title: 'Remove this picture?', text: 'It goes from your list. Designs and certificates that use it keep it'
      + `${used ? ', also this one' : ''}.`, choices: [[false, 'Cancel'], [true, 'Remove', 'danger']]});
    if (!answer) return;
    const {ok, data} = await CS.post(`${asset.url}/delete`);
    if (!ok) { CS.say(data.error); return; }
    has(list.filter(a => a.id !== asset.id));
  }

  /* Another name, or into another folder */
  async function change(asset, more, said) {
    const {ok, data} = await CS.post(asset.url, more);
    if (!ok) { CS.say(data.error); return; }
    has(list.map(a => (a.id === asset.id ? data.asset : a)));
    CS.say(said);
  }

  async function rename(asset) {
    const box = h('input', {class: 'cs-input', type: 'text', value: asset.name, maxlength: '60', 'aria-label': 'Name of the picture', data: {key: 'picture-name'}});
    box.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); CS.$('[data-answer="true"]', box.closest('dialog')).click(); } });
    const answer = await CS.ask({title: 'Name of the picture', text: 'The search finds it by this name.', body: box, choices: [[false, 'Cancel'], [true, 'Keep', 'main']]});
    if (answer && box.value.trim() && box.value.trim() !== asset.name) change(asset, {name: box.value.trim()}, 'Name changed.');
  }

  const foldersOf = asset => FOLDERS.map(([use_, name, , sign]) => ({label: name, icon: sign, on: asset.use === use_,
    run: () => { if (asset.use !== use_) change(asset, {use: use_}, `Moved to ${name}.`); }}));

  const menuOf = (asset, at) => [
    {label: 'Put it on the page', icon: 'fa-plus', run: () => use(asset)},
    {label: 'Use it as the background', icon: 'fa-image', run: () => {
      CS.asGround(asset);
      CS.panel.open('background', true);
      CS.say('It is behind everything now, a little faded so that words stay easy to read.', ['Undo', () => CS.act.undo()]);
    }},
    {label: 'Take the background away', icon: 'fa-eraser', run: () => CS.cleaning.open(asset, cleaned => put(cleaned))},
    {label: 'Use it as a signature', icon: 'fa-signature', run: () => CS.signers.from(asset)},
    {label: "Use its colours for the design", icon: 'fa-palette', run: () => CS.coloursFrom(asset.url)}, null,
    ...(asset.mine ? [{label: 'Move to a folder', icon: 'fa-folder', run: () => CS.menu.at(at(), 'Move to a folder', foldersOf(asset), {side: 'end'})},
      {label: 'Rename', icon: 'fa-pen', run: () => rename(asset)}] : []),
    {label: 'Remove from the list', icon: 'fa-trash', danger: true, off: !asset.mine, run: () => forget(asset)}];

  /* A picture of one's own for the page, at most half as large */
  function made(asset) {
    const [w, high] = CS.doc.size(S.doc), item = CS.make.image(srcOf(asset), asset.w / asset.h, {nm: nameOf(asset)});
    const k = Math.min(1, w * 0.5 / item.w, high * 0.5 / item.h);
    return Object.assign(item, {w: two(item.w * k), h: two(item.h * k)});
  }

  const face = asset => h('img', {src: asset.url, alt: '', loading: 'lazy', decoding: 'async', draggable: 'false'});

  function tile(asset) {
    const name = nameOf(asset);
    const button = h('button', {type: 'button', class: 'cs-photo__button', 'aria-label': `Add ${name}`, title: name}, face(asset));
    CS.dragOut(button, () => { if (!instead) return made(asset); swap(instead, asset); return null; }, {label: 'Picture added'});
    const key = `photo-${asset.id}`, more = () => CS.$(`[data-key="${key}"]`, body);
    return h('div', {class: 'cs-photo', data: {asset: asset.id}}, button, h('button', {type: 'button', class: 'cs-photo__more',
      'aria-label': `More for ${name}`, data: {key}, on: {click: e => CS.menu.at(e.currentTarget, name, menuOf(asset, more), {side: 'end'})}},
    icon('fa-ellipsis')));
  }

  const photos = (title, some) => (some.length ? [h('h3', {class: 'cs-gallery__title', text: title}), h('div', {class: 'cs-photos'}, some.map(tile))] : []);

  const inFolder = kind => (list || []).filter(a => !kind || a.use === kind);

  /* The folders; without a picture in any, they aren't needed yet */
  function folders() {
    if (!list || !list.length) return null;
    return CS.chipRow('Folder', [['', `All ${list.length}`], ...FOLDERS.map(([kind, name]) => [kind, `${name} ${inFolder(kind).length || ''}`.trim()])],
      kind => { folder = kind; show(); const chip = CS.$(`[data-chip="${kind}"]`, body); if (chip) chip.focus({preventScroll: true}); }, folder);
  }

  function show() {
    if (!body) return;
    const now = instead && CS.doc.item(S.doc, instead);
    if (!now) instead = null;
    const one = FOLDERS.find(([kind]) => kind === folder), shown = inFolder(folder), row = CS.$('.cs-chips', body), along = row ? row.scrollLeft : 0;
    body.replaceChildren(...[
      now ? h('div', {class: 'cs-notice'}, h('p', {text: 'Choose the picture that comes in its place.'}),
        CS.ui.button({label: 'Never mind', look: 'quiet', run: () => { instead = null; show(); }})) : null,
      CS.ui.button({label: `Add a ${one ? one[2] : 'picture'}`, icon: 'fa-upload', look: 'main', key: 'upload', data: {act: 'upload'},
        run: e => { e.stopPropagation(); choose({insert: true, use: folder}); }}),
      now ? null : CS.ui.button({label: 'Draw a signature', icon: 'fa-pen-nib', key: 'draw-signature', run: () => CS.signers.draw()}),
      CS.ui.note('A logo, a photo or a sticker of your own. You can also drop it on the page or paste it.'),
      busy ? h('p', {class: 'cs-busy', role: 'status'}, h('span', {class: 'cs-spin cs-spin--small', 'aria-hidden': 'true'}), 'Adding') : null,
      ...(!list ? [h('p', {class: 'cs-busy'}, h('span', {class: 'cs-spin cs-spin--small', 'aria-hidden': 'true'}), 'Loading your pictures')]
        : [folders(), ...photos('Yours', shown.filter(a => a.mine)), ...photos("The university's", shown.filter(a => !a.mine)),
          shown.length ? null : h('div', {class: 'cs-none'}, icon(one ? one[3] : 'fa-image'), h('p', {text: one
            ? `No ${one[1].toLowerCase()} yet. Add one here, or move one here from the menu of a picture.` : 'The pictures you add stay here for your next designs.'}))])
    ].filter(Boolean));
    if (along) CS.$('.cs-chips', body).scrollLeft = along;
    CS.$$(':scope > .cs-btn', body).forEach(button => button.classList.add('cs-btn--wide'));
  }

  CS.panel.add('uploads', {build(box) { body = box; show(); load(); }, picked() { if (instead && !S.chosen.includes(instead)) { instead = null; show(); } }});

  // ── Shapes a picture can have ─────────────────────────────────────────────

  const BASIC = ['Basic', 'Arches', 'Shields', 'Polygons', 'Brush and blobs', 'Seals', 'Nature', 'Symbols', 'Stars'];

  /* The picture in a box of the shape's own proportions, so that a circle is a circle */
  function cut(item, shape) {
    if (!shape) return {mask: undefined};
    const ar = shape === 'ellipse' ? 1 : (CS.library.shapes[shape] || {}).ar || 1, area = item.w * item.h;
    const w = two(Math.sqrt(area * ar)), high = two(w / ar), middle = [item.x + item.w / 2, item.y + item.h / 2];
    return {mask: shape, rad: undefined, x: two(middle[0] - w / 2), y: two(middle[1] - high / 2), w, h: high,
      crop: CS.geo.covering(item.ar, w / high, item.crop)};
  }

  function masks() {
    const item = lead(), seen = CS.lazily(el => el.append(el.look()));
    const tileOf = (shape, name, patch) => {
      const el = h('button', {type: 'button', class: 'cs-tile', title: name, 'aria-label': name, data: {key: `mask-${shape || 'none'}`},
        'aria-pressed': String((item.mask || '') === shape), on: {click: () => {
          CS.apply(shape ? 'Cut to a shape' : 'Shape taken off', i => (i.t === 'image' && i.ar ? patch(i) : null));
          CS.pop.refresh();
        }}});
      el.look = () => {
        const small = Object.assign({}, CS.make.image(item.src, item.ar), {x: 0, y: 0, w: 60, h: 60, crop: CS.geo.covering(item.ar, 1, item.crop)},
          shape ? patch(Object.assign({}, item, {x: 0, y: 0, w: 60, h: 60})) : {});
        return CS.picture([small], {x: small.x - 2, y: small.y - 2, w: small.w + 4, h: small.h + 4});
      };
      seen.observe(el);
      return el;
    };
    const shapes = BASIC.flatMap(cat => CS.library.shapeList.filter(s => s.cat === cat));
    return [h('div', {class: 'cs-grid cs-grid--small'}, tileOf('', 'The whole picture', i => cut(i, null)), tileOf('ellipse', 'Circle', i => cut(i, 'ellipse')),
      shapes.map(s => tileOf(s.id, s.n, i => cut(i, s.id)))),
    item.mask ? null : CS.slideOf('Round corners', i => i.rad || 0, (i, rad) => ({rad: two(rad) || undefined}), {min: 0, max: 100, step: 1})].filter(Boolean);
  }

  // ── Filters ───────────────────────────────────────────────────────────────

  const FILTERS = [['Original', undefined], ['Black and white', {colour: -100}, 'Grayscale'], ['Strong black', {colour: -100, contrast: 38, light: -4}],
    ['Soft grey', {colour: -100, contrast: -22, light: 12}], ['Old photo', {tint: '#6b4a22', by: 78, contrast: 6}, 'Sepia'], ['Warm', {warmth: 45, colour: 8}],
    ['Cool', {warmth: -45, colour: 4}], ['Bright', {light: 18, contrast: 8}], ['Clear', {contrast: 24, colour: 18}], ['Vivid', {colour: 55, contrast: 14}],
    ['Pale', {colour: -40, light: 20, contrast: -18}], ['Evening', {warmth: 60, light: -10, contrast: 12}], ['Faded', {light: 34, contrast: -40, colour: -20}],
    ["Design's main colour", {tint: '@1'}], ["Design's accent", {tint: '@2'}], ['Night blue', {tint: '#101a4a', by: 85}]];

  function filters() {
    const item = lead(), now = item.flt || {}, box = [item.w, item.h], k = 72 / Math.max(...box);
    const small = flt => CS.picture([Object.assign({}, item, {x: 0, y: 0, w: item.w * k, h: item.h * k, r: 0, o: 1, sw: 0, rad: 4, mask: undefined, flt})],
      {x: (item.w * k - 72) / 2, y: (item.h * k - 72) / 2, w: 72, h: 72});
    const part = (label, name, more) => CS.slideOf(label, i => (i.flt || {})[name] || 0, (i, n) => {
      const flt = Object.assign({}, i.flt, {[name]: n || undefined});
      Object.keys(flt).forEach(key => { if (flt[key] === undefined) delete flt[key]; });
      return {flt: Object.keys(flt).length ? flt : undefined};
    }, Object.assign({min: -100, max: 100, step: 1, middle: 0}, more));
    const choice = h('div', {class: 'cs-filters', role: 'group', 'aria-label': 'Ready filters'}, FILTERS.map(([name, flt, old]) => h('button', {type: 'button',
      'aria-pressed': String(CS.same(item.flt || {}, flt || {})), data: Object.assign({key: `filter-${name}`}, old ? {filter: old} : {}),
      on: {click: () => { CS.apply('Filter changed', () => ({flt: flt && CS.copy(flt)})); CS.pop.refresh(); }}}, small(flt), h('span', {text: name}))));
    return [choice, CS.ui.part('Finer', part('Light', 'light'), part('Contrast', 'contrast'), part('Colour', 'colour'), part('Warmth', 'warmth')),
      CS.ui.part('', CS.ui.row('Tint', CS.colourOf('Tint', i => (i.flt || {}).tint, (i, tint) => {
        const flt = Object.assign({}, i.flt, tint ? {tint, by: (i.flt || {}).by || 60} : {});
        if (!tint) { delete flt.tint; delete flt.by; }
        return {flt: Object.keys(flt).length ? flt : undefined};
      }, {none: true})), now.tint ? part('Strength of the tint', 'by', {min: 0, middle: undefined}) : null)];
  }

  // ── Which colours a picture has ───────────────────────────────────────────

  const far = (a, b) => Math.hypot(...a.map((n, i) => n - b[i]));

  /* Up to six colours, the most used first; white paper and see-through parts don't count */
  CS.picturePalette = async function (url) {
    const image = await CS.loadImage(url), k = Math.min(1, 96 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = CS.canvasFrom(image, image.naturalWidth * k, image.naturalHeight * k);
    const {data} = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height), buckets = new Map();
    for (let i = 0; i < data.length; i += 4) {
      const [r, g, b, a] = data.subarray(i, i + 4);
      if (a < 200 || (r > 238 && g > 238 && b > 238)) continue;
      const key = (r >> 4) << 8 | (g >> 4) << 4 | b >> 4, one = buckets.get(key) || [0, 0, 0, 0];
      buckets.set(key, [one[0] + r, one[1] + g, one[2] + b, one[3] + 1]);
    }
    const out = [];
    Array.from(buckets.values()).sort((a, b) => b[3] - a[3]).forEach(([r, g, b, n]) => {
      const colour = [r / n, g / n, b / n];
      if (out.length < 6 && out.every(other => far(other, colour) > 56)) out.push(colour);
    });
    return out.map(CS.tint.hexOf);
  };

  // ── By name ───────────────────────────────────────────────────────────────

  const one = () => { const item = S.one(); return item && item.t === 'image' && item.ar ? item : null; };
  const assetOf = item => ({id: item.src.slice(6), url: `${CS.data.urls.assets}/${item.src.slice(6)}`, name: item.nm || 'Picture'});

  CS.pictures = {
    upload, choose, masks, filters, list: pictures, now: () => list || [], known: () => Boolean(list), assetOf, made, face, nameOf, folders: FOLDERS,
    /* The panel with one folder open */
    open(kind) { folder = kind || ''; CS.panel.open('uploads', true); show(); },
    fresh: () => (list ? load() : null),
    replace(id) { instead = id; CS.panel.open('uploads'); show(); },
    clean(id) {
      const item = CS.doc.item(S.doc, id);
      CS.cleaning.open(assetOf(item), cleaned => {
        S.change('Background removed', d => CS.doc.edit(d, [id], i => ({src: srcOf(cleaned), ar: i.ar})));
        S.pick([id]);
      });
    },
    keep(asset) { has([asset, ...(list || []).filter(a => a.id !== asset.id)]); }
  };

  CS.act['remove-bg'] = () => { if (one()) CS.pictures.clean(one().id); };
  CS.act.upload = () => choose({insert: true});
}(CertStudio));
