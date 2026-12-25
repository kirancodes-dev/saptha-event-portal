/* The certificate studio (UPG-801): the keyboard. Every shortcut runs an action by its
 * name (studio.actions.js); the list a person can read is made from the same table.
 */
(function (CS) {
  'use strict';

  /* [keys, action, what it does]; mod is Ctrl, or Command on a Mac */
  const KEYS = [
    ['Often used', [
      ['mod+z', 'undo', 'Undo'], ['mod+shift+z', 'redo', 'Redo'], ['mod+s', 'save', 'Save now, and keep this version'],
      ['mod+c', null, 'Copy'], ['mod+x', null, 'Cut'], ['mod+v', null, 'Paste, also pictures and text from elsewhere'],
      ['mod+d', 'duplicate', 'Duplicate'], ['delete', 'delete', 'Delete'], ['mod+a', 'all', 'Choose everything'],
      ['escape', null, 'Finish, close or choose nothing']]],
    ['Text', [
      ['enter', 'edit', 'Edit the chosen text, or crop the picture'], ['t', 'new-text', 'Add a text'],
      ['mod+b', 'bold', 'Bold'], ['mod+i', 'italic', 'Italic'], ['mod+u', 'underline', 'Underline'],
      ['@', null, 'While typing: put in a detail, like the name']]],
    ['Placing', [
      ['arrows', null, 'Move a little; with shift, more'], ['tab', null, 'Go to the next item'],
      ['mod+g', 'group', 'Group'], ['mod+shift+g', 'ungroup', 'Ungroup'], ['mod+l', 'lock', 'Lock or unlock'],
      [']', 'front', 'Bring to the front'], ['[', 'back', 'Send to the back'], ['mod+]', 'forward', 'Bring forward'],
      ['mod+[', 'backward', 'Send backward'], ['mod+alt+c', 'copy-style', 'Copy the style'],
      ['mod+alt+v', 'paste-style', 'Paste the style']]],
    ['Looking', [
      ['mod+plus', 'zoom-in', 'Closer'], ['mod+minus', 'zoom-out', 'Further away'], ['mod+0', 'zoom-fit', 'The whole page'],
      ['mod+1', 'zoom-100', 'Real size'], ['space', null, 'Hold and drag to move the page'], ['g', 'grid', 'Grid'],
      ['r', 'rulers', 'Rulers'],
      ['p', 'preview', 'Preview'], ['?', 'help', 'This list']]],
    ['With the mouse', [
      ['shift', null, 'Hold: choose several; keep a line straight; turn in steps of 15°'],
      ['alt', null, 'Hold: no guides; size from the middle; drag to copy'],
      ['alt', null, 'Click: choose what lies under']]]
  ];

  const table = {};
  KEYS.forEach(([, rows]) => rows.forEach(([keys, act]) => { if (act) table[keys] = act; }));
  Object.assign(table, {'mod+y': 'redo', 'mod+=': 'zoom-in', 'mod+-': 'zoom-out', 'backspace': 'delete', 'c': 'crop',
    'shift+plus': 'zoom-in'});

  const typing = el => Boolean(el && el.closest && (el.closest('[contenteditable]:not([contenteditable="false"]), textarea, select')
    || (el.closest('input') && !['range', 'checkbox', 'radio', 'button', 'color'].includes(el.type))));

  function named(e) {
    const mod = e.ctrlKey || e.metaKey, code = e.code || '';
    // With Ctrl or Alt the letter is taken from the key itself: Alt makes other signs of it on a Mac
    let key = mod || e.altKey ? ({BracketLeft: '[', BracketRight: ']', Equal: '=', NumpadAdd: 'plus', Minus: 'minus',
      NumpadSubtract: 'minus'}[code] || (/^Key[A-Z]$/.test(code) && /[^a-z]/i.test(e.key) ? code.slice(3) : '')
      || (/^Digit\d$/.test(code) ? code.slice(5) : '') || e.key) : e.key;
    key = key.toLowerCase();
    if (key === '+') key = 'plus';
    const shift = e.shiftKey && /^[a-z]$|^plus$/.test(key);
    return `${mod ? 'mod+' : ''}${shift ? 'shift+' : ''}${e.altKey ? 'alt+' : ''}${key}`;
  }

  const ARROWS = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
  /* The page itself is in use, and not a button that lies over it */
  const onStage = () => {
    const el = document.activeElement;
    return !el || el === document.body
      || Boolean(el.closest('[data-stage]') && !el.closest('[data-toolbar], [data-quick], [data-stage-free], button, input, select, a'));
  };

  function pressed(e) {
    if (e.defaultPrevented || document.querySelector('dialog[open], [data-show]') || CS.pointer.active()) return;
    const name = named(e), write = typing(e.target), inPop = CS.pop.has(e.target);
    if (name === 'escape') { if (escape(e)) e.preventDefault(); return; }
    if (['mod+s', 'mod+z', 'mod+shift+z', 'mod+y'].includes(name) && !(write && e.target.closest('input, textarea'))) {
      e.preventDefault();
      CS.act[table[name]]();
      return;
    }
    if (name === 'mod+s') { e.preventDefault(); e.target.blur(); CS.act.save(); return; }
    if (write || CS.mode) return;
    if (e.key in ARROWS) {
      if (!CS.state.chosen.length || inPop || e.target.closest('[data-panel], [data-rail], input, [role="menu"]')) return;
      e.preventDefault();
      const by = e.shiftKey ? 10 : 1;
      CS.act.nudge(ARROWS[e.key][0] * by, ARROWS[e.key][1] * by);
      return;
    }
    if (e.key === 'Tab') { if (onStage() && CS.act.walk(e.shiftKey ? -1 : 1)) e.preventDefault(); return; }
    if (e.key === 'Enter' && !onStage()) return;
    if (inPop && !name.startsWith('mod+')) return;
    const act = table[name];
    if (!act || !CS.act[act]) return;
    e.preventDefault();
    CS.act[act]();
  }

  /* One thing at a time: a tool, a text, a window, a group, the choice */
  function escape(e) {
    if (CS.mode && CS.mode.leave) { CS.mode.leave(); return true; }
    if (CS.text && CS.text.id) { CS.text.close(); return true; }
    if (CS.pop.any()) { CS.pop.close(CS.pop.top()); return true; }
    if (typing(e.target)) { e.target.blur(); return true; }
    if (CS.state.inside) { CS.state.pick(CS.doc.whole(CS.state.doc, CS.state.chosen)); return true; }
    if (CS.state.chosen.length) { CS.state.pick([]); return true; }
    return false;
  }

  function clipboard(e) {
    if (typing(e.target) || document.querySelector('dialog[open]')) return;
    if (e.type === 'paste') CS.clip.pasted(e);
    else if (!String(document.getSelection()) && CS.clip.copy(e) && e.type === 'cut') CS.act.delete();
  }

  const SIGNS = {arrows: '← ↑ → ↓', escape: 'Esc', delete: 'Del', enter: 'Enter', tab: 'Tab', space: 'Space', plus: '+', minus: '−'};

  function help() {
    const body = CS.h('div', {class: 'cs-keys', data: {help: ''}}, KEYS.map(([title, rows]) => CS.h('section', {}, CS.h('h3', {text: title}),
      CS.h('dl', {}, rows.map(([keys, , what]) => CS.h('div', {}, CS.h('dt', {}, CS.keysText(keys)
        .replace(/[a-z]+$|^[a-z]+$/, word => SIGNS[word] || word.charAt(0).toUpperCase() + word.slice(1)).split(' ')
        .map(part => CS.h('kbd', {text: part}))), CS.h('dd', {text: what})))))));
    CS.ask({title: 'Keys that save time', body, wide: true, choices: [[true, 'Close', 'main']]});
  }

  CS.keys = {
    typing,
    start() {
      document.addEventListener('keydown', pressed);
      ['copy', 'cut', 'paste'].forEach(name => document.addEventListener(name, clipboard));
      CS.act.help = help;
    }
  };
}(CertStudio));
