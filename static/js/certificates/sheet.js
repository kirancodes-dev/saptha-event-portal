/* The check's contact sheet (UPG-805): every certificate that will be made, drawn here by
 * the same engine that prints them (certstudio/draw.js). Only those on the screen are
 * drawn, so 500 stay quick. A kind printed on a built-in page or an uploaded picture has
 * its names here, and the server draws the one that is opened.
 */
(function () {
  'use strict';

  const page = window.CertificatePage, sheet = page && page.$('[data-sheet]');
  if (!sheet) return;
  const {$, all, h} = page, AT_ONCE = 60;
  const list = $('[data-sheet-list]'), says = $('[data-sheet-says]'), more = $('[data-sheet-more]');
  const search = $('#sheet-q'), wrong = $('#sheet-wrong'), large = $('[data-large]');
  let data = null, draw = null, shown = [], count = 0, open = -1;
  sheet.hidden = false;

  const doc = person => data.kinds[person.kind].doc;
  const values = person => Object.assign({}, data.kinds[person.kind].values, person.values);
  const flat = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

  function picture(person) {
    const [w, tall] = CertDraw.PAGES[doc(person).page];
    const svg = document.createElementNS(CertDraw.SVG, 'svg');
    svg.setAttribute('viewBox', `0 0 ${w} ${tall}`);
    svg.setAttribute('aria-hidden', 'true');
    svg.append(...draw.page(doc(person), {values: values(person), people: data.drawing.signs, qr: data.drawing.qr})
      .map(CertDraw.dom));
    return svg;
  }

  // A picture is there while it is on or near the screen
  const near = new IntersectionObserver(seen => seen.forEach(({isIntersecting, target}) => {
    if (!isIntersecting) target.replaceChildren();
    else if (!target.firstChild) target.append(picture(shown[target.dataset.nth]));
  }), {rootMargin: '300px'});

  function card(person, nth) {
    const kind = data.kinds[person.kind], look = person.problems.length > 0;
    const face = h('span', {class: 'ci-face', 'data-nth': nth});
    if (kind.doc) {
      const [w, tall] = CertDraw.PAGES[kind.doc.page];
      face.style.aspectRatio = `${w} / ${tall}`;
      near.observe(face);
    } else {
      face.classList.add('ci-face--name');
      face.textContent = person.name;
    }
    return h('li', {}, h('button', {type: 'button', class: `ci-one${look ? ' ci-one--look' : ''}`,
        on: {click: () => enlarge(nth)}},
      face, h('span', {class: 'ci-one__name', text: person.name}),
      h('span', {class: 'ci-one__kind', text: look ? `${kind.title}, to look at` : kind.title})));
  }

  function next() {
    const to = Math.min(count + AT_ONCE, shown.length);
    list.append(...shown.slice(count, to).map((person, n) => card(person, count + n)));
    count = to;
    more.hidden = count >= shown.length;
    more.textContent = `Show ${Math.min(AT_ONCE, shown.length - count)} more`;
  }

  function choose() {
    const q = flat(search.value.trim());
    shown = data.people.filter(p => (!q || flat(p.name).includes(q))
      && (!wrong || !wrong.checked || p.problems.length));
    near.disconnect();
    list.replaceChildren();
    count = 0;
    next();
    says.textContent = shown.length === data.people.length ? 'Choose one to see it large.'
      : shown.length ? `${shown.length} of ${data.people.length}` : 'No certificate fits this.';
  }

  function enlarge(nth) {
    const person = shown[nth], place = $('[data-large-page]');
    if (!person) return;
    open = nth;
    $('[data-large-name]').textContent = person.name;
    $('[data-large-kind]').textContent = `${data.kinds[person.kind].title}, ${nth + 1} of ${shown.length}`;
    all('[data-large-step]').forEach(button => { button.disabled = !shown[nth + Number(button.dataset.largeStep)]; });
    if (doc(person)) {
      place.replaceChildren(picture(person));
    } else {
      const image = h('img', {alt: `The certificate of ${person.name}`});
      const wait = h('p', {class: 'ci-note', role: 'status', text: 'Drawing it…'});
      image.addEventListener('load', () => wait.remove());
      image.addEventListener('error', () => {
        image.remove();
        wait.textContent = "It couldn't be drawn. Open the page again.";
      });
      place.replaceChildren(wait, image);
      image.src = `${sheet.dataset.picture}?pair=${encodeURIComponent(person.pair)}`;
    }
    if (!large.open) large.showModal();
  }

  async function load() {
    says.textContent = 'Drawing the certificates…';
    try {
      data = await page.ask(sheet.dataset.sheet);
      const drawn = Object.values(data.kinds).map(kind => kind.doc).filter(Boolean);
      if (drawn.length) {
        const fonts = await page.ask(data.drawing.files.fonts);
        draw = CertDraw.create({fonts, logos: data.drawing.logos, ownFonts: data.drawing.ownFonts,
          assetUrl: id => data.drawing.assets + encodeURIComponent(id)});
        const letters = Array.from(new Set(data.people.flatMap(p => Object.values(values(p))).join(''))).join('');
        await Promise.all(drawn.map(one => draw.loadFonts(one, {all: letters})));
      }
      choose();
      if (page.changed) says.textContent = 'With the names as you corrected them.';
    } catch (error) {
      says.replaceChildren(`${error.message} `, h('button', {type: 'button', class: 'btn btn-sm btn-outline-primary',
        text: 'Try again', on: {click: load}}));
    }
  }
  page.sheetAgain = () => { if (data) load(); };

  search.addEventListener('input', () => { if (data) choose(); });
  if (wrong) wrong.addEventListener('change', () => { if (data) choose(); });
  more.addEventListener('click', next);
  $('[data-large-close]').addEventListener('click', () => large.close());
  large.addEventListener('click', event => { if (event.target === large) large.close(); });
  large.addEventListener('keydown', event => {
    const step = {ArrowLeft: -1, ArrowRight: 1}[event.key];
    if (step) enlarge(open + step);
  });
  all('[data-large-step]').forEach(button => button.addEventListener('click',
    () => enlarge(open + Number(button.dataset.largeStep))));

  // The sheet is read when somebody comes near it; one behind the bar with the steps can wait
  const coming = new IntersectionObserver(seen => {
    if (!seen.some(one => one.isIntersecting)) return;
    coming.disconnect();
    load();
  }, {rootMargin: '-160px 0px 600px'});
  coming.observe(sheet);
}());
