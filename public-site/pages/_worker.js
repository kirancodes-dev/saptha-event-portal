/* The public website's front door (UPG-772).
   The first page is the portal's own home page, with today's events, read from
   the portal and shown at this address. Every link on it, and any other address,
   leads to the same page of the portal: signing in, registering and paying happen
   there and never here. This only reads. It sends the portal nothing about the
   visitor, and passes on no cookie. If the portal doesn't answer, people get the
   plain page (index.html) with a note.
   Made by build.py, which fills in the places in [[ ]]. */
const PORTAL = '[[portal]]';
const LOOK = '[[file:refresh.css]]';
const LETTERS = '[[file:letters.css]]';
const PREVIEW = '[[preview]]' === 'yes';

const FRESH = 20;          // seconds a copy of the page is used as it is
const KEEP = 120;          // seconds it may still be shown while a new one is fetched
const PATIENCE = 8000;     // milliseconds to wait for the portal

const EVENT = '[A-Za-z0-9_-]{1,80}';
/* The few small addresses the home page's own scripts read: [path, its exact question, seconds to keep] */
const PARTS = [
  [new RegExp(`^/event/${EVENT}$`), /^\?fragment=1$/, 20],
  [/^\/live\/state\.json$/, new RegExp(`^\\?events=${EVENT}(,${EVENT}){0,59}$`), 5],
  [/^\/api\/translations$/, /^\?locale=[a-z]{2}$/, 300],
  [/^\/api\/locales$/, /^$/, 300],
];

