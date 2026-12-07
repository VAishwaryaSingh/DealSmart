"""Public "try it" mode (TRY_MODE=1): each browser gets its own throwaway database,
and an optional Anthropic key held only in memory. Nothing is shared between visitors."""
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = Path(tempfile.gettempdir()) / "dealsmart-workspaces"
COOKIE = "ds_workspace"
MAX_AGE = 6 * 3600
MAX_WORKSPACES = 200
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_keys = {}
_lock = threading.Lock()


def enabled():
    return os.environ.get("TRY_MODE") == "1"


def path_for(token):
    return FOLDER / f"{token}.db"


def _clean():
    files = sorted(FOLDER.glob("*.db"), key=lambda f: f.stat().st_mtime)
    cutoff = time.time() - MAX_AGE
    for i, f in enumerate(files):
        if f.stat().st_mtime < cutoff or i < len(files) - MAX_WORKSPACES + 1:
            f.unlink(missing_ok=True)
            _keys.pop(f.stem, None)


def open_workspace(token):
    """Returns (token, is_new)."""
    with _lock:
        if token and TOKEN.fullmatch(token) and path_for(token).exists():
            os.utime(path_for(token))
            return token, False
        FOLDER.mkdir(mode=0o700, exist_ok=True)
        _clean()
        token = secrets.token_urlsafe(32)
        shutil.copy(ROOT / "seed" / "demo.db", path_for(token))
        return token, True


def set_key(token, key):
    if key:
        _keys[token] = key
    else:
        _keys.pop(token, None)


def get_key(token):
    return _keys.get(token)
