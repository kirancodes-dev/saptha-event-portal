/* The certificate studio (UPG-801): saving. Work is never lost: every change goes into this
 * browser's memory at once and to the server about three seconds later; a design becomes a
 * record with its first real change; and when somebody else saved in between, the person
 * decides what happens.
 */
(function (CS) {
  'use strict';

  const WAIT = 3000, AGAIN = 12000, BEACON = 60000;      // a request that outlives the page may hold 64 KB
  let running = null, stopped = false, retry = 0, savedDoc = null, savedName = '';

  const save = CS.save = {
    id: null, rev: 0, name: '', at: null, state: 'new', shared: false, mine: true,

    start(design) {
      const own = design && design.id && design.can_edit !== false;
      Object.assign(save, {id: own ? design.id : null, rev: own ? design.rev : 0, at: null, mine: !design || design.mine !== false,
        shared: Boolean(own && design.shared), from: design && design.id && !own ? design.id : null,
        name: (design && design.name) || firstName(), state: own ? 'saved' : 'new'});
      savedDoc = CS.state.doc;
      savedName = save.name;
      CS.on('doc', change => { if (!change.live && !change.start) touched(); });
      window.addEventListener('pagehide', () => save.leave());
      document.addEventListener('visibilitychange', () => { if (document.hidden) save.leave(); });
      window.addEventListener('online', () => { if (save.dirty()) save.now(); });
      window.addEventListener('beforeunload', e => { if (save.dirty() && !keep.good) e.preventDefault(); });
      show();
      offer();
    },

    dirty: () => CS.state.doc !== savedDoc || save.name !== savedName,

    rename(name) {
      const next = name.trim().slice(0, 80) || save.name;
      if (next === save.name) return next;
      save.name = next;
      touched();
      return next;
    },

    /* Saves what there is now. {keep: true} also keeps it as a version. Gives true when it is on the server. */
    async now(more) {
      soon.stop();
      clearTimeout(retry);
      if (running) { await running; }
      if (stopped) return false;
      if (!save.dirty() && save.id && !(more && more.keep)) return true;
      if (!save.id && !(more && more.make) && !save.dirty()) return true;
      running = send(more || {});
      const done = await running;
      running = null;
      if (done && save.dirty()) soon();
      return done;
    },

    /* When the page is left: the last change still goes out */
    leave() {
      keep.now();
      if (!save.dirty() || stopped || running) return;
      soon.stop();
      const body = JSON.stringify(bodyOf({}));
      if (body.length < BEACON) running = send({}, {keepalive: true}).then(done => { running = null; return done; });
    },

    /* The design as it is on the server now, after a version was brought back */
    took(answer, doc) {
      Object.assign(save, {rev: answer.rev, at: new Date(), state: 'saved'});
      savedDoc = doc;
      show();
    }
  };

  const firstName = () => (CS.data.event ? `${CS.data.event.title} certificate`.slice(0, 80) : 'My certificate');
  const soon = CS.later(WAIT, () => save.now());
  const place = () => `draft:${save.id || `new:${CS.data.event ? `${CS.data.event.id}:${CS.data.kind}` : 'own'}`}`;

  const keep = CS.later(350, () => {
    keep.good = CS.memory.set(place(), {doc: CS.state.doc, name: save.name, rev: save.rev, at: Date.now()});
  });
  keep.good = true;

  function touched() {
    if (!save.dirty()) { asBefore(); return; }
    keep();
    if (save.state !== 'trouble') save.state = 'changed';
    show();
    if (!stopped) soon();
  }

  /* Undo and redo can lead back to what the server has: then nothing waits to be saved */
  function asBefore() {
    if (save.state !== 'changed') return;
    soon.stop();
    keep.stop();
    CS.memory.drop(place());
    save.state = save.id ? 'saved' : 'new';
    show();
  }

  const bodyOf = more => (save.id
    ? Object.assign({rev: save.rev, doc: CS.state.doc}, save.name !== savedName ? {name: save.name} : {}, more.keep ? {keep: true} : {},
      more.force ? {force: true} : {})
    : Object.assign({name: save.name, doc: CS.state.doc}, CS.data.event ? {event: CS.data.event.id, kind: CS.data.kind} : {}));

  async function send(more, how) {
    const doc = CS.state.doc, name = save.name, was = place(), making = !save.id;
    save.state = 'saving';
    show();
    const {ok, status, data} = await CS.post(making ? CS.data.urls.designs : `${CS.data.urls.designs}/${save.id}`, bodyOf(more), how);
    if (ok) {
      Object.assign(save, {rev: data.rev, at: new Date(), state: 'saved'}, making ? {id: data.id, mine: true} : {});
      savedDoc = doc;
      savedName = name;
      CS.memory.drop(was);
      if (making) moved();
      if (save.dirty()) keep();
      show();
      CS.emit('saved');
      return true;
    }
    if (status === 409 && data.conflict) { save.state = 'conflict'; show(); return conflict(data); }
    save.state = 'trouble';
    save.why = data.error;
    show();
    if (status === 404 && !making) { save.id = null; return gone(); }
    if (status === 401 || data.signed_out) CS.say(data.error || 'You are signed out. Sign in again in another tab.', ['Save now', () => save.now()]);
    else if (status === 0 || status >= 500) retry = setTimeout(() => save.now(), AGAIN);
    else CS.say(data.error || "The design couldn't be saved.", ['Try again', () => save.now()]);
    return false;
  }

  /* The design has an address of its own now, so that opening the page again finds it */
  function moved() {
    const event = CS.data.event;
    const url = event ? `/certificates/events/${event.id}/designer?kind=${encodeURIComponent(CS.data.kind)}&design=${save.id}`
      : `${CS.data.urls.open}${save.id}`;
    history.replaceState(null, '', url);
    if (save.from) CS.say('Your changes are in a copy of your own. The shared design stays as it was.');
    save.from = null;
  }

  // ── Somebody else saved it ────────────────────────────────────────────────

  async function conflict(data) {
    stopped = true;
    keep.now();
    const answer = await CS.ask({title: `${data.by || 'Somebody'} changed this design too`,
      text: `${data.by || 'Somebody'} saved it ${CS.when(data.at)}, after you opened it. What should happen with your changes?`,
      choices: [['over', 'Save over it', 'danger'], ['theirs', 'Use theirs'], ['copy', 'Keep mine as a copy', 'main']]});
    stopped = false;
    if (answer === 'over') { save.rev = data.rev; return send({force: true}); }
    if (answer === 'copy') {
      CS.memory.drop(place());
      Object.assign(save, {id: null, rev: 0, name: `${save.name} (my copy)`.slice(0, 80)});
      show();
      return send({});
    }
    if (answer === 'theirs') return theirs();
    save.state = 'conflict';                             // closed without an answer: asked again at the next save
    show();
    return false;
  }

  async function theirs() {
    const event = CS.data.event ? `?event=${encodeURIComponent(CS.data.event.id)}` : '';
    const {ok, data} = await CS.get(`${CS.data.urls.designs}/${save.id}${event}`);
    if (!ok) { CS.say(data.error); return false; }
    CS.state.change('Took the other version', () => data.doc);
    Object.assign(save, {rev: data.rev, name: data.name, at: new Date(), state: 'saved'});
    savedDoc = CS.state.doc;
    savedName = save.name;
    CS.memory.drop(place());
    keep.stop();
    soon.stop();
    show();
    CS.say('This is their version now. Undo brings yours back.');
    return true;
  }

  async function gone() {
    const answer = await CS.ask({title: 'This design was deleted', text: 'Somebody deleted it while you were working on it. '
      + 'Your version is still here. Keep it as a new design?', choices: [['no', 'Not now'], ['yes', 'Keep it', 'main']]});
    return answer === 'yes' ? send({}) : false;
  }

  // ── What the last visit left behind ───────────────────────────────────────

  function offer() {
    const kept = CS.memory.get(place());
    if (!kept || !kept.doc || CS.same(kept.doc, CS.state.doc) || !(kept.doc.items || []).length) { CS.memory.drop(place()); return; }
    const bar = CS.$('[data-restore]');
    CS.$('[data-restore-text]', bar).textContent = `Changes from ${CS.when(kept.at)} were not saved. Bring them back?`;
    bar.hidden = false;
    const answer = back => {
      bar.hidden = true;
      if (back) {
        if (kept.name) save.name = kept.name;
        CS.state.change('Brought back', () => kept.doc);
        CS.page.fit();
        CS.say('Your changes are back.');
      } else CS.memory.drop(place());
    };
    CS.act['restore-yes'] = () => answer(true);
    CS.act['restore-no'] = () => answer(false);
  }

  // ── What the top bar says ─────────────────────────────────────────────────

  function show() {
    const spot = CS.$('[data-saved-at]'), name = CS.$('[data-name]');
    const words = {new: 'Not saved yet', changed: 'Saving soon', saving: 'Saving', trouble: 'Not saved. Trying again',
      conflict: 'Not saved', saved: save.at ? `Saved at ${CS.clock(save.at)}` : 'Saved'}[save.state];
    if (spot.textContent !== words) spot.textContent = words;
    spot.dataset.state = save.state;
    spot.title = save.state === 'trouble' && save.why ? save.why : '';
    if (name !== document.activeElement) name.value = save.name;
    document.title = `${save.name} | SapthaEvent`;
  }

  CS.act.save = async () => {
    CS.text.close();
    const first = !save.id;                              // making the record keeps no version yet
    if (await save.now({keep: true, make: true}) && (!first || await save.now({keep: true}))) CS.say('Saved.');
  };
}(CertStudio));
