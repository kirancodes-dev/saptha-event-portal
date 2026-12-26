"""
india_clock.py — the portal keeps India's time, whatever the server is set to
=============================================================================
Event days, shifts and check-in times are the university's own clock times, and
much of the code reads "now" from the server's clock. Cloud servers run on UTC,
5½ hours behind, so app.py and celery_app.py import this module before anything
else (UPG-657). Times kept with a zone (`datetime.now(timezone.utc)`) are not
affected.
"""

import os
import time

ZONE = 'Asia/Kolkata'
OFFSET = 5 * 3600 + 30 * 60


def keep_india_time() -> None:
    """Set this process's clock to India's time. On Windows, which has no
    `tzset`, the computer's own setting stands."""
    if not hasattr(time, 'tzset'):
        return
    for zone in (ZONE, 'IST-5:30'):   # the second needs no time zone files
        os.environ['TZ'] = zone
        time.tzset()
        if time.localtime(0).tm_gmtoff == OFFSET:
            return


keep_india_time()
