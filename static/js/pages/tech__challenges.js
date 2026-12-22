// The challenge board (UPG-608): countdowns to the board opening or closing,
// from each element's data-countdown (an ISO time). The page reloads when one
// runs out so the submit boxes appear or go.
(function () {
    'use strict';
    var els = document.querySelectorAll('[data-countdown]');
    if (!els.length) { return; }

    function left(ms) {
        var s = Math.floor(ms / 1000);
        var d = Math.floor(s / 86400); s -= d * 86400;
        var h = Math.floor(s / 3600); s -= h * 3600;
        var m = Math.floor(s / 60); s -= m * 60;
        var parts = [];
        if (d) { parts.push(d + 'd'); }
        if (d || h) { parts.push(h + 'h'); }
        parts.push(m + 'm');
        if (!d) { parts.push(s + 's'); }
        return parts.join(' ');
    }

    // reload only for a countdown that was still running when the page loaded,
    // so a browser clock ahead of the server's can't reload in a loop
    var loaded = Date.now();
    function tick() {
        var now = Date.now();
        els.forEach(function (el) {
            var at = Date.parse(el.getAttribute('data-countdown'));
            if (isNaN(at)) { return; }
            if (at - now > 0) {
                el.textContent = left(at - now);
            } else if (!el.dataset.reloaded && at > loaded) {
                el.dataset.reloaded = '1';
                el.textContent = 'now';
                setTimeout(function () { window.location.reload(); }, 1500);
            }
        });
    }
    tick();
    setInterval(tick, 1000);
})();
