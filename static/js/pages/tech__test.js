// The online test (UPG-607). Staff page: a confirm before removing a question,
// using the marks or sending teams through. Test page: the countdown that
// submits the form at the deadline, and autosave of each answer as it changes.
(function () {
    'use strict';

    function confirms() {
        document.querySelectorAll('form[data-confirm]').forEach(function (form) {
            form.addEventListener('submit', function (e) {
                if (!window.confirm(form.getAttribute('data-confirm'))) { e.preventDefault(); }
            });
        });
        document.querySelectorAll('button[data-confirm]').forEach(function (button) {
            button.addEventListener('click', function (e) {
                if (!window.confirm(button.getAttribute('data-confirm'))) { e.preventDefault(); }
            });
        });
    }

    function testPage() {
        var form = document.getElementById('ttForm');
        if (!form) { return; }
        var deadline = Date.parse(form.getAttribute('data-deadline'));
        var serverNow = Date.parse(form.getAttribute('data-now') || '');
        var skew = isNaN(serverNow) ? 0 : serverNow - Date.now();   // server clock minus this one
        var clock = document.getElementById('ttClock');
        var state = document.getElementById('ttSaveState');
        var auto = document.getElementById('ttAuto');
        var meta = document.querySelector('meta[name="csrf-token"]');
        var saveUrl = form.getAttribute('data-save-url');
        var total = parseInt(form.getAttribute('data-total') || '0', 10);
        var submitted = false;

        function finish() {
            if (submitted) { return; }
            submitted = true;
            if (auto) { auto.value = '1'; }
            if (clock) { clock.textContent = '0:00'; }
            if (state) { state.textContent = 'Time is up. Submitting your answers…'; }
            form.submit();
        }
        form.addEventListener('submit', function () { submitted = true; });

        function pad(n) { return (n < 10 ? '0' : '') + n; }
        function tick() {
            var left = Math.floor((deadline - (Date.now() + skew)) / 1000);
            if (isNaN(deadline)) { return; }
            if (left <= 0) { finish(); return; }
            var h = Math.floor(left / 3600), m = Math.floor((left % 3600) / 60), s = left % 60;
            if (clock) {
                clock.textContent = (h ? h + ':' + pad(m) : m) + ':' + pad(s);
                clock.classList.toggle('tt-clock--low', left <= 60);
            }
            window.setTimeout(tick, 1000 - (Date.now() % 1000) + 5);
        }
        tick();

        function answered() {
            var seen = {};
            form.querySelectorAll('input[type="radio"][data-qid]:checked').forEach(function (r) {
                seen[r.getAttribute('data-qid')] = true;
            });
            return Object.keys(seen).length;
        }

        function save(qid, choice) {
            if (submitted || !saveUrl || !window.fetch) { return; }
            if (state) { state.textContent = 'Saving…'; }
            fetch(saveUrl, {
                method: 'POST', credentials: 'same-origin',
                headers: {'Content-Type': 'application/json', 'Accept': 'application/json',
                          'X-CSRFToken': meta ? meta.content : ''},
                body: JSON.stringify({qid: qid, choice: choice})
            }).then(function (r) {
                return r.json().then(function (p) { return {status: r.status, body: p}; });
            }).then(function (res) {
                if (!state) { return; }
                if (res.body && res.body.ok) {
                    state.textContent = answered() + ' of ' + total + ' answered · saved';
                } else {
                    state.textContent = (res.body && res.body.message) || 'Not saved.';
                }
            }).catch(function () {
                if (state) { state.textContent = 'Not saved (connection problem). Your choice is still sent when you submit.'; }
            });
        }

        form.addEventListener('change', function (e) {
            var t = e.target;
            if (t && t.type === 'radio' && t.hasAttribute('data-qid')) {
                save(t.getAttribute('data-qid'), t.value);
            }
        });

        form.querySelectorAll('[data-clear-q]').forEach(function (button) {
            button.hidden = false;
            button.addEventListener('click', function () {
                var qid = button.getAttribute('data-clear-q');
                form.querySelectorAll('input[type="radio"][data-qid]').forEach(function (r) {
                    if (r.getAttribute('data-qid') === qid) { r.checked = false; }
                });
                save(qid, '');
            });
        });
    }

    confirms();
    testPage();
})();
