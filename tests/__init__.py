# tests/__init__.py — SapthaEvent test package
import atexit
import os
import shutil
import tempfile

# Each run keeps its sessions in a folder of its own. With SESSION_TYPE=filesystem they
# all went to /tmp/flask_session for good, and at 50,000 files every page took seconds,
# which made browser tests fail for no fault of the portal (UPG-849). This file is read
# before the tests load the app.
if not os.environ.get('SESSION_FILE_DIR'):
    os.environ['SESSION_FILE_DIR'] = tempfile.mkdtemp(prefix='saptha-test-sessions-')
    atexit.register(shutil.rmtree, os.environ['SESSION_FILE_DIR'], ignore_errors=True)
