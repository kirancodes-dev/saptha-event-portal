/* Stands in for the Amazon server's front door (deploy/aws/Caddyfile) on this computer (UPG-795):
   a request with the website's own name on it reaches the portal with the address that was opened
   and the visitor's real address, and the answer says it was believed.
   node tests/website_gate.mjs <portal address> <on|off> [port]   (it prints its own address) */
import { createServer, request as ask } from 'node:http';

const [portal, believes] = [new URL(process.argv[2]), process.argv[3] === 'on'];
const server = createServer((req, res) => {
  const headers = { ...req.headers };
  const known = believes && headers['cf-worker'] === 'website.test' && headers['x-website-host'];
  headers['x-forwarded-for'] = known ? headers['x-website-visitor'] : req.socket.remoteAddress;
  headers['x-forwarded-proto'] = 'http';
  if (known) headers.host = headers['x-website-host'];
  const on = ask({ host: portal.hostname, port: portal.port, method: req.method, path: req.url, headers }, (got) => {
    res.writeHead(got.statusCode, got.statusMessage, [...got.rawHeaders, ...(known ? ['X-Through-Website', 'yes'] : [])]);
    got.pipe(res);
  });
  on.on('error', () => { if (!res.headersSent) res.writeHead(502); res.end(); });
  req.pipe(on);
});
server.listen(Number(process.argv[4] || 0), '127.0.0.1', () => console.log(`http://127.0.0.1:${server.address().port}`));
