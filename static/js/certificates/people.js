/* People from a list (UPG-805): pasted text, an Excel or a CSV file becomes a list with what
 * is wrong with each row, and is put right here before anything is saved. The server
 * reads and checks every list (services_certificate_lists, services_certificate_people);
 * this shows its answer and sends the rows back.
 */
(function () {
  'use strict';

  const page = window.CertificatePage, root = page && page.$('[data-people-list]');
  if (!root) return;
  const {$, all, h, ask} = page, AT_ONCE = 100;
  const start = $('[data-list-start]'), seen = $('[data-list-seen]'), wrong = $('[data-list-error]');
  const paste = $('#list-text'), chosen = $('#list-file'), usual = $('#list-kind');
  const FIELDS = JSON.parse($('#list-fields').textContent);
  const LABEL = Object.fromEntries(FIELDS.map(([k, v]) => [k, v[0]]));
  const LONGEST = Object.fromEntries(FIELDS.map(([k, v]) => [k, v[1]]));
  const KINDS = Object.fromEntries(Array.from(usual.options, o => [o.value, o.textContent]));
  const FIRST = ['stop', 'look', 'skip', 'ready', 'out'];
  let list = null, asked = 0;
  start.hidden = false;

  page.unsaved = () => Boolean(list);
  addEventListener('beforeunload', event => { if (list) event.preventDefault(); });
  const people = n => `${n.toLocaleString('en-IN')} ${n === 1 ? 'person' : 'people'}`;
  const count = state => list.rows.filter(row => row.state === state).length;
  const button = (text, does, look) => h('button', {type: 'button',
    class: `btn btn-sm ${look || 'btn-outline-secondary'}`,
    text, on: {click: does}});

  function say(error) {
    wrong.textContent = error ? error.message : '';
    wrong.hidden = !error;
  }

  /* One question at a time: an answer that comes after a newer question is left out */
  async function from(url, body) {
    const mine = asked += 1;
    root.setAttribute('aria-busy', 'true');
    try {
      const said = await ask(`${page.address}/${url}`, body);
      if (mine !== asked) return null;
      say(null);
      return said;
    } catch (error) {
      if (mine === asked) say(error);
      return null;
    } finally {
      if (mine === asked) root.removeAttribute('aria-busy');
    }
  }

  // ── Reading a list ────────────────────────────────────────────────────────
  async function read(file, sheet) {
    const form = new FormData();
    if (file) form.append('file', file);
    else form.append('text', paste.value);
    form.append('kind', usual.value);
    form.append('sheet', sheet || '');
    const look = $('[data-list-look]');
    look.disabled = true;
    const said = await from('people/read', form);
    look.disabled = false;
    chosen.value = '';
    if (!said) return;
    list = {file, table: said.table, source: file ? file.name : 'pasted names', only: false, shown: AT_ONCE};
    take(said);
    seen.scrollIntoView({block: 'nearest'});
  }

  /* A list as the server read it: what needs somebody stands first */
  function take(said) {
    list.rows = said.rows;
    const weight = n => FIRST.indexOf(said.rows[n].state);
    list.order = said.rows.map((row, n) => n).sort((a, b) => weight(a) - weight(b) || a - b);
    draw();
  }

  const back = row => Object.assign({}, row, {cert_type: row.usual ? '' : row.cert_type});

  async function again() {
    const said = await from('people/check', {people: list.rows.map(back), kind: usual.value});
    if (!said || !list) return;
    const before = list.rows.map(row => JSON.stringify(row));
    list.rows = said.rows;
    all('[data-row]', seen).forEach(old => {
      const n = Number(old.dataset.row);
      if (JSON.stringify(list.rows[n]) === before[n] && !old.dataset.changed) return;
      const field = old.contains(document.activeElement) && document.activeElement.name;
      const fresh = one(n, old.dataset.open);
      old.replaceWith(fresh);
      if (field && $(`[name="${field}"]`, fresh)) $(`[name="${field}"]`, fresh).focus();
    });
    top();
  }

  // ── One row ───────────────────────────────────────────────────────────────
  function set(n, values) {
    Object.assign(list.rows[n], values);
    if ('cert_type' in values) list.rows[n].usual = false;
    const shown = $(`[data-row="${n}"]`, seen);
    if (shown) shown.dataset.changed = '1';
    again();
  }

  function input(n, field) {
    const row = list.rows[n], id = `row-${n}-${field}`;
    const bad = row.problems.some(p => p.field === field && p.level === 'stop');
    const changed = event => set(n, {[field]: event.target.value});
    let box;
    if (field === 'cert_type') {
      box = h('select', {class: 'form-select form-select-sm', id, name: field, on: {change: changed}},
        !KINDS[row.cert_type] && h('option', {value: row.cert_type, text: 'Choose one'}),
        ...Object.entries(KINDS).map(([value, text]) => h('option', {value, text})));
      box.value = row.cert_type;
    } else {
      box = h('input', {class: 'form-control form-control-sm', id, name: field, maxlength: LONGEST[field],
        autocomplete: 'off',
        on: {change: changed}});
      box.value = row[field] === null || row[field] === undefined ? '' : row[field];
    }
    if (bad) box.setAttribute('aria-invalid', 'true');
    return h('div', {}, h('label', {class: 'form-label', for: id, text: LABEL[field]}), box);
  }

  function problem(n, p) {
    const line = h('li', {class: `ci-said ci-said--${p.level}`}, h('span', {text: p.text}));
    if (p.better) {
      line.append(button(p.code === 'registered' ? 'Yes, the same person' : `Write “${p.better}”`,
        () => set(n, {[p.field]: p.better}), 'btn-outline-primary'));
    }
    if (p.code === 'same_name') {
      line.append(button('They are two people', () => set(n, {twin: true}), 'btn-outline-primary'));
    }
    return line;
  }

  function one(n, open) {
    const row = list.rows[n], out = row.state === 'out', known = KINDS[row.cert_type];
    const need = row.problems.filter(p => p.level === 'stop').map(p => p.field);
    const fields = open ? ['name', 'email', 'usn', 'cert_type', ...FIELDS.map(([k]) => k).filter(k => (k === 'position'
      ? ['winner', 'runner_up', 'position'].includes(row.cert_type) || need.includes(k)
      : !['name', 'email', 'usn', 'cert_type'].includes(k) && (row[k] || need.includes(k))))]
      : Array.from(new Set(need));
    const rest = FIELDS.map(([k]) => k).filter(k => !['name', 'cert_type', 'position'].includes(k) && row[k])
      .map(k => row[k]);
    const kind = known ? `${known}${row.position ? ` (${row.position})` : ''}` : '';
    return h('li', {class: `ci-row ci-row--${row.state}`, 'data-row': n, 'data-open': open ? '1' : false},
      h('span', {class: 'ci-row__line', text: row.line, title: `Line ${row.line} of the list`}),
      h('div', {class: 'ci-row__who'}, h('strong', {text: row.name || 'No name'}),
        h('span', {class: 'ci-note', text: out ? 'Left out' : [kind, ...rest].filter(Boolean).join(' · ')})),
      h('div', {class: 'ci-row__do'},
        !out && button(open ? 'Close' : 'Edit', () => $(`[data-row="${n}"]`, seen).replaceWith(one(n, !open))),
        row.state !== 'skip' && button(out ? 'Put back' : 'Leave out', () => set(n, {out: !out}))),
      !out && row.problems.length > 0 && h('ul', {class: 'ci-row__said'}, ...row.problems.map(p => problem(n, p))),
      !out && fields.length > 0 && h('div', {class: 'ci-row__edit'}, ...fields.map(field => input(n, field))));
  }

  // ── The whole list ────────────────────────────────────────────────────────
  function columns() {
    const {headings, match, rows} = list.table;
    if (match.length < 2 && match[0] === 'name') return null;
    const named = match.filter(Boolean).map(k => LABEL[k]).join(', ');
    return h('details', {class: 'ci-fold', open: !match.includes('name')},
      h('summary', {
        text: match.includes('name') ? `Columns found: ${named}. Not right?` : 'Which column has the names?',
      }),
      h('p', {class: 'ci-note', text: 'Choose what each column is. The rows are then read once more.'}),
      h('div', {class: 'ci-columns'}, ...match.map((field, n) => {
        const box = h('select', {class: 'form-select form-select-sm', id: `column-${n}`, on: {change: async event => {
          list.table.match[n] = event.target.value;
          const said = await from('people/check', {table: list.table, kind: usual.value});
          if (said && list) take(said);
        }}}, h('option', {value: '', text: 'Leave this column out'}),
          ...FIELDS.map(([value, [text]]) => h('option', {value, text})));
        box.value = field;
        const like = rows.map(row => row[n]).filter(Boolean).slice(0, 2).join(', ');
        return h('div', {},
          h('label', {class: 'form-label', for: `column-${n}`, text: headings[n] || `Column ${n + 1}`}), box,
          h('span', {class: 'ci-note', text: like && `like ${like.slice(0, 60)}`}));
      })));
  }

  function sheets() {
    if (list.table.sheets.length < 2) return null;
    const box = h('select', {class: 'form-select form-select-sm', id: 'list-sheet',
      on: {change: event => read(list.file, event.target.value)}},
      ...list.table.sheets.map(name => h('option', {value: name, text: name})));
    box.value = list.table.sheet;
    return h('div', {class: 'ci-line'}, h('div', {},
      h('label', {class: 'form-label', for: 'list-sheet', text: 'Sheet of the file'}), box));
  }

  /* What stands above and below the rows; it changes with every row put right */
  function top() {
    const stop = count('stop'), look = count('look'), skip = count('skip') + count('out'), go = count('ready') + look;
    const shout = list.rows.map((row, n) => [n, row.problems.find(p => p.code === 'capitals')])
      .filter(([n, p]) => p && !list.rows[n].out);
    $('[data-sum]', seen).replaceChildren(
      h('span', {class: 'se-badge se-badge--success', text: `${go - look} ready`}),
      stop ? h('span', {class: 'se-badge se-badge--danger', text: `${stop} to put right`}) : '',
      look ? h('span', {class: 'se-badge se-badge--warning', text: `${look} to look at`}) : '',
      skip ? h('span', {class: 'se-badge se-badge--neutral', text: `${skip} left out`}) : '');
    $('[data-for-all]', seen).replaceChildren(
      shout.length > 1 ? button(`Write all ${shout.length} names properly`, () => {
        shout.forEach(([n, p]) => { list.rows[n].name = p.better; });
        again();
      }, 'btn-outline-primary') : '',
      stop ? button(`Leave out the ${stop} with mistakes`, () => {
        list.rows.forEach(row => { if (row.state === 'stop') row.out = true; });
        again();
      }) : '',
      list.only || (stop + look && go) ? button(list.only ? 'Show everybody' : 'Show only those to look at', () => {
        list.only = !list.only;
        draw();
      }) : '');
    const save = $('[data-save]', seen);
    save.textContent = go ? `Add ${people(go)}` : 'Nobody to add';
    save.disabled = Boolean(stop) || !go;
    $('[data-save-says]', seen).textContent = !stop ? 'Their certificates are checked and made with all the others.'
      : stop === 1 ? 'One row needs you first: put it right, or leave it out.'
        : `${stop} rows need you first: put them right, or leave them out.`;
  }

  function rows() {
    const which = list.order.filter(n => !list.only || !['ready'].includes(list.rows[n].state));
    const left = which.length - list.shown;
    $('[data-rows]', seen).replaceChildren(...which.slice(0, list.shown).map(n => one(n)));
    const more = $('[data-more-rows]', seen);
    more.hidden = left <= 0;
    more.textContent = `Show ${Math.min(left, AT_ONCE)} more of ${which.length}`;
  }

  function draw() {
    seen.replaceChildren(...[
      h('div', {class: 'ci-seen__top'},
        h('h4', {text: `${people(list.rows.length)} in ${list.file ? list.file.name : 'your list'}`}),
        h('div', {class: 'ci-sum', 'data-sum': true, role: 'status'})),
      ...list.table.notes.map(text => h('p', {class: 'ci-note', text})),
      sheets(), columns(),
      h('div', {class: 'ci-actions', 'data-for-all': true}),
      h('ul', {class: 'ci-rows', 'data-rows': true}),
      h('button', {type: 'button', class: 'btn btn-outline-primary', 'data-more-rows': true,
        on: {click: () => { list.shown += AT_ONCE; rows(); }}}),
      h('div', {class: 'ci-save'},
        h('button', {type: 'button', class: 'btn btn-primary', 'data-save': true, on: {click: save}}),
        h('button', {type: 'button', class: 'btn btn-link', text: 'Start again', on: {click: close}}),
        h('span', {class: 'ci-note', 'data-save-says': true})),
    ].filter(Boolean));
    seen.hidden = false;
    start.hidden = true;
    rows();
    top();
  }

  function close() {
    list = null;
    asked += 1;
    say(null);
    seen.replaceChildren();
    seen.hidden = true;
    start.hidden = false;
    paste.focus();
  }

  async function save(event) {
    event.target.disabled = true;
    try {
      await ask(`${page.address}/people`, {people: list.rows.map(back), kind: usual.value, source: list.source});
      list = null;
      location.hash = 'people';
      location.reload();
    } catch (error) {
      if (error.said && error.said.checked) take(error.said.checked);
      say(error);
      event.target.disabled = false;
      wrong.scrollIntoView({block: 'center'});
    }
  }

  // ── Starting ──────────────────────────────────────────────────────────────
  $('[data-list-look]').addEventListener('click', () => read());
  chosen.addEventListener('change', () => { if (chosen.files[0]) read(chosen.files[0]); });
  root.addEventListener('dragover', event => {
    if (!Array.from(event.dataTransfer.types).includes('Files')) return;
    event.preventDefault();
    root.classList.add('is-over');
  });
  ['dragleave', 'drop'].forEach(kind => root.addEventListener(kind, () => root.classList.remove('is-over')));
  root.addEventListener('drop', event => {
    if (!event.dataTransfer.files.length) return;
    event.preventDefault();
    read(event.dataTransfer.files[0]);
  });
}());
