/**
 * SapthaEvent Service Worker (v3)
 * ─────────────────────────────────────────────────────────────
 * Strategy overview:
 *   /static/*          → Cache-First  (one copy per build of the portal)
 *   /login, /register  → Network-First (always fresh auth pages)
 *   /offline           → Cache-Only   (fallback page)
 *   everything else    → Network-First with cache fallback
 * ─────────────────────────────────────────────────────────────
 */

// The server puts its own build here when it sends this file, so every deploy
// starts a fresh copy (UPG-631, services_build.py). Nobody changes it by hand.
const CACHE_VERSION  = 'sapthaevent-dev';
// Until a new worker takes over, this one goes by the build the last page came from.
let build = CACHE_VERSION;
const OFFLINE_URL    = '/offline';

// Assets cached immediately on install (shell)
const PRECACHE_ASSETS = [
  OFFLINE_URL,
  '/static/css/global.css',
  '/static/css/loading.css',
  '/static/js/global.js',
  '/static/js/page-loading.js',
  '/static/js/offline-sync.js',   // the scanner's offline queue (UPG-02)
  '/static/snpsu-logo.png',
  '/static/img/snpsu-logo-reversed.png',
  '/static/app-icon.png',
  '/static/manifest.webmanifest',
];

// ── INSTALL ────────────────────────────────────────────────────
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION)
      .then((cache) => cache.addAll(PRECACHE_ASSETS))
  );
});

// ── MESSAGE ────────────────────────────────────────────────────
self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

// ── ACTIVATE ───────────────────────────────────────────────────
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((key) => key !== CACHE_VERSION)
          .map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

// ── FETCH ──────────────────────────────────────────────────────
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;   // never intercept POST/PUT

  const url = new URL(req.url);

  // Skip cross-origin requests (CDN, external APIs)
  if (url.origin !== self.location.origin) return;

  // Skip chatbot & SSE (streaming connections must not be intercepted)
  if (url.pathname.includes('/chatbot') ||
      url.pathname.includes('/stream') ||
      url.pathname.includes('/events/sse')) {
    return;
  }

  // The live refresh must reach the server or fail: a cached answer would show
  // an old registration state as if it were current (UPG-267)
  if (url.pathname === '/live/state.json' || url.pathname === '/live/ops.json') {
    return;
  }

  // ── Static assets → Cache-First, background update ────
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(cacheFirstWithUpdate(req));
    return;
  }

  // ── Offline page → Cache-Only ────
  if (url.pathname === OFFLINE_URL) {
    event.respondWith(caches.match(OFFLINE_URL));
    return;
  }

  // ── All other pages → Network-First, cache fallback ────
  event.respondWith(networkFirstWithFallback(req));
});

// ── HELPER: Cache-First with background refresh ────────────────
async function cacheFirstWithUpdate(req) {
  const cache  = await caches.open(build);
  const cached = await cache.match(req);

  // Behind the public website a file's address says what is in it (?v=…, UPG-795):
  // the copy kept is the right one for good, and a copy from another build is
  // better than nothing when there is no connection. Letters never change under
  // their name, and every build of the portal starts a fresh store anyway
  if (new URL(req.url).searchParams.has('v') || req.destination === 'font') {
    if (cached) return cached;
    try {
      const fresh = await fetch(req);
      if (fresh.status === 200) cache.put(req, fresh.clone());
      return fresh;
    } catch (_err) {
      return await caches.match(req, { ignoreSearch: true }) || Response.error();
    }
  }

  // Update cache in background without blocking
  // 'no-cache': ask the server, not the browser's own store, which may be old too
  const networkFetch = fetch(req, { cache: 'no-cache' }).then((netResp) => {
    if (netResp && netResp.status === 200) {
      cache.put(req, netResp.clone());
    }
    return netResp;
  }).catch(() => null);

  return cached || await networkFetch;
}

// ── HELPER: Network-First with offline fallback ────────────────
async function networkFirstWithFallback(req) {
  let cache = await caches.open(build);
  try {
    const netResp = await fetch(req);
    // A page from a newer build takes its styles and scripts from that build
    const stamp = netResp && netResp.headers.get('X-App-Build');
    if (stamp && 'sapthaevent-' + stamp !== build) {
      build = 'sapthaevent-' + stamp;
      cache = await caches.open(build);
    }
    // Cache successful HTML responses for offline use
    if (netResp && netResp.status === 200) {
      const ct = netResp.headers.get('content-type') || '';
      if (ct.includes('text/html')) {
        cache.put(req, netResp.clone());
      }
    }
    return netResp;
  } catch (_err) {
    // Offline: try every copy kept, then show offline page
    const cached = await cache.match(req);
    return cached || await caches.match(req) || await caches.match(OFFLINE_URL);
  }
}

// ── PUSH NOTIFICATIONS ─────────────────────────────────────────
self.addEventListener('push', (event) => {
  if (!event.data) return;
  let data = {};
  try { data = event.data.json(); }
  catch (_) { data = { title: 'SapthaEvent', body: event.data.text() }; }

  event.waitUntil(
    self.registration.showNotification(data.title || 'SapthaEvent', {
      body:    data.body   || '',
      icon:    data.icon   || '/static/app-icon.png',
      badge:   '/static/app-icon.png',
      tag:     data.tag    || 'saptha-notif',
      renotify: true,
      data:    { url: data.url || '/' },
      actions: data.actions || [],
      vibrate: [200, 100, 200],
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((clientList) => {
        for (const client of clientList) {
          if (client.url === targetUrl && 'focus' in client) {
            return client.focus();
          }
        }
        return clients.openWindow(targetUrl);
      })
  );
});
