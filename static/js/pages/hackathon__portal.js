// The hackathon page (UPG-196): countdowns, and a poll every 60 seconds that
// reloads the page when something on it has changed. No SSE: a poll holds no
// server thread.
(function () {
    'use strict';
    var root = document.getElementById('hkPortal');
    if (!root) { return; }

    // Once something is typed or chosen in a form, the page never loads itself
    // again: that emptied a half-written submission. It says there is news (UPG-841).
    var typed = false;
    function changed(e) { if (e.target.form && e.target.type !== 'hidden') { typed = true; } }
    root.addEventListener('input', changed);
    root.addEventListener('change', changed);
    var news = document.getElementById('hkNews');
    function reload() {
        if (!typed) { window.location.reload(); return; }
        if (news) { news.hidden = false; }
    }
    var now = document.getElementById('hkReload');
    if (now) { now.addEventListener('click', function () { window.location.reload(); }); }

    function left(ms) {
        if (ms <= 0) { return 'now'; }
        var s = Math.floor(ms / 1000);
        var d = Math.floor(s / 86400); s -= d * 86400;
        var h = Math.floor(s / 3600); s -= h * 3600;
        var m = Math.floor(s / 60); s -= m * 60;
        var parts = [];
        if (d) { parts.push(d + 'd'); }
        if (d || h) { parts.push(h + 'h'); }
        parts.push(m + 'm');
        if (!d) { parts.push(s + 's'); }
        return parts.join(' ') + ' left';
    }

    // The countdowns go by the server's clock, which the first poll brings. A phone
    // whose own clock is past a deadline reloaded this page every 1.5 s (UPG-624).
    var offset = 0;        // server clock minus this browser's clock
    var since = null;      // the server's time when it first answered
    var running = false;   // it has answered, or can't be reached
    function tick() {
        if (!running) { return; }
        var now = Date.now() + offset;
        document.querySelectorAll('[data-countdown]').forEach(function (el) {
            var at = Date.parse(el.getAttribute('data-countdown'));
            if (isNaN(at)) { return; }
            el.textContent = left(at - now);
            if (since !== null && at > since && at - now <= 0 && !el.dataset.reloaded) {
                el.dataset.reloaded = '1';
                setTimeout(reload, 1500);
            }
        });
    }
    function start() { running = true; tick(); }
    setInterval(tick, 1000);

    var url = root.getAttribute('data-state-url');
    var version = root.getAttribute('data-version');
    function poll() {
        if (document.hidden) { return; }
        fetch(url, {credentials: 'same-origin', headers: {'Accept': 'application/json'}})
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (state) {
                if (!state) { start(); return; }
                if (state.now) {
                    offset = Date.parse(state.now) - Date.now();
                    if (since === null) { since = Date.parse(state.now); }
                }
                start();
                var typing = document.activeElement && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
                if (state.version && state.version !== version && !typing) { reload(); }
            })
            .catch(start);   // offline: this device's clock, and try again next minute
    }
    document.addEventListener('visibilitychange', function () { if (since === null) { poll(); } });
    poll();
    setInterval(poll, 60000);
})();
