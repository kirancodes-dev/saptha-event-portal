/* The certificate studio (UPG-815): a design made somewhere else, opened here.
 * The window has two steps: choose a file, then see what is in it and which of its words
 * change for each person. The file goes to the server twice, once to look and once to
 * open, so nothing is kept of a file that nobody opened.
 */
(function (CS) {
  'use strict';

  const {h, icon, $} = CS;
  const S = CS.state;
  const MOST = 25 * 1024 * 1024, OWN = 30 * 1024 * 1024;
  const DESIGN = /\.(pptx?|potx|ppsx|pdf|ai|svgz|json|docx?|odp|odg|key|cdr|psd|eps|indd|fig|sketch|xd)$/i;
  const KINDS = [
    ['PowerPoint (.pptx)', 'fa-file-powerpoint', 'The best choice. Words, shapes and pictures can all be changed.'],
    ['PDF, Illustrator (.ai)', 'fa-file-pdf', 'Words, shapes and pictures can be changed.'],
    ['SVG', 'fa-bezier-curve', 'Shapes can be changed, and words that were saved as words.'],
    ['JPG, PNG, WebP', 'fa-image', 'Becomes the background. Its own words stay as they are.'],
    ['Design file saved here', 'fa-file-arrow-down', 'Comes back exactly as it was.']];

  let box = null, seen = null;                           // the window, and what is chosen in it

  const label = key => ((CS.data.fields.find(([k]) => k === key) || [])[1] || key);
  const spoken = text => text.replace(/\*\*/g, '').replace(/\{\{\s*([a-z_]+)\s*\}\}/g, (all, key) => `‹${label(key)}›`);
  const short = (text, most) => (text.length > most ? `${text.slice(0, most - 1).trimEnd()}…` : text);
  const plenty = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  // ── The window ────────────────────────────────────────────────────────────

  function open(file) {
    if (box) { if (file) read(file); return; }
    CS.text.close();
    CS.pop.closeAll();
    const back = document.activeElement;
    box = h('dialog', {class: 'cs-dialog cs-dialog--wide cs-bring', 'aria-labelledby': 'cs-bring', data: {bring: ''}},
      h('div', {class: 'cs-dialog__head'}, h('h2', {id: 'cs-bring', text: 'Open your own design'}),
        h('button', {type: 'button', class: 'cs-x', 'aria-label': 'Close', on: {click: () => box.close()}}, icon('fa-xmark'))),
      h('div', {data: {bringBody: ''}}));
    box.addEventListener('close', () => {
      box.remove();
      box = seen = null;
      if (back && back.isConnected) back.focus({preventScroll: true});
    });
    box.addEventListener('pointerdown', e => { if (e.target === box && !seen) box.close(); });
    ['dragenter', 'dragover'].forEach(name => box.addEventListener(name, e => { e.preventDefault(); e.stopPropagation(); box.classList.add('is-over'); }));
    box.addEventListener('dragleave', e => { e.stopPropagation(); if (!box.contains(e.relatedTarget)) box.classList.remove('is-over'); });
    box.addEventListener('drop', e => {
      e.preventDefault();
      e.stopPropagation();
      box.classList.remove('is-over');
      if (e.dataTransfer.files[0]) read(e.dataTransfer.files[0]);
    });
    $('[data-studio]').append(box);
    choosing();
    box.showModal();
    if (file) read(file); else $('[data-bring-file]', box).focus({preventScroll: true});
  }

  const fill = (...parts) => {
    $('[data-bring-body]', box).replaceChildren(...parts.flat().filter(Boolean));
    box.scrollTop = 0;
  };

  const wait = text => fill(h('div', {class: 'cs-wait cs-wait--in', role: 'status'}, h('span', {class: 'cs-spin', 'aria-hidden': 'true'}), h('p', {text})));

  /* Every file may be chosen: the answer to one that can't be opened says how to save it */
  function choosing(problem) {
    seen = null;
    const input = h('input', {type: 'file', class: 'cs-bring__file', 'aria-label': 'Choose a design file', data: {bringFile: ''},
      on: {change: () => { if (input.files[0]) read(input.files[0]); }}});
    fill(problem ? h('p', {class: 'cs-bring__problem', role: 'alert'}, icon('fa-circle-exclamation'), h('span', {text: problem})) : null,
      h('label', {class: 'cs-bring__drop'}, input, icon('fa-file-import'), h('strong', {text: problem ? 'Choose another file' : 'Choose a file'}),
        h('span', {class: 'cs-bring__or', text: 'or drop it here. Up to 25 MB.'})),
      h('h3', {class: 'cs-gallery__title', text: 'Which file is best'}),
      h('ul', {class: 'cs-bring__kinds'}, KINDS.map(([name, sign, text]) => h('li', {}, icon(sign), h('span', {}, h('strong', {text: name}), h('small', {text}))))),
      h('p', {class: 'cs-bring__tip'}, h('strong', {text: 'From Canva: '}), 'press Share, then Download, and choose PPTX or PDF Print. ',
        h('strong', {text: 'From Word, Photoshop or CorelDRAW: '}), 'save it as a PDF first.'));
    if (problem) input.focus({preventScroll: true});
  }

  // ── Looking at a file ─────────────────────────────────────────────────────

  function form(step) {
    const body = new FormData();
    body.append('file', seen.file, seen.file.name);
    body.append('step', step);
    body.append('page', String(seen.page));
    if (seen.keep) body.append('code', 'keep');
    if (step === 'take') body.append('words', JSON.stringify(seen.words));
    return body;
  }

  function read(file) {
    if (file.size > (/\.json$/i.test(file.name) ? OWN : MOST)) { choosing('The file must be 25 MB or smaller. Save the certificate’s page on its own, or make its pictures smaller.'); return null; }
    seen = {file, page: 1, keep: false, words: {}};
    return look('Opening the file');
  }

  /* `kept`: the same page again, so what was chosen for its words stays */
  async function look(text, kept) {
    const mine = seen;
    wait(text);
    const {ok, data} = await CS.post(CS.data.urls.import, form('look'));
    if (!box || seen !== mine) return;
    if (!ok) { choosing(data.error); return; }
    if (!kept) mine.words = Object.fromEntries(data.words.filter(row => row.sure).map(row => [row.id, 'yes']));
    mine.data = data;
    review();
  }

  // ── What was found ────────────────────────────────────────────────────────

  const CHANGES = ['name', 'event', 'title', 'title_first', 'title_rest', 'phrase', 'date', 'position', 'team', 'usn', 'college', 'department', 'designation',
    'role', 'hours', 'points', 'topic', 'grade', 'course', 'venue', 'university', 'issued_on', 'number', 'link', 'note'];

  function wordRow(row) {
    const whole = (row.to.match(/^\{\{([a-z_]+)\}\}$/) || [])[1], options = [['', 'Stays as it is']];
    if (row.to && !whole) options.push(['yes', short(spoken(row.to), 70)]);
    CHANGES.forEach(key => options.push([key === whole ? 'yes' : key, label(key)]));
    const pick = h('select', {class: 'cs-bring__pick', 'aria-label': `What “${short(row.text, 60)}” becomes`, data: {word: row.id}, on: {change: e => {
      if (e.target.value) seen.words[row.id] = e.target.value; else delete seen.words[row.id];
      line.classList.toggle('is-on', Boolean(e.target.value));
      named();
    }}}, options.map(([value, text]) => h('option', {value, text})));
    pick.value = seen.words[row.id] || '';
    const line = h('li', {class: pick.value ? 'is-on' : ''}, h('span', {class: 'cs-bring__words', text: short(row.text.replace(/\n/g, ' '), 90)}), icon('fa-arrow-right'), pick);
    return line;
  }

  const hasName = () => seen.data.words.some(row => {
    const chosen = seen.words[row.id];
    return chosen === 'name' || (chosen === 'yes' && row.to.includes('{{name}}')) || row.text.includes('{{name}}');
  });

  function named() {
    const spot = $('[data-bring-name]', box);
    if (spot) spot.hidden = hasName();
  }

  function words() {
    const rows = seen.data.words;
    if (!rows.length) return null;
    const first = rows.filter(row => row.to || seen.words[row.id]), rest = rows.filter(row => !first.includes(row));
    return h('section', {}, h('h3', {class: 'cs-gallery__title', text: 'Words that change for each person'}),
      h('p', {class: 'cs-bring__hint', role: 'status', hidden: hasName(), data: {bringName: ''}, text: 'No words are for the name yet. Choose “Name” beside the words that stand in its place.'}),
      first.length ? h('ul', {class: 'cs-bring__list'}, first.map(wordRow)) : null,
      rest.length ? h('details', {class: 'cs-bring__more', open: !first.length}, h('summary', {text: first.length ? `The other words (${rest.length})` : `All words (${rest.length})`}),
        h('ul', {class: 'cs-bring__list'}, rest.map(wordRow))) : null);
  }

  function pages() {
    const {page, pages: all} = seen.data;
    if (all < 2) return null;
    const turn = n => { seen.page = n; look('Opening that page'); };
    const step = (n, text, sign) => h('button', {type: 'button', class: 'cs-x', 'aria-label': text, disabled: n < 1 || n > all, on: {click: () => turn(n)}}, icon(sign));
    return h('div', {class: 'cs-bring__pages', role: 'group', 'aria-label': 'Which page'}, step(page - 1, 'The page before', 'fa-chevron-left'),
      h('span', {text: `Page ${page} of ${all}`}), step(page + 1, 'The next page', 'fa-chevron-right'));
  }

  function codes() {
    if (!seen.data.code && !seen.keep) return null;
    const way = (keep, title, text) => h('label', {class: 'cs-kind'}, h('input', {type: 'radio', name: 'cs-bring-code', checked: seen.keep === keep,
      on: {change: () => { seen.keep = keep; look('Placing the code', true); }}}), h('span', {}, h('strong', {text: title}), h('small', {text})));
    return h('section', {}, h('h3', {class: 'cs-gallery__title', text: 'Your design has a QR code'}), h('div', {class: 'cs-kinds'},
      way(false, 'Use the checking code in its place', 'It proves that a certificate is real, for each person'),
      way(true, 'Keep it, and add the checking code', 'For a code that leads to your own page')));
  }

  function faces() {
    const rows = seen.data.fonts;
    if (!rows.length) return null;
    return h('section', {}, h('h3', {class: 'cs-gallery__title', text: 'Fonts'}), h('ul', {class: 'cs-bring__fonts'}, rows.map(row => h('li', {},
      h('span', {}, h('strong', {text: row.asked}), ` isn’t here, so ${row.used} is used.`)))),
    CS.ui.button({label: 'Add the font (.ttf)', icon: 'fa-plus', act: 'bring-font', run: async () => { if (await CS.addFont() && seen) look('Using the font', true); }}));
  }

  function review() {
    const d = seen.data, own = d.kind === 'own', full = S.doc.items.length > 0;
    const {words: w, pictures: p, shapes: s} = d.counts;
    const got = [w && plenty(w, 'text', 'texts'), p && plenty(p, 'picture', 'pictures'), s && plenty(s, 'shape', 'shapes')].filter(Boolean).join(', ');
    const button = (act, text, look_, run) => h('button', {type: 'button', class: `cs-btn${look_ ? ` cs-btn--${look_}` : ''}`, text, data: {act}, on: {click: run}});
    fill(h('div', {class: `cs-bring__cols cs-bring__cols--${d.shape}`},
      h('div', {class: 'cs-bring__look'}, h('img', {src: d.picture, alt: `How ${seen.file.name} looks here`}), pages(), h('p', {class: 'cs-bring__got', text: `${got} to change`})),
      h('div', {class: 'cs-bring__side'}, d.notes.length ? h('ul', {class: 'cs-bring__notes'}, d.notes.map(note => h('li', {}, icon('fa-circle-info'), h('span', {text: note})))) : null,
        own ? h('p', {class: 'cs-bring__hint', text: 'A design file that was saved here. It opens as it was, with its pictures and fonts.'}) : words(), codes(), faces())),
    full ? h('p', {class: 'cs-bring__tip', text: '“Open it” takes the place of what is on the page now. You can undo that.'}) : null,
    h('div', {class: 'cs-dialog__foot'}, button('bring-other', 'Another file', '', () => choosing()),
      full ? button('bring-add', 'Add to this page', '', () => take(true)) : null, button('bring-open', 'Open it', 'main', () => take(false))));
    const main = $('[data-act="bring-open"]', box);
    main.focus({preventScroll: true});
  }

  // ── Onto the page ─────────────────────────────────────────────────────────

  async function take(beside) {
    const mine = seen;
    wait('Putting it on the page');
    const {ok, data} = await CS.post(CS.data.urls.import, form('take'));
    if (!box || seen !== mine) return;
    if (!ok) { CS.say(data.error); review(); return; }
    CS.page.engine.addFonts(data.fonts);
    if (beside && !added(data)) { review(); return; }
    if (!beside) {
      const fresh = !CS.save.id;
      S.change('Design opened', () => data.doc);
      S.pick([]);
      if (fresh) CS.save.rename(data.name);
      CS.page.fit();
    }
    box.close();
    CS.pictures.fresh();
    if (CS.phone()) CS.panel.close();
    const name = S.doc.items.some(i => i.t === 'text' && i.text.includes('{{name}}'));
    if (!name) CS.say('It is on the page. The name isn’t on it yet.', ['Add the name', () => CS.addNeed('Name')]);
    else CS.say('It is on the page. Click any words, shape or picture to change it.', ['Undo', () => CS.act.undo()]);
  }

  /* Its items as one group over the present page; a page has one checking code */
  function added({doc}) {
    const has = test => S.doc.items.some(test), code = has(i => i.t === 'qr'), g = CS.uid();
    const items = doc.items.filter(i => !(code && (i.t === 'qr' || /^qr-/.test(i.id))) && !(i.t === 'signs' && has(o => o.t === 'signs')));
    const from = CS.doc.size(doc), to = CS.doc.size(S.doc), k = Math.min(1, to[0] / from[0], to[1] / from[1]);
    const whole = {x: 0, y: 0, w: from[0], h: from[1]}, small = {x: 0, y: 0, w: from[0] * k, h: from[1] * k};
    const put = items.map(i => Object.assign({}, k < 1 ? CS.geo.scaledWith(i, whole, small) : i, {id: CS.uid(), g: items.length > 1 ? g : undefined, lock: undefined}));
    return put.length ? CS.insert(put, {label: 'Design added'}) : null;
  }

  // ── A design as a file ────────────────────────────────────────────────────

  async function keep() {
    CS.say('Making the design file');
    const answer = await CS.postFile(CS.data.urls.file, {name: CS.save.name, doc: S.doc}).catch(() => null);
    if (answer && answer.ok) {
      const name = CS.save.name.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'Certificate';
      CS.download(await answer.blob(), `${name}.design.json`);
      CS.say('The design file is in your downloads. “Open your own design” brings it back.');
      return;
    }
    const why = answer ? await answer.json().catch(() => ({})) : {};
    CS.say(why.error || 'The design file couldn’t be made. Check the connection and try again.');
  }

  /* A file dropped on the editor that is a design, not a picture */
  CS.bring = {open, isDesign: file => DESIGN.test(file.name) || file.type === 'application/pdf'};
  Object.assign(CS.act, {bring: () => open(), 'export-design': keep});
  CS.on('ready', () => { if (CS.data.bring) open(); });
}(CertStudio));
