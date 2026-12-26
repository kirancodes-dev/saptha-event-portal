/* The certificate studio (UPG-801): the page with a person's designs and the templates
 * (templates/certificates/studio_home.html). Open, rename, copy, share and delete a design,
 * or begin a new one.
 */
(function (CS) {
  'use strict';

  const {h, icon, $} = CS;
  let home, asked = {q: '', whose: ''};

  const opens = query => (home.event ? `/certificates/events/${encodeURIComponent(home.event.id)}/designer${query}` : null);
  const url = d => `${home.urls.designs}/${d.id}`;
  const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  // ── The designs ───────────────────────────────────────────────────────────

  function tile(d) {
    const picture = h('img', {src: d.thumb, alt: '', loading: 'lazy', decoding: 'async'});
    picture.addEventListener('error', () => picture.replaceWith(icon('fa-certificate')));
    const about = [d.mine ? '' : `By ${d.by || 'somebody else'}`, `Changed ${CS.when(d.updated)}`].filter(Boolean).join(' · ');
    return h('li', {class: `cs-design cs-design--${d.page}`, data: {design: d.id}},
      h('a', {class: 'cs-design__pic', href: d.url, 'aria-label': `Open ${d.name}`, tabindex: '-1'}, picture),
      h('div', {class: 'cs-design__foot'}, h('div', {class: 'cs-design__words'}, h('a', {class: 'cs-design__name', href: d.url, text: d.name}),
        h('p', {text: about}), d.shared ? h('p', {class: 'cs-design__shared'}, icon('fa-users'), 'Everyone who makes certificates can use it') : null),
      h('button', {type: 'button', class: 'cs-x', 'aria-label': `More for ${d.name}`, 'aria-expanded': 'false', data: {key: `more-${d.id}`},
        on: {click: e => more(d, e.currentTarget)}}, icon('fa-ellipsis-vertical'))));
  }

  function more(d, button) {
    CS.menu.at(button, d.name, [{label: 'Open', icon: 'fa-pen', run: () => { location.href = d.url; }},
      {label: 'Rename', icon: 'fa-i-cursor', off: !d.mine, run: () => rename(d)},
      {label: 'Make a copy', icon: 'fa-clone', run: () => copy(d)},
      {label: d.shared ? 'Stop sharing' : 'Share with everyone', icon: d.shared ? 'fa-user-lock' : 'fa-users', off: !(home.can_share && (d.mine || d.shared)),
        run: () => share(d)}, null,
      {label: 'Delete', icon: 'fa-trash', danger: true, off: !d.mine, run: () => remove(d)}], {side: 'end'});
  }

  function show() {
    const rows = home.designs.filter(d => (!asked.q || CS.finds(`${d.name} ${d.by}`, asked.q))
      && (!asked.whose || (asked.whose === 'mine' ? d.mine : d.shared)));
    const box = $('[data-designs]');
    if (rows.length) box.replaceChildren(h('ul', {class: 'cs-designs'}, rows.map(tile)));
    else box.replaceChildren(h('div', {class: 'cs-none'}, icon('fa-certificate'), h('p', {text: home.designs.length
      ? 'No design has that name.' : 'The designs you make are kept here. Begin with an empty page above or a template below.'})));
  }

  function finder() {
    const box = $('[data-find]'), both = home.designs.some(d => d.shared) && home.designs.some(d => d.mine);
    const parts = [];
    if (both) parts.push(CS.ui.choice({label: 'Whose designs', value: '', options: [['', 'All'], ['mine', 'Mine'], ['shared', 'Shared']],
      change: value => { asked.whose = value; show(); }}));
    if (home.designs.length > 6) parts.push(CS.ui.search({label: 'Search designs', input: value => { asked.q = value; show(); }}));
    box.replaceChildren(...parts);
  }

  // ── What can be done with one ─────────────────────────────────────────────

  const nameField = value => h('input', {type: 'text', class: 'cs-input', value, maxlength: '80', 'aria-label': 'Name', autocomplete: 'off'});

  async function rename(d) {
    const field = nameField(d.name);
    const answer = await CS.ask({title: 'Rename this design', body: field, choices: [['no', 'Leave it'], ['yes', 'Rename', 'main']]});
    const name = field.value.trim();
    if (answer !== 'yes' || !name || name === d.name) return;
    const {ok, data} = await CS.post(url(d), {rev: d.rev, name});
    if (!ok) { CS.say(data.conflict ? 'Somebody changed this design just now. Load this page again first.' : data.error); return; }
    Object.assign(d, {name, rev: data.rev});
    show();
    CS.say('Renamed.');
  }

  async function copy(d) {
    const {ok, data} = await CS.post(`${url(d)}/copy`, Object.assign({name: `${d.name} (copy)`.slice(0, 80)}, home.event ? {event: home.event.id} : {}));
    if (!ok) { CS.say(data.error); return; }
    const query = home.event ? `?event=${encodeURIComponent(home.event.id)}` : '', fresh = await CS.get(`${home.urls.designs}${query}`);
    if (fresh.ok) home.designs = fresh.data.designs;
    show();
    CS.say(`A copy is in your designs: ${data.name}.`, ['Open it', () => { location.href = opens(`?design=${data.id}`) || home.urls.open + data.id; }]);
  }

  async function share(d) {
    const on = !d.shared;
    if (on) {
      const sure = await CS.ask({title: `Share “${d.name}”?`, text: 'Everyone who makes certificates can open it and use a copy. '
        + 'Only you can change this one.', choices: [['no', 'Not now'], ['yes', 'Share it', 'main']]});
      if (sure !== 'yes') return;
    }
    const {ok, data} = await CS.post(`${url(d)}/share`, {on});
    if (!ok) { CS.say(data.error); return; }
    d.shared = data.shared;
    show();
    finder();
    CS.say(on ? 'Shared.' : 'Only you see it now.');
  }

  async function remove(d) {
    const sure = await CS.ask({title: `Delete “${d.name}”?`, text: 'It can’t be brought back. Certificates and events that use it keep it as it is.',
      choices: [['no', 'Keep it'], ['yes', 'Delete', 'danger']]});
    if (sure !== 'yes') return;
    const {ok, data} = await CS.post(`${url(d)}/delete`);
    if (!ok) { CS.say(data.error); return; }
    home.designs = home.designs.filter(one => one !== d);
    show();
    finder();
    CS.say('Deleted.');
  }

  // ── Starting ──────────────────────────────────────────────────────────────

  async function templates() {
    const box = $('[data-templates]');
    let all = {templates: [], shelves: [], styles: []};
    try { all = await CS.file(home.files.templates); } catch (error) { CS.say("The templates couldn't load. Check the connection."); }
    box.replaceChildren();
    CS.gallery(box, {list: all.templates, shelves: all.shelves, styles: all.styles, thumbs: home.files.thumbs, event: home.event, past: true, choose: t => {
      const id = encodeURIComponent(t.id);
      location.href = opens(`?template=${id}`) || `${home.urls.new}?template=${id}`;
    }});
    if (all.templates.length) $('[data-template-count]').textContent = count(all.templates.length, 'template', 'templates');
  }

  function start() {
    const kept = $('#studio-home');
    if (!kept) return;
    home = JSON.parse(kept.textContent);
    finder();
    show();
    templates();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
}(CertStudio));
