"""
log_redact.py — keep emailed link tokens out of the logs (UPG-152).

Set-password, password-reset, cancel and email-check links carry their token in the path,
and so do tickets, private photos, team and certificate links (UPG-851); a calendar
feed has it after the "?". A logged address would log it: `redact` replaces it with
"[redacted]"; the app's request logs and gunicorn's access log use it.
No Flask import, so gunicorn.conf.py can load it.
"""
import re

_TOKEN_PATH = re.compile(r'(/(?:set_password|reset_token|forms/cancel|verify_email|teams/confirm|certificates/download'
                         r'|impact/testimonial|gallery/photo|ticket/(?:api/)?(?:verify|wallet))/)[^\s/?#"]+')
_TOKEN_QUERY = re.compile(r'((?:^|[?&])(?:token|key|code|state)=)[^&\s#"]+')


def redact(text):
    """`text` with every link token in it replaced by [redacted]."""
    if not text:
        return text
    return _TOKEN_QUERY.sub(r'\1[redacted]', _TOKEN_PATH.sub(r'\1[redacted]', str(text)))
