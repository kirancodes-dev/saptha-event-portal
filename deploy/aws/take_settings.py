"""
take_settings.py — which of the old portal's settings the new one takes (UPG-771).

Reads the package's settings.json and writes NAME, a zero byte, VALUE, a zero
byte for each setting `sudo saptha move-in` should save. Nothing is printed
for a person to see. With "practice" as the second argument, whatever could
reach a real person or take real money stays behind.
"""
import json
import sys

# The old host's own: the new server has its own of each.
OF_THE_HOST = {
    'CLOUD_SQL_INSTANCE', 'DB_USER', 'DB_PASS', 'DB_NAME', 'DB_HOST', 'DATABASE_URL', 'READ_REPLICA_URL', 'BASE_URL',
    'STORAGE_TYPE', 'WEB_CONCURRENCY', 'WORKERS', 'PORT', 'FLASK_ENV', 'FORCE_HTTPS', 'REDIS_URL', 'CRON_SECRET',
    'TRUSTED_HOSTS', 'SUPER_ADMIN_PASS', 'SITE_DOMAIN', 'POSTGRES_PASSWORD', 'PRACTICE_COPY', 'DEMO_ENVIRONMENT',
    'DATABASE_TYPE', 'SESSION_TYPE', 'SESSION_FILE_DIR', 'PRIVATE_STORAGE_DIR', 'RATELIMIT_STORAGE_URL',
    'LOGIN_THROTTLE_STORAGE', 'MOVED_IN', 'PATH', 'HOME',
}
OF_THE_HOST_PREFIX = ('GOOGLE_APPLICATION_', 'GOOGLE_CLOUD_', 'GCS_', 'GUNICORN_', 'PGBOUNCER_', 'CELERY_', 'AWS_',
                      'S3_', 'K_', 'CLOUD_RUN_')
# They send messages or take payments.
REACHES_PEOPLE = ('BREVO_', 'MAIL_', 'RESEND_', 'VAPID_', 'RAZORPAY_', 'TWILIO_', 'META_WA_', 'WHATSAPP_', 'CASHFREE_',
                  'STRIPE_')


def chosen(settings: dict, practice: bool) -> dict:
    out = {}
    for name, value in settings.items():
        if name in OF_THE_HOST or name.startswith(OF_THE_HOST_PREFIX) or not str(value):
            continue
        if practice and name.startswith(REACHES_PEOPLE):
            continue
        out[name] = str(value)
    return out


if __name__ == '__main__':
    with open(sys.argv[1], encoding='utf-8') as fh:
        picked = chosen(json.load(fh), practice=sys.argv[2:] == ['practice'])
    for key, value in picked.items():
        sys.stdout.write(f'{key}\0{value}\0')
