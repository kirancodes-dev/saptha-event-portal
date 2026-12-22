"""
services_build.py — which build of the portal this is (UPG-631).

Browsers keep a copy of the styles and scripts. The stamp changes with every
release, every deploy and every changed file, so a copy from an older build is
never mistaken for this one's.
"""
import hashlib
import os
import re
from functools import lru_cache

import services_releases

ROOT = os.path.dirname(os.path.abspath(__file__))
HEADER = 'X-App-Build'


@lru_cache(maxsize=1)
def files() -> str:
    """A short mark of every style and script this build serves."""
    seen = hashlib.sha256()
    for folder in ('css', 'js'):
        for path, folders, names in os.walk(os.path.join(ROOT, 'static', folder)):
            folders.sort()
            for name in sorted(names):
                full = os.path.join(path, name)
                seen.update(os.path.relpath(full, ROOT).encode())
                with open(full, 'rb') as f:
                    seen.update(f.read())
    return seen.hexdigest()[:12]


def stamp() -> str:
    """'v1.26-saptha-00042-lat-1b9a205aad9a': the release, the deploy (Cloud
    Run names each one) and the files."""
    parts = [services_releases.version(), os.environ.get('K_REVISION', ''), files()]
    return re.sub(r'[^\w.-]', '', '-'.join(p for p in parts if p))


def worker(source: str) -> str:
    """The service worker with this build's stamp as the name of its copy."""
    return re.sub(r"(const CACHE_VERSION\s*=\s*)'[^']*'", lambda m: f"{m.group(1)}'sapthaevent-{stamp()}'", source, count=1)
