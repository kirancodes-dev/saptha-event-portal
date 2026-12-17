"""
tests/test_security_tightened.py — UPG-535: every response says no other
window keeps a handle on ours and no cross-domain policy files; production
adds HSTS; the camera stays allowed for this site (the QR scanner) and for
no one else.
"""


def test_headers_on_every_page(client, monkeypatch):
    monkeypatch.delenv('FLASK_ENV', raising=False)
    resp = client.get('/')
    assert resp.headers['Cross-Origin-Opener-Policy'] == 'same-origin-allow-popups'
    assert resp.headers['X-Permitted-Cross-Domain-Policies'] == 'none'
    assert 'Strict-Transport-Security' not in resp.headers       # local http stays usable
    assert 'camera=(self)' in resp.headers['Permissions-Policy']


def test_production_adds_hsts(client, monkeypatch):
    monkeypatch.setenv('FLASK_ENV', 'production')
    resp = client.get('/health')
    assert resp.headers['Strict-Transport-Security'].startswith('max-age=31536000')
