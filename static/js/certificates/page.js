/* An event's certificate page (UPG-805): the bar with the four steps, what the main button
 * says, the bar of a running batch, and the small forms of the check that are answered
 * without opening the page again. Everything here also works without this script.
 */
(function () {
  'use strict';

  const page = window.CertificatePage = {};
  const $ = page.$ = (what, inside) => (inside || document).querySelector(what);
  const all = page.all = (what, inside) => Array.from((inside || document).querySelectorAll(what));
  const root = $('[data-certificates]');
  if (!root) return;
  page.address = `/certificates/events/${encodeURIComponent(root.dataset.certificates)}`;

  /* An element: h('p', {class: 'x', text: 'words', on: {click}}, child, …) */
  page.h = function (tag, given, ...children) {
    const made = document.createElement(tag);
    Object.entries(given || {}).forEach(([key, value]) => {
      if (key === 'text') made.textContent = value;
      else if (key === 'on') Object.entries(value).forEach(([event, does]) => made.addEventListener(event, does));
      else if (value === true) made.setAttribute(key, '');
      else if (value !== false && value !== undefined && value !== null) made.setAttribute(key, value);
    });
    made.append(...children.filter(Boolean));
    return made;
  };

  /* The server's answer as an object; an Error in plain words when it says no */
  page.ask = async function (url, body) {
    const headers = {Accept: 'application/json'};
    if (body && !(body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(body);
    }
    if (body) headers['X-CSRFToken'] = $('meta[name="csrf-token"]').content;
    let answer;
    try {
      answer = await fetch(url, {method: body ? 'POST' : 'GET', headers, body, credentials: 'same-origin'});
    } catch (error) {
      throw new Error('No connection. Check the internet and try again.');
    }
    const said = await answer.json().catch(() => ({}));
    if (!answer.ok || said.ok === false) {
      const failed = new Error(said.error || 'That did not work. Open the page again and try once more.');
      failed.said = said;
      throw failed;
    }
    return said;
  };

  // ── The bar with the steps ────────────────────────────────────────────────
  const links = all('[data-steps] a');
  const steps = links.map(link => $(link.getAttribute('href')));
  let part = null, held = 0;                    // the part a link led to, until the person scrolls

  /* Marked is the step a link led to, else the one just under the bar */
  function here() {
    const line = $('[data-steps]').getBoundingClientRect().bottom + 60;
    let now = steps.indexOf(part);
    if (now < 0) now = steps.findIndex(step => step && step.getBoundingClientRect().bottom > line);
    if (now < 0) now = steps.length - 1;
    links.forEach((link, n) => {
      if (n === now) link.setAttribute('aria-current', 'step');
      else link.removeAttribute('aria-current');
    });
  }
  let waiting = false;
  addEventListener('scroll', () => {
    if (waiting) return;
    waiting = true;
    requestAnimationFrame(() => { waiting = false; here(); });
  }, {passive: true});
  addEventListener('resize', here);
  here();

  /* A link to a part inside something folded opens it. The page stays at that part
     while pictures above it still get their height, until the person scrolls. */
  function hold() {
    if (!part) return;
    part.scrollIntoView();
    held = scrollY;
    here();
  }
  function unfold() {
    part = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
    for (let one = part; one; one = one.parentElement) if (one.tagName === 'DETAILS') one.open = true;
    hold();
  }
  addEventListener('hashchange', unfold);
  const leave = () => { part = null; };
  ['wheel', 'touchmove', 'keydown'].forEach(kind => addEventListener(kind, leave, {passive: true}));
  addEventListener('load', () => {              // until then the browser scrolls to the part by itself, too
    hold();
    addEventListener('scroll', () => { if (Math.abs(scrollY - held) > 2) leave(); }, {passive: true});
  });
  new ResizeObserver(hold).observe($('.ci'));
  unfold();

  // ── What the main button does ─────────────────────────────────────────────
  const which = $('#issue-which'), says = $('[data-says]'), also = $('[data-also]');
  if (which && says) {
    const tell = () => {
      says.textContent = says.dataset[which.value];
      if (also) also.hidden = which.value === 'all';
    };
    which.addEventListener('change', tell);
    tell();
  }

  // ── A running batch ───────────────────────────────────────────────────────
  const WORKING = {queued: 'Starting', running: 'Making the certificates', emails: 'Sending the emails'};
  const pause = ms => new Promise(done => { setTimeout(done, ms); });

  function show(bar, run) {
    $('[data-run-title]', bar).textContent = run.status === 'running' && run.what === 'emails' ? WORKING.emails
      : WORKING[run.status] || 'Ready';
    $('[data-run-count]', bar).textContent = `${run.done} of ${run.total} done, ${run.failed} failed`;
    const progress = $('[data-run-bar]', bar);
    progress.max = run.total || 1;
    progress.value = run.done + run.failed;
  }

  function finished(run) {
    if (page.unsaved && page.unsaved()) {
      $('[data-run-place]').replaceChildren(page.h('p', {class: 'ci-good', role: 'status',
        text: 'It is finished. Save your list first; then open this page again to see the certificates.'}));
      return;
    }
    location.replace(`${location.pathname}?run=${run}#send`);        // a reload would scroll to where the old page was
  }

  async function follow(bar) {
    let missed = 0;
    while (bar.isConnected) {
      await pause(1500);
      try {
        const run = await page.ask(`${page.address}/runs/${bar.dataset.run}`);
        missed = 0;
        show(bar, run);
        if (run.stopped || !WORKING[run.status]) { finished(bar.dataset.run); return; }
      } catch (error) {
        missed += 1;
        if (missed === 4) $('[data-run-title]', bar).textContent = 'No connection just now; the work goes on';
        await pause(3000);
      }
    }
  }
  all('[data-run]').forEach(bar => { if (WORKING[bar.dataset.runState] && !$('form', bar)) follow(bar); });

  /* While the server starts a batch, the page that asked for it shows how far it is */
  function newBar() {
    const h = page.h;
    return h('div', {class: 'ci-run'},
      h('p', {class: 'ci-run__text', role: 'status'}, h('strong', {'data-run-title': true, text: 'Starting'}), ' ',
        h('span', {'data-run-count': true})),
      h('progress', {class: 'ci-bar', 'data-run-bar': true, max: 1, value: 0, 'aria-label': 'How far it is'}));
  }

  all('form[data-starts-run]').forEach(form => form.addEventListener('submit', async () => {
    const place = $('[data-run-place]'), main = $('.ci-main'), before = main ? main.dataset.lastRun : '';
    const bar = newBar();
    all('.ci-run').forEach(old => { old.hidden = true; });
    place.append(bar);
    for (let n = 0; n < 60 && bar.isConnected; n += 1) {
      await pause(1000);
      const {run} = await page.ask(`${page.address}/progress.json`).catch(() => ({}));
      if (run && (run.id !== before || !form.matches('.ci-main'))) show(bar, run);
    }
  }));

  // ── The check: one name, one "it's right" ─────────────────────────────────
  /* Where the check stands now, in the bar, at its heading and beside the main button */
  function stands({left, step}) {
    const link = $('[data-steps] a[href="#check"]'), still = $('[data-still]');
    $('.ci-step__text', link).textContent = step;
    if (still) still.hidden = true;
    if (left) return;
    link.classList.replace('ci-step--you', 'ci-step--done');
    $('#check .se-badge').replaceWith(page.h('span', {class: 'se-badge se-badge--success', text: 'Done'}));
    $('[data-all-good]').hidden = false;
  }

  function done(row, words) {
    const group = row.closest('[data-problem]'), left = $('[data-left]', group);
    row.classList.add('is-done');
    $('.ci-people__do', row).replaceChildren(page.h('span', {class: 'ci-good', role: 'status', text: words}));
    const open = Number(left.textContent) - 1;
    left.textContent = open;
    if (!open) group.classList.add('is-done');
  }

  all('form[data-quiet]').forEach(form => form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = $('button[type=submit]', form), row = form.closest('[data-person]');
    button.disabled = true;
    try {
      const said = await page.ask(form.action, new FormData(form));
      const name = $('input[name=name]', form);
      if (name) $('strong', row).textContent = name.value;
      done(row, said.said);
      stands(said);
      page.changed = true;                              // the list the main button would make is another one now
      if (page.sheetAgain) page.sheetAgain();
      const seen = $('input[name=seen]');
      if (seen) seen.remove();
    } catch (error) {
      button.disabled = false;
      let note = $('.ci-wrong', row);
      if (!note) row.append(note = page.h('p', {class: 'ci-wrong', role: 'alert'}));
      note.textContent = error.message;
    }
  }));
}());
