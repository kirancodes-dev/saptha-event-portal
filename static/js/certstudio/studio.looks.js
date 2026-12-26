/* The certificate studio (UPG-801): the larger windows of the toolbar. Effects for letters,
 * how the details look, the lines and corners of a border, the names that sign, and
 * the exact place and size of what is chosen.
 */
(function (CS) {
  'use strict';

  const {h, icon, round} = CS;
  const S = CS.state, two = CS.geo.two;
  const lead = () => S.free()[0];
  const apply = (label, recipe) => CS.apply(label, recipe);
  const again = run => { run(); CS.pop.refresh(); };

  // ── Effects for letters ───────────────────────────────────────────────────

  /* Each gives the settings for a letter size, so that a large and a small text look alike */
  const EFFECTS = [
    ['none', 'None', () => ({shadow: undefined, outline: undefined})],
    ['shadow', 'Shadow', s => ({outline: undefined, shadow: {x: two(s * 0.05), y: two(s * 0.05), c: '#000000', o: 0.35}})],
    ['lift', 'Lift', s => ({outline: undefined, shadow: {x: 0, y: two(s * 0.06), c: '@1', o: 0.22, n: 2}})],
    ['outline', 'Outline', s => ({shadow: undefined, outline: {w: two(Math.max(0.3, s * 0.035)), c: '@2'}})],
    ['hollow', 'Hollow', (s, i) => ({shadow: undefined,
      outline: {w: two(Math.max(0.3, s * 0.025)), c: typeof i.fill === 'string' ? i.fill : '@1', hollow: 1}})],
    ['glow', 'Halo', s => ({shadow: undefined, outline: {w: two(Math.max(0.6, s * 0.11)), c: '@6'}})],
    ['echo', 'Echo', s => ({outline: undefined, shadow: {x: two(s * 0.07), y: two(s * 0.07), c: '@2', o: 0.6, n: 3}})]];

  function effectOf(i) {
    if (i.outline) return i.outline.hollow ? 'hollow' : i.outline.w > i.size * 0.08 ? 'glow' : 'outline';
    if (!i.shadow) return 'none';
    return i.shadow.n === 3 ? 'echo' : i.shadow.x ? 'shadow' : 'lift';
  }

  /* Letters drawn with an effect, by the same engine as the page */
  function sample(patch, more) {
    const now = lead(), first = now.fill.s ? now.fill.s[0][1] : now.fill;
    const seen = CS.tint.contrast(CS.real(first), '#ffffff') > 1.6;
    const item = CS.make.text('Aa', Object.assign({w: 90, h: 52, size: 30, font: now.font, fill: seen ? now.fill : '@1', b: now.b}, more, patch));
    return h('span', {class: 'cs-sample'}, CS.picture([item], {w: 90, h: 52}));
  }

  /* A slider or a colour for one part of a setting like shadow or outline */
  const inside = (part, name) => (i, value) => (i[part] ? {[part]: Object.assign({}, i[part], {[name]: value})} : null);
  const inner = (part, name, label, min, max, step, more) => CS.slideOf(label, i => (i[part] || {})[name] || 0,
    (i, n) => inside(part, name)(i, two(n)), Object.assign({min, max, step}, more));
  const innerColour = (part, label, more) => CS.ui.row(label,
    CS.colourOf(label, i => (i[part] || {}).c, inside(part, 'c'), Object.assign({key: `${part}-colour`}, more)));

  function effects() {
    const item = lead(), now = effectOf(item), out = [];
    out.push(CS.ui.choice({label: 'Letters', look: 'tiles', value: now, key: 'effect',
      options: EFFECTS.map(([key, name, make]) => [key, name, sample(make(30, item))]),
      change: key => again(() => apply(key === 'none' ? 'Effect taken off' : 'Effect added',
        i => EFFECTS.find(([one]) => one === key)[2](i.size, i)))}));
    if (item.shadow) {
      const far = Math.max(6, round(item.size * 0.3)), even = {middle: 0, places: 1};
      out.push(CS.ui.part('Shadow', innerColour('shadow', 'Shadow colour'), inner('shadow', 'x', 'Across', -far, far, 0.1, even),
        inner('shadow', 'y', 'Down', -far, far, 0.1, even),
        CS.slideOf('Strength', i => (i.shadow || {o: 1}).o * 100, (i, n) => inside('shadow', 'o')(i, two(n / 100)),
          {min: 5, max: 100, step: 1, unit: '%'})));
    }
    if (item.outline) {
      out.push(CS.ui.part(now === 'glow' ? 'Halo' : 'Outline', innerColour('outline', 'Line colour'),
        inner('outline', 'w', 'Line thickness', 0.1, Math.max(3, round(item.size * 0.25)), 0.1, {places: 1})));
    }
    const bend = item.curve || 0, name = {size: 17, text: 'Name'};
    out.push(CS.ui.part('Shape', CS.ui.choice({label: 'Shape of the line', look: 'tiles', key: 'bend', value: !bend ? 0 : bend > 0 ? 40 : -40,
      options: [[0, 'Straight', sample({}, name)], [40, 'Arch', sample({curve: 40}, name)], [-40, 'Bowl', sample({curve: -40}, name)]],
      change: curve => again(() => apply(curve ? 'Bent' : 'Straightened', i => CS.size.text(i, {curve: curve || undefined})))}),
    bend ? CS.slideOf('Bend', i => i.curve || 0, (i, n) => CS.size.text(i, {curve: n || undefined}), {min: -100, max: 100, step: 1, middle: 0})
      : null));
    out.push(CS.ui.part('', CS.ui.toggle({label: 'Panel behind the words', value: item.box, key: 'panel',
      change: on => again(() => apply(on ? 'Panel added' : 'Panel taken off',
        i => ({box: on ? {c: '@6', px: two(i.size * 0.6), py: two(i.size * 0.2), r: two(i.size * 0.3)} : undefined})))}),
    ...(item.box ? [innerColour('box', 'Panel colour', {paint: true}), inner('box', 'px', 'Room at the sides', 0, 80, 1),
      inner('box', 'py', 'Room above and below', 0, 50, 0.5, {places: 1}), inner('box', 'r', 'Round corners', 0, 60, 1)] : [])));
    return out;
  }

  // ── How the details look ──────────────────────────────────────────────────

  const loaded = () => CS.page.fonts().then(CS.page.again);

  /* A button with a font's name that opens the list of fonts */
  const fontButton = CS.fontButton = ({title, value, choose, key, empty}) => h('button', {type: 'button', class: 'cs-btn cs-btn--font',
    'aria-label': `${title}: ${value() ? CS.fontOf(value()).name : empty}`, data: {key}, on: {click: e => CS.pop.open(e.currentTarget, {title,
      look: 'cs-pop--fonts', keep: true, build: () => CS.fontList({roles: true, value, choose: font => { choose(font); loaded(); }})})}},
  h('span', {class: 'cs-bar__font', text: value() ? CS.fontOf(value()).name : empty}), icon('fa-chevron-down'));

  /* The words the portal fills in can look different from the rest: usually bold, in the accent colour */
  function details() {
    const now = () => (lead() || {}).merge || {};
    const set = patch => i => {
      const merge = Object.assign({}, i.merge, patch);
      Object.keys(merge).forEach(key => { if (!merge[key]) delete merge[key]; });
      return CS.size.text(i, {merge: Object.keys(merge).length ? merge : undefined});
    };
    return [CS.ui.note('The name, the event and other details in this text. Words in [square brackets] look the same.'),
      CS.ui.row('Colour', CS.colourOf('Colour of the details', i => (i.merge || {}).c, (i, c) => set({c})(i), {none: true})),
      CS.ui.toggle({label: 'Bold', value: now().b, key: 'merge-bold', change: on => apply('Details changed', set({b: on ? 1 : undefined}))}),
      CS.ui.row('Font', fontButton({title: 'Font of the details', key: 'merge-font', empty: 'Same as the text', value: () => now().font,
        choose: font => apply('Details changed', set({font}))})),
      now().font ? CS.ui.button({label: 'Use the font of the text', look: 'quiet', key: 'merge-font-off',
        run: () => again(() => apply('Details changed', set({font: undefined})))}) : null].filter(Boolean);
  }

  // ── Borders ───────────────────────────────────────────────────────────────

  const CORNERS = [['square', 'Plain', 'M4 24V4h20'], ['round', 'Round', 'M4 24V14A10 10 0 0 1 14 4h10'], ['cut', 'Cut', 'M4 24V14L14 4h10'],
    ['scoop', 'Scoop', 'M4 24V14A10 10 0 0 0 14 4h10'], ['notch', 'Notch', 'M4 24V14h10V4h10'], ['step', 'Step', 'M4 24V15h5.500V9.500H15V4h9']];
  const corner = d => CS.svg('svg', {viewBox: '0 0 28 28', class: 'cs-corner', 'aria-hidden': 'true'}, CS.svg('path', {d}));
  let which = 0;

  /* One line of the border, changed on every chosen border that has it */
  const lined = (i, n, patch) => (i.lines[n] ? {lines: i.lines.map((one, m) => (m === n ? CS.doc.patched(one, patch) : one))} : null);

  function lines() {
    const item = lead(), n = which = Math.min(which, Math.max(0, item.lines.length - 1)), now = item.lines[n];
    const slide = (label, name, min, max, step, more) => CS.slideOf(label, i => (i.lines[n] || {})[name] || 0,
      (i, value) => lined(i, n, {[name]: two(value)}), Object.assign({min, max, step}, more));
    const add = () => again(() => {
      const last = item.lines[item.lines.length - 1];
      which = item.lines.length;
      apply('Line added', i => ({lines: [...i.lines, last ? Object.assign({}, last, {in: two(last.in + last.sw + 6), sw: 1})
        : {in: 20, sw: 2, c: '@1', k: 'square', r: 0}]}));
    });
    const list = h('div', {class: 'cs-lines', role: 'group', 'aria-label': 'Lines of the border'}, item.lines.map((one, m) => h('button', {
      type: 'button', 'aria-pressed': String(m === n), data: {key: `line-${m}`}, on: {click: () => { which = m; CS.pop.refresh(); }}},
    h('span', {class: 'cs-lines__dot', style: `background:${CS.paintCss(one.c)}`}), h('span', {text: `Line ${m + 1}`}))),
    item.lines.length < 6 ? CS.ui.button({label: 'Add a line', icon: 'fa-plus', text: false, key: 'line-add', run: add}) : null);
    if (!now) return [list, CS.ui.note('This border has no lines, only its ornament.')];
    return [list, CS.ui.row('Colour', CS.colourOf('Line colour', i => (i.lines[n] || {}).c, (i, c) => lined(i, n, {c}), {paint: true})),
      slide('Thickness', 'sw', 0.25, 40, 0.25, {places: 2}),
      CS.slideOf('Distance from the edge', i => CS.mm((i.lines[n] || {in: 0}).in), (i, mm) => lined(i, n, {in: two(CS.points(mm))}),
        {min: 0, max: 40, step: 0.5, unit: 'mm', places: 1}),
      CS.ui.choice({label: 'Corners', look: 'tiles', key: 'line-corner', value: now.k, options: CORNERS.map(([key, name, d]) => [key, name, corner(d)]),
        change: k => again(() => apply('Corners changed', i => lined(i, n, {k, r: k !== 'square' && !(i.lines[n] || {}).r ? 18 : (i.lines[n] || {}).r})))}),
      now.k !== 'square' ? slide('Size of the corners', 'r', 0, 120, 1) : null,
      CS.ui.choice({label: 'Kind of line', key: 'line-dash', options: CS.dashes(), value: now.dash || 'solid',
        change: dash => apply('Line changed', i => lined(i, n, {dash: dash === 'solid' ? undefined : dash}))}),
      CS.ui.button({label: 'Take this line away', icon: 'fa-trash', look: 'quiet', key: 'line-drop',
        run: () => again(() => apply('Line taken away', i => ({lines: i.lines.filter((one, m) => m !== n)})))})].filter(Boolean);
  }

  const motifOf = i => i.motif || {};

  /* The border with another ornament in its corners or along its edges, or with none */
  function motif(i, patch) {
    const next = CS.doc.patched(Object.assign({size: 92, es: 22, in: 20, c: []}, i.motif), patch);
    if (!next.corner && !next.edge) return {motif: undefined};
    const drawn = next.corner || next.edge;
    if (!i.motif || drawn !== (i.motif.corner || i.motif.edge)) next.c = CS.library.art[drawn] ? CS.make.slots(drawn) : [];
    return {motif: next};
  }

  function ornaments() {
    const now = motifOf(lead());
    const grid = (cat, key, label) => {
      const seen = CS.lazily(tile => tile.append(CS.artPicture(tile.dataset.art)));
      const tile = (art, ...inner) => h('button', {type: 'button', class: 'cs-tile', title: art ? art.n : null, 'aria-label': art ? art.n : 'None',
        'aria-pressed': String((now[key] || '') === (art ? art.id : '')), data: Object.assign({key: `${key}-${art ? art.id : 'none'}`}, art ? {art: art.id} : {}),
        on: {click: () => again(() => apply('Ornament changed', i => motif(i, {[key]: art ? art.id : undefined})))}}, ...inner);
      const tiles = CS.library.artList.filter(art => art.cat === cat).map(art => tile(art));
      tiles.forEach(one => seen.observe(one));
      return CS.ui.part(label, h('div', {class: 'cs-grid cs-grid--small', role: 'group', 'aria-label': label},
        tile(null, h('span', {class: 'cs-tile__none', text: 'None'})), tiles));
    };
    const slide = (label, name, min, max) => CS.slideOf(label, i => motifOf(i)[name] || 0, (i, n) => inside('motif', name)(i, two(n)), {min, max, step: 1});
    return [now.corner ? slide('Size of the corners', 'size', 20, 260) : null, now.edge ? slide('Size along the edge', 'es', 6, 90) : null,
      now.corner || now.edge ? slide('Distance from the edge', 'in', 0, 90) : null, grid('Corners', 'corner', 'Corners'),
      grid('Edges', 'edge', 'Along the edge')].filter(Boolean);
  }

  /* The bar for a border: each line's colour, the ornament's colours, and the two windows */
  function frameBar({opens, slots}) {
    const item = lead(), drawn = item.motif && (item.motif.corner || item.motif.edge);
    return [...item.lines.slice(0, 4).map((one, n) => CS.colourOf(item.lines.length > 1 ? `Line ${n + 1}` : 'Colour',
      i => (i.lines[n] || {}).c, (i, c) => lined(i, n, {c}), {paint: true})),
    ...(drawn ? slots(drawn, i => motifOf(i).c, (i, c) => inside('motif', 'c')(i, c), 'Ornament') : []),
    opens('Lines', 'frame-lines', lines, {text: true, wide: true, head: 'Lines of the border'}),
    opens('Ornament', 'fa-crown', ornaments, {text: true, wide: true}),
    CS.ui.button({label: 'Other borders', key: 'bar-borders', run: () => { CS.panel.open('elements'); CS.emit('borders'); }})];
  }

  // ── The names that sign ───────────────────────────────────────────────────

  function signsBar({opens, colour, slide, pick}) {
    const font = (title, key) => CS.ui.row('Font', fontButton({title, key: `signs-${key}`, value: () => (lead() || {})[key],
      choose: value => apply('Font changed', () => ({[key]: value}))}));
    const who = () => [(CS.data.signs || []).length > 1 && pick('Who signs', [[0, 'Everybody'], ...CS.data.signs.slice(0, 3).map((one, n) => [n + 1, one.name || `Signature ${n + 1}`])],
      i => i.n, (i, n) => ({n}), {look: 'list'}),
    ...CS.signers.rows()];
    const words = () => [CS.ui.part('Name', font('Font of the names', 'font'),
      slide('Size of the names', i => i.size, (i, n) => ({size: two(n)}), {min: 5, max: 40, step: 0.5, places: 1}),
      CS.ui.toggle({label: 'Bold', value: lead().b, key: 'signs-bold', change: on => apply('Names changed', () => ({b: on ? 1 : undefined}))})),
    CS.ui.part('Title under it', font('Font of the titles', 'font2'),
      slide('Size of the titles', i => i.size2, (i, n) => ({size2: two(n)}), {min: 4, max: 30, step: 0.5, places: 1}),
      CS.ui.row('Colour', colour('Colour of the titles', i => i.c2, (i, c2) => ({c2}))))];
    const line = () => [CS.ui.row('Colour', colour('Colour of the line', i => i.line, (i, c) => ({line: c}), {none: true})),
      slide('Thickness', i => i.lw, (i, n) => ({lw: two(n)}), {min: 0.1, max: 5, step: 0.1, places: 1}),
      slide('Room between them', i => i.gap, (i, n) => ({gap: two(n)}), {min: 0, max: 200, step: 2})];
    return [opens('Who signs', 'fa-signature', who, {text: true, wide: true}), colour('Colour of the names', i => i.c, (i, c) => ({c}), {ring: true}),
      opens('Names', 'fa-font', words, {text: true, head: 'Names and titles'}), opens('Line', 'weight', line, {text: true, head: 'Line under the signature'}),
      opens('Side', CS.SIDES.find(([key]) => key === lead().al)[2], () => pick('Side', CS.SIDES, i => i.al, (i, al) => ({al})))];
  }

  // ── Place and size ────────────────────────────────────────────────────────

  const TO = [['l', 'Left', 'align-l'], ['cx', 'Middle', 'align-cx'], ['r', 'Right', 'align-r'], ['t', 'Top', 'align-t'],
    ['cy', 'Centre', 'align-cy'], ['b', 'Foot', 'align-b']];

  function position() {
    const items = S.free(), one = items.length === 1 ? items[0] : null, box = one || CS.geo.union(items), units = CS.geo.units(items);
    const many = units.length > 1, code = items.every(i => i.t === 'qr');
    const keeps = one && (one.t === 'art' || one.t === 'qr' || (one.t === 'image' && !one.ar));
    const field = (label, value, change, more) => CS.ui.number(Object.assign({label, unit: 'mm', places: 1, step: 0.5, value, key: `place-${label}`,
      change: n => { change(n); CS.pop.refresh(); }}, more));
    const move = (label, axis) => field(label, CS.mm(box[axis]), n => {
      const by = CS.points(n) - box[axis];
      apply('Moved', i => ({[axis]: two(i[axis] + by)}));
    });
    const size = (label, key, other) => field(label, CS.mm(one[key]), n => {
      const to = {x: one.x, y: one.y, w: one.w, h: one.h}, long = CS.points(n);
      to[key] = two(long);
      if (keeps) to[other] = two(one[other] * long / one[key]);
      apply('Size changed', i => CS.size.fit(i, to, key === 'w' ? 'e' : 's'));
    }, {min: 0.5, max: 900});
    const tool = (label, sign, run, off) => CS.ui.button({label, icon: sign, text: false, off, key: `place-${label}`,
      run: () => { run(); CS.pop.refresh(); }});
    const tools = (...list) => h('div', {class: 'cs-tools'}, list);
    const {act} = CS;
    return [h('div', {class: 'cs-place'}, move('From left', 'x'), move('From top', 'y'), one ? size('Width', 'w', 'h') : null,
      one && one.t !== 'line' ? size('Height', 'h', 'w') : null,
      one && !code ? field('Turn', one.r || 0, n => apply('Turned', () => ({r: two(((n % 360) + 540) % 360 - 180) || undefined})),
        {unit: '°', step: 1, min: -360, max: 360}) : null),
    many ? CS.ui.part('Line up with each other', tools(TO.map(([side, name, sign]) => tool(name, sign, () => act.align(side))))) : null,
    CS.ui.part('Line up on the page', tools(TO.map(([side, name, sign]) => tool(`${name} of the page`, sign, () => act.align({dataset: {side, to: 'page'}}))))),
    many ? CS.ui.part('Between them', tools(tool('Same room across', 'dist-x', () => act.distribute('x'), units.length < 3),
      tool('Same room down', 'dist-y', () => act.distribute('y'), units.length < 3), tool('Tidy up', 'tidy', () => act.tidy()),
      tool('Same size', 'same-size', () => act['same-size']()))) : null,
    CS.ui.part('In front or behind', tools(tool('To the front', 'front', () => act.front()), tool('One forward', 'forward', () => act.forward()),
      tool('One back', 'backward', () => act.backward()), tool('To the back', 'back', () => act.back()))),
    code ? null : CS.ui.part('Mirror', tools(tool('Left and right', 'flip-x', () => act['flip-x']()),
      tool('Up and down', 'flip-y', () => act['flip-y']())))].filter(Boolean);
  }

  CS.SIDES = [['l', 'Left', 'fa-align-left'], ['c', 'Middle', 'fa-align-center'], ['r', 'Right', 'fa-align-right']];
  CS.looks = {effects, details, frameBar, signsBar, position};
}(CertStudio));
