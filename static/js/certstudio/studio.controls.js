/* The certificate studio (UPG-801): the controls the toolbar and the panels are made of:
 * little windows that open at a button (sheets from below on a phone), menus, sliders,
 * number fields, switches and rows of choices. None of them knows what it changes.
 */
(function (CS) {
  'use strict';

  const {h, icon} = CS;

  /* What is inside a box, made anew: the control in use stays in use, and nothing jumps */
  CS.refill = function (box, parts) {
    const held = box.contains(document.activeElement) && document.activeElement.dataset.key, top = box.scrollTop;
    box.replaceChildren(...parts.flat(Infinity).filter(Boolean));
    box.scrollTop = top;
    const again = held && CS.$(`[data-key="${CSS.escape(held)}"]`, box);
    if (again) again.focus({preventScroll: true});
  };

  // ── Windows at a button ───────────────────────────────────────────────────

  const open = [];                       // the lowest first; a colour picker can open from inside another

  const pop = CS.pop = {
    /* Opens at `anchor` (or at the point `at`). build() gives what is inside; it is called again by refresh().
     * Pressing the same button again closes it. */
    open(anchor, {title, build, at, side, look, focus, done, keep, sticky}) {
      const key = anchor && (anchor.dataset.key || anchor);
      const same = open.find(one => key && one.key === key);
      if (same) { pop.close(same); return null; }
      open.slice().reverse().forEach(one => { if (!anchor || !one.box.contains(anchor)) pop.close(one); });
      const body = h('div', {class: 'cs-pop__body'});
      const box = h('div', {class: `cs-pop${look ? ` ${look}` : ''}`, role: 'dialog', 'aria-label': title, tabindex: '-1',
        data: {pop: ''}}, h('div', {class: 'cs-pop__head'}, h('h3', {text: title}), h('button', {type: 'button', class: 'cs-x',
        'aria-label': 'Close', on: {click: () => pop.close(one)}}, icon('fa-xmark'))), body);
      const one = {key, anchor, box, body, build, side, at, done, keep, sticky, back: document.activeElement};
      body.append(...[build()].flat(Infinity).filter(Boolean));
      CS.$('[data-pops]').append(box);
      open.push(one);
      settle(one);
      if (anchor && anchor.setAttribute) anchor.setAttribute('aria-expanded', 'true');
      const first = focus && !CS.phone() && CS.$(focus, box);
      (first || box).focus({preventScroll: true});
      CS.emit('sheet');
      return one;
    },

    close(one) {
      const n = open.indexOf(one);
      if (n < 0) return;
      open.splice(n).reverse().forEach(each => {
        const held = each.box.contains(document.activeElement), anchor = anchorOf(each);
        each.box.remove();
        if (anchor && anchor.setAttribute) anchor.setAttribute('aria-expanded', 'false');
        if (held) (anchor && anchor.isConnected ? anchor : CS.$('[data-stage]')).focus({preventScroll: true});
        if (each.done) each.done();
      });
      CS.emit('sheet');
    },
    closeAll() { if (open.length) pop.close(open[0]); },
    /* Builds what is inside once more, as after undo; the control in use stays in use */
    refresh() {
      open.forEach(one => {
        if (one.keep) return;
        const tall = one.box.offsetHeight;
        CS.refill(one.body, [one.build()]);
        if (one.box.offsetHeight !== tall) settle(one);                 // it grew or shrank: still whole on the screen, at its button
      });
    },
    /* After the buttons were made anew or something else was chosen: windows whose button is gone close */
    settle(again) {
      open.slice().forEach(one => {
        const anchor = one.anchor && anchorOf(one);
        if (one.anchor && !anchor.isConnected) pop.close(one);
        else if (anchor && anchor.setAttribute) anchor.setAttribute('aria-expanded', 'true');
      });
      if (again) pop.refresh();
    },
    any: () => open.length > 0,
    has: el => open.some(one => one.box.contains(el)),
    top: () => open[open.length - 1]
  };

  const anchorOf = one => (typeof one.key === 'string' && CS.$(`[data-key="${CSS.escape(one.key)}"]`)) || one.anchor;

  function settle(one) {
    if (CS.phone()) return;                              // a sheet at the foot of the screen: see the stylesheet
    const wide = one.box.offsetWidth, tall = one.box.offsetHeight, gap = 8;
    const from = one.at ? {left: one.at[0], right: one.at[0], top: one.at[1], bottom: one.at[1]}
      : anchorOf(one).getBoundingClientRect();
    let x = from.left, y = from.bottom + gap;
    if (one.side === 'right') { x = from.right + 12; y = from.top - 8; }
    if (one.side === 'end') x = from.right - wide;
    if (y + tall > innerHeight - 8) y = one.side !== 'right' && from.top - gap - tall > 8 ? from.top - gap - tall : innerHeight - tall - 8;
    one.box.style.left = `${Math.round(CS.clamp(x, 8, innerWidth - wide - 8))}px`;
    one.box.style.top = `${Math.round(Math.max(8, y))}px`;
  }

  document.addEventListener('pointerdown', e => {
    if (!open.length || pop.has(e.target) || e.target.closest('dialog')) return;
    const anchor = anchorOf(open[0]);
    if (anchor && anchor.contains && anchor.contains(e.target)) return;
    if (open[0].sticky && !e.target.closest('[data-toolbar], [data-panel]')) return;
    pop.closeAll();
  }, true);

  // ── Menus ─────────────────────────────────────────────────────────────────

  /* rows: [{label, icon, keys, run, off, on, danger} or null for a line] */
  function menuOf(rows, close) {
    const list = h('div', {class: 'cs-menu', role: 'menu'});
    rows.forEach(row => {
      if (!row) { if (list.lastChild && list.lastChild.tagName !== 'HR') list.append(h('hr')); return; }
      if (row.off) return;
      list.append(h('button', {type: 'button', role: row.on === undefined ? 'menuitem' : 'menuitemcheckbox', 'aria-checked': row.on,
        class: row.danger ? 'is-danger' : '', data: row.act ? {act: row.act} : {}, tabindex: '-1', on: {click: e => {
          e.stopPropagation();
          close();
          row.run();
        }}}, h('span', {class: 'cs-menu__icon'}, row.on !== undefined ? (row.on ? icon('fa-check') : null)
        : row.icon ? icon(row.icon) : null), h('span', {text: row.label}), row.keys ? h('kbd', {text: row.keys}) : null));
    });
    if (list.lastChild && list.lastChild.tagName === 'HR') list.lastChild.remove();
    list.addEventListener('keydown', e => {
      const all = CS.$$('button', list), at = all.indexOf(document.activeElement);
      const to = {ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1}[e.key];
      if (to === undefined) return;
      e.preventDefault();
      all[(to + all.length) % all.length].focus();
    });
    return list;
  }

  CS.menu = {
    at(anchor, title, rows, more) {
      const one = pop.open(anchor, Object.assign({title, look: 'cs-pop--menu', keep: true,
        build: () => menuOf(rows, () => pop.close(one))}, more));
      const first = one && CS.$('button[role]', one.box);
      if (first && !CS.phone()) first.focus({preventScroll: true});
      return one;
    },
    /* The menu of a right click or a long press */
    open: (x, y) => CS.menu.at(null, 'What to do', CS.commands(), {at: [x, y]})
  };

  // ── Controls ──────────────────────────────────────────────────────────────

  let count = 0;
  const shown = (n, places) => String(CS.round(n, places === undefined ? 2 : places));

  /* What a field says, as a number: "12,5" and "12.5 mm" are both fine */
  const numberIn = text => { const n = parseFloat(String(text).replace(',', '.')); return Number.isFinite(n) ? n : null; };

  const ui = CS.ui = {
    row: (label, ...controls) => h('div', {class: 'cs-row'}, label ? h('span', {class: 'cs-row__label', text: label}) : null,
      ...controls),
    part: (title, ...children) => h('section', {class: 'cs-part'}, title ? h('h4', {text: title}) : null, ...children),
    note: text => h('p', {class: 'cs-note', text}),

    /* act names the button; what it does is run(), or without it the action of that name */
    button: ({label, icon: sign, run, look, act, key, text, on, off, data, title}) => h('button', {type: 'button',
      class: `cs-btn${look ? ` cs-btn--${look}` : ''}${text === false ? ' cs-btn--icon' : ''}`, 'aria-label': text === false ? label : null,
      title: title || (text === false ? label : null), 'aria-pressed': on === undefined ? null : String(Boolean(on)), disabled: off,
      data: Object.assign({}, act ? {act} : {}, key ? {key} : {}, data), on: run ? {click: e => { if (act) e.stopPropagation(); run(e); }} : {}},
    sign ? icon(sign) : null, text === false ? null : h('span', {text: label})),

    /* input(value) while it moves, done(value) when it is let go. The number beside it can be typed. */
    slider({label, value, min, max, step, unit, places, input, done, key, middle}) {
      const id = `cs-c${++count}`, name = key || label;
      const range = h('input', {type: 'range', id, min, max, step: step || 1, value: String(value), class: 'cs-range',
        data: {key: `${name}-range`}});
      const box = h('input', {type: 'text', inputmode: 'decimal', class: 'cs-num', value: shown(value, places),
        'aria-label': `${label}${unit ? `, ${unit}` : ''}`, data: {key: `${name}-number`}});
      const fill = () => {
        const from = middle === undefined ? min : middle, a = (Math.min(from, range.value) - min) / (max - min);
        const b = (Math.max(from, range.value) - min) / (max - min);
        range.style.setProperty('--from', `${a * 100}%`);
        range.style.setProperty('--to', `${b * 100}%`);
      };
      const typed = () => {
        const n = numberIn(box.value);
        if (n === null) { box.value = shown(range.value, places); return; }
        const next = CS.clamp(n, min, max);
        range.value = String(next);
        box.value = shown(next, places);
        fill();
        input(next);
        done(next);
      };
      range.addEventListener('input', () => { box.value = shown(Number(range.value), places); fill(); input(Number(range.value)); });
      range.addEventListener('change', () => done(Number(range.value)));
      if (middle !== undefined) range.addEventListener('dblclick', () => { range.value = String(middle); box.value = shown(middle, places); fill(); input(middle); done(middle); });
      box.addEventListener('change', typed);
      box.addEventListener('focus', () => box.select());
      steps(box, step || 1, min, max, typed);
      fill();
      return h('div', {class: 'cs-slider'}, h('label', {for: id, text: label}), h('span', {class: 'cs-num__wrap'}, box,
        unit ? h('span', {class: 'cs-num__unit', text: unit, 'aria-hidden': 'true'}) : null), range);
    },

    /* A number with − and + */
    stepper({label, value, min, max, step, places, change, key, mixed}) {
      const box = h('input', {type: 'text', inputmode: 'decimal', class: 'cs-num', value: mixed ? '' : shown(value, places),
        placeholder: mixed ? '…' : null, 'aria-label': label, data: {key: `${key || label}-number`}});
      const go = by => { const n = numberIn(box.value); change(CS.clamp((n === null ? value : n) + by, min, max), true); };
      box.addEventListener('change', () => {
        const n = numberIn(box.value);
        if (n === null) box.value = shown(value, places); else change(CS.clamp(n, min, max), false);
      });
      box.addEventListener('focus', () => box.select());
      steps(box, step, min, max, () => box.dispatchEvent(new Event('change')));
      return h('div', {class: 'cs-stepper', role: 'group', 'aria-label': label},
        h('button', {type: 'button', 'aria-label': `${label}: smaller`, data: {key: `${key || label}-less`}, on: {click: () => go(-step)}},
          icon('fa-minus')), box, h('button', {type: 'button', 'aria-label': `${label}: larger`,
          data: {key: `${key || label}-more`}, on: {click: () => go(step)}}, icon('fa-plus')));
    },

    number({label, value, unit, places, change, key, min, max, step, short}) {
      const box = h('input', {type: 'text', inputmode: 'decimal', class: 'cs-num', value: shown(value, places), 'aria-label': label,
        data: {key: key || label}});
      box.addEventListener('change', () => {
        const n = numberIn(box.value);
        if (n === null) { box.value = shown(value, places); return; }
        change(CS.clamp(n, min === undefined ? -9999 : min, max === undefined ? 9999 : max));
      });
      box.addEventListener('focus', () => box.select());
      steps(box, step || 1, min, max, () => box.dispatchEvent(new Event('change')));
      return h('label', {class: 'cs-field'}, h('span', {text: short || label, 'aria-hidden': 'true'}), h('span', {class: 'cs-num__wrap'}, box,
        unit ? h('span', {class: 'cs-num__unit', text: unit, 'aria-hidden': 'true'}) : null));
    },

    /* options: [[value, label, icon or element or nothing], …] */
    choice({label, options, value, change, look, key}) {
      const box = h('div', {class: `cs-choice${look ? ` cs-choice--${look}` : ''}`, role: 'group', 'aria-label': label});
      options.forEach(([one, name, sign]) => box.append(h('button', {type: 'button', 'aria-pressed': String(CS.same(one, value)),
        'aria-label': sign && look !== 'tiles' ? name : null, title: sign && look !== 'tiles' ? name : null,
        data: {key: `${key || label}-${name}`}, on: {click: e => {
          CS.$$('button', box).forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget)));
          change(one);
        }}}, sign ? (typeof sign === 'string' ? icon(sign) : sign) : null, !sign || look === 'tiles' ? h('span', {text: name}) : null)));
      return box;
    },

    toggle({label, value, change, key, note, act}) {
      const button = h('button', {type: 'button', role: 'switch', class: 'cs-switch', 'aria-checked': String(Boolean(value)),
        data: Object.assign({key: key || label}, act ? {act} : {}), on: {click: () => {
          const next = button.getAttribute('aria-checked') !== 'true';
          button.setAttribute('aria-checked', String(next));
          change(next);
        }}}, h('span', {class: 'cs-switch__knob', 'aria-hidden': 'true'}), h('span', {class: 'cs-switch__text'}, h('span', {text: label}),
        note ? h('small', {text: note}) : null));
      return button;
    },

    search({label, value, input, key}) {
      const box = h('input', {type: 'search', placeholder: label, 'aria-label': label, value: value || '', autocomplete: 'off',
        spellcheck: 'false', data: {key: key || label}});
      box.addEventListener('input', () => input(box.value));
      return h('div', {class: 'cs-search'}, icon('fa-magnifying-glass'), box);
    }
  };

  /* The arrow keys in a number field; shift takes ten at once */
  function steps(box, step, min, max, apply) {
    box.addEventListener('keydown', e => {
      if (e.key === 'Enter') { box.blur(); e.preventDefault(); return; }
      if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
      e.preventDefault();
      const by = step * (e.shiftKey ? 10 : 1) * (e.key === 'ArrowUp' ? 1 : -1), n = numberIn(box.value) || 0;
      box.value = shown(CS.clamp(n + by, min === undefined ? -9999 : min, max === undefined ? 9999 : max));
      apply();
      box.select();
    });
  }

  /* One step of undo for a control that is dragged: input(value) as it moves, done() when it is let go.
   * recipe(item, value) gives the settings to change on each chosen item. */
  CS.tune = function (label, recipe) {
    let on = false;
    return {
      input(value) {
        if (!on) { CS.state.begin(); on = true; }
        CS.state.live(d => CS.doc.edit(d, CS.state.chosen, item => (item.lock ? null : recipe(item, value))));
      },
      done() { if (on) CS.state.end(label); on = false; }
    };
  };

  /* The same for the design itself: its page colour, its theme */
  CS.tuneDoc = function (label, recipe) {
    let on = false;
    return {
      input(value) { if (!on) { CS.state.begin(); on = true; } CS.state.live(d => recipe(d, value)); },
      done() { if (on) CS.state.end(label); on = false; }
    };
  };

  /* Something that scrolls sideways or down and fills itself as it comes into view */
  CS.lazily = function (fill) {
    const seen = new IntersectionObserver(entries => entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      seen.unobserve(entry.target);
      fill(entry.target);
    }), {rootMargin: '200px', scrollMargin: '200px'});
    return seen;
  };
}(CertStudio));
