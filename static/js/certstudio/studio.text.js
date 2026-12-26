/* The certificate studio (UPG-801): writing in a text, right on the page.
 *
 * The engine goes on drawing the text; over it lies a field with the same font, size and
 * lines whose own letters can't be seen, so what is typed looks as it will print, with its
 * colours and effects. When the browser breaks the lines differently, the field shows its
 * own letters and the drawn ones wait. A bent text is written in a small card under it.
 *
 * In the field a text is a list of signs: a letter {c}, a detail {k: 'name'} shown as a chip
 * with its example, or a bracket {m} around words that go when their detail is empty; each
 * with b for bold. read() and written() turn the design's own notation into signs and back.
 */
(function (CS) {
  'use strict';

  const {h, $} = CS;
  const GLUE = '\ufeff';                                 // takes no room; lets the caret stand beside a chip
  const MOST = 2000, SMALLEST = 7;
  let box = null, area = null, last = null, kept = [0, 0], composing = false, offer = null, zoomed = false;

  // ── Signs ─────────────────────────────────────────────────────────────────

  function read(source) {
    const silent = new Set(), out = [];
    source.replace(/\[([^[\]]*)\]/g, (whole, inside, at) => {
      if (CertDraw.fieldsIn(inside).length) { silent.add(at); silent.add(at + whole.length - 1); }
      return whole;
    });
    let b = false;
    for (let i = 0; i < source.length;) {
      const detail = /^\{\{\s*([a-z_]+)\s*\}\}/.exec(source.slice(i, i + 40));
      if (source.startsWith('**', i)) { b = !b; i += 2; }
      else if (detail && CertDraw.MERGE.includes(detail[1])) { out.push({k: detail[1], b}); i += detail[0].length; }
      else { out.push(silent.has(i) ? {m: source[i], b} : {c: source[i], b}); i += 1; }
    }
    return out;
  }

  function written(signs) {
    let loud = false, out = '';
    signs.forEach(sign => {
      if (loud && !sign.b) { out += '**'; loud = false; }
      if (!loud && sign.b && !/\s/.test(sign.c || 'x')) { out += '**'; loud = true; }
      out += sign.k ? `{{${sign.k}}}` : sign.c || sign.m;
    });
    return out + (loud ? '**' : '');
  }

  CS.signs = {read, written};

  // ── The field ─────────────────────────────────────────────────────────────

  const WORDING = ['title', 'title_first', 'title_rest', 'phrase'];      // these read as part of the sentence
  const valueOf = key => String(CS.page.context.values[key] || '').trim();
  const labelOf = key => (CS.data.fields.find(([one]) => one === key) || [key, key])[1];

  function chip(sign) {
    if (sign.m) {
      return h('span', {class: 'cs-mark', contenteditable: 'false', data: {mark: sign.m},
        title: 'The words in the brackets are left out when the detail is empty'});
    }
    return h('span', {class: `cs-chip${WORDING.includes(sign.k) ? ' cs-chip--plain' : ''}`, contenteditable: 'false',
      data: {key: sign.k}, title: labelOf(sign.k), text: valueOf(sign.k) || labelOf(sign.k)});
  }

  function show(signs) {
    const parts = [];
    signs.forEach(sign => {
      let part = parts[parts.length - 1];
      if (!part || part.b !== Boolean(sign.b)) parts.push(part = {b: Boolean(sign.b), nodes: []});
      const end = part.nodes.length - 1, open = typeof part.nodes[end] === 'string';
      if (sign.c) { if (open) part.nodes[end] += sign.c; else part.nodes.push(sign.c); return; }
      if (!open) part.nodes.push(GLUE);
      part.nodes.push(chip(sign), GLUE);
    });
    area.replaceChildren(...parts.flatMap(part => (part.b ? [h('b', {}, part.nodes)] : part.nodes)));
    if (!signs.length || signs[signs.length - 1].c === '\n') area.append(h('br', {data: {end: ''}}));   // the last, empty line
  }

  function collect() {
    const out = [];
    const walk = (parent, b) => parent.childNodes.forEach(node => {
      if (node.nodeType === 3) {
        node.data.split('').forEach(c => { if (c !== GLUE && c !== '\r') out.push({c: c === '\u00a0' ? ' ' : c, b}); });
      } else if (node.nodeName === 'BR') { if (!('end' in node.dataset)) out.push({c: '\n', b}); }
      else if (node.dataset.key) out.push({k: node.dataset.key, b});
      else if (node.dataset.mark) out.push({m: node.dataset.mark, b});
      else walk(node, b || node.nodeName === 'B');
    });
    walk(area, false);
    return out;
  }

  // ── The caret, counted in signs ───────────────────────────────────────────

  const plain = data => data.split(GLUE).join('').length;

  function count(node, at) {
    let n = 0, found = false;
    const walk = parent => {
      const all = Array.from(parent.childNodes);
      for (let i = 0; i <= all.length && !found; i++) {
        const child = all[i];
        if (parent === node && i === at) { found = true; return; }
        if (!child) return;
        if (child.nodeType === 3) {
          n += plain(child === node ? child.data.slice(0, at) : child.data);
          found = child === node;
        } else if (child.dataset.key || child.dataset.mark) { if (child.contains(node)) found = true; else n += 1; }
        else if (child.nodeName === 'BR') n += 'end' in child.dataset ? 0 : 1;
        else walk(child);
      }
    };
    walk(area);
    return n;
  }

  function spotOf(wanted) {
    let left = wanted, best = [area, left ? area.childNodes.length : 0], done = false;
    const walk = parent => parent.childNodes.forEach(child => {
      if (done) return;
      if (child.nodeType === 3) {
        const size = plain(child.data);
        if (left <= size) {
          let at = 0;
          for (let n = 0; at < child.data.length && (n < left || child.data[at] === GLUE); at++) if (child.data[at] !== GLUE) n += 1;
          best = [child, at];
          done = true;
        } else left -= size;
      } else if (child.dataset.key || child.dataset.mark || child.nodeName === 'BR') {
        if (!('end' in child.dataset)) left -= 1;
      } else walk(child);
    });
    walk(area);
    return best;
  }

  function look() {
    const now = document.getSelection();
    if (!area || !now.rangeCount || !area.contains(now.anchorNode)) return null;
    const range = now.getRangeAt(0);
    return [count(range.startContainer, range.startOffset), count(range.endContainer, range.endOffset)];
  }

  function choose(from, to) {
    const range = document.createRange(), now = document.getSelection();
    range.setStart(...spotOf(from));
    range.setEnd(...spotOf(to === undefined ? from : to));
    now.removeAllRanges();
    now.addRange(range);
    kept = [from, to === undefined ? from : to];
  }

  // ── Changing ──────────────────────────────────────────────────────────────

  const itemNow = () => CS.doc.item(CS.state.doc, text.id);

  function save(signs, more) {
    const words = written(signs);
    if (words.length > MOST) {
      CS.say('That is as long as one text can be.');
      show(read(last));
      choose(Math.min(kept[0], read(last).length));
      return;
    }
    last = words;
    CS.state.change('Text changed', d => CS.doc.edit(d, [text.id], item => CS.size.text(item, Object.assign({text: words}, more))),
      `typing:${text.id}`);
  }

  /* Changes the signs themselves: draws the field again and puts the caret back */
  function change(signs, from, to, more) {
    show(signs);
    choose(from, to);
    save(signs, more);
  }

  /* One thing done to the text is one step of undo, apart from the letters typed around it */
  function changed(...given) {
    CS.state.seal();
    change(...given);
    CS.state.seal();
  }

  function put(fresh) {
    const signs = collect(), [from, to] = look() || kept, before = signs[from - 1] || signs[to] || {};
    const added = fresh.map(sign => Object.assign({}, sign, {b: Boolean(sign.b || before.b)}));
    signs.splice(from, to - from, ...added);
    (fresh.length === 1 && fresh[0].c ? change : changed)(signs, from + added.length);
  }

  function typed(e) {
    const how = e.inputType;
    if (how === 'historyUndo' || how === 'historyRedo') { e.preventDefault(); CS.act[how === 'historyUndo' ? 'undo' : 'redo'](); return; }
    const style = {formatBold: 'b', formatItalic: 'i', formatUnderline: 'u'}[how];
    if (style) { e.preventDefault(); text.style(style); return; }
    if (how.startsWith('format')) { e.preventDefault(); return; }
    if (how === 'insertParagraph' || how === 'insertLineBreak') { e.preventDefault(); put([{c: '\n'}]); return; }
    if (how === 'insertFromPaste' || how === 'insertFromDrop' || how === 'insertReplacementText') {
      const words = e.dataTransfer ? e.dataTransfer.getData('text/plain') : e.data;
      if (words) { e.preventDefault(); put(read(words.replace(/\r\n?/g, '\n').replace(/\t/g, ' '))); }
      return;
    }
    if (composing || !how.startsWith('delete')) return;
    // The browser deletes letters; chips, brackets and whole choices are deleted here
    const [from, to] = look() || kept, signs = collect(), back = how.endsWith('Backward'), next = signs[back ? from - 1 : from];
    if (from === to && !next) { e.preventDefault(); return; }
    if (from === to && next.c) return;
    e.preventDefault();
    if (from !== to) signs.splice(from, to - from); else signs.splice(back ? from - 1 : from, 1);
    change(signs, from !== to || !back ? from : from - 1);
  }

  function came() {
    const signs = collect(), at = look();
    if (at) kept = at;
    save(signs);
    if (!text.id || composing) return;
    // Brackets that became silent, or a chip that lost its room for the caret
    const again = read(last), same = again.length === signs.length && again.every((one, n) => one.c === signs[n].c && one.k === signs[n].k);
    const cramped = CS.$$('.cs-chip, .cs-mark', area).some(one => !one.nextSibling || one.nextSibling.nodeType !== 3);
    if (!same || cramped) { show(again); choose(Math.min(kept[0], again.length)); }
    offers();
  }

  // ── Where the field lies ──────────────────────────────────────────────────

  function place() {
    const item = itemNow(), {zoom, engine, context} = CS.page, theme = CS.state.doc.theme;
    const block = engine.text(item, context.values, theme), none = !block.lines.length && !block.glyphs.length;
    const size = none ? item.size : block.size, k = size * zoom, face = block.styles, {fallback} = engine.listing;
    const others = ['n', 'k', 'd'].map(key => fallback[key].family);
    const stack = level => [face[level].font.family + (face[level].bold && face[level].font.bold ? '-b' : ''), ...others]
      .map(name => `"${name}"`).join(', ');
    const apart = Boolean(item.curve || item.fx || item.fy) || k < SMALLEST;
    box.classList.toggle('cs-write--apart', apart);
    area.style.cssText = '';
    if (apart) {
      const low = CS.geo.bounds(item), [x, y] = CS.page.toStage(low.x + low.w / 2, low.y + low.h), stage = $('[data-stage]');
      box.style.cssText = `left:${CS.round(CS.clamp(x, 170, Math.max(170, stage.clientWidth - 170)))}px;`
        + `top:${CS.round(CS.clamp(y + 14, 8, stage.clientHeight - 90))}px`;
      cover(false);
      return;
    }
    const [cx, cy] = CS.page.toStage(item.x + item.w / 2, item.y + item.h / 2), w = item.w * zoom, tall = item.h * zoom;
    box.style.cssText = `left:${CS.round(cx - w / 2, 2)}px;top:${CS.round(cy - tall / 2, 2)}px;width:${CS.round(w, 2)}px;`
      + `height:${CS.round(tall, 2)}px;transform:rotate(${item.r || 0}deg)`;
    const top = none ? {t: 0, m: (item.h - size * item.lh) / 2, b: item.h - size * item.lh}[item.va] : block.top;
    const fill = typeof item.fill === 'string' ? item.fill : item.fill ? item.fill.s[0][1] : (item.outline || {}).c || '@3';
    const typedLines = last.split('\n').length, indic = /[\u0900-\u097f\u0c80-\u0cff]/.test(area.textContent);
    Object.assign(area.style, {
      top: `${CS.round(top * zoom, 2)}px`, width: `${CS.round((item.w + item.ls / 1000 * size) * zoom, 2)}px`, fontSize: `${CS.round(k, 3)}px`,
      lineHeight: String(item.lh), letterSpacing: `${item.ls / 1000}em`, textAlign: {l: 'left', c: 'center', r: 'right'}[item.al],
      whiteSpace: item.one || (!none && block.lines.length <= typedLines) ? 'pre' : 'pre-wrap', fontStyle: item.i ? 'italic' : 'normal',
      textTransform: {upper: 'uppercase', lower: 'lowercase', title: 'capitalize'}[item.case] || 'none',
      fontFeatureSettings: indic ? '"kern" 1, "dlig" 0' : '"kern" 1, "liga" 0, "clig" 0, "dlig" 0, "hlig" 0, "calt" 0'
    });
    [['--face', stack(0)], ['--face-1', stack(1)], ['--face-2', stack(2)], ['--ink', engine.colourOf(fill, theme)]]
      .forEach(([name, value]) => area.style.setProperty(name, value));
    const seen = Math.round(area.offsetHeight / (k * item.lh)), missing = read(last).some(sign => sign.k && !valueOf(sign.k));
    cover(!none && (missing || seen !== block.lines.length));
  }

  /* on: the field shows its own letters, and the drawn ones wait */
  function cover(on) {
    box.classList.toggle('cs-write--own', on);
    const drawn = CS.page.nodeOf(text.id);
    if (drawn) drawn.style.visibility = on ? 'hidden' : '';
  }

  /* On a phone: large enough to read, and above the keyboard */
  function bring() {
    const item = itemNow();
    if (!item || !CS.phone()) return;
    if (item.size * CS.page.zoom < 13) {
      const [cx, cy] = CS.page.toStage(item.x + item.w / 2, item.y + item.h / 2), stage = $('[data-stage]').getBoundingClientRect();
      zoomed = zoomed || CS.page.fitted;
      CS.page.zoomTo(Math.min(15 / item.size, (stage.width - 24) / Math.min(item.w, 260)), cx + stage.left, cy + stage.top);
    }
    CS.page.reveal(CS.geo.bounds(item));
  }

  // ── Details offered while typing @ or {{ ──────────────────────────────────

  function offers() {
    const signs = collect(), [at, to] = look() || [0, 1];
    const before = signs.slice(Math.max(0, at - 24), at).map(sign => sign.c || '\0').join('');
    const m = at === to && /(?:^|[\s(,])(@)([a-z ]{0,20})$|(\{\{)\s*([a-z_ ]{0,20})$/i.exec(before);
    const asked = m ? m[2] || m[4] || '' : '';
    const found = m ? CS.data.fields.filter(([key, label]) => CS.finds(`${label} ${key}`, asked)).slice(0, 7) : [];
    unoffer();
    if (!found.length) return;
    const list = h('div', {class: 'cs-offer', role: 'listbox', id: 'cs-offer', 'aria-label': 'Details'}, found.map(([key, label], n) => h('div', {
      role: 'option', id: `cs-offer-${n}`, 'aria-selected': String(!n), data: {offer: key}, on: {click: () => take(key)}},
    h('strong', {text: label}), h('span', {text: valueOf(key)}))));
    offer = {list, long: before.length - before.lastIndexOf(m[1] || m[3]), at: 0};
    $('[data-pops]').append(list);
    const range = document.getSelection().getRangeAt(0).getBoundingClientRect(), from = range.height ? range : area.getBoundingClientRect();
    const below = from.bottom + 8 + list.offsetHeight < innerHeight;
    list.style.left = `${CS.round(CS.clamp(from.left - 12, 8, innerWidth - list.offsetWidth - 8))}px`;
    list.style.top = `${CS.round(below ? from.bottom + 8 : Math.max(8, from.top - 8 - list.offsetHeight))}px`;
    area.setAttribute('aria-controls', 'cs-offer');
    area.setAttribute('aria-activedescendant', 'cs-offer-0');
  }

  function unoffer() {
    if (!offer) return;
    offer.list.remove();
    offer = null;
    if (area) { area.removeAttribute('aria-controls'); area.removeAttribute('aria-activedescendant'); }
  }

  function take(key) {
    const [at] = look() || kept, {long} = offer, signs = collect();
    unoffer();
    signs.splice(at - long, long, {k: key, b: Boolean((signs[at - long] || {}).b)});
    changed(signs, at - long + 1);
    area.focus({preventScroll: true});
  }

  function step(by) {
    const all = CS.$$('[data-offer]', offer.list);
    offer.at = (offer.at + by + all.length) % all.length;
    all.forEach((one, n) => one.setAttribute('aria-selected', String(n === offer.at)));
    area.setAttribute('aria-activedescendant', `cs-offer-${offer.at}`);
  }

  function keyed(e) {
    if (e.isComposing) return;
    if (offer) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); step(e.key === 'ArrowDown' ? 1 : -1); return; }
      if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); take(CS.$$('[data-offer]', offer.list)[offer.at].dataset.offer); return; }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); unoffer(); return; }
    }
    const mod = e.ctrlKey || e.metaKey, style = mod && !e.altKey && {b: 'b', i: 'i', u: 'u'}[e.key.toLowerCase()];
    if (style) { e.preventDefault(); text.style(style); }
    else if (e.key === 'Escape' || e.key === 'Tab' || (mod && e.key === 'Enter')) { e.preventDefault(); e.stopPropagation(); text.close(); }
  }

  // ── What others call ──────────────────────────────────────────────────────

  const text = CS.text = {
    id: null,

    /* event: where it was clicked; all: with everything chosen, ready to be typed over */
    open(id, event, all) {
      const item = CS.doc.item(CS.state.doc, id);
      if (!item || item.t !== 'text' || item.lock || text.id === id) return;
      text.close();
      CS.state.seal();
      text.id = id;
      last = item.text;
      composing = zoomed = false;
      area = h('div', {class: 'cs-write__area', contenteditable: 'true', role: 'textbox', 'aria-multiline': 'true',
        'aria-label': 'Text. Type @ to put in a detail.', spellcheck: 'false', autocapitalize: 'sentences'});
      try { area.contentEditable = 'plaintext-only'; } catch (error) { /* an older browser: "true" does */ }
      box = h('div', {class: 'cs-write', data: {editing: ''}}, area);
      box.addEventListener('mousedown', e => {
        if (e.target !== box) return;
        e.preventDefault();
        area.focus({preventScroll: true});
        choose(e.clientY < area.getBoundingClientRect().top ? 0 : collect().length);
      });
      area.addEventListener('beforeinput', typed);
      area.addEventListener('input', came);
      area.addEventListener('keydown', keyed);
      area.addEventListener('compositionstart', () => { composing = true; });
      area.addEventListener('compositionend', () => { composing = false; came(); });
      $('[data-stage]').append(box);
      show(read(item.text));
      place();
      bring();
      area.focus({preventScroll: true});
      const spot = event && document.caretRangeFromPoint && document.caretRangeFromPoint(event.clientX, event.clientY);
      const size = read(item.text).length;
      if (all) choose(0, size);
      else if (spot && area.contains(spot.startContainer)) choose(count(spot.startContainer, spot.startOffset));
      else choose(size);
      $('[data-studio]').classList.add('is-writing');
      CS.marks.hover = null;
      CS.marks.ask();
      CS.emit('editing', id);
    },

    close() {
      if (!text.id) return;
      const {id} = text, held = box.contains(document.activeElement), item = itemNow();
      unoffer();
      cover(false);
      text.id = null;
      box.remove();
      box = area = null;
      if (item && !item.text.trim()) CS.state.change('Empty text removed', d => CS.doc.drop(d, [id]), `typing:${id}`);
      CS.state.seal();
      if (held) $('[data-stage]').focus({preventScroll: true});
      $('[data-studio]').classList.remove('is-writing');
      if (zoomed) CS.page.fit();
      CS.marks.ask();
      CS.emit('editing', null);
    },

    /* A detail at the caret; false when no text is being written */
    insert(key) {
      if (!text.id) return false;
      put([{k: key}]);
      area.focus({preventScroll: true});
      return true;
    },

    /* Bold, italic or underlined. Bold can be a part of a text: what is chosen in it. */
    style(key) {
      const [from, to] = text.id ? look() || kept : [0, 0];
      if (key !== 'b' || from === to) {
        const items = CS.state.free().filter(i => i.t === 'text'), on = !items.every(i => i[key]);
        const names = {b: ['Made bold', 'Bold taken off'], i: ['Made italic', 'Italic taken off'], u: ['Underlined', 'Line under it taken off']};
        CS.apply(names[key][on ? 0 : 1], i => (i.t === 'text' ? CS.size.text(i, {[key]: on ? 1 : undefined}) : null));
        return;
      }
      const item = itemNow(), signs = collect().map(sign => Object.assign(sign, {b: Boolean(item.b || sign.b)}));
      const on = !signs.slice(from, to).every(sign => sign.b);
      signs.slice(from, to).forEach(sign => { sign.b = on; });
      const all = signs.every(sign => sign.b);                           // all of it bold is one switch, not signs in the text
      if (all) signs.forEach(sign => { sign.b = false; });
      changed(signs, from, to, {b: all ? 1 : undefined});
      area.focus({preventScroll: true});
      CS.emit('caret');
    },

    /* Whether what is chosen now is bold */
    bold() {
      const item = itemNow();
      if (!item || item.b) return Boolean(item);
      const signs = collect(), [from, to] = kept, part = from === to ? signs.slice(Math.max(0, from - 1), from) : signs.slice(from, to);
      return part.length > 0 && part.every(sign => sign.b);
    }
  };

  document.addEventListener('selectionchange', () => {
    const now = text.id && look();
    if (!now || (now[0] === kept[0] && now[1] === kept[1])) return;
    kept = now;
    CS.emit('caret');
  });

  // The buttons that change a text leave the caret where it is
  document.addEventListener('mousedown', e => {
    if (text.id && e.target.closest('[data-toolbar] button, [data-pop] button, [data-panel] button, .cs-offer')) e.preventDefault();
  });

  CS.on('doc', () => {
    if (!text.id) return;
    const item = itemNow();
    if (!item) { text.close(); return; }
    if (item.text !== last) {
      last = item.text;
      show(read(last));
      if (document.activeElement === area) choose(Math.min(kept[0], read(last).length));
    }
    place();
  });
  CS.on('painted', () => { if (text.id && box.classList.contains('cs-write--own')) cover(true); });
  CS.on('view', () => { if (text.id) place(); });
  CS.on('room', () => { if (text.id) bring(); });
  CS.on('context', () => { if (text.id) { show(read(last)); place(); } });
  CS.on('ground', () => text.close());
  CS.on('pick', () => { if (text.id && !CS.state.chosen.includes(text.id)) text.close(); });

  // The keyboard of a phone lies over the page: the editor ends above it
  if (window.visualViewport) {
    const fit = () => document.documentElement.style.setProperty('--cs-keys', `${text.id && CS.phone()
      ? Math.max(0, Math.round(innerHeight - visualViewport.height - visualViewport.offsetTop)) : 0}px`);
    visualViewport.addEventListener('resize', fit);
    CS.on('editing', fit);
  }
}(CertStudio));
