"""
tests/test_crypto.py — UPG-534: personal data at rest is encrypted with a key
derived from SECRET_KEY (or DATA_ENCRYPTION_KEY); old plain values still read;
lookups use a keyed hash, never the value; masks keep only the last digits.
"""
import services_crypto as crypto


def test_encrypt_round_trips_and_hides_the_value(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', 'k' * 48)
    monkeypatch.delenv('DATA_ENCRYPTION_KEY', raising=False)
    token = crypto.encrypt('123456789012')
    assert token.startswith('enc:v1:') and '123456789012' not in token
    assert crypto.is_encrypted(token) and crypto.decrypt(token) == '123456789012'
    assert crypto.encrypt(token) == token            # never twice
    assert crypto.encrypt('') == '' and crypto.decrypt('') == ''


def test_plain_legacy_values_still_read_and_a_wrong_key_reads_nothing(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', 'a' * 48)
    monkeypatch.delenv('DATA_ENCRYPTION_KEY', raising=False)
    assert crypto.decrypt('9876543210') == '9876543210'
    token = crypto.encrypt('secret phone')
    monkeypatch.setenv('SECRET_KEY', 'b' * 48)
    assert crypto.decrypt(token) == ''               # never garbage, never an error


def test_lookup_hash_is_keyed_stable_and_ignores_spacing_and_case(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', 'c' * 48)
    monkeypatch.delenv('DATA_ENCRYPTION_KEY', raising=False)
    one = crypto.lookup_hash('1234 5678 9012', 'utr')
    assert one == crypto.lookup_hash('123456789012', 'utr')
    assert one != crypto.lookup_hash('123456789012', 'phone')
    assert '123456789012' not in one
    monkeypatch.setenv('SECRET_KEY', 'd' * 48)
    assert crypto.lookup_hash('123456789012', 'utr') != one


def test_mask_keeps_only_the_last_digits():
    assert crypto.mask('123456789012') == '••••••••9012'
    assert crypto.mask('12') == '12' and crypto.mask('') == ''


def test_setting_a_dedicated_key_later_keeps_old_data_readable(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv('SECRET_KEY', 'e' * 48)
    monkeypatch.delenv('DATA_ENCRYPTION_KEY', raising=False)
    old = crypto.encrypt('Peanut allergy')
    monkeypatch.setenv('DATA_ENCRYPTION_KEY', Fernet.generate_key().decode())
    new = crypto.encrypt('Peanut allergy')
    assert crypto.decrypt(old) == crypto.decrypt(new) == 'Peanut allergy'
    monkeypatch.setenv('SECRET_KEY', 'f' * 48)      # SECRET_KEY rotated: the dedicated key still reads its data
    assert crypto.decrypt(new) == 'Peanut allergy'
