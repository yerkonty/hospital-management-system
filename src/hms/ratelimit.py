"""Rate limit for sign-in: fixed window, kept in our own HashTable.

Each email may fail to sign in LIMIT times inside one WINDOW (seconds). The window
starts at the first failure; when it ends the counter starts again. While the limit
is reached, even the correct password is refused until the window ends.
Like the indexes, the counters live in memory of the single server process.
"""
import threading
import time

from hms.ds.hash_table import HashTable

LIMIT = 5
WINDOW = 60
PURGE_AT = 1000          # clean old windows when this many emails are tracked

_windows = HashTable()   # email -> [window_start, failed_attempts]
_lock = threading.Lock()


def seconds_left(key, now=None):
    """0 when the key may try; otherwise how many seconds until the window ends."""
    now = time.time() if now is None else now
    with _lock:
        entry = _windows.get(key)
        if entry is None or now - entry[0] >= WINDOW or entry[1] < LIMIT:
            return 0
        return int(entry[0] + WINDOW - now) + 1


def record_failure(key, now=None):
    now = time.time() if now is None else now
    with _lock:
        entry = _windows.get(key)
        if entry is None or now - entry[0] >= WINDOW:
            _windows.put(key, [now, 1])
        else:
            entry[1] += 1
        if len(_windows) > PURGE_AT:
            _purge(now)


def reset(key):
    with _lock:
        _windows.remove(key)


def _purge(now):
    # without this, many different emails would grow the table forever
    for key, (started, _) in _windows.items():
        if now - started >= WINDOW:
            _windows.remove(key)
