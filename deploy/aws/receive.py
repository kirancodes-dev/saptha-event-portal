"""
receive.py — the Amazon server's side of the move from Google Cloud (UPG-771).

`sudo saptha move-in` starts it, behind the server's own https address, with a
one-time code in MOVE_CODE; it is stopped again when the move is over. It takes
two packages from deploy/aws/leave-google.sh, each once, and tells that script
how the move is going. Without the code it answers nothing.

  GET  /move-in/ready     may the packages come?
  PUT  /move-in/files     the files, while the old portal is still open (UPG-792)
  PUT  /move-in/package   the rest; each has its SHA-256 in X-Package-Sha256
  GET  /move-in/status    one word, then a sentence: written by `saptha move-in`
"""
import hashlib
import hmac
import os
import shutil
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FOLDER = os.environ.get('MOVE_FOLDER', '/arrived')
WRONG_CODES_ALLOWED = 20
CHUNK = 1024 * 1024
PACKAGES = {'/move-in/files': 'files.tar', '/move-in/package': 'package.tar'}
TAKEN = 'It is already here, from this try or an earlier one. Start again: sudo saptha move-in'
wrong = 0


def path_of(name):
    return os.path.join(FOLDER, name)


def here(*names):
    return any(os.path.exists(path_of(name)) for name in names)


class Receiver(BaseHTTPRequestHandler):
    server_version, sys_version = 'saptha', ''

    def answer(self, code, text):
        body = (text + '\n').encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        global wrong
        given = self.headers.get('X-Move-Code', '')
        # Once a package is here, a stranger's guesses must not keep leave-google.sh
        # from hearing how it ended: it would open the old portal again beside the new one.
        listening = wrong < WRONG_CODES_ALLOWED or here(*PACKAGES.values())
        if listening and hmac.compare_digest(given.encode(), os.environ['MOVE_CODE'].encode()):
            return True
        if given:      # a visit without any code is nobody guessing
            wrong += 1
        self.close_connection = True      # an unread package may still be on its way
        self.answer(403, 'That code is not right.' if wrong <= WRONG_CODES_ALLOWED else
                    'Too many wrong codes. Start again: sudo saptha move-in')
        return False

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == '/move-in/ready':
            if here(*PACKAGES.values()):
                self.answer(409, TAKEN)
            else:
                self.answer(200, 'ready')
        elif self.path == '/move-in/status':
            try:
                with open(path_of('status'), encoding='utf-8') as fh:
                    status = fh.read().strip() or 'waiting'
            except FileNotFoundError:
                status = 'waiting'
            self.answer(200, status)
            if status.startswith(('done', 'failed')):      # `saptha move-in` waits for this
                open(path_of('heard'), 'w').close()
        else:
            self.answer(404, 'There is nothing here.')

    def do_PUT(self):
        if not self.allowed():
            return
        size = int(self.headers.get('Content-Length') or 0)
        self.close_connection = True
        name = PACKAGES.get(self.path)
        if not name or size <= 0:
            return self.answer(404, 'There is nothing here.')
        if here(name, 'package.tar'):      # the files come first or not at all
            return self.answer(409, TAKEN)
        if size * 3 > shutil.disk_usage(FOLDER).free:      # it is unpacked, then restored
            return self.answer(507, 'The server has too little free space for it.')
        # A name of its own: an upload that was cut may still be here when the next one starts.
        number, part = tempfile.mkstemp(prefix='part.', dir=FOLDER)
        digest, left = hashlib.sha256(), size
        with open(number, 'wb') as fh:
            while left:
                block = self.rfile.read(min(CHUNK, left))
                if not block:
                    break
                fh.write(block)
                digest.update(block)
                left -= len(block)
        if left or not hmac.compare_digest(digest.hexdigest(), self.headers.get('X-Package-Sha256', '')):
            os.remove(part)
            return self.answer(400, 'The package was cut on the way. Send it again.')
        if here(name, 'package.tar'):
            os.remove(part)
            return self.answer(409, TAKEN)
        os.replace(part, path_of(name))
        self.answer(200, 'received')

    def log_message(self, format, *args):      # no code, no address in the log
        sys.stderr.write(f'{self.command} {args[1] if len(args) > 1 else ""}\n')


if __name__ == '__main__':
    if len(os.environ.get('MOVE_CODE', '')) < 12:
        sys.exit('MOVE_CODE is not set.')
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('MOVE_PORT', '8099'))), Receiver).serve_forever()  # nosec B104
