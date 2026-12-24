#!/usr/bin/env python3
"""
build.py — makes the public website's folder, public-site/public/ (UPG-765).

    python3 build.py                 a preview: marked as one, kept out of search engines
    python3 build.py --production    the real site; refuses a portal address people can't use
    python3 build.py --every-page    every page of the portal at the website's own address (UPG-795)
    python3 build.py --links         also opens every portal link and says if one is broken
    python3 build.py --zip           also packs the folder as one file to drop on Cloudflare (UPG-769)

The portal's address is the one setting, in settings.json. The pages are in
pages/; the pictures, letters and look are the portal's own (../static). On
Cloudflare, pages/_worker.js shows the portal's live home page as the first page
(UPG-772); index.html is what people get when the portal doesn't answer. With
--every-page, pages/_worker_every_page.js passes every page on instead, and
_redirects sends people to the portal's own address if Cloudflare's daily limit
runs out. Nothing else can get into the folder: a file outside FILES stops the build.
"""
import argparse
import hashlib
import html.parser
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, '..', 'static')
ASSETS = {  # name → where it comes from
    'campus.webp': 'img/campus.webp', 'campus-800.webp': 'img/campus-800.webp',
    'snpsu-logo-reversed.png': 'img/snpsu-logo-reversed.png', 'apple-touch-icon.png': 'apple-touch-icon.png',
    'Inter-latin-wght-normal.woff2': 'fonts/Inter-latin-wght-normal.woff2',
    'PlusJakartaSans-latin-wght-normal.woff2': 'fonts/PlusJakartaSans-latin-wght-normal.woff2',
}
PAGES = ('index.html', '404.html')
WORKER = '_worker.js'                                    # Cloudflare runs this one for every address
EVERY_PAGE = '_worker_every_page.js'                     # published under the same name with --every-page
REDIRECTS = '_redirects'                                 # what happens when the worker may not run (the daily limit)
ROUTES = {'version': 1, 'include': ['/*'], 'exclude': ['/assets/*']}      # except the files, which cost nothing
FILES = re.compile(r'(index|404)\.html|_worker\.js|_routes\.json|_redirects|assets/[\w-]+\.[0-9a-f]{10}\.(css|webp|png|woff2)')
OTHER_SITES = ('https://snpsu.edu.in',)                  # the only addresses besides the portal's
NOT_REAL = re.compile(r'(^|[.-])(localhost|local|test|testing|staging|stage|dev|demo|qa|preview|sandbox|example|invalid|'
                      r'placeholder|portal[_-]?host|your[\w-]*)([.-]|$)', re.I)


class Refused(Exception):
    """What has to change before the folder can be made."""


def portal_address(raw: str, production: bool) -> str:
    """The portal's address without a slash at the end, or Refused."""
    address = str(raw or '').strip().rstrip('/')
    parts = urlsplit(address)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.path or parts.query or parts.fragment \
            or '@' in parts.netloc or re.search(r'[\s"\'<>]', address):
        raise Refused(f"The portal's address in settings.json must look like https://events.example.edu, not {address!r}.")
    if production:
        host = parts.hostname
        if parts.scheme != 'https' or parts.port or '.' not in host or re.fullmatch(r'[\d.]+|.*:.*', host) \
                or NOT_REAL.search(host) or '---' in host:       # "name---service" is a Cloud Run test address
            raise Refused(f"{address} isn't the portal's real address, so the real site can't be built with it.")
    return address


class _Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.tags, self.inline = [], set(), []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        for key, value in attrs:
            if key in ('href', 'src'):
                self.found.append(value or '')
            elif key == 'srcset':
                self.found += [part.split()[0] for part in (value or '').split(',')]
            elif key == 'style' or key.startswith('on'):
                self.inline.append(key)


def spare_way(portal: str) -> str:
    """The same page at the portal's own address; this website's few files stay here."""
    return f"/assets/* /assets/:splat 200\n/* {portal}/:splat 302\n"


