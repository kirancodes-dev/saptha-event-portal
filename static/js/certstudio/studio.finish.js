/* The certificate studio (UPG-801): the last steps. The preview with real names, printing an
 * event's certificates on this design, and taking a copy away as a PDF or a picture.
 */
(function (CS) {
  'use strict';

  const {h, icon, $} = CS;
  const S = CS.state;
  const PRINT = 3508 / 842;                              // an A4 page at 300 dots an inch
  const things = n => `${n} ${n === 1 ? 'thing' : 'things'}`;

  // ── Preview ───────────────────────────────────────────────────────────────

  /* The people of the event; without any, the example person and a very long name */
  function viewers() {
    const {people, values} = CS.data;
    if (people.length) return people;
    return [{label: `${values.name} (example)`, values},
      {label: 'A very long name', longest: true, values: Object.assign({}, values, {name: CS.longest()})}];
  }

  function preview() {
    CS.text.close();
    CS.pop.closeAll();
    const list = viewers(), longest = list.findIndex(one => one.longest), back = document.activeElement;
    let at = 0, from = null;
    const page = h('div', {class: 'cs-show__page'}), place = h('span', {class: 'cs-show__place', role: 'status'});
    const who = h('select', {class: 'cs-show__who', 'aria-label': 'Whose certificate'},
      list.map((one, n) => h('option', {value: String(n), text: one.label})));
    const press = (turn, label, sign, run) => h('button', {type: 'button', class: 'cs-show__btn', 'aria-label': label,
      title: label, data: {turn}, on: {click: run}}, icon(sign));
    const whole = () => (document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen()).catch(() => {});
    const box = h('dialog', {class: 'cs-show', 'aria-label': 'Preview', data: {show: ''}},
      h('header', {class: 'cs-show__head'},
        h('div', {class: 'cs-show__set'}, press('back', 'The person before', 'fa-chevron-left', () => go(at - 1)), who,
          press('next', 'The next person', 'fa-chevron-right', () => go(at + 1)), place),
        h('div', {class: 'cs-show__set'},
          longest >= 0 && list.length > 1 ? h('button', {type: 'button', class: 'cs-show__btn cs-show__btn--words',
            text: 'Longest name', data: {turn: 'longest'}, on: {click: () => go(longest)}}) : null,
          document.fullscreenEnabled ? press('whole', 'Full screen', 'fa-expand', whole) : null,
          press('close', 'Close the preview', 'fa-xmark', () => box.close()))), page);

    async function go(n) {
      at = (n + list.length) % list.length;
      const mine = at, one = list[at], context = {values: one.values, people: CS.data.signs, qr: CS.data.qr};
      who.value = String(at);
      place.textContent = list.length > 1 ? `${at + 1} of ${list.length}` : '';
      const paint = () => page.replaceChildren(CS.pictureOf(S.doc, context, `Certificate of ${one.values.name}`));
      paint();
      await CS.page.engine.loadFonts(S.doc, one.values);
      if (mine === at && box.isConnected) paint();       // a name in another script brings its own letters
    }

    page.addEventListener('pointerdown', e => { from = e.clientX; });
    page.addEventListener('pointerup', e => {
      const way = from === null ? 0 : e.clientX - from;
      from = null;
      if (Math.abs(way) > 40) go(at + (way < 0 ? 1 : -1));
    });
    who.addEventListener('change', () => go(Number(who.value)));
    box.addEventListener('keydown', e => {
      if (e.target === who || (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft')) return;
      e.preventDefault();
      go(at + (e.key === 'ArrowRight' ? 1 : -1));
    });
    box.addEventListener('close', () => {
      box.remove();
      if (back && back.isConnected) back.focus({preventScroll: true});
    });
    $('[data-studio]').append(box);
    box.showModal();
    go(0);
  }

  // ── Use this design ───────────────────────────────────────────────────────

  const nowOn = kind => `Now: ${(kind && kind.uses) || 'Built-in design'}`;

  /* Which certificates it is for, and what each kind is printed on today */
  function kindsForm() {
    const {kinds, kind} = CS.data, some = kinds.slice(1), chosen = new Set(some.some(k => k.key === kind) ? [kind] : []);
    let all = !chosen.size;
    const line = (input, title, text, more) => h('label', {class: 'cs-kind'}, input,
      h('span', {}, h('strong', {text: title}), h('small', {text})), more || null);
    const box = k => line(h('input', {type: 'checkbox', value: k.key, checked: chosen.has(k.key),
      on: {change: e => { if (e.target.checked) chosen.add(k.key); else chosen.delete(k.key); }}}), k.title, nowOn(k),
    k.own ? CS.ui.button({label: 'Use the one for all', act: 'unuse', run: e => unuse(k, e)}) : null);
    const list = h('div', {class: 'cs-kinds__some', role: 'group', 'aria-label': 'Kinds of certificates'}, some.map(box));
    const show = () => { list.hidden = all; };
    const way = (value, title, text) => line(h('input', {type: 'radio', name: 'cs-for', value: value ? 'all' : 'some',
      checked: all === value, on: {change: () => { all = value; show(); }}}), title, text);
    show();
    return {
      body: h('div', {class: 'cs-kinds'}, way(true, 'Every certificate of this event', some.map(k => k.title).join(', ')),
        way(false, 'Only some kinds', 'Winners or volunteers can have a design of their own'), list),
      chosen: () => (all ? ['all'] : [...chosen])
    };
  }

  /* A kind with a design of its own goes back to the one for all */
  async function unuse(kind, e) {
    e.preventDefault();
    const button = e.currentTarget, line = button.closest('label');
    button.disabled = true;
    const {ok, data} = await CS.post(CS.data.urls.unuse, {event: CS.data.event.id, kind: kind.key});
    if (!ok) { button.disabled = false; CS.say(data.error); return; }
    CS.data.kinds = data.kinds;
    $('small', line).textContent = nowOn(data.kinds.find(k => k.key === kind.key));
    button.remove();
  }

  function stopped(problems) {
    CS.check.open();
    CS.check.look();
    CS.say(`${things(problems.filter(p => p.level === 'stop').length)} to put right before it can be used.`);
  }

  const busy = (button, on) => { if (on) button.setAttribute('aria-busy', 'true'); else button.removeAttribute('aria-busy'); };

  async function use(button) {
    if (!CS.data.event || button.getAttribute('aria-busy') === 'true') return;
    CS.text.close();
    CS.pop.closeAll();
    busy(button, true);
    const problems = await CS.check.look();
    busy(button, false);
    if (!problems) { CS.say("The design couldn't be checked. Try again in a minute."); return; }
    if (problems.some(p => p.level === 'stop')) { stopped(problems); return; }
    const form = kindsForm(), more = problems.length;
    const answer = await CS.ask({title: 'Print the certificates on this design?', body: form.body,
      text: more ? `It can be used. ${things(more)} could be better.` : 'It is checked and ready to print.',
      choices: [...(more ? [['see', 'See what could be better']] : []), ['use', 'Use this design', 'main']]});
    if (answer === 'see') { CS.check.open(); CS.check.look(); return; }
    if (answer !== 'use') return;
    const kinds = form.chosen();
    if (!kinds.length) { CS.say('Choose at least one kind of certificate.'); return; }
    busy(button, true);
    await given(kinds);
    busy(button, false);
  }

  async function given(kinds) {
    if (!await CS.save.now({make: true, keep: true}) || !CS.save.id) return;
    const event = CS.data.event;
    const {ok, status, data} = await CS.post(CS.data.urls.use,
      {design: CS.save.id, event: event.id, kinds, rev: CS.save.rev});
    if (status === 422 && data.problems) { stopped(data.problems); return; }
    if (!ok) {
      CS.say(data.conflict ? `${data.by || 'Somebody'} changed this design just now. Open it again to see it.` : data.error);
      return;
    }
    CS.data.kinds = data.kinds;
    const names = data.kinds.filter(k => kinds.includes(k.key)).map(k => k.title).join(', '), n = data.made;
    const which = kinds[0] === 'all' ? `Every certificate of ${event.title}` : `These certificates of ${event.title} (${names})`;
    const kept = n ? ` ${n === 1 ? 'The one that is made already keeps the design it was' : `The ${n} that are made already keep the design they were`} made on.` : '';
    await CS.ask({title: 'This design is in use',
      text: `${which}${n ? ' made from now on' : ''} will look like this.${kept} After another change, press “Use this design” again.`,
      body: h('a', {class: 'cs-btn cs-btn--main cs-btn--wide cs-next', href: event.url, data: {issueLink: ''}},
        'Go on to the certificates', icon('fa-arrow-right')),
      choices: [['stay', 'Stay here']]});
  }

  // ── A copy to take away ───────────────────────────────────────────────────

  const fileName = end => `${CS.save.name.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'Certificate'}.${end}`;

  async function png() {
    CS.say('Making the picture');
    try {
      const canvas = await CS.canvasOf(S.doc, CS.page.context, PRINT);
      CS.download(await CS.blobOf(canvas, 'image/png'), fileName('png'));
      CS.say('The picture is in your downloads.');
    } catch (error) {
      CS.say("The picture couldn't be made. Check the connection and try again.");
    }
  }

  async function pdf(more) {
    CS.say('Making the PDF');
    const event = CS.data.event, body = Object.assign({doc: S.doc, values: CS.page.context.values},
      event ? {event: event.id, kind: CS.data.kind} : {}, more);
    const answer = await CS.postFile(CS.data.urls.proof, body).catch(() => null);
    if (answer && answer.ok) {
      CS.download(await answer.blob(), fileName('pdf'));
      CS.say('The PDF is in your downloads.');
      return;
    }
    const why = answer ? await answer.json().catch(() => ({})) : {};
    CS.say(why.error || "The PDF couldn't be made. Check the connection and try again.");
  }

  function downloads(el) {
    CS.text.close();
    const file = (label, sign, more) => ({label, icon: sign, act: 'export-pdf', run: () => pdf(more)});
    CS.menu.at(el, 'Download', [file('PDF, A4', 'fa-file-pdf', {}),
      file('PDF, A4 with a white edge', 'fa-print', {margin: true}), file('PDF, Letter', 'fa-file-pdf', {paper: 'letter'}),
      file('PDF, Letter with a white edge', 'fa-print', {paper: 'letter', margin: true}), null,
      {label: 'Picture (PNG)', icon: 'fa-image', act: 'export-png', run: png},
      {label: 'Design file, to keep or move', icon: 'fa-file-arrow-down', act: 'export-design', run: () => CS.act['export-design']()}], {side: 'end'});
  }

  Object.assign(CS.act, {preview, use, 'download-menu': downloads, 'export-png': png, 'export-pdf': () => pdf({})});
}(CertStudio));
