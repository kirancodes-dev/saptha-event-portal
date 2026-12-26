/*
 * live-filter.js — lists filter as you type (UPG-529).
 *
 * 1. A paginated list's search box (includes/list_search.html, marked
 *    data-live-search) asks the server again a moment after each key, with
 *    the same URL and the new q, and swaps in the part of the page around
 *    the box. Typing "KIR" shows every match at once, from the whole list,
 *    not only the page on screen. The Search button stays for browsers
 *    without JavaScript and is hidden otherwise; Enter still works.
 * 2. Every other table with more than five rows gets a small filter box
 *    above it that hides the rows that don't match. A table marked
 *    data-no-filter is left alone. Where the page's own search box carries
 *    data-filters="<table id>", that box does it, so a list never has two
 *    (UPG-763); Enter still asks the server for the whole list.
 * 3. A table marked .table-cards is a list of cards on a phone (UPG-761):
 *    each cell gets its column's heading, and an empty one is marked so that
 *    it takes no line there. static/css/global.css draws the cards.
 * No inline code, so the strict CSP holds.
 */
(function () {
  'use strict';

  var MIN_ROWS = 6;

  function debounce(fn, ms) {
    var t;
    return function () {
      var self = this, args = arguments;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(self, args); }, ms);
    };
  }

  // ── 1. Server search, live ─────────────────────────────────────────────
  function liveForms() {
    return Array.prototype.slice.call(document.querySelectorAll('form[data-live-search]'));
  }

  function setupLive(form) {
    if (form.__seLive) return;
    form.__seLive = true;
    var input = form.querySelector('input[name="q"]');
    if (!input || !window.fetch || !window.DOMParser) return;
    form.classList.add('is-live');
    var region = form.parentElement;
    region.setAttribute('data-live-region', '');
    var hash = (form.getAttribute('action') || '').split('#')[1] || '';
    var asked = 0;

    function urlFor() {
      var url = new URL((form.getAttribute('action') || location.pathname).split('#')[0], location.href);
      var data = new FormData(form);
      data.forEach(function (value, key) {
        if (key === 'page') return;
        if (key === 'q' && !String(value).trim()) return;
        url.searchParams.set(key, value);
      });
      return url;
    }

    function search() {
      var mine = ++asked;
      var sent = input.value;
      var url = urlFor();
      region.setAttribute('aria-busy', 'true');
      fetch(url.toString(), { credentials: 'same-origin', headers: { 'X-Requested-With': 'live-search' } })
        .then(function (r) {
          if (!r.ok || r.redirected) throw new Error('not the list');
          return r.text();
        })
        .then(function (html) {
          if (mine !== asked || input.value !== sent) return; // a newer key press is on its way
          var doc = new DOMParser().parseFromString(html, 'text/html');
          var index = liveForms().indexOf(form);
          var next = doc.querySelectorAll('form[data-live-search]')[index];
          if (!next) throw new Error('no list in the answer');
          var start = input.selectionStart, end = input.selectionEnd;
          region.innerHTML = next.parentElement.innerHTML;
          history.replaceState(history.state, '', url.pathname + url.search + (hash ? '#' + hash : ''));
          var newForm = region.querySelector('form[data-live-search]');
          if (newForm) {
            setupLive(newForm);
            var box = newForm.querySelector('input[name="q"]');
            if (box) {
              box.value = sent;
              box.focus();
              try { box.setSelectionRange(start, end); } catch (e) { /* type=search may refuse */ }
            }
          }
          setupTables(region);
          document.dispatchEvent(new CustomEvent('se:list-updated', { detail: { region: region } }));
        })
        .catch(function () { /* leave the list as it was; the Search button path still works */ })
        .then(function () { region.removeAttribute('aria-busy'); });
    }

    // data-live-wait: a longer pause for a list that is heavy to read (UPG-763)
    input.addEventListener('input', debounce(search, Number(form.getAttribute('data-live-wait')) || 250));
    // Enter still loads the page the usual way, which also scrolls to the list
    form.addEventListener('submit', function () { asked++; });
  }

  // ── 2. Any other table: filter the rows on screen ──────────────────────
  function rowText(row) { return (row.textContent || '').replace(/\s+/g, ' ').toLowerCase(); }

  function setupTable(table) {
    if (table.__seFilter || table.hasAttribute('data-no-filter')) return;
    if (table.closest('[data-live-region], .fc')) return;   // nor inside the calendar's own list (UPG-718)
    var body = table.tBodies[0];
    if (!body || body.rows.length < MIN_ROWS) return;
    table.__seFilter = true;
    var holder = table.closest('.table-responsive') || table;
    var bar = document.createElement('div');
    bar.className = 'table-filter d-flex align-items-center gap-2 mb-2';
    var own = table.id ? document.querySelector('input[data-filters="' + table.id + '"]') : null;
    var input = own || document.createElement('input');
    if (!own) {
      input.type = 'search';
      input.className = 'form-control form-control-sm';
      input.placeholder = 'Type to filter';
      input.autocomplete = 'off';
      var caption = table.caption ? table.caption.textContent.trim() : '';
      input.setAttribute('aria-label', caption ? 'Filter: ' + caption : 'Filter this table');
      bar.appendChild(input);
    } else { bar.hidden = true; bar.classList.remove('d-flex'); bar.classList.add('px-3', 'pt-2'); }
    var count = document.createElement('span');
    count.className = 'small text-muted';
    count.setAttribute('aria-live', 'polite');
    bar.appendChild(count);
    holder.parentNode.insertBefore(bar, holder);
    input.addEventListener('input', function () {
      var q = input.value.trim().toLowerCase();
      var rows = Array.prototype.slice.call(body.rows);
      var shown = 0;
      rows.forEach(function (row) {
        var hit = !q || rowText(row).indexOf(q) !== -1;
        row.hidden = !hit;
        if (hit) shown++;
      });
      count.textContent = !q ? '' : own ? shown + ' of the ' + rows.length + ' on this page. Press Enter to search them all.'
        : shown + ' of ' + rows.length;
      if (own) { bar.hidden = !q; bar.classList.toggle('d-flex', !!q); }
      var fold = table.closest('.fold');   // a match among the folded rows shows too (UPG-755)
      var button = fold && fold.querySelector('.fold-btn');
      if (button) {
        fold.classList.toggle('fold--open', !!q);
        button.setAttribute('aria-expanded', String(!!q));
        button.hidden = !!q;
      }
    });
  }

  // ── 3. Cards on a phone: each cell says which column it is ──────────────
  function labelCells(table) {
    var heads = table.tHead && table.tHead.rows[0] ? table.tHead.rows[0].cells : [];
    Array.prototype.forEach.call(table.tBodies, function (body) {
      Array.prototype.forEach.call(body.rows, function (row) {
        Array.prototype.forEach.call(row.cells, function (cell, i) {
          if (cell.colSpan > 1) return;               // a line across the whole table
          var head = heads[i] && !heads[i].querySelector('.visually-hidden')
            ? heads[i].textContent.replace(/\s+/g, ' ').trim() : '';
          if (head && !cell.hasAttribute('data-label')) cell.setAttribute('data-label', head);
          var text = cell.textContent.trim();
          cell.classList.toggle('tc-empty', (!text || text === '—') &&
            !cell.querySelector('a, button, input, select, textarea, img, svg, i'));
        });
      });
    });
  }

  function setupTables(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll('table'), setupTable);
    Array.prototype.forEach.call((root || document).querySelectorAll('table.table-cards'), labelCells);
  }

  function start() {
    liveForms().forEach(setupLive);
    setupTables(document);
  }

  window.SE_LiveFilter = { start: start, setupTables: setupTables };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
