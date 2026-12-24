/* The public website with every page of the portal at its own address (UPG-795).
   Each request is passed to the portal on Amazon and the answer is given back as it
   is: pages, sign-in, forms, uploads and downloads. The portal is told which address
   was opened and who asked, and it says "seen" (X-Through-Website) when it believed
   that. An answer without that word means the server isn't set up for this website, so
   people are sent to the same page on Amazon instead. If the portal doesn't answer,
   they get the plain page with a note.
   Made by build.py --every-page, which fills in the places in [[ ]]. */
const PORTAL = '[[portal]]';
const PREVIEW = '[[preview]]' === 'yes';
const AWAY = [[away]];

const SEEN = 'X-Through-Website';
/* Only this worker says where a request came from, so whatever a visitor claims is dropped. */
const CLAIMS = /^(x-website-|x-forwarded-|cf-|forwarded$|x-real-ip$|true-client-ip$)/i;

function toPortal(request, url) {
  const headers = new Headers(request.headers);
  for (const name of [...headers.keys()]) if (CLAIMS.test(name)) headers.delete(name);
  headers.set('X-Website-Host', url.host);
  headers.set('X-Website-Visitor', request.headers.get('CF-Connecting-IP') || '');
  const reads = request.method === 'GET' || request.method === 'HEAD';
  const shared = reads && url.pathname.startsWith('/static/');     // the same for everybody: a copy may be kept
  if (shared) headers.delete('Cookie');
  const asked = { method: request.method, headers, redirect: 'manual' };
  if (!reads && request.body) { asked.body = request.body; asked.duplex = 'half'; }
  if (!shared) asked.cache = 'no-store';
  return fetch(PORTAL + url.pathname + url.search, asked);
}

function wantsPage(request) {
  return request.method === 'GET' && (request.headers.get('Accept') || '').includes('text/html');
}

function away(request) {
  const headers = { 'Cache-Control': 'no-store', 'Retry-After': '30', 'X-Content-Type-Options': 'nosniff' };
  return wantsPage(request)
    ? new Response(AWAY, { status: 503, headers: { ...headers, 'Content-Type': 'text/html; charset=utf-8' } })
    : new Response(null, { status: 503, headers });
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    let got;
    try {
      got = await toPortal(request, url);
    } catch (e) {
      return away(request);
    }
    if (!got.headers.has(SEEN)) {
      if (got.status >= 500) return away(request);
      if (request.method === 'GET' || request.method === 'HEAD') {
        return new Response(null, { status: 302, headers: { Location: PORTAL + url.pathname + url.search, 'Cache-Control': 'no-store' } });
      }
    }
    const answer = new Response(got.body, got);
    answer.headers.delete(SEEN);
    const to = answer.headers.get('Location') || '';
    if (to === PORTAL || to.startsWith(`${PORTAL}/`)) answer.headers.set('Location', to.slice(PORTAL.length) || '/');
    if (PREVIEW) answer.headers.set('X-Robots-Tag', 'noindex');
    return answer;
  },
};
