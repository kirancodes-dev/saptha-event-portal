/* The certificate studio (UPG-814): who signs the event's certificates, without leaving the
 * editor, and signatures as pictures of their own. The window that cleans a photo or takes a
 * drawn signature is signature.js; the names are kept with the event (services_signatories).
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS, S = CS.state, MOST = 3;

  const people = () => CS.data.signs || [];

  /* The names as the server has them now, on the page at once */
  function use(signs) {
    CS.data.signs = signs;
    CS.page.show({people: signs});
    CS.pop.refresh();
    CS.emit('signers');
  }

  /* The colour of the page where the signatures stand, to see the ink on */
  async function ground() {
    const item = S.doc.items.find(i => i.t === 'signs' && !i.hide), [w, high] = CS.doc.size(S.doc);
    try { return await CS.behind(item || {x: w / 4, y: high * 0.75, w: w / 2, h: high * 0.12}); } catch (error) { return ''; }
  }

  async function edit(one) {
    const done = await SignaturePad.person({title: one ? 'Change who signs' : 'Add who signs', name: one && one.name, role: one && one.title,
      image: one && one.image, page: await ground(), save: async given => {
        const form = new FormData();
        form.append('name', given.name);
        form.append('title', given.title);
        if (given.blob) form.append('signature', given.blob, 'signature.png');
        const {ok, data} = await CS.post(one ? `${CS.data.urls.signs}/${one.id}` : CS.data.urls.signs, form);
        if (ok) use(data.signs);
        return ok ? '' : data.error || 'That did not work. Try again.';
      }});
    if (!done) return;
    if (!S.doc.items.some(i => i.t === 'signs' && !i.hide)) CS.addNeed('Signatures');
    CS.say(one ? 'Changed. New certificates get it.' : 'Added to this event.');
  }

  async function remove(one) {
    const sure = await CS.ask({title: `Remove ${one.name}?`, text: 'New certificates of this event will not have this signature. Those already made keep it.',
      choices: [[false, 'Cancel'], [true, 'Remove', 'danger']]});
    if (!sure) return;
    const {ok, data} = await CS.post(`${CS.data.urls.signs}/${one.id}/delete`);
    if (ok) use(data.signs); else CS.say(data.error);
  }

  async function forward(n) {
    const ids = people().map(one => one.id);
    ids.splice(n - 1, 0, ids.splice(n, 1)[0]);
    const {ok, data} = await CS.post(`${CS.data.urls.signs}/order`, {ids});
    if (ok) use(data.signs); else CS.say(data.error);
  }

  function row(one, n) {
    const tool = (label, sign, run, key) => CS.ui.button({label, icon: sign, text: false, look: 'quiet', key: `signer-${key}-${one.id}`, run});
    return h('li', {class: 'cs-signer'}, h('span', {class: 'cs-signer__pic'}, one.image ? h('img', {src: one.image, alt: ''}) : icon('fa-signature')),
      h('span', {class: 'cs-signer__who'}, h('strong', {text: one.name}), h('small', {text: one.title})),
      n ? tool(`Put ${one.name} before`, 'fa-arrow-up', () => forward(n), 'up') : null,
      tool(`Change ${one.name}`, 'fa-pen', () => edit(one), 'edit'), tool(`Remove ${one.name}`, 'fa-trash', () => remove(one), 'remove'));
  }

  /* What stands in the window "Who signs" */
  function rows() {
    if (!CS.data.event) return [CS.ui.note('These are example names. Open this design from an event to choose who signs.')];
    const all = people();
    return [all.length ? h('ul', {class: 'cs-signers'}, all.map(row)) : CS.ui.note('Nobody signs yet. Add a name, a title and a signature.'),
      all.length < MOST ? CS.ui.button({label: 'Add who signs', icon: 'fa-plus', look: all.length ? '' : 'main', key: 'signer-add',
        run: () => edit(null)}) : null,
      CS.ui.note('Up to three people. They sign every certificate of this event.')];
  }

  /* A signature as a picture of its own, for a design without an event or somebody extra */
  async function picture(given) {
    const blob = await SignaturePad.open(Object.assign({page: await ground()}, given));
    if (blob) CS.pictures.upload([new File([blob], 'Signature.png', {type: 'image/png'})], {insert: true, use: 'signature'});
  }

  CS.signers = {
    rows, edit,
    draw: () => picture({draw: true}),
    from: async asset => picture({file: await (await fetch(asset.url, {credentials: 'same-origin'})).blob()}),
    /* The check names somebody whose signature can't be seen */
    fix(text) {
      const one = people().find(each => text.includes(`The signature of ${each.name} `)) || people()[0];
      if (one) edit(one);
    }
  };
}(CertStudio));