def check(folder: str, portal: str) -> list:
    """Every file of the finished folder as (path, size, sha256), or Refused."""
    listed = []
    for at, folders, names in os.walk(folder):
        for name in folders + names:
            path = os.path.join(at, name)
            short = os.path.relpath(path, folder)
            if os.path.islink(path):
                raise Refused(f"{short} is a link to another file.")
            if name in names:
                if not FILES.fullmatch(short):
                    raise Refused(f"{short} doesn't belong on the public website.")
                with open(path, 'rb') as fh:
                    data = fh.read()
                listed.append((short, len(data), hashlib.sha256(data).hexdigest()))
    have = {short for short, _, _ in listed}
    with open(os.path.join(folder, WORKER), encoding='utf-8') as fh:
        worker = fh.read()
    if '[[' in worker.split('*/', 1)[1]:
        raise Refused(f"{WORKER} still has an empty place in it.")
    for link in re.findall(r"'(/assets/[^']*)'", worker):
        if link.lstrip('/') not in have:
            raise Refused(f"{WORKER} uses {link}, which isn't a file here.")
    if REDIRECTS in have:
        with open(os.path.join(folder, REDIRECTS), encoding='utf-8') as fh:
            if fh.read() != spare_way(portal):
                raise Refused(f"{REDIRECTS} leads somewhere else than the portal.")
    for page in PAGES:
        with open(os.path.join(folder, page), encoding='utf-8') as fh:
            text = fh.read()
        if '[[' in text:
            raise Refused(f"{page} still has an empty place in it.")
        reader = _Links()
        reader.feed(text)
        extra = reader.tags & {'script', 'form', 'input', 'iframe', 'button', 'textarea', 'select', 'object', 'embed'}
        if extra or reader.inline:
            raise Refused(f"{page} has {', '.join(sorted(extra) + reader.inline)}: this site is only for reading.")
        for link in reader.found:
            inside = link == '/' or (link.startswith('#') and f'id="{link[1:]}"' in text) or link.lstrip('/') in have
            if not (inside or link.startswith((portal + '/', 'tel:', 'mailto:')) or link in OTHER_SITES):
                raise Refused(f"{page} links to {link}, which isn't the portal, the university or a file here.")
    return sorted(listed)


def build(portal: str, production: bool = False, out: str = '', every_page: bool = False) -> list:
    """Makes the folder and returns its files. A refused build leaves the last good folder as it was."""
    out = out or os.path.join(HERE, 'public')
    portal = portal_address(portal, production)
    desk = tempfile.mkdtemp(prefix='.building-', dir=os.path.dirname(out))      # only we can open this one
    work = os.path.join(desk, 'public')
    try:
        os.makedirs(os.path.join(work, 'assets'))
        address = {}

        def keep(name, data):            # the name changes with the content, so nobody sees an old copy
            stem, end = name.rsplit('.', 1)
            address[name] = f"/assets/{stem}.{hashlib.sha256(data).hexdigest()[:10]}.{end}"
            with open(work + address[name], 'wb') as fh:
                fh.write(data)

        def fill(text):
            text = re.sub(r'\[\[file:([\w.-]+)\]\]', lambda m: address[m.group(1)], text)
            text = text.replace('[[preview-meta]]', '' if production else '<meta name="robots" content="noindex">')
            text = text.replace('[[preview-note]]', '' if production else
                                '<p class="trial">This is a preview of the page, not the final website.</p>')
            return text.replace('[[preview]]', 'no' if production else 'yes').replace('[[portal]]', portal)

        def style(name):                 # one of the portal's own style sheets, with this site's pictures and letters
            with open(os.path.join(STATIC, 'css', name), encoding='utf-8') as fh:
                text = fh.read()
            own = {source: address[mine] for mine, source in ASSETS.items()}
            faces = re.split(r'(?=@font-face)', text) if name == 'fonts.css' else [text]
            text = ''.join(part for part in faces if '@font-face' not in part or any(f'/static/{s}' in part for s in own))
            text = re.sub(r"/static/([\w./-]+)", lambda m: own.get(m.group(1), m.group(0)), text)
            if '/static/' in text:
                raise Refused(f"{name} uses a file this website doesn't have: {re.search(r'/static/[^) ]+', text)[0]}")
            return text.encode()

        def page(name):
            with open(os.path.join(HERE, 'pages', name), encoding='utf-8') as fh:
                return fill(fh.read())

        for name, source in ASSETS.items():
            with open(os.path.join(STATIC, source), 'rb') as fh:
                keep(name, fh.read())
        keep('site.css', page('site.css').encode())
        keep('refresh.css', style('refresh.css'))
        keep('letters.css', style('fonts.css'))
        with open(os.path.join(work, '_routes.json'), 'w', encoding='utf-8') as fh:
            json.dump(ROUTES, fh)
        made = {name: page(name) for name in PAGES + (EVERY_PAGE if every_page else WORKER,)}
        if every_page:                   # this worker carries the plain page itself
            away = made['index.html'].replace(' hidden data-portal-away', '')
            made[WORKER] = made.pop(EVERY_PAGE).replace('[[away]]', json.dumps(away))
            made[REDIRECTS] = spare_way(portal)
        for name, text in made.items():
            with open(os.path.join(work, name), 'w', encoding='utf-8') as fh:
                fh.write(text)
        files = check(work, portal)
        if os.path.isdir(out):
            shutil.rmtree(out)
        os.rename(work, out)
        return files
    finally:
        shutil.rmtree(desk, ignore_errors=True)


