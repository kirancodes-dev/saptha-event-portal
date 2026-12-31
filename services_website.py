"""
services_website.py — the portal behind the public website (UPG-795).

People open every page at the public website's address (Cloudflare Pages), which
passes each request on to this server. `sudo saptha website <address>` sets
DIRECT_ADDRESS to this server's own address, and then, beside that:

  * live scores and pages that refresh themselves are asked for at the server's
    own address: Cloudflare's free plan allows 100,000 requests a day, and a
    league day with many people watching would use them up;
  * styles, scripts and pictures carry a mark of what is in them (?v=…), so a
    browser keeps them and asks again only when they changed.

Without DIRECT_ADDRESS nothing here does anything.
"""
import hashlib
import os
import re
from functools import lru_cache
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))

# Public pages and answers the website's pages may read from the server's own
# address. They ask without the visitor's sign-in, so only what everybody may see
# comes back. Never add an endpoint that shows more to somebody signed in.
OPEN_ENDPOINTS = frozenset({
    'sports.live_state', 'sports.screen_body', 'sports.fixtures', 'live.live_states',
    'sport_events.athletics_results', 'sport_events.chess_standings', 'cultural.lineup',
    'tech_challenges.public_scoreboard', 'tech_stage.board', 'participant.leaderboard',
})
KEEP_FOREVER = 'public, max-age=31536000, immutable'
KEEP = {'.woff2': 'public, max-age=604800', '.png': 'public, max-age=3600', '.jpg': 'public, max-age=3600',
        '.webp': 'public, max-age=3600', '.svg': 'public, max-age=3600', '.ico': 'public, max-age=3600'}
_LINK = re.compile(r'(?<![\w-])((?:href|src|srcset)=")([^"]*/static/[^"]*)(")')
_FILE = re.compile(r'(?:(?<=[\s,])|^)/static/([\w./@-]+\.(?:css|js|png|jpg|webp|svg|ico|webmanifest))(?=[\s,]|$)')


def direct_address() -> str:
    """'https://…', this server's own address, while people use the portal through the website; else ''."""
    url = urlparse(os.environ.get('DIRECT_ADDRESS', '').strip())
    return f'{url.scheme}://{url.netloc}' if url.scheme in ('http', 'https') and url.netloc else ''


def is_direct_host(name: str) -> bool:
    return bool(name) and name == (urlparse(direct_address()).hostname or '')


@lru_cache(maxsize=1024)
def mark(name: str) -> str:
    """A short mark of what is in this file of static/, or '' when it isn't one of the portal's own."""
    if name.startswith('uploads/') or '..' in name:
        return ''
    try:
        with open(os.path.join(ROOT, 'static', name), 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError:
        return ''


def _marked(match) -> str:
    found = mark(match.group(1))
    return f'{match.group(0)}?v={found}' if found else match.group(0)


def with_marks(html: str) -> str:
    """The page with ?v=… on every style, script and picture of the portal's own."""
    return _LINK.sub(lambda m: m.group(1) + _FILE.sub(_marked, m.group(2)) + m.group(3), html)


def finish(response, request):
    """The last touch on every answer (app.py's after_request)."""
    if not direct_address() or request.method not in ('GET', 'HEAD'):
        return response
    if request.path.startswith('/static/'):
        name = request.path[len('/static/'):]
        if response.status_code in (200, 304) and not name.startswith('uploads/'):
            if request.args.get('v') and request.args['v'] == mark(name):
                response.headers['Cache-Control'] = KEEP_FOREVER
            else:
                kept = KEEP.get(os.path.splitext(name)[1].lower())
                if kept:
                    response.headers['Cache-Control'] = kept
        return response
    if request.endpoint in OPEN_ENDPOINTS or (request.endpoint == 'home' and request.args.get('part') == 'live'):
        response.headers['Access-Control-Allow-Origin'] = '*'      # and never with the visitor's cookies
    if response.mimetype == 'text/html' and response.is_sequence and not response.direct_passthrough:
        page = response.get_data(as_text=True)
        marked = with_marks(page)
        if marked != page:
            response.set_data(marked)
    return response
