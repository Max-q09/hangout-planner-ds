"""Password hashing, and a pause after too many wrong guesses.

Only a salted scrypt hash is ever saved. It can't be turned back into the password.
"""

import hashlib
import hmac
import secrets
import unicodedata
from threading import BoundedSemaphore, Lock
from time import monotonic

from structures import HashMap

from .errors import ApiError

N, R, P = 2**14, 8, 5
TRIES, PAUSE = 10, 60
# Each hash needs 16 MB, so a rush of sign-ins must not run them all at once.
_room = BoundedSemaphore(2)


class WrongLogin(ApiError):
    code, http_status = "wrong_login", 401


class TooManyTries(ApiError):
    code, http_status = "too_many_tries", 429


def _scrypt(password, salt, n, r, p):
    # The same accented letter can be typed as different bytes on different phones.
    raw = unicodedata.normalize("NFKC", password).encode("utf8")
    with _room:
        return hashlib.scrypt(raw, salt=salt, n=n, r=r, p=p)


def hash_password(password):
    salt = secrets.token_bytes(16)
    return f"scrypt:{N}:{R}:{P}:{salt.hex()}:{_scrypt(password, salt, N, R, P).hex()}"


def matches(password, saved):
    _, n, r, p, salt, digest = saved.split(":")
    found = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    return hmac.compare_digest(found, bytes.fromhex(digest))


class Guesses:
    """Wrong guesses per account: user ID to (count, time of the last one). Memory only."""

    def __init__(self):
        self.lock = Lock()
        self.wrong = HashMap()

    def start(self, uid):
        """Count the guess before checking it, so guesses sent together can't slip by."""
        with self.lock:
            count, last = self.wrong.get(uid, (0, 0.0))
            if monotonic() - last > PAUSE:
                count = 0
            if count >= TRIES:
                raise TooManyTries("Too many wrong passwords. Wait a minute, then try again.")
            self.wrong.put(uid, (count + 1, monotonic()))

    def right(self, uid):
        with self.lock:
            self.wrong.put(uid, (0, 0.0))