def pack(folder: str, files: list, target: str) -> str:
    """The checked files as one zip, the first page at its top. The same pages always make the same zip."""
    with zipfile.ZipFile(target + '.part', 'w', zipfile.ZIP_DEFLATED) as box:
        for short, _, digest in files:
            with open(os.path.join(folder, short), 'rb') as fh:
                data = fh.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise Refused(f"{short} changed while the zip was being made.")
            box.writestr(zipfile.ZipInfo(short), data, zipfile.ZIP_DEFLATED)       # always the same date inside
    os.replace(target + '.part', target)
    return target


def broken_links(folder: str, portal: str) -> list:
    """The portal links that don't open, each with the reason."""
    links, bad = set(), []
    for page in PAGES:
        reader = _Links()
        with open(os.path.join(folder, page), encoding='utf-8') as fh:
            reader.feed(fh.read())
        links |= {link for link in reader.found if link.startswith(portal + '/')}
    for link in sorted(links):
        try:
            with urllib.request.urlopen(link, timeout=30) as answer:      # nosec B310 (http or https only)
                if answer.status != 200:
                    bad.append(f"{link}: {answer.status}")
        except (urllib.error.URLError, OSError) as exc:
            bad.append(f"{link}: {exc}")
    print(f"{len(links) - len(bad)} of {len(links)} portal links open.")
    return bad


def main(args=None) -> int:
    parser = argparse.ArgumentParser(description="Makes the public website's folder.")
    parser.add_argument('--production', action='store_true', help="the real site, not a preview")
    parser.add_argument('--every-page', action='store_true', help="every page of the portal at the website's own address")
    parser.add_argument('--links', action='store_true', help="also open every portal link")
    parser.add_argument('--zip', action='store_true', help="also pack the folder as one file to upload")
    chosen = parser.parse_args(args)
    try:
        with open(os.path.join(HERE, 'settings.json'), encoding='utf-8') as fh:
            portal = json.load(fh)['portal_address']
        files = build(portal, chosen.production, every_page=chosen.every_page)
        for short, size, digest in files:
            print(f"{digest[:12]}  {size:>7}  {short}")
        whole = hashlib.sha256(''.join(f'{s}{d}' for s, _, d in files).encode()).hexdigest()
        print(f"{'Real site' if chosen.production else 'Preview'} made in public/: {len(files)} files, "
              f"{sum(size for _, size, _ in files) // 1024} KB, checksum {whole[:16]}")
        bad = broken_links(os.path.join(HERE, 'public'), portal.strip().rstrip('/')) if chosen.links else []
        for line in bad:
            print(line, file=sys.stderr)
        if chosen.zip and not bad:
            name = 'website.zip' if chosen.production else 'website-preview.zip'
            pack(os.path.join(HERE, 'public'), files, os.path.join(HERE, name))
            print(f"Packed as {name}: drop this one file on Cloudflare.")
        elif chosen.zip:
            print("Not packed: a link is broken.", file=sys.stderr)
        return 1 if bad else 0
    except Refused as exc:
        print(f"Not built. {exc}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
