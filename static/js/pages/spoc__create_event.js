/* Create-event wizard (UPG-73, UPG-74). The page works without this script (all
   steps show and the server checks everything); with it, the steps show one at a
   time, each kind of event shows only its own fields, and the judging, sponsor and
   question builders fill their hidden JSON fields. Every node is built with the
   DOM, never from HTML strings (BLK-19). */
(function () {
  'use strict';
  var form = document.getElementById('wz-form');
  if (!form) return;
  var root = form.closest('.wz');
  var TYPES = JSON.parse(document.getElementById('wz-types').textContent || '{}');
  var steps = Array.prototype.slice.call(form.querySelectorAll('.wz-step'));
  var nav = document.getElementById('wz-nav');
  var pager = document.getElementById('wz-pager');
  var back = document.getElementById('wz-back');
  var next = document.getElementById('wz-next');
  var current = 1;
  var hadErrors = !!document.getElementById('wz-errors');

  function $(sel, scope) { return (scope || form).querySelector(sel); }
  function $$(sel, scope) { return Array.prototype.slice.call((scope || form).querySelectorAll(sel)); }
  function el(tag, attrs, children) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') n.textContent = attrs[k];
      else if (k === 'value') n.value = attrs[k];
      else if (k === 'checked') n.checked = !!attrs[k];
      else n.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }
  function toast(msg, type) { if (window.showToast) window.showToast(msg, type || 'info'); }
  function selectedType() {
    var r = $('input[name="event_type"]:checked');
    return r ? r.value : '';
  }
  function spec() { return TYPES[selectedType()] || TYPES.custom || {}; }
  function kindName() {   // a custom event is called what its SPOC calls it (UPG-584)
    var own = $('#f-kind-name');
    return (selectedType() === 'custom' && own && own.value.trim()) || spec().name || '';
  }

  // ── Steps ──────────────────────────────────────────────────────────────
  root.classList.add('js');
  nav.hidden = false;
  pager.hidden = false;

  function show(n, opening) {
    unsay();
    current = Math.max(1, Math.min(steps.length, n));
    steps.forEach(function (s) { s.classList.toggle('is-active', +s.dataset.step === current); });
    var saved = document.getElementById('templates');   // a way to start, so only on step 1 (UPG-586)
    if (saved) saved.hidden = current !== 1;
    $$('[data-step-go]', nav).forEach(function (b) {
      var i = +b.dataset.stepGo;
      if (i === current) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
      b.classList.toggle('is-done', i < current);
    });
    var tab = $('[aria-current="step"]', nav);   // the step you're on, in view on a phone too (UPG-831)
    if (tab) nav.scrollLeft += tab.getBoundingClientRect().left - nav.getBoundingClientRect().left
      - (nav.clientWidth - tab.offsetWidth) / 2;
    back.disabled = current === 1;
    next.hidden = current === steps.length;
    if (current === steps.length) buildSummary();
    if (opening) return;                    // the page opens at its own top (UPG-644)
    var h = steps[current - 1].querySelector('h2');
    if (h) { h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
    window.scrollTo({ top: Math.max(0, root.getBoundingClientRect().top + window.scrollY - 90), behavior: 'smooth' });
  }

  // What is missing stands at its field, one at a time, and goes once it's put
  // right. As messages at the bottom they piled up over Next (UPG-840)
  var note = null;
  function unsay() {
    if (!note) return;
    note.at.classList.remove('is-invalid');
    note.at.removeAttribute('aria-invalid');
    note.box.remove();
    note = null;
  }
  function problem(field, msg) {
    unsay();
    if (!field) { toast(msg, 'warning'); return false; }
    var kinds = field.name === 'event_type' && field.closest('.wz-kinds');
    note = { at: field, box: el('p', { id: 'wz-problem', role: 'alert', text: msg }) };
    if (kinds) kinds.parentNode.insertBefore(note.box, kinds);
    else (field.closest('.input-group') || field).insertAdjacentElement('afterend', note.box);
    if (!kinds) { field.classList.add('is-invalid'); field.setAttribute('aria-invalid', 'true'); }
    field.focus({ preventScroll: true });
    (kinds ? note.box : field).scrollIntoView({ block: 'center' });
    return false;
  }
  form.addEventListener('input', unsay);
  form.addEventListener('change', unsay);

  function stepOk(n) {
    var s = spec();
    if (n === 1 && !selectedType()) return problem($('input[name="event_type"]'), 'Choose the kind of event first. If none fits, take "Custom event", the last one.');
    if (n === 2 && !$('#f-title').value.trim()) return problem($('#f-title'), 'Give the event a title.');
    if (n === 3) {
      if (!$('#f-date').value) return problem($('#f-date'), 'Choose the date it starts.');
      if (!s.fest && !$('#f-deadline').value) return problem($('#f-deadline'), 'Choose the last date to register.');
      var mode = ($('input[name="event_mode"]:checked') || {}).value || 'offline';
      if (mode !== 'online' && !$('#f-venue').value.trim() && !$('#f-room').value)
        return problem($('#f-venue'), 'Add a venue or pick a room.');
      if (selectedType() === 'custom') {
        var gap = stageProblem();
        if (gap) return problem(gap.field, gap.msg);
      }
    }
    if (n === 5) {
      var missing = $$('.type-details:not([disabled]) [required]').filter(function (f) { return !f.value.trim(); })[0];
      if (missing) return problem(missing, 'Fill in the required details for this kind of event.');
    }
    if (n === 6 && !s.fest) {
      var bad = formProblem();
      if (bad) return problem(bad.field, bad.msg);
    }
    return true;
  }

  // The phone's Back goes one step back, not out of the page with everything typed (UPG-840)
  function go(n) {
    var from = history.state || {};
    if (from.wizardFrom === n) { history.back(); return; }
    var left = current;
    show(n);
    if (current !== left) history.pushState({ wizard: current, wizardFrom: left }, '');
  }
  window.addEventListener('popstate', function (e) { if (e.state && e.state.wizard) show(e.state.wizard); });
  function stopAt(n) { show(n, true); stepOk(n); }     // the step first, then what is missing on it

  // Leaving with something typed asks first: nothing is saved before the last step (UPG-840)
  var typed = false;
  function touched(e) { if (!e || e.target.name !== 'event_type') typed = true; }
  form.addEventListener('input', touched);
  form.addEventListener('change', touched);
  window.addEventListener('beforeunload', function (e) { if (typed) { e.preventDefault(); e.returnValue = ''; } });

  back.addEventListener('click', function () { go(current - 1); });
  next.addEventListener('click', function () { if (stepOk(current)) go(current + 1); });
  $$('[data-step-go]', nav).forEach(function (b) {
    b.addEventListener('click', function () {
      var target = +b.dataset.stepGo;
      for (var i = current; i < target; i++) { if (!stepOk(i)) { stopAt(i); return; } }
      go(target);
    });
  });

  // ── The kind of event ──────────────────────────────────────────────────
  function setIf(sel, value, force) {
    var f = $(sel);
    if (f && (force || !f.value)) f.value = value;
  }

  var featureBoxes = $$('[data-features] input[name="tools"]');

  function applyType(initial) {
    var key = selectedType();
    var s = spec();
    // Each type's own fields; the others are disabled so they don't submit
    var fest = !!s.fest;
    var hasDetails = false;
    $$('.type-details').forEach(function (fs) {
      // The company and eligibility fields follow the Placement tick, on any kind (UPG-582)
      var box = fs.dataset.forTool ? document.getElementById('feat-' + fs.dataset.forTool) : null;
      var on = box ? box.checked && !fest : fs.dataset.forType === key;
      fs.hidden = !on;
      fs.disabled = !on;
      if (on) hasDetails = true;
    });
    $$('[data-hide-for-fest]').forEach(function (n) { n.hidden = fest; });
    $$('[data-show-for-fest]').forEach(function (n) { n.hidden = !fest; });
    // A custom event has its own name and stages (UPG-584)
    $$('[data-custom-only]').forEach(function (n) { n.hidden = key !== 'custom'; });
    // Rounds, judging, prizes: asked only when one of their tools is ticked (UPG-583)
    var on = featureBoxes.filter(function (b) { return b.checked; }).map(function (b) { return b.value; });
    $$('[data-tool-part]').forEach(function (n) {
      n.hidden = fest || !n.dataset.toolPart.split(' ').some(function (k) { return on.indexOf(k) !== -1; });
    });
    $('#nothing-specific').hidden = hasDetails || !$('#competition-block').hidden;
    if (!initial) {
      // Defaults for the newly chosen kind; the SPOC can change them
      setIf('#f-category', s.category, true);
      setIf('#f-participation', s.participation, true);
      setIf('#f-team-min', (s.team || [1, 1])[0], true);
      setIf('#f-team-max', (s.team || [1, 1])[1], true);
      var mode = $('#mode-' + (s.mode || 'offline'));
      if (mode) mode.checked = true;
      $$('input[name="allowed_participants"]').forEach(function (c) {
        c.checked = (s.audience || ['student']).indexOf(c.value) !== -1;
      });
    }
    var ticks = $('[data-features]');   // the kind ticks them, so not before one is chosen (UPG-840)
    if (ticks && !key) ticks.hidden = true;
    applyMode();
    applyParticipation();
    followKind();
    drawSuggest();
  }

  // UPG-782: an event being edited shows its own kind; "Change" opens the whole list
  var changeKind = $('[data-change-kind]');
  if (changeKind) changeKind.addEventListener('click', function () {
    document.getElementById('wz-kinds').removeAttribute('data-folded');
    var on = $('input[name="event_type"]:checked');
    if (on) on.focus();
  });

  // UPG-597: picking a sport sets the team size to that sport's usual list
  // (volleyball 6 to 14); the SPOC can still change it
  form.addEventListener('change', function (e) {
    var t = e.target;
    if (!t || t.name !== 'detail_' + selectedType() + '__sport') return;
    var size = (spec().sport_rosters || {})[t.value];
    if (!size) return;
    setIf('#f-participation', size[1] > 1 ? 'Team' : 'Individual', true);
    setIf('#f-team-min', size[0], true);
    setIf('#f-team-max', size[1], true);
    applyParticipation();
    toast('Team size set to ' + size[0] + '–' + size[1] + ' players for ' + t.value + '. You can change it.');
  });

  // UPG-684: Solo, Duo or Group sets who takes part, so a solo contest doesn't
  // ask for a team name; a group size already typed is kept
  form.addEventListener('change', function (e) {
    var t = e.target;
    if (!t || t.name !== 'detail_' + selectedType() + '__performance_size') return;
    var size = (spec().act_sizes || {})[t.value];
    if (!size) return;
    var least = +$('#f-team-min').value, most = +$('#f-team-max').value;
    var teams = $('#f-participation').value === 'Team';
    if (size[1] > size[0] && teams && least >= size[0] && most > size[0]) return;
    setIf('#f-participation', size[1] > 1 ? 'Team' : 'Individual', true);
    setIf('#f-team-min', size[0], true);
    setIf('#f-team-max', size[1], true);
    applyParticipation();
    toast((size[1] === 1 ? 'People now register alone'
      : 'Teams are now ' + (size[0] === size[1] ? size[0] : size[0] + '–' + size[1]) + ' people')
      + ' (step 4). You can change it.');
  });

  function applyMode() {
    var mode = ($('input[name="event_mode"]:checked') || {}).value || 'offline';
    $$('[data-mode]').forEach(function (n) { n.hidden = n.dataset.mode.split(' ').indexOf(mode) === -1; });
  }
  function applyParticipation() {
    var p = $('#f-participation').value;
    $('#team-row').hidden = p === 'Individual';
    var members = document.getElementById('member-fields');
    if (members) members.hidden = p === 'Individual';
  }

  // UPG-531, UPG-583: picking a kind ticks its tools, until the SPOC changes a tick themselves
  var featuresTouched = false;
  featureBoxes.forEach(function (b) { b.addEventListener('change', function () { featuresTouched = true; }); });
  $$('input[name="event_type"]').forEach(function (r) {
    r.addEventListener('change', function () {
      if (featuresTouched) return;
      featureBoxes.forEach(function (b) { b.checked = (' ' + b.dataset.onFor).indexOf(' ' + r.value + ' ') !== -1; });
    });
  });
  // After the ticks above, so the fields a tick opens match the new kind (UPG-582)
  $$('input[name="event_type"]').forEach(function (r) { r.addEventListener('change', function () { applyType(false); }); });
  featureBoxes.forEach(function (b) { b.addEventListener('change', function () { applyType(true); }); });
  $$('input[name="event_mode"]').forEach(function (r) { r.addEventListener('change', applyMode); });
  $('#f-participation').addEventListener('change', applyParticipation);

  // ── Banner preview (https only) ────────────────────────────────────────
  var banner = $('#f-banner');
  var preview = document.getElementById('banner-preview');
  function previewBanner() {
    var u = banner.value.trim();
    var ok = /^https:\/\//i.test(u);
    preview.hidden = !ok;
    if (ok) preview.src = u; else preview.removeAttribute('src');
  }
  banner.addEventListener('change', previewBanner);
  preview.addEventListener('error', function () { preview.hidden = true; });

  // ── AI writer (description and rules) ──────────────────────────────────
  var aiBox = document.getElementById('ai-box');
  document.getElementById('ai-toggle').addEventListener('click', function () { aiBox.hidden = !aiBox.hidden; });
  document.getElementById('ai-go').addEventListener('click', function () {
    var btn = this;
    var title = $('#f-title').value.trim();
    if (!title) return problem($('#f-title'), 'Enter the event title first.');
    btn.disabled = true;
    var csrf = (document.querySelector('meta[name="csrf-token"]') || {}).content || '';
    fetch('/spoc/marketing/event_writer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
      body: JSON.stringify({ title: title, prompt: document.getElementById('ai-prompt').value.trim(),
                             event_type: kindName() })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.description) $('#f-description').value = d.description;
      if (d.rules) $('#f-rules').value = d.rules;
      if (d.description || d.rules) { touched(); toast('Written. Read it through and edit before saving.', 'success'); aiBox.hidden = true; }
      else toast(d.error || "The assistant couldn't write this now.", 'danger');
    }).catch(function () { toast("The assistant couldn't be reached.", 'danger'); })
      .finally(function () { btn.disabled = false; });
  });

  // ── Builders: judging criteria, sponsors, extra questions ──────────────
  function readJson(id) {
    try { var v = JSON.parse(document.getElementById(id).value || '[]'); return Array.isArray(v) ? v : []; }
    catch (e) { return []; }
  }
  function removeBtn(label, onClick) {
    var b = el('button', { type: 'button', 'class': 'btn btn-outline-danger btn-sm', 'aria-label': label },
               [el('i', { 'class': 'fas fa-xmark', 'aria-hidden': 'true' })]);
    b.addEventListener('click', onClick);
    return b;
  }

  // Judging criteria
  var crit = readJson('crit-json');
  var critRows = document.getElementById('crit-rows');
  function syncCrit() { document.getElementById('crit-json').value = JSON.stringify(crit.filter(function (c) { return (c.name || '').trim(); })); }
  function drawCrit() {
    critRows.textContent = '';
    crit.forEach(function (c, i) {
      var name = el('input', { 'class': 'form-control', placeholder: 'Criterion, e.g. Innovation', 'aria-label': 'Criterion ' + (i + 1), value: c.name || '' });
      var max = el('input', { 'class': 'form-control', type: 'number', min: '1', max: '1000', 'aria-label': 'Maximum score', value: c.max_score || 10 });
      var desc = el('input', { 'class': 'form-control', placeholder: 'What judges look for', 'aria-label': 'Description', value: c.description || '' });
      name.addEventListener('input', function () { c.name = name.value; syncCrit(); });
      max.addEventListener('input', function () { c.max_score = +max.value || 10; syncCrit(); });
      desc.addEventListener('input', function () { c.description = desc.value; syncCrit(); });
      critRows.appendChild(el('div', { 'class': 'builder-row' }, [name, max, desc,
        removeBtn('Remove criterion', function () { crit.splice(i, 1); drawCrit(); syncCrit(); })]));
    });
  }
  var RUBRICS = {
    competition: [['Innovation', 10], ['Technical execution', 10], ['Impact', 10], ['Presentation', 10]],
    cultural: [['Performance', 10], ['Creativity', 10], ['Stage presence', 10], ['Overall impression', 10]],
    learning: [['Content', 10], ['Delivery', 10]],
    other: [['Overall', 10]]
  };
  document.getElementById('crit-add').addEventListener('click', function () { crit.push({ name: '', max_score: 10, description: '' }); drawCrit(); critRows.lastChild.querySelector('input').focus(); });
  document.getElementById('crit-defaults').addEventListener('click', function () {
    // UPG-595: the kind of event's own criteria (a cultural competition's by
    // its discipline), then its group's
    var s = spec(), set = null;
    var disc = $('[name="detail_' + selectedType() + '__discipline"]');
    if (s.rubrics_by_discipline && disc && s.rubrics_by_discipline[disc.value]) set = s.rubrics_by_discipline[disc.value];
    if (!set && s.rubric && s.rubric.length) set = s.rubric;
    if (!set) set = RUBRICS[s.group] || RUBRICS.competition;
    crit = set.map(function (p) { return { name: p[0], max_score: p[1], description: p[2] || '' }; });
    drawCrit(); syncCrit();
  });

  // Sponsors
  var sponsors = readJson('sponsors-json');
  var sponsorRows = document.getElementById('sponsor-rows');
  function syncSponsors() { document.getElementById('sponsors-json').value = JSON.stringify(sponsors.filter(function (s) { return (s.name || '').trim(); })); }
  function drawSponsors() {
    sponsorRows.textContent = '';
    sponsors.forEach(function (s, i) {
      var name = el('input', { 'class': 'form-control', placeholder: 'Sponsor name', 'aria-label': 'Sponsor ' + (i + 1), value: s.name || '' });
      var tier = el('select', { 'class': 'form-select', 'aria-label': 'Tier' }, ['Title', 'Gold', 'Silver', 'Partner', 'Media'].map(function (t) {
        return el('option', { value: t, text: t });
      }));
      tier.value = s.tier || 'Partner';
      var logo = el('input', { 'class': 'form-control', type: 'url', placeholder: 'Logo https://…', 'aria-label': 'Logo address', value: s.logo_url || '' });
      var site = el('input', { 'class': 'form-control', type: 'url', placeholder: 'Website https://…', 'aria-label': 'Website', value: s.website || '' });
      [[name, 'name'], [tier, 'tier'], [logo, 'logo_url'], [site, 'website']].forEach(function (p) {
        p[0].addEventListener('input', function () { s[p[1]] = p[0].value; syncSponsors(); });
        p[0].addEventListener('change', function () { s[p[1]] = p[0].value; syncSponsors(); });
      });
      sponsorRows.appendChild(el('div', { 'class': 'builder-row sponsor' }, [name, tier, logo, site,
        removeBtn('Remove sponsor', function () { sponsors.splice(i, 1); drawSponsors(); syncSponsors(); })]));
    });
  }
  document.getElementById('sponsor-add').addEventListener('click', function () { sponsors.push({ tier: 'Partner' }); drawSponsors(); syncSponsors(); sponsorRows.lastChild.querySelector('input').focus(); });

  // A custom event's stages: a name and a date each, in the SPOC's order (UPG-584)
  var stages = readJson('stages-json');
  var stageRows = document.getElementById('stage-rows');
  function filled(s) { return !!((s.name || '').trim() || s.date || s.time); }
  function namedStages() { return stages.filter(filled); }
  function syncStages() { document.getElementById('stages-json').value = JSON.stringify(namedStages()); }
  function drawStages() {
    stageRows.textContent = '';
    stages.forEach(function (s, i) {
      var n = i + 1;
      var name = el('input', { 'class': 'form-control', maxlength: '60', placeholder: 'Stage, e.g. Auditions', 'aria-label': 'Stage ' + n + ' name', value: s.name || '' });
      var date = el('input', { 'class': 'form-control', type: 'date', 'aria-label': 'Stage ' + n + ' date', value: s.date || '' });
      var time = el('input', { 'class': 'form-control', type: 'time', 'aria-label': 'Stage ' + n + ' time (optional)', value: s.time || '' });
      [[name, 'name'], [date, 'date'], [time, 'time']].forEach(function (p) {
        ['input', 'change'].forEach(function (ev) { p[0].addEventListener(ev, function () { s[p[1]] = p[0].value; syncStages(); }); });
      });
      function move(d) { stages[i] = stages[i + d]; stages[i + d] = s; drawStages(); syncStages(); }
      stageRows.appendChild(el('div', { 'class': 'builder-row stage', 'data-stage-row': n }, [name, date, time,
        moveBtn('Move stage ' + n + ' up', 'fa-arrow-up', function () { move(-1); }, i === 0),
        moveBtn('Move stage ' + n + ' down', 'fa-arrow-down', function () { move(1); }, i === stages.length - 1),
        removeBtn('Remove stage ' + n, function () { stages.splice(i, 1); drawStages(); syncStages(); })]));
    });
    document.getElementById('stage-add').disabled = stages.length >= 15;
  }
  document.getElementById('stage-add').addEventListener('click', function () {
    stages.push({ name: '', date: '', time: '' });
    drawStages();
    stageRows.lastChild.querySelector('input').focus();
  });
  function stageProblem() {
    var before = '', found = null;
    stages.forEach(function (s, i) {
      if (found || !filled(s)) return;
      var box = stageRows.children[i].querySelectorAll('input');
      var name = (s.name || '').trim(), at = s.date + 'T' + (s.time || '00:00');
      if (!name) found = { field: box[0], msg: 'Give the stage a name.' };
      else if (!s.date) found = { field: box[1], msg: 'Choose a date for "' + name + '".' };
      else if (at < before) found = { field: box[1], msg: '"' + name + '" is dated before the stage above it.' };
      before = at;
    });
    return found;
  }

  // ── Step 6: the registration form, exactly as listed (UPG-219) ─────────
  // Name and email are fixed rows in the page; phone and USN start as ordinary
  // questions the SPOC can change or remove (a faculty programme starts with the
  // department instead, UPG-711); the type's catalogue questions are only suggested. Editing an event shows the form instead (the builder changes it).
  var FIXED_IDS = ['full_name', 'name', 'email'];
  var DEFAULT_ROWS = [
    { id: 'phone', type: 'tel', label: 'Phone Number', placeholder: '10-digit mobile', required: true, options: [], help_text: '' },
    { id: 'usn', type: 'text', label: 'USN / Roll Number', placeholder: 'e.g. 1SN21CS001', required: false, options: [], help_text: '' }
  ];
  var CHOICE_KINDS = ['select', 'radio', 'checkbox_group'];
  var KINDS = [['text', 'Short answer'], ['textarea', 'Long answer'], ['number', 'Number'], ['url', 'Link'],
               ['email', 'Email'], ['tel', 'Phone'], ['select', 'Dropdown'], ['radio', 'One choice'],
               ['checkbox_group', 'Checkboxes'], ['date', 'Date']];
  var SUGGEST = {};
  try { SUGGEST = JSON.parse((document.getElementById('wz-suggest') || {}).textContent || '{}') || {}; } catch (e) { SUGGEST = {}; }
  var fieldRows = document.getElementById('field-rows');
  var formJson = document.getElementById('form-json');
  var extras = [];
  function usualRows() {
    var s = spec();
    return JSON.parse(JSON.stringify(DEFAULT_ROWS.filter(function (f) {
      return (s.leaves_out || []).indexOf(f.id) === -1;
    }).concat(s.asks || [])));
  }
  var usual = JSON.stringify(usualRows());
  // Another kind chosen: its own questions, unless the SPOC has changed the list
  function followKind() {
    if (!fieldRows || JSON.stringify(extras) !== usual) return;
    extras = usualRows();
    usual = JSON.stringify(extras);
    drawFields();
  }
  if (fieldRows && formJson) {
    extras = formJson.value.trim() ? readJson('form-json') : usualRows();
    extras = extras.filter(function (f) { return f && FIXED_IDS.indexOf(f.id) === -1; }).map(function (f) {
      // "Checkboxes" with choices was saved as one tick box before UPG-219
      if (f.type === 'checkbox' && (f.options || []).length) f.type = 'checkbox_group';
      return f;
    });
  }
  function askedRows() { return extras.filter(function (f) { return (f.label || '').trim(); }); }
  function syncFields() { if (formJson) formJson.value = JSON.stringify(askedRows()); }
  function moveBtn(label, icon, onClick, disabled) {
    var b = el('button', { type: 'button', 'class': 'btn btn-outline-secondary btn-sm', 'aria-label': label },
               [el('i', { 'class': 'fas ' + icon, 'aria-hidden': 'true' })]);
    b.disabled = !!disabled;
    b.addEventListener('click', onClick);
    return b;
  }
  function drawSuggest() {
    var block = document.getElementById('suggest-block');
    var chips = document.getElementById('suggest-chips');
    if (!block || !chips) return;
    chips.textContent = '';
    var have = extras.map(function (f) { return f.id; });
    var offer = (SUGGEST[selectedType()] || []).filter(function (q) { return have.indexOf(q.id) === -1; });
    offer.forEach(function (q) {
      var b = el('button', { type: 'button', 'class': 'btn btn-outline-secondary btn-sm', 'data-suggest': q.id },
                 [el('i', { 'class': 'fas fa-plus me-1', 'aria-hidden': 'true' }), document.createTextNode(q.label)]);
      b.addEventListener('click', function () {
        extras.push(JSON.parse(JSON.stringify(q)));
        drawFields(); syncFields(); drawSuggest();
      });
      chips.appendChild(b);
    });
    block.hidden = !offer.length;
  }
  function drawFields() {
    if (!fieldRows) return;
    fieldRows.textContent = '';
    extras.forEach(function (f, i) {
      var label = el('input', { 'class': 'form-control', placeholder: 'Question, e.g. T-shirt size', 'aria-label': 'Question ' + (i + 3), value: f.label || '' });
      var kind = el('select', { 'class': 'form-select', 'aria-label': 'Answer type' }, KINDS.map(function (k) { return el('option', { value: k[0], text: k[1] }); }));
      kind.value = f.type || 'text';
      if (kind.value !== (f.type || 'text')) { kind.value = 'text'; f.type = 'text'; }
      var opts = el('input', { 'class': 'form-control', placeholder: 'Choices, comma-separated', 'aria-label': 'Choices', value: (f.options || []).join(', ') });
      var reqId = 'req-' + f.id;
      var req = el('input', { type: 'checkbox', 'class': 'form-check-input', id: reqId, checked: f.required });
      var reqWrap = el('div', { 'class': 'form-check pt-2' }, [req, el('label', { 'class': 'form-check-label', 'for': reqId, text: 'Required' })]);
      function needOpts() {
        // Kept in its column when unused, so every row's buttons line up
        var off = CHOICE_KINDS.indexOf(kind.value) === -1;
        opts.classList.toggle('is-unused', off);
        opts.disabled = off;
        if (off) opts.setAttribute('aria-hidden', 'true'); else opts.removeAttribute('aria-hidden');
      }
      label.addEventListener('input', function () { f.label = label.value; syncFields(); });
      kind.addEventListener('change', function () { f.type = kind.value; needOpts(); syncFields(); });
      opts.addEventListener('input', function () { f.options = opts.value.split(',').map(function (o) { return o.trim(); }).filter(Boolean); syncFields(); });
      req.addEventListener('change', function () { f.required = req.checked; syncFields(); });
      needOpts();
      function move(d) { var j = i + d; extras[i] = extras[j]; extras[j] = f; drawFields(); syncFields(); }
      fieldRows.appendChild(el('div', { 'class': 'builder-row field', 'data-question': f.id }, [label, kind, opts, reqWrap,
        moveBtn('Move up', 'fa-arrow-up', function () { move(-1); }, i === 0),
        moveBtn('Move down', 'fa-arrow-down', function () { move(1); }, i === extras.length - 1),
        removeBtn('Remove question', function () { extras.splice(i, 1); drawFields(); syncFields(); drawSuggest(); })]));
    });
  }
  var fieldAdd = document.getElementById('field-add');
  if (fieldAdd) fieldAdd.addEventListener('click', function () {
    extras.push({ id: 'q_' + Math.random().toString(36).slice(2, 8), type: 'text', label: '', placeholder: '', required: false, options: [], help_text: '' });
    drawFields(); fieldRows.lastChild.querySelector('input').focus();
  });
  function formProblem() {
    var bad = askedRows().filter(function (f) { return CHOICE_KINDS.indexOf(f.type) !== -1 && !(f.options || []).length; })[0];
    if (!bad) return null;
    var row = fieldRows && fieldRows.querySelector('[data-question="' + bad.id + '"] input[aria-label="Choices"]');
    return { field: row, msg: '"' + bad.label + '" needs at least one choice.' };
  }

  // ── Ticket types (UPG-155) ─────────────────────────────────────────────
  var ttRows = document.getElementById('tt-rows');
  var ttTemplate = document.getElementById('tt-template');
  if (ttRows && ttTemplate) {
    document.getElementById('tt-add').addEventListener('click', function () {
      if (ttRows.querySelectorAll('[data-tt-row]').length >= 10) return;
      ttRows.appendChild(ttTemplate.content.cloneNode(true));
      ttRows.lastElementChild.querySelector('input[name="tt_name"]').focus();
    });
    ttRows.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-tt-remove]');
      if (btn) btn.closest('[data-tt-row]').remove();
    });
  }

  // ── Summary (step 7) ───────────────────────────────────────────────────
  function buildSummary() {
    var s = spec();
    var dl = document.getElementById('summary');
    dl.textContent = '';
    function row(label, value) {
      if (value === undefined || value === null || value === '') return;
      dl.appendChild(el('dt', { text: label }));
      dl.appendChild(el('dd', { text: String(value) }));
    }
    function v(id) { var f = document.getElementById(id); return f ? f.value.trim() : ''; }
    var mode = ($('input[name="event_mode"]:checked') || {}).value || 'offline';
    function day(id) {   // "Sat, 20 Feb 2027", as on the other pages (UPG-840)
      return v(id) && new Date(v(id) + 'T00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
    }
    var start = day('f-date') + (v('f-time') ? ', ' + v('f-time') : '');
    var end = v('f-end-date') ? day('f-end-date') + (v('f-end-time') ? ', ' + v('f-end-time') : '') : '';
    row('Kind', kindName());
    row('Title', v('f-title') || '(missing)');
    row('Category', v('f-category'));
    row('When', end && end !== start ? start + ' to ' + end : start || '(missing)');
    if (selectedType() === 'custom') {
      row('Stages', namedStages().map(function (x) { return x.name + (x.date ? ' (' + x.date + (x.time ? ' ' + x.time : '') + ')' : ''); }).join(', '));
    }
    row('How', { offline: 'In person', online: 'Online', hybrid: 'In person and online' }[mode]);
    row('Where', mode === 'online' ? 'Online' : (v('f-venue') || ($('#f-room').selectedOptions[0] || {}).textContent || '(missing)'));
    if (!s.fest) {
      row('Registration', (v('f-reg-opens') ? 'From ' + day('f-reg-opens') + ' ' : '') + 'until ' + (day('f-deadline') || '(missing)'));
      var who = $$('input[name="allowed_participants"]:checked').map(function (c) { return c.nextElementSibling.textContent; });
      row('Who can register', who.length ? who.join(', ') : 'Default for this kind');
      row('Seats', v('f-capacity') && v('f-capacity') !== '0' ? v('f-capacity') : 'No limit');
      var p = v('f-participation');
      row('Taking part as', p === 'Individual' ? 'Individuals' : p + ' (' + v('f-team-min') + '–' + v('f-team-max') + ' members)');
      var tickets = ttRows ? $$('#tt-rows [data-tt-row]').map(function (r) {
        var n = r.querySelector('[name="tt_name"]').value.trim(), pr = +r.querySelector('[name="tt_price"]').value || 0;
        return n ? n + ' (' + (pr > 0 ? '₹' + pr : 'free') + ')' : '';
      }).filter(Boolean) : [];
      row(tickets.length ? 'Tickets' : 'Fee', tickets.length ? tickets.join(', ') : (+v('f-fee') > 0 ? '₹' + v('f-fee') : 'Free'));
      var crits = readJson('crit-json');
      if (!$('#competition-block').hidden) {
        row('Rounds', v('f-rounds'));
        row('Judging', crits.length ? crits.map(function (c) { return c.name + ' (/' + c.max_score + ')'; }).join(', ') : 'No criteria yet');
        row('Prizes', [v('f-prize1'), v('f-prize2'), v('f-prize3')].filter(Boolean).join(' · '));
      }
      if (fieldRows) {
        row('Registration form', ['Full Name', 'Email Address'].concat(askedRows().map(function (f) {
          return f.label.trim() + (f.required ? ' (required)' : '');
        })).join(', '));
        if (v('f-participation') !== 'Individual') {
          var mem = ['name', 'email'];
          [['f-member-usn', 'USN'], ['f-member-phone', 'phone']].forEach(function (m) {
            var c = v(m[0]);
            if (c && c !== 'off') mem.push(m[1] + ' (' + c + ')');
          });
          row('Each team member gives', mem.join(', '));
        }
      } else {
        row('Registration form', 'Unchanged here; edit it in the form builder');
      }
    } else {
      row('Registration', 'None for the fest itself; add its events after saving.');
    }
    row('Sponsors', sponsors.filter(function (x) { return (x.name || '').trim(); }).map(function (x) { return x.name; }).join(', '));
  }

  form.addEventListener('submit', function (e) {
    syncCrit(); syncSponsors(); syncFields(); syncStages();
    for (var i = 1; i < steps.length; i++) {
      if (!stepOk(i)) { e.preventDefault(); stopAt(i); return; }
    }
    typed = false;
  });

  // ── Start ──────────────────────────────────────────────────────────────
  drawCrit(); drawSponsors(); drawFields(); drawStages(); previewBanner();
  applyType(true);
  if (!hadErrors && !$('#f-team-min').value) applyType(false);
  var firstStep = hadErrors ? 2 : (selectedType() && selectedType() !== 'custom' && /[?&]type=/.test(location.search) ? 2 : 1);
  show(firstStep, firstStep === 1);
  // The console's links open a step: /spoc/event/<id>/setup#step-3
  var asked = /^#step-([1-7])$/.exec(location.hash);
  if (asked && !hadErrors) show(+asked[1]);
  history.replaceState({ wizard: current }, '');
  if (hadErrors) { var box = document.getElementById('wz-errors'); if (box) box.focus(); }
})();
