/* The certificate studio (UPG-801): starting. Reads what the page brought along, loads the
 * shapes, artwork and fonts, and wakes the parts in their order.
 */
(function (CS) {
  'use strict';

  const TITLES = {title_first: 'Title, first line', title_rest: 'Title, second line'};
  const byId = list => Object.fromEntries(list.map(one => [one.id, one]));
  const file = CS.file = url => fetch(url, {credentials: 'same-origin'}).then(answer => {
    if (!answer.ok) throw new Error(`${answer.status} ${url}`);
    return answer.json();
  });

  /* {shapes, art, artList, templates}; one missing file of artwork doesn't stop the rest. The event pictures
   * come without their drawings (p), which CS.need brings when they are first wanted. */
  CS.loadLibrary = async function (files) {
    const [fonts, shapes, templates, ...art] = await Promise.all([file(files.fonts), file(files.shapes),
      file(files.templates).catch(() => ({shelves: [], styles: [], templates: []})), ...[...files.art, files.pictures].map(url => file(url).catch(() => ({art: []})))]);
    const artList = art.flatMap(one => one.art);
    return {fonts, shapeList: shapes.shapes, shapes: byId(shapes.shapes), artList, art: byId(artList),
      templates: templates.templates, shelves: templates.shelves, styles: templates.styles};
  };

  /* The names of the artwork in a design */
  CS.artIn = d => d.items.flatMap(i => (i.t === 'art' || i.t === 'pattern' ? [i.art] : i.t === 'frame' && i.motif ? [i.motif.corner, i.motif.edge] : [])).filter(Boolean);

  const coming = new Map();

  /* The drawings of these event pictures; each is asked for once */
  CS.need = names => Promise.all(Array.from(new Set(names)).map(id => {
    const own = CS.library.art[id];
    if (!own || own.p) return null;
    if (!coming.has(id)) {
      coming.set(id, file(`${CS.data.files.picture}${encodeURIComponent(id)}.json`).then(one => { own.p = one.p; }));
      coming.get(id).catch(() => coming.delete(id));
    }
    return coming.get(id);
  }));

  CS.engineOf = (library, data) => CertDraw.create({fonts: library.fonts, shapes: library.shapes, art: library.art,
    missing: id => { CS.need([id]).then(() => CS.page.again()).catch(() => {}); }, logos: data.logos, ownFonts: data.ownFonts, assetUrl: id => `${data.urls.assets}/${id}`});

  /* A new design that begins with a template: not saved until something is changed or used */
  async function fromTemplate(data) {
    const row = data.template && CS.library.templates.find(t => t.id === data.template);
    if (!row) return null;
    try {
      const {doc} = await file(`${data.files.template}${encodeURIComponent(row.id)}.json`);
      await CS.need(CS.artIn(doc));
      return {id: null, rev: 0, name: row.n, doc};
    } catch (error) {
      CS.say("That template couldn't load, so this is an empty page.");
      return null;
    }
  }

  async function start() {
    const root = CS.$('[data-studio]');
    if (!root) return;                                   // the page with the designs uses only the loading above
    const data = CS.data = JSON.parse(CS.$('#studio-data').textContent);
    data.fields = data.fields.map(([key, label, example]) => [key, TITLES[key] || label, example]);
    CS.glyphs(root);
    try {
      CS.library = await CS.loadLibrary(data.files);
    } catch (error) {
      CS.$('[data-wait]').replaceChildren(CS.h('p', {text: "The editor couldn't load. Check the connection."}),
        CS.h('button', {type: 'button', class: 'cs-btn cs-btn--main', text: 'Try again', on: {click: () => location.reload()}}));
      return;
    }
    const design = data.design || await fromTemplate(data), doc = design ? design.doc : CS.doc.blank(data.page);
    const engine = CS.engineOf(CS.library, data);
    CS.state.start(doc);
    CS.page.start(engine, {values: Object.assign({}, data.values), people: data.signs, qr: data.qr});
    CS.marks.start();
    CS.pointer.start();
    CS.keys.start();
    CS.save.start(design);
    CS.emit('start');
    CS.page.fit();
    await Promise.race([CS.page.fonts(), new Promise(done => { setTimeout(done, 4000); })]);
    CS.page.again();
    CS.page.flush();
    root.classList.add('is-ready');
    CS.$('[data-wait]').remove();
    CS.emit('ready');
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
}(CertStudio));
