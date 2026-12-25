/* The certificate studio (UPG-801): the panels an organiser needs first. Templates to start
 * from, words ready to use, and the details the portal fills in for each person.
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS;
  const S = CS.state, two = CS.geo.two;

  // ── Templates ─────────────────────────────────────────────────────────────

  const loaded = new Map();
  const SECOND = 'title-second-line';
  let last = null;                                       // the template the page began with

  /* The design of a template; asked for once */
  const templateDoc = id => {
    if (!loaded.has(id)) {
      loaded.set(id, CS.file(`${CS.data.files.template}${encodeURIComponent(id)}.json`)
        .then(one => CS.need(CS.artIn(one.doc)).then(() => Object.assign({}, one.doc, {about: id}))));
      loaded.get(id).catch(() => loaded.delete(id));
    }
    return loaded.get(id);
  };

  const details = text => (text.match(/\{\{\s*[a-z_]+\s*\}\}/g) || []).sort().join();
  const bare = text => text.replace(/\{\{[^}]*\}\}|[*[\]\s]/g, '');

  /* The texts a person wrote: those that say more than details, and that no template brought */
  function ownWords() {
    const theirs = new Set((last ? last.items : []).filter(i => i.t === 'text').map(i => i.text));
    return S.doc.items.filter(i => i.t === 'text' && bare(i.text) && !theirs.has(i.text));
  }

  /* The largest words of a page, apart from the name: its title */
  const headline = texts => texts.filter(i => !i.text.includes('{{name}}')).sort((a, b) => b.size - a.size)[0];

  /* The template with the person's words: in the text that has the same name or the same details,
   * a title in the title, and the others beside it */
  function withWords(next, own) {
    const taken = new Set(), left = [], title = headline(S.doc.items.filter(i => i.t === 'text'));
    let items = next.items;
    own.forEach(mine => {
      const texts = items.filter(i => i.t === 'text' && !taken.has(i.id));
      const spot = texts.find(i => i.id === mine.id) || (mine.nm && texts.find(i => i.nm === mine.nm))
        || (details(mine.text) && texts.find(i => details(i.text) === details(mine.text)))
        || (mine === title && texts.find(i => i.id === 'title'));
      if (!spot) { left.push(mine); return; }
      taken.add(spot.id);
      items = items.map(i => (i === spot ? Object.assign({}, i, {text: mine.text}) : i));
      // A whole title in the first line of two leaves nothing for the second
      if (spot.id === 'title' && !CS.doc.item(S.doc, SECOND)) items = items.filter(i => i.id !== SECOND);
    });
    const from = CS.doc.size(S.doc), to = CS.doc.size(next), used = new Set(items.map(i => i.id));
    const beside = left.map(i => CS.doc.patched(i, {id: used.has(i.id) ? CS.uid() : i.id, g: undefined,
      x: two(CS.clamp(i.x * to[0] / from[0], 0, Math.max(0, to[0] - i.w))), y: two(CS.clamp(i.y * to[1] / from[1], 0, Math.max(0, to[1] - i.h)))}));
    return Object.assign({}, next, {items: [...items, ...beside]});
  }

  async function useTemplate(t, button) {
    let next;
    button.setAttribute('aria-busy', 'true');
    try {
      next = await templateDoc(t.id);
      if (!last && S.doc.about) last = await templateDoc(S.doc.about).catch(() => null);
    } catch (error) {
      CS.say("That template couldn't load. Check the connection and try again.");
      return;
    } finally { button.removeAttribute('aria-busy'); }
    CS.text.close();
    const own = ownWords();
    let answer = 'all';
    if (own.length) {
      answer = await CS.ask({title: `Use “${t.n}”?`, text: own.length === 1 ? 'You wrote words of your own on this page. The new template can take them over.'
        : `You wrote ${own.length} texts of your own on this page. The new template can take them over.`,
      choices: [['', 'Cancel'], ['all', "Use the template's words"], ['keep', 'Keep my words', 'main']]});
    }
    if (!answer) return;
    S.change('Template used', () => (answer === 'keep' ? withWords(next, own) : next));
    last = next;
    S.pick([]);
    CS.say(`${t.n} is on the page. Click any words, colour or picture to change it.`, ['Undo', () => CS.act.undo()]);
    if (CS.phone()) CS.panel.close();
  }

  CS.on('ready', () => { if (CS.data.template) last = S.doc; });

  CS.panel.add('templates', {
    build(body) {
      body.append(h('button', {type: 'button', class: 'cs-own', data: {act: 'bring'}}, icon('fa-file-import'),
        h('span', {}, h('strong', {text: 'Open your own design'}), h('small', {text: 'PowerPoint, PDF, SVG or a picture'}))));
      CS.gallery(body, {list: CS.library.templates, shelves: CS.library.shelves, styles: CS.library.styles, thumbs: CS.data.files.thumbs, choose: useTemplate, event: CS.data.event, kind: CS.data.kind,
        page: S.doc.items.length ? '' : CS.data.page && CS.data.page !== 'landscape' ? CS.data.page : '',
        draw: t => templateDoc(t.id).then(d => CS.pictureOf(d, null, t.n))});
    }
  });

  // ── Words ─────────────────────────────────────────────────────────────────

  const text = (words, more) => CS.make.text(words, more);

  /* Items under each other, with a box as high as their words */
  function stack(items, gap) {
    let y = 0;
    return items.map(item => {
      const high = item.t === 'text' ? CS.size.natural(item) : item.h, put = Object.assign({}, item, {x: two((420 - item.w) / 2), y: two(y), h: two(high)});
      y += high + (gap === undefined ? 6 : gap);
      return put;
    });
  }

  const PAIRS = [
    ['Capitals and script', () => stack([text('CERTIFICATE', {font: '@head', size: 40, fill: '@1', ls: 120}), text('of Achievement', {font: '@script', size: 30, fill: '@2'})], 0)],
    ['Thank you', () => stack([text('Thank you', {font: '@script', size: 48, fill: '@1'}), text('for your time and care', {size: 14, fill: '@4', ls: 60})], 2)],
    ['Large word with a line', () => stack([text('WINNER', {font: '@head', size: 44, fill: '@2', b: 1, ls: 160}), CS.make.line({w: 90, sw: 2, stroke: '@1'}),
      text('WITH OUR CONGRATULATIONS', {size: 11, fill: '@4', ls: 200})], 4)],
    ['Small line above', () => stack([text('WITH PRIDE AND THANKS', {size: 10.5, fill: '@2', ls: 260, b: 1}), text('In Recognition', {font: '@head', size: 36, fill: '@1'})], 4)],
    ['On a panel', () => stack([text('First Place', {font: '@head', size: 26, fill: '@5', b: 1, w: 300, box: {c: '@1', px: 26, py: 9, r: 24}})])],
    ['Bent title', () => stack([text('CERTIFICATE OF MERIT', {font: '@head', size: 26, fill: '@1', b: 1, ls: 80, curve: 35, w: 380})])]
  ];

  const BLOCKS = [
    ['Title and name', () => stack([text('{{title}}', {font: '@head', size: 32, fill: '@1', nm: 'Title', one: 1}), text('This certificate is presented to', {size: 13, fill: '@4', i: 1}),
      text('{{name}}', {font: '@script', size: 42, fill: '@1', one: 1, nm: 'Name', lh: 1.15}), CS.make.line({w: 320, sw: 0.8, stroke: '@2'})], 8)],
    ['Title in two lines', () => stack([text('{{title_first}}', {font: '@head', size: 44, fill: '@1', case: 'upper', ls: 60, one: 1, nm: 'Title'}),
      text('[{{title_rest}}]', {font: '@head', size: 17, fill: '@2', case: 'upper', ls: 160, one: 1, nm: 'Title, second line'})], 2)],
    ['What it is for', () => stack([text('{{phrase}} **{{event}}**\n[organised by the {{department}}]\n[held on {{date}}]', {size: 14, lh: 1.5, nm: 'What for'})])],
    ['Place won', () => stack([text('{{position}}', {font: '@head', size: 36, fill: '@2', b: 1, one: 1, nm: 'Place'}), text('in {{event}}', {size: 14, one: 1})], 2)],
    ['Team and college', () => stack([text('[Team {{team}}]', {size: 16, b: 1, fill: '@1', one: 1, nm: 'Team'}), text('{{college}}', {size: 13, fill: '@4', one: 1, nm: 'College'})], 2)],
    ['Date and number', () => stack([text('[Issued on {{issued_on}}]', {size: 9, fill: '@4', nm: 'Issued on'}), text('Certificate no. {{number}}', {size: 9, fill: '@4', nm: 'Certificate number'})], 1)]
  ];

  /* The part of a text's box that has letters in it */
  function wordsOnly(item) {
    if (item.t !== 'text') return item;
    const {left, width} = CS.page.engine.text(item, CS.page.context.values, S.doc.theme);
    return Object.assign({}, item, {x: item.x + left, w: width});
  }

  /* A card that shows the words as they will look, and puts them on the page */
  function wordCard([name, make]) {
    const items = make(), box = CS.geo.union(items.map(wordsOnly)), room = 12;
    const card = h('button', {type: 'button', class: 'cs-words', 'aria-label': name, title: name, data: {act: 'words'}},
      CS.picture(items, {x: box.x - room, y: box.y - room, w: box.w + 2 * room, h: box.h + 2 * room}));
    card.addEventListener('click', e => e.stopPropagation());
    return CS.dragOut(card, () => {
      const fresh = CS.doc.fresh(make()), g = CS.uid();
      return fresh.length > 1 ? fresh.map(i => Object.assign(i, {g})) : fresh;
    }, {label: `${name} added`});
  }

  /* Words to write at once: put in the middle, with everything in them chosen */
  function write(words, more) {
    const item = text(words, Object.assign({w: 340}, more));
    item.h = CS.size.natural(item);
    const put = CS.insert([item], {label: 'Text added'});
    if (put) { CS.page.fonts(); CS.text.open(put[0].id, null, true); }
  }

  const STYLES = [['Add a heading', 'Heading', {font: '@head', size: 34, fill: '@1'}, 21], ['Add a smaller heading', 'Smaller heading', {font: '@head', size: 20, fill: '@1'}, 16],
    ['Add plain text', 'Write here', {size: 14}, 13.5], ['Add handwriting', 'Handwriting', {font: '@script', size: 38, fill: '@1'}, 22]];
  const LANGUAGES = [['text-kn', 'ಕನ್ನಡ', 'Kannada', 'ಪ್ರಮಾಣಪತ್ರ'], ['text-hi', 'हिन्दी', 'Hindi', 'प्रमाणपत्र']];

  let seenTheme = null;

  function words(body) {
    seenTheme = S.doc.theme;
    body.style.setProperty('--tile', CS.real('@5'));
    const style = ([label, start, more, size]) => {
      const font = CS.fontOf(more.font || '@body');
      CS.page.engine.loadFace(font, false).catch(() => {});
      return h('button', {type: 'button', class: 'cs-write-new', style: `font-family:"${font.family}";font-size:${size}px`, text: label, data: {act: 'text'},
        on: {click: e => { e.stopPropagation(); write(start, more); }}});
    };
    const choose = key => {
      const texts = S.free().filter(i => i.t === 'text');
      if (texts.length) CS.apply('Font changed', i => (i.t === 'text' ? CS.size.text(i, {font: key}) : null)); else write('Write here', {font: key, size: 26, fill: '@1'});
      CS.page.fonts().then(CS.page.again);
    };
    const cards = list => h('div', {class: 'cs-words-list'}, list.map(wordCard));
    body.replaceChildren(...STYLES.map(style), h('div', {class: 'cs-languages', role: 'group', 'aria-label': 'Other languages'}, LANGUAGES.map(([act, name, english, start]) =>
      CS.ui.button({label: name, act, title: `Add words in ${english}`, run: () => write(start, {size: 28, fill: '@1'})}))),
    h('h3', {class: 'cs-gallery__title', text: 'For a certificate'}), cards(BLOCKS), h('h3', {class: 'cs-gallery__title', text: 'Ready to change'}), cards(PAIRS),
    h('h3', {class: 'cs-gallery__title', text: 'All fonts'}), CS.ui.note('Choose words on the page first, then a font. With nothing chosen, new words are added.'),
    ...CS.fontList({choose, value: () => { const one = S.one(); return one && one.t === 'text' ? one.font : null; }}).filter(Boolean));
  }

  CS.panel.add('text', {build: words, shown(body) { if (seenTheme !== S.doc.theme) words(body); }, changed(change, body) { if (seenTheme !== S.doc.theme) words(body); }});

  // ── Details the portal fills in ───────────────────────────────────────────

  const PARTS = [['The person', ['name', 'team', 'usn', 'college', 'course', 'designation', 'role']],
    ['What it is for', ['title', 'title_first', 'title_rest', 'phrase', 'position', 'grade', 'topic', 'hours', 'points', 'note']],
    ['The event', ['event', 'date', 'venue', 'department', 'university']], ['Proof', ['number', 'issued_on', 'link']]];
  const LOOKS = {name: {font: '@script', size: 40, fill: '@1', one: 1, w: 480, lh: 1.15}, title: {font: '@head', size: 32, fill: '@1', one: 1, w: 480},
    title_first: {font: '@head', size: 44, fill: '@1', one: 1, w: 480}, title_rest: {font: '@head', size: 18, fill: '@2', one: 1}, event: {size: 20, b: 1, fill: '@1', w: 480},
    position: {font: '@head', size: 30, fill: '@2', one: 1}, number: {size: 9, fill: '@4'}, link: {size: 9, fill: '@4'}, issued_on: {size: 10, fill: '@4'}};

  const uses = key => S.doc.items.find(i => i.t === 'text' && !i.hide && new RegExp(`\\{\\{\\s*${key}\\s*\\}\\}`).test(i.text));
  const ofType = t => S.doc.items.find(i => i.t === t && !i.hide);

  const show = item => { S.pick(CS.doc.whole(S.doc, [item.id])); CS.page.reveal(CS.geo.bounds(item)); if (CS.phone()) CS.panel.close(); };

  function place(key, label) {
    if (CS.text.insert(key)) return;
    const item = text(`{{${key}}}`, Object.assign({w: 360, nm: label}, LOOKS[key]));
    item.h = CS.size.natural(item);
    CS.insert([item], {label: `${label} added`});
    CS.page.fonts();
  }

  /* What a certificate can't do without: added with a press, or shown where it is */
  const NEEDS = [
    ['Name', 'fa-user', 'placeholder', () => uses('name'), () => place('name', 'Name')],
    ['QR code', 'fa-qrcode', 'qr', () => ofType('qr'), () => CS.addQr()],
    ['Signatures', 'fa-signature', 'signature', () => ofType('signs'), () => {
      const d = S.doc, [w, high] = CS.doc.size(d);
      const item = CS.make.signs({w: Math.min(560, w - 120), al: 'c'});
      CS.insert([Object.assign(item, {x: two((w - item.w) / 2), y: two(high - 48 - item.h)})], {stay: true, label: 'Signatures added'});
    }],
    ['Event name', 'fa-calendar-day', 'placeholder', () => uses('event'), () => place('event', 'Event name')],
    ['Number', 'fa-hashtag', 'placeholder', () => uses('number'), () => place('number', 'Certificate number')],
    ['Logo', 'fa-shield-halved', 'logo', () => S.doc.items.find(i => i.t === 'image' && !i.hide && CS.data.logos[i.src]), () => CS.addLogo('logo')]];

  /* The check adds what is missing by its name here */
  CS.addNeed = label => NEEDS.find(([name]) => name === label)[4]();

  /* The university's logo, at the top in the middle */
  CS.addLogo = function (src) {
    const [w] = CS.doc.size(S.doc), item = CS.make.image(src, CS.data.logos[src].ar, {nm: 'Logo'});
    return CS.insert([Object.assign(item, {x: two((w - item.w) / 2), y: 44})], {stay: true, label: 'Logo added'});
  };

  function needs() {
    return h('div', {class: 'cs-needs', role: 'group', 'aria-label': 'On every certificate'}, NEEDS.map(([label, sign, act, find, add]) => {
      const there = find();
      return h('button', {type: 'button', class: `cs-need${there ? ' is-there' : ''}`, 'aria-label': there ? `${label}: on the page. Show it` : `${label}: not on the page yet. Add it`,
        data: {act, need: label}, on: {click: e => { e.stopPropagation(); if (there) show(there); else add(); }}},
      h('span', {class: 'cs-need__icon'}, icon(sign)), h('span', {text: label}), h('small', {}, there ? [icon('fa-check'), 'On the page'] : [icon('fa-plus'), 'Add']));
    }));
  }

  function fields(body) {
    const known = new Map(CS.data.fields.map(([key, label, example]) => [key, [label, example]])), writing = Boolean(CS.text.id), top = body.scrollTop;
    const listed = PARTS.flatMap(([, keys]) => keys), more = Array.from(known.keys()).filter(key => !listed.includes(key));
    const row = key => {
      const [label, example] = known.get(key), there = uses(key);
      return h('button', {type: 'button', class: 'cs-detail', data: {act: 'placeholder', field: key, key: `field-${key}`}, title: writing ? `Put ${label} where you are writing` : `Add ${label}`,
        on: {click: e => { e.stopPropagation(); place(key, label); }}}, h('span', {class: 'cs-detail__words'}, h('strong', {text: label}), h('small', {text: example})),
      there ? h('span', {class: 'cs-detail__there', title: 'On the page'}, icon('fa-check'), h('span', {class: 'visually-hidden', text: 'On the page'})) : icon('fa-plus'));
    };
    body.replaceChildren(h('h3', {class: 'cs-gallery__title', text: 'On every certificate'}), needs(),
      CS.ui.note(writing ? 'You are writing: press a detail to put it at the cursor.' : 'The portal fills these in for each person. Press one to add it, or type @ while you write.'),
      ...[...PARTS, ['More', more]].filter(([, keys]) => keys.some(key => known.has(key))).flatMap(([title, keys]) => [h('h3', {class: 'cs-gallery__title', text: title}),
        h('div', {class: 'cs-details'}, keys.filter(key => known.has(key)).map(row))]));
    body.scrollTop = top;
  }

  const again = CS.later(120, () => { if (CS.panel.now === 'details') fields(CS.panel.body('details')); });
  CS.panel.add('details', {build: () => {}, shown: fields, changed: again});
  CS.on('editing', again);
}(CertStudio));
