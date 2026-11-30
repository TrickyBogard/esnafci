"""Ephemeral loopback access gate. Not a multi-user authentication system."""
import hashlib
import secrets
import time

COOKIE = "commerce_hub_session"
IDLE_SECONDS = 30 * 60
MAX_SESSIONS = 8
MAX_ATTEMPTS = 5
WINDOW_SECONDS = 60

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).digest()

class LocalAccess:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.code = secrets.token_urlsafe(24)
        self._code_digest = digest(self.code)
        self._sessions = {}
        self._attempts = []

    def _expire(self, now):
        self._sessions = {k: v for k, v in self._sessions.items() if now-v < IDLE_SECONDS}
        self._attempts = [t for t in self._attempts if now-t < WINDOW_SECONDS]

    def login(self, code):
        now = self.clock()
        self._expire(now)
        if len(self._attempts) >= MAX_ATTEMPTS:
            return None, 429
        # A copied one-time code may include accidental surrounding whitespace.
        # Keep the original length bound and comparison; no internal changes.
        if len(code) > 128 or not secrets.compare_digest(digest(code.strip(" \t\r\n")), self._code_digest):
            self._attempts.append(now)
            return None, 403
        self._attempts.clear()
        if len(self._sessions) >= MAX_SESSIONS:
            del self._sessions[min(self._sessions,key=self._sessions.get)]
        token = secrets.token_urlsafe(32)
        self._sessions[digest(token)] = now
        return token, 303

    def valid(self, token):
        if not token or len(token) > 128:
            return False
        now = self.clock()
        self._expire(now)
        key = digest(token)
        if key not in self._sessions:
            return False
        self._sessions[key] = now
        return True

    def revoke(self, token):
        if token and len(token) <= 128:
            self._sessions.pop(digest(token), None)
