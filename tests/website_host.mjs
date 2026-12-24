/* Runs the public website's folder on this computer the way Cloudflare Pages does
   (UPG-772): _worker.js for the addresses _routes.json includes, plain files for the rest.
   node tests/website_host.mjs <folder> <port>   (port 0: any free one; it prints the address) */
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { join, normalize } from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';

const [folder, port] = [process.argv[2], Number(process.argv[3] || 0)];
const TYPES = { html: 'text/html; charset=utf-8', css: 'text/css', png: 'image/png', webp: 'image/webp', woff2: 'font/woff2' };

async function file(path) {                       // a plain file, or our "page not found"
  const short = normalize(path === '/' ? '/index.html' : path);
  try {
    if (/^\/_/.test(short)) throw new Error('never served');
    return new Response(await readFile(join(folder, short)), { headers: { 'Content-Type': TYPES[short.split('.').pop()] || 'text/plain' } });
  } catch (e) {
    return new Response(await readFile(join(folder, '404.html')), { status: 404, headers: { 'Content-Type': TYPES.html } });
  }
}

const copies = new Map();
globalThis.caches = { default: {
  async match(request) {
    const kept = copies.get(request.url);
    return kept && kept.until > Date.now() ? kept.response.clone() : undefined;
  },
  async put(request, response) {
    const seconds = Number(/max-age=(\d+)/.exec(response.headers.get('Cache-Control'))[1]);
    copies.set(request.url, { response, until: Date.now() + seconds * 1000 });
  },
} };

/* Cloudflare writes these two itself: who asks, and whose worker passes a request on (UPG-795). */
const VISITOR = '203.0.113.9', OWN_NAME = 'website.test';
const plainFetch = globalThis.fetch;
globalThis.fetch = (address, options = {}) => {
  const headers = new Headers(options.headers);
  headers.set('CF-Worker', OWN_NAME);
  return plainFetch(address, { ...options, headers });
};
const PER_CONNECTION = /^(host|connection|keep-alive|transfer-encoding|upgrade|expect|content-length|cf-connecting-ip)$/;

const source = await readFile(join(folder, '_worker.js'), 'utf-8');
const worker = (await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'))).default;
const routes = JSON.parse(await readFile(join(folder, '_routes.json'), 'utf-8'));
const fits = (rule, path) => (rule.endsWith('*') ? path.startsWith(rule.slice(0, -1)) : rule === path);

const server = createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  const byWorker = routes.include.some((r) => fits(r, url.pathname)) && !routes.exclude.some((r) => fits(r, url.pathname));
  const headers = Object.entries(req.headers).filter(([k]) => !PER_CONNECTION.test(k)).concat([['cf-connecting-ip', VISITOR]]);
  const sends = req.method !== 'GET' && req.method !== 'HEAD';
  const request = new Request(url, { method: req.method, headers, ...(sends && { body: Readable.toWeb(req), duplex: 'half' }) });
  const env = { ASSETS: { fetch: (asked) => file(new URL(asked.url).pathname) } };
  const ctx = { waitUntil: (promise) => { promise.catch(() => {}); } };
  const got = byWorker ? await worker.fetch(request, env, ctx) : await file(url.pathname);
  // fetch() has unpacked the body, so its old length and packing no longer fit
  for (const [name, value] of got.headers) {
    if (!/^(set-cookie|connection|keep-alive|transfer-encoding|content-encoding|content-length)$/.test(name)) res.setHeader(name, value);
  }
  if (got.headers.getSetCookie().length) res.setHeader('Set-Cookie', got.headers.getSetCookie());
  res.statusCode = got.status;
  if (req.method === 'HEAD' || !got.body) return res.end();
  await pipeline(Readable.fromWeb(got.body), res).catch(() => {});        // the visitor may leave in the middle
});
server.listen(port, '127.0.0.1', () => console.log(`http://127.0.0.1:${server.address().port}`));