/* Links that start with "/" lead to the portal. The first page itself stays here. */
function toPortal(html) {
  return html
    .replace(/(\s(?:href|src|action|formaction|poster|data-href)=")\/(?!\/)([^"]*)/g, (all, start, rest) =>
      start.trimStart().startsWith('href') && /^($|[?#])/.test(rest) ? all : `${start}${PORTAL}/${rest}`)
    .replace(/(\ssrcset=")([^"]*)/g, (all, start, list) =>
      start + list.replace(/(^|,\s*)\/(?!\/)/g, (part, before) => `${before}${PORTAL}/`))
    .replace(/url\((['"]?)\/(?!\/)/g, (all, quote) => `url(${quote}${PORTAL}/`);
}

function homePage(html, here) {
  html = html
    .replace(/<meta name="csrf-token"[^>]*>/g, '')
    .replace(/<link rel="(?:manifest|canonical)"[^>]*>/g, '')
    .replace(/<meta property="og:url"[^>]*>/g, '')
    .replace(/<script[^>]*\/includes__(?:pwa_head|csrf_fetch)\.js"[^>]*><\/script>/g, '')
    .replace(/(<meta (?:property|name)="(?:og|twitter):image" content=")\/(?!\/)/g, (all, start) => `${start}${PORTAL}/`)
    .replace(/ nonce="[^"]*"/g, '');
  // The portal's own copies of Bootstrap and the icons (UPG-826) open only at its own
  // address, so here the same files come from where they were published
  html = html.replace(/\/static\/vendor\/bootstrap@/g, 'https://cdn.jsdelivr.net/npm/bootstrap@')
    .replace(/\/static\/vendor\/font-awesome@/g, 'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/');
  // A browser only takes letters from the page's own address, so these are the website's
  html = toPortal(html).replace(/<link[^>]*\/static\/css\/fonts\.css"[^>]*>/g, () => `<link rel="stylesheet" href="${LETTERS}">`);
  const look = html.includes('/static/css/refresh.css') ? '' : `<link rel="stylesheet" href="${LOOK}">`;
  // The portal's app is added to a phone from the portal, so its button isn't offered here
  const extra = `<link rel="canonical" href="${here}/"><meta property="og:url" content="${here}/">`
    + (PREVIEW ? '<meta name="robots" content="noindex">' : '') + look
    + '<style>#mn-install-btn, #pwaInstallModal { display: none !important; }</style>';
  return html.replace('</head>', () => `${extra}</head>`).replace(/(id="pwaInstallModal")\s+data-offer/g, '$1');
}

const HEADERS = {
  'Cache-Control': 'no-cache',
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=()',
  'Strict-Transport-Security': 'max-age=31536000',
};
const LIBRARIES = 'https://cdnjs.cloudflare.com https://cdn.jsdelivr.net';
const RULES = [
  "default-src 'none'", `script-src ${PORTAL} ${LIBRARIES}`, `style-src 'self' 'unsafe-inline' ${PORTAL} ${LIBRARIES}`,
  `img-src 'self' data: https: ${PORTAL}`, "font-src 'self' https://cdnjs.cloudflare.com data:", "connect-src 'self'",
  `form-action ${PORTAL}`, "base-uri 'none'", "frame-ancestors 'none'",
].join('; ');

function answer(body, type, more) {
  return new Response(body, { headers: { ...HEADERS, 'Content-Type': type, ...more } });
}

/* One address of the portal, as text; null if it doesn't answer properly. */
async function ask(path, type) {
  try {
    const got = await fetch(PORTAL + path, {
      headers: { Accept: type, 'User-Agent': 'SapthaEvent public website' },
      signal: AbortSignal.timeout(PATIENCE),
    });
    if (got.status !== 200 || !(got.headers.get('Content-Type') || '').startsWith(type)) return null;
    return await got.text();
  } catch (e) {
    return null;
  }
}

/* A copy kept near the visitor, so the portal is asked once for many people. */
async function kept(here, path, type, seconds, longest, ctx, make) {
  const key = new Request(`${here}/kept${path}`);
  const cache = caches.default;
  const refresh = async () => {
    const text = make(await ask(path, type));
    if (text !== null) {
      await cache.put(key, new Response(text, {
        headers: { 'Cache-Control': `public, max-age=${longest}`, 'X-Kept-At': String(Date.now()) },
      }));
    }
    return text;
  };
  const copy = await cache.match(key);
  if (!copy) return refresh();
  if (Date.now() - Number(copy.headers.get('X-Kept-At')) > seconds * 1000) ctx.waitUntil(refresh());
  return copy.text();
}

async function plainPage(url, env) {
  const page = await env.ASSETS.fetch(new Request(`${url.origin}/`));
  const text = (await page.text()).replace(' hidden data-portal-away', '');
  return answer(text, 'text/html; charset=utf-8');
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('This website is only for reading. Please use the event portal.',
        { status: 405, headers: { ...HEADERS, Allow: 'GET, HEAD', 'Content-Type': 'text/plain; charset=utf-8' } });
    }
    if (url.pathname === '/' || url.pathname === '/index.html') {
      const html = await kept(url.origin, '/', 'text/html', FRESH, KEEP, ctx,
        (text) => (text && text.includes('id="events"') && text.includes('</head>') ? homePage(text, url.origin) : null));
      return html === null ? plainPage(url, env)
        : answer(html, 'text/html; charset=utf-8', { 'Content-Security-Policy': RULES });
    }
    for (const [path, question, seconds] of PARTS) {
      if (!path.test(url.pathname) || !question.test(url.search)) continue;
      const json = !url.search.startsWith('?fragment');
      const type = json ? 'application/json' : 'text/html';
      const text = await kept(url.origin, url.pathname + url.search, type, seconds, seconds, ctx,
        (got) => (got === null || json ? got : toPortal(got)));
      return text === null ? new Response('', { status: 502, headers: HEADERS }) : answer(text, `${type}; charset=utf-8`);
    }
    if (url.pathname === '/sw.js') return new Response('', { status: 404, headers: HEADERS });
    // Everything else is a page of the portal: the same address there
    return new Response(null, { status: 302, headers: { ...HEADERS, Location: PORTAL + url.pathname + url.search } });
  },
};
