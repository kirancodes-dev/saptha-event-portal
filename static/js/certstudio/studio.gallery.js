/* The certificate studio (UPG-801, UPG-824): the templates to choose from. First come those for this event, the person's
 * favourites and a shelf for each kind of event; then topics, a search and filters. Cards are drawn as one scrolls.
 * The editor's panel and the page with the designs both show it.
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS;

  // ── Which colour a template is, as a person would say it ──────────────────

  const FAMILIES = [['blue', 'Blue', '#1f4fc4'], ['teal', 'Teal', '#0f8a8a'], ['green', 'Green', '#2a7d3f'], ['gold', 'Gold', '#c9a020'],
    ['orange', 'Orange', '#d9691e'], ['red', 'Red', '#b3232c'], ['pink', 'Pink', '#d13d84'], ['purple', 'Purple', '#6a3fb5'],
    ['dark', 'Black and grey', '#33363d']];

  const familyOf = function (hex) {
    const [r, g, b] = [1, 3, 5].map(n => parseInt(hex.slice(n, n + 2), 16) / 255), high = Math.max(r, g, b), low = Math.min(r, g, b);
    const span = high - low, light = (high + low) / 2;
    if (span < 0.09 || (light > 0.93 && span < 0.12)) return 'dark';
    const turn = high === r ? ((g - b) / span + 6) % 6 : high === g ? (b - r) / span + 2 : (r - g) / span + 4, hue = turn * 60;
    return [[14, 'red'], [36, 'orange'], [66, 'gold'], [160, 'green'], [198, 'teal'], [255, 'blue'], [292, 'purple'], [340, 'pink'],
      [361, 'red']].find(([end]) => hue < end)[1];
  };

  const words = text => String(text || '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);

  /* Every word that was typed begins a word of the text */
  CS.finds = function (text, typed) {
    const wanted = words(typed), has = words(text);
    return wanted.every(one => has.some(word => word.startsWith(one)));
  };

  // Words that say nothing about what an event is
  const PLAIN = new Set(['the', 'and', 'for', 'with', 'from', 'our', 'event', 'events', 'certificate', 'certificates', 'day', 'fest', 'annual',
    'national', 'state', 'level', 'inter', 'college', 'university', 'department', 'online', 'offline', 'general', 'other']);

  /* The templates (or elements) that share whole words with the event: those of its name first, then of what the organiser
   * said about it (the sport, the art form), then of its type, whose own topics count as well, then of its category; the
   * best first, at most `most`. Those made for this kind of certificate go before the others. What comes after "for" in a
   * name is often only who it is for ("AI for Engineers") and counts half. */
  const forEvent = CS.forEvent = function (list, event, kind, most) {
    if (!event) return [];
    const [title, ...whom] = String(event.title || '').split(/\bfor\b/i);
    const about = [[title, 100], [whom.join(' '), 50], [event.about, 60], ['', 10], [event.category, 1]].map(([text, worth]) => [
      new Set(words(text).filter(word => word.length > 1 && !PLAIN.has(word) && !/^\d+$/.test(word))), worth]);
    words(event.words).forEach(word => about[3][0].add(word));           // what its type is called: certstudio/shelves.py
    const topics = event.topics || [], made = kind && kind !== 'all' ? kind : 'participation';
    const worth = t => {
      const name = new Set(words(t.n)), has = new Set(words(`${t.k} ${t.n} ${t.cat || ''}`)), at = topics.indexOf(`${t.shelf}: ${t.topic}`);
      const sum = about.reduce((all, [wanted, each]) => all + Math.min(9, Array.from(wanted)
        .reduce((n, word) => n + (name.has(word) ? 1 : has.has(word) ? 0.6 : 0), 0)) * each, 0) + (at < 0 ? 0 : 6 - at);
      if (sum < 3) return sum;                                 // nothing but the event's wide category says it: after the topics
      return sum + (t.for && t.for.indexOf(made) >= 0 ? (t.for[0] === made ? 8 : 2) : 0);
    };
    return list.map((t, n) => ({t, n, s: worth(t)})).filter(one => one.s > 0)
      .sort((a, b) => b.s - a.s || a.n - b.n).slice(0, most || 12).map(one => one.t);
  };

  /* The templates of the same style as one: those that share its words, the rare ones counting most and the first of them,
   * which says what it is ("pixel", "chess"), twice; then its colours, its category and its page. The one that was asked
   * for stays first. */
  CS.alike = function (list, to, hues) {
    const of = new Map(list.map(t => [t.id, new Set(words(`${t.k} ${t.n}`).filter(word => word.length > 2 && !PLAIN.has(word)))]));
    const often = {};
    of.forEach(set => set.forEach(word => { often[word] = (often[word] || 0) + 1; }));
    const mine = Array.from(of.get(to.id)), colours = hues.get(to.id);
    const says = new Map(mine.map((word, at) => [word, Math.log(list.length / often[word]) ** 2 / (at ? 4 : 2)]));
    const worth = t => {
      const shared = mine.filter(word => of.get(t.id).has(word)).reduce((sum, word) => sum + says.get(word), 0);
      const [first, second] = hues.get(t.id);
      return shared + (t.cat === to.cat ? 1 : 0) + (t.shelf === to.shelf && t.topic === to.topic ? 1 : 0)
        + (first === colours[0] ? 1.5 : 0) + (second === colours[1] ? 0.5 : 0) + (t.page === to.page ? 0.5 : 0);
    };
    const rest = list.filter(t => t !== to).map((t, n) => ({t, n, s: worth(t)})).sort((a, b) => b.s - a.s || a.n - b.n);
    return [to, ...rest.slice(0, 23).map(one => one.t)];
  };

  const swatches = t => h('span', {class: 'cs-card__plain', 'aria-hidden': 'true'}, (t.c || []).slice(0, 5)
    .map(c => h('i', {style: `background:${c}`})));

  /* The picture of a template, asked for when its place comes into view; when there is none, draw(t) makes one */
  function picture(spot, t, {thumbs, draw}) {
    const img = h('img', {src: `${thumbs}${encodeURIComponent(t.id)}.webp`, alt: '', decoding: 'async', draggable: 'false'});
    img.addEventListener('load', () => spot.replaceChildren(img));
    img.addEventListener('error', () => {
      if (draw) Promise.resolve(draw(t)).then(made => { if (made) spot.replaceChildren(made); }).catch(() => {});
    });
  }

  // ── The gallery ───────────────────────────────────────────────────────────

  /* Pages of both kinds side by side leave no holes: the next card goes under the shortest
   * column. The order in the page stays the order of the list, for the keyboard. */
  const STEP = 4, NAME = 26, SPACE = 12;
  function stack(box) {
    const columns = getComputedStyle(box).gridTemplateColumns.split(' ').map(parseFloat);
    if (!(columns[0] > 0)) return;                       // not on the screen yet: see the observer
    const ends = columns.map(() => 1);
    Array.from(box.children).forEach(one => {
      const at = ends.indexOf(Math.min(...ends)), tall = CS.$('.cs-card--portrait', one) ? 842 / 595 : 595 / 842;
      const rows = Math.ceil((columns[0] * tall + NAME + SPACE) / STEP);
      one.style.gridArea = `${ends[at]} / ${at + 1} / span ${rows}`;
      ends[at] += rows;
    });
  }

  // Who a template is made for: the first kind of certificate that it names. One that names none suits everybody.
  const WHO = [['joined', 'Taking part', ['participation', 'completion', 'extension']],
    ['won', 'Winners', ['winner', 'runner_up', 'position', 'merit', 'special_mention']],
    ['thanks', 'Helpers and guests', ['volunteer', 'coordinator', 'organiser', 'judge', 'speaker']]];
  const PORTION = 24, IN_ROW = 8;

  /* A few templates that show what is on a shelf: one of each topic in turn */
  function mixed(some, most) {
    const topics = new Map(), out = [];
    some.forEach(t => { if (!topics.has(t.topic)) topics.set(t.topic, []); topics.get(t.topic).push(t); });
    topics.forEach(those => those.sort((a, b) => a.n.includes(':') - b.n.includes(':')));
    for (let n = 0; out.length < Math.min(most, some.length); n += 1) topics.forEach(those => { if (those[n] && out.length < most) out.push(those[n]); });
    return out;
  }

  /* Those that fit what was typed, the best first: words of the name count most, whole words more than beginnings.
   * When nothing has every word, those with most of them, and near is true. */
  function search(list, typed) {
    const wanted = words(typed);
    const rows = list.map((t, n) => {
      const name = words(t.n), all = words(`${t.n} ${t.k} ${t.shelf} ${t.topic} ${t.style}`);
      const each = wanted.map(one => (name.includes(one) ? 4 : name.some(w => w.startsWith(one)) ? 3 : all.includes(one) ? 2
        : all.some(w => w.startsWith(one)) ? 1 : 0));
      return {t, n, hits: each.filter(Boolean).length, s: each.reduce((a, b) => a + b, 0)};
    });
    const order = some => some.sort((a, b) => b.hits - a.hits || b.s - a.s || a.n - b.n).map(one => one.t);
    const whole = rows.filter(one => one.hits === wanted.length);
    if (whole.length || wanted.length < 2) return {found: order(whole), near: false};
    return {found: order(rows.filter(one => one.hits)).slice(0, PORTION), near: true};
  }

  /* list, shelves, styles: from templates/index.json; choose(t, button) when one is pressed; kind: the certificate it is for;
   * past: the browser's own Back button leads back through the shelves (the page with the designs) */
  CS.gallery = function (box, {list, shelves, styles, thumbs, draw, choose, event, kind, page, past}) {
    if (!list.length) {
      box.append(h('div', {class: 'cs-none'}, icon('fa-table-cells-large'), h('p', {text: 'There are no templates yet. Start with an empty page.'})));
      return;
    }
    // like: the template whose like are shown; at: a shelf's name, or event, liked or used; much: how many cards are drawn
    const FIRST = {like: '', q: '', at: '', topic: '', page: page || '', hue: '', style: '', who: '', much: PORTION};
    const asked = Object.assign({}, FIRST), byId = new Map(list.map(t => [t.id, t]));
    let trail = [];                                      // the steps that Back leads through: [{asked, top, from}]
    const hues = new Map(list.map(t => [t.id, (t.c || []).slice(0, 2).map(familyOf)]));
    const known = FAMILIES.filter(([key]) => list.some(t => hues.get(t.id).includes(key)));
    const own = forEvent(list, event, kind, 48), made = own.length || !kind || kind === 'all' ? [] : list.filter(t => (t.for || []).includes(kind)).slice(0, 48);
    const seen = CS.lazily(spot => picture(spot, byId.get(spot.parentNode.dataset.template), {thumbs, draw}));
    const rows = CS.lazily(row => row.fill()), foot = CS.lazily(() => more());
    const grid = h('div', {class: 'cs-gallery__list'}), count = h('p', {class: 'cs-gallery__count', role: 'status'});

    const kept = key => CS.memory.get(`templates-${key}`, []).map(id => byId.get(id)).filter(Boolean);
    const keep = (key, t, on) => CS.memory.set(`templates-${key}`, [...(on ? [t.id] : []), ...CS.memory.get(`templates-${key}`, []).filter(id => id !== t.id)].slice(0, key === 'used' ? 12 : 200));

    // ── One card ────────────────────────────────────────────────────────────

    function card(t) {
      const spot = h('span', {class: 'cs-card__pic'}, swatches(t)), loved = CS.memory.get('templates-liked', []).includes(t.id);
      return h('div', {class: `cs-cell cs-cell--${t.page}`},
        h('button', {type: 'button', class: `cs-card cs-card--${t.page}`, data: {act: 'template', template: t.id}, title: t.n,
          on: {click: e => { e.stopPropagation(); keep('used', t, true); note(); choose(t, e.currentTarget); }}}, spot, h('span', {class: 'cs-card__name', text: t.n})),
        asked.like !== t.id && h('button', {type: 'button', class: 'cs-like', tabindex: '-1', data: {like: t.id}, title: 'More like this',
          'aria-label': `More like this: ${t.n}`, on: {click: e => { e.stopPropagation(); go({like: t.id}, `[data-like="${CSS.escape(t.id)}"]`); }}}, icon('fa-clone'),
        h('span', {text: 'More like this'})),
        h('button', {type: 'button', class: 'cs-love', tabindex: '-1', data: {love: t.id}, title: 'Favourite', 'aria-pressed': String(loved),
          'aria-label': `Favourite: ${t.n}`, on: {click: e => {
            e.stopPropagation();
            const on = e.currentTarget.getAttribute('aria-pressed') !== 'true';
            keep('liked', t, on);
            CS.$$(`[data-love="${CSS.escape(t.id)}"]`, grid).forEach(one => one.setAttribute('aria-pressed', String(on)));
            CS.say(on ? 'Added to your favourites in this browser.' : 'No longer a favourite.');
          }}}, icon('fa-heart')));
    }

    /* Tab goes from card to card, and in a row past it; the arrows go to the next card in any direction. The buttons on a
     * card can be reached once the card is in use. */
    function current(cell) {
      const group = cell.parentNode, row = group.classList.contains('cs-strip');
      Array.from(group.children).forEach(one => CS.$$('button', one).forEach((b, n) => {
        const on = one === cell || (!n && !row);
        if (b.tabIndex !== (on ? 0 : -1)) b.tabIndex = on ? 0 : -1;
      }));
    }
    grid.addEventListener('focusin', e => { const cell = e.target.closest('.cs-cell'); if (cell) current(cell); });
    grid.addEventListener('keydown', e => {
      const cell = e.target.closest('.cs-cell'), way = {ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1]}[e.key];
      if (!cell || !way || e.altKey || e.ctrlKey || e.metaKey) return;
      const middle = one => { const r = one.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
      const [x, y] = middle(cell);
      const next = CS.$$('.cs-cell', grid).map(one => { const [a, b] = middle(one); return {one, on: (a - x) * way[0] + (b - y) * way[1], off: Math.abs((a - x) * way[1]) + Math.abs((b - y) * way[0])}; })
        .filter(({one, on, off}) => one !== cell && on > 4 && (way[1] || off < cell.offsetHeight)).sort((a, b) => a.on + a.off * 2 - b.on - b.off * 2)[0];
      e.preventDefault();
      if (next) { const to = CS.$('.cs-card', next.one); to.focus({preventScroll: true}); to.scrollIntoView({block: 'nearest', inline: 'nearest'}); }
    });

    const watch = cards => cards.forEach(one => seen.observe(CS.$('.cs-card__pic', one)));

    // ── Where one is, and the way back ──────────────────────────────────────

    const roll = () => { let el = box; while (el && !/auto|scroll/.test(getComputedStyle(el).overflowY)) el = el.parentElement;
      return el || document.scrollingElement; };
    const state = () => ({gallery: {asked: Object.assign({}, asked), trail, top: roll().scrollTop}});
    function note() { if (past) history.replaceState(state(), ''); }

    /* Another view: a shelf, the templates like one. from: what the keyboard returns to when one comes back */
    function go(change, from) {
      const pane = roll();
      note();
      trail = [...trail, {asked: Object.assign({}, asked), top: pane.scrollTop, from}];
      Object.assign(asked, {like: '', much: PORTION}, change);
      if (past) { history.pushState(state(), ''); history.scrollRestoration = 'manual'; }
      show();
      const back = CS.$('.cs-gallery__back', grid);
      back.focus({preventScroll: true});
      pane.scrollTop += back.getBoundingClientRect().top - Math.max(0, pane === document.scrollingElement ? 0 : pane.getBoundingClientRect().top) - 90;
    }
    function to(view, top, from) {
      Object.assign(asked, FIRST, view);
      show();
      roll().scrollTop = top;
      const el = from && CS.$(from, grid);
      if (el) el.focus({preventScroll: true});
    }
    function back() {
      if (past) { history.back(); return; }
      const was = trail[trail.length - 1];
      trail = trail.slice(0, -1);
      to(was.asked, was.top, was.from);
    }
    if (past) {
      window.addEventListener('popstate', e => {
        const next = e.state && e.state.gallery, was = next && trail[next.trail.length];
        if (!next) {                                     // a link within the page
          if (trail.length) { trail = []; Object.assign(asked, FIRST); show(); }
          return;
        }
        trail = next.trail;
        to(next.asked, was ? was.top : next.top, was && was.from);
      });
    }

    // ── The views ───────────────────────────────────────────────────────────

    const suits = t => {
      const group = WHO.find(([key]) => key === asked.who);
      return (!asked.page || t.page === asked.page) && (!asked.hue || hues.get(t.id).includes(asked.hue)) && (!asked.style || t.style === asked.style)
        && (!group || !(t.for || []).length || group[2].includes(t.for[0]));
    };
    /* Those that the filters let through; with "for winners" the ones made for them go first */
    const fit = some => { const out = some.filter(suits); return asked.who ? [...out.filter(t => (t.for || []).length), ...out.filter(t => !(t.for || []).length)] : out; };

    const OWN = {event: ['For this event', 'fa-calendar-check', () => own], made: ['Made for this certificate', 'fa-certificate', () => made],
      liked: ['Your favourites', 'fa-heart', () => kept('liked')], used: ['Used lately', 'fa-clock-rotate-left', () => kept('used')]};
    const holds = at => (OWN[at] ? OWN[at][2]() : list.filter(t => t.shelf === at));
    const nameOf = at => (OWN[at] ? OWN[at][0] : at);

    let left = [];                                       // those of this view that are not drawn yet
    function more(byHand) {
      const cards = CS.$('.cs-cards', grid), button = CS.$('.cs-gallery__next', grid);
      if (!cards || !left.length) return;
      const next = left.splice(0, PORTION).map(card);
      asked.much += next.length;
      cards.append(...next);
      stack(cards);
      watch(next);
      if (byHand) CS.$('.cs-card', next[0]).focus();
      if (!left.length) button.remove(); else foot.observe(button);
    }
    /* A list that grows as one gets to its end */
    function cards(some) {
      left = some.slice(asked.much);
      return [h('div', {class: 'cs-cards'}, some.slice(0, asked.much).map(card)),
        left.length ? h('button', {type: 'button', class: 'cs-btn cs-gallery__next', text: 'Show more', on: {click: () => more(true)}}) : null];
    }

    /* One line of a few templates with "See all" */
    function shelf({at, name, sign, about, some}) {
      const row = h('div', {class: 'cs-strip', role: 'group', 'aria-label': name});
      row.fill = () => {
        const cells = (OWN[at] ? some.slice(0, IN_ROW + 4) : mixed(some, IN_ROW)).map(card);
        row.replaceChildren(...cells);
        current(cells[0]);
        watch(cells);
        ends();
      };
      const by = way => row.scrollBy({left: way * row.clientWidth * 0.8, behavior: CS.calm() ? 'auto' : 'smooth'});
      const arrow = (way, sign) => h('button', {type: 'button', class: `cs-turn cs-turn--${sign}`, tabindex: '-1', 'aria-hidden': 'true', on: {click: () => by(way)}}, icon(`fa-chevron-${sign}`));
      const first = arrow(-1, 'left'), last = arrow(1, 'right');
      const ends = () => { first.hidden = row.scrollLeft < 4; last.hidden = row.scrollLeft > row.scrollWidth - row.clientWidth - 4; };
      row.addEventListener('scroll', ends, {passive: true});
      const all = h('button', {type: 'button', class: 'cs-all', data: {shelf: at}, 'aria-label': `See all: ${name}, ${some.length}`,
        on: {click: () => go({at, topic: ''}, `[data-shelf="${at}"]`)}}, h('span', {text: `See all ${some.length}`}), icon('fa-chevron-right'));
      return h('section', {class: 'cs-gallery__shelf', data: at === 'event' || at === 'made' ? {forEvent: ''} : {}},
        h('div', {class: 'cs-gallery__head'}, icon(sign), h('h3', {class: 'cs-gallery__title', text: name}), all),
        about ? h('p', {class: 'cs-gallery__about', text: about}) : null, h('div', {class: 'cs-gallery__line'}, row, first, last));
    }

    const heading = (words, sub) => [h('button', {type: 'button', class: 'cs-gallery__back', on: {click: back}}, icon('fa-arrow-left'), h('span', {text: sub})),
      h('h3', {class: 'cs-gallery__title', text: words})];
    const before = () => { const was = trail[trail.length - 1].asked; return was.like || was.q ? 'Back' : was.at ? nameOf(was.at) : 'All templates'; };

    /* [the parts of the page, how many templates it is about] */
    function start() {
      const some = fit(list), parts = [];
      Object.entries(OWN).forEach(([at, [name, sign, those]]) => {
        const mine = fit(those());
        if (mine.length) parts.push(shelf({at, name, sign, some: mine}));
      });
      shelves.forEach(one => {
        const those = some.filter(t => t.shelf === one.n);
        if (those.length) parts.push(shelf({at: one.n, name: one.n, sign: one.icon, about: one.about, some: those}));
      });
      return [parts, some.length];
    }
    function whole() {
      const some = fit(holds(asked.at)), named = (shelves.find(one => one.n === asked.at) || {topics: []}).topics
        .map(topic => [topic, some.filter(t => t.topic === topic).length]).filter(([, n]) => n);
      const those = asked.topic ? some.filter(t => t.topic === asked.topic) : some;
      return [[h('div', {class: 'cs-gallery__at'}, heading(nameOf(asked.at), before()), named.length > 1
        && chipRow('Topic', [['', `All ${some.length}`], ...named.map(([topic, n]) => [topic, `${topic} ${n}`])], topic => change({topic}), asked.topic)), cards(those)], those.length];
    }
    function results() {
      const {found, near} = search(list, asked.q), some = found.filter(suits), named = shelves.map(one => [one.n, some.filter(t => t.shelf === one.n).length]).filter(([, n]) => n);
      const those = asked.topic ? some.filter(t => t.shelf === asked.topic) : some;
      return [[near && some.length ? h('p', {class: 'cs-gallery__near', text: 'Nothing has all of these words. These come closest:'}) : null,
        named.length > 1 ? chipRow('Shelf', [['', `All ${some.length}`], ...named.map(([one, n]) => [one, `${one} ${n}`])], topic => change({topic}), asked.topic) : null,
        cards(those)], those.length];
    }

    function show() {
      const like = asked.like && byId.get(asked.like);
      const [parts, much] = like ? [[h('div', {class: 'cs-gallery__alike'}, heading(`More like “${like.n}”`, before())), cards(CS.alike(list, like, hues))], 0]
        : asked.q.trim() ? results() : asked.at ? whole() : start();
      [seen, rows, foot].forEach(one => one.disconnect());
      if (like || (!asked.at && !asked.q.trim())) left = [];
      if (!like && !much) {
        parts.push(h('div', {class: 'cs-none'}, icon('fa-magnifying-glass'), h('p', {text: 'No template fits all of that.'}), CS.ui.button({label: 'Show all', run: clear})));
      }
      grid.replaceChildren(...parts.flat(Infinity).filter(Boolean));
      CS.$$('.cs-cards', grid).forEach(one => { stack(one); watch(Array.from(one.children)); });
      CS.$$('.cs-strip', grid).forEach(row => rows.observe(row));
      if (left.length) foot.observe(CS.$('.cs-gallery__next', grid));
      count.textContent = like ? '' : `${much.toLocaleString('en-IN')} ${much === 1 ? 'template' : 'templates'}`;
      marks();
    }

    // ── What can be asked for ───────────────────────────────────────────────

    /* A search or a choice begins the list again; "More like this" is over */
    const change = more => { Object.assign(asked, {like: '', much: PORTION}, more); show(); };

    const find = CS.ui.search({label: 'Search: chess, blood donation, winner', key: 'template-search', input: value => change({q: value, topic: ''})});
    CS.$('input', find).setAttribute('aria-label', 'Search templates');
    const set = h('div', {class: 'cs-gallery__more', id: `cs-filters-${past ? 'page' : 'panel'}`}), opener = h('button', {type: 'button', class: 'cs-btn cs-gallery__filter',
      'aria-expanded': 'false', 'aria-controls': set.id, data: {key: 'template-filters'}, on: {click: () => unfold(set.hidden)}}, icon('fa-sliders'), h('span', {text: 'Filters'}), h('b', {hidden: true}));
    function unfold(on) { set.hidden = !on; opener.setAttribute('aria-expanded', String(on)); }

    const line = (name, row) => h('div', {class: 'cs-gallery__set'}, h('span', {class: 'cs-gallery__label', 'aria-hidden': 'true', text: name}), row);
    function filters() {
      const dots = h('div', {class: 'cs-hues', role: 'group', 'aria-label': 'Colour'}, known.map(([key, name, hex]) => h('button', {type: 'button', class: 'cs-hue',
        'aria-label': name, title: name, 'aria-pressed': String(asked.hue === key), style: `--dot:${hex}`, data: {hue: key}, on: {click: () => change({hue: asked.hue === key ? '' : key})}})));
      set.replaceChildren(
        line('For', chipRow('For', [['', 'Everybody'], ...WHO.map(([key, name]) => [key, name])], who => change({who}), asked.who)),
        line('Style', chipRow('Style', [['', 'Any'], ...styles.map(one => [one, one])], style => change({style}), asked.style)),
        line('Page', CS.ui.choice({label: 'Page', options: [['', 'Both'], ['landscape', 'Landscape'], ['portrait', 'Portrait']], value: asked.page, key: 'template-page', change: one => change({page: one})})),
        line('Colour', dots),
        CS.ui.button({label: 'Clear the filters', look: 'quiet', key: 'template-clear', run: () => { change({page: '', hue: '', style: '', who: ''}); filters(); marks(); }}));
    }
    /* What is chosen, on the controls: they stay where they are, so that the keyboard stays with them */
    function marks() {
      const on = ['page', 'hue', 'style', 'who'].filter(key => asked[key]).length, badge = CS.$('b', opener), typed = CS.$('input', find);
      badge.hidden = !on;
      badge.textContent = on ? String(on) : '';
      opener.setAttribute('aria-label', on ? `Filters, ${on} in use` : 'Filters');
      CS.$('[data-key="template-clear"]', set).hidden = !on;
      CS.$$('.cs-hue', set).forEach(b => b.setAttribute('aria-pressed', String(b.dataset.hue === asked.hue)));
      if (typed.value !== asked.q) typed.value = asked.q;
    }
    function clear() { trail = []; change(Object.assign({}, FIRST, {page: ''})); filters(); marks(); }

    filters();
    unfold(Boolean(past) && !CS.phone());
    box.append(h('div', {class: 'cs-gallery__find'}, h('div', {class: 'cs-gallery__ask'}, find, opener), set), count, grid);
    const left_at = past && history.state && history.state.gallery;                     // back from a template: where one was
    if (left_at) { trail = left_at.trail; to(left_at.asked, left_at.top); filters(); marks(); } else show();
    new ResizeObserver(() => CS.$$('.cs-cards', grid).forEach(stack)).observe(grid);
  };

  /* A row of small choices that scrolls sideways */
  const chipRow = CS.chipRow = function (label, options, change, value) {
    const row = h('div', {class: 'cs-chips', role: 'group', 'aria-label': label});
    options.forEach(([key, name]) => row.append(h('button', {type: 'button', class: 'cs-chip-btn', text: name,
      'aria-pressed': String(key === (value || '')), data: {chip: key}, on: {click: e => {
        CS.$$('button', row).forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget)));
        e.currentTarget.scrollIntoView({block: 'nearest', inline: 'nearest', behavior: CS.calm() ? 'auto' : 'smooth'});
        change(key);
      }}})));
    return row;
  };
}(CertStudio));
