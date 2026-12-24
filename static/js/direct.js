/* Asks for what everybody may see at the server's own address (UPG-795).

   The portal's pages are at the public website, and Cloudflare's free plan passes on
   100,000 requests a day. Live scores are asked for every second or two, so they go
   straight to the server, without the visitor's sign-in. When that can't be reached,
   the same question goes to the page's own address for the next five minutes.
   Only on the page when the portal is used through the website (services_website.py). */
(function () {
  'use strict';
  var REST_MS = 300000, WAIT_MS = 6000;
  var meta = document.querySelector('meta[name="direct-address"]');
  var base = meta ? meta.getAttribute('content') : '';
  var restUntil = 0;

  function ask(path, options) {
    if (!base || base === window.location.origin || Date.now() < restUntil) { return window.fetch(path, options); }
    var stop = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (stop) { stop.abort(); } }, WAIT_MS);
    var plain = { credentials: 'omit', cache: 'no-cache' };
    if (options && options.headers && options.headers.Accept) { plain.headers = { Accept: options.headers.Accept }; }
    if (stop) { plain.signal = stop.signal; }
    return window.fetch(base + path, plain).then(function (r) {
      clearTimeout(timer);
      if (r.status >= 500) { throw new Error(r.status); }
      return r;
    }).catch(function () {
      clearTimeout(timer);
      restUntil = Date.now() + REST_MS;
      return window.fetch(path, options);
    });
  }

  window.SEDirect = { fetch: ask };
})();
