"""Local account authentication using salted PBKDF2-HMAC-SHA256 verification."""

from __future__ import annotations

import hashlib
import hmac
import logging

logger = logging.getLogger(__name__)

_SALT = b"boom_click_mgr_v1_salt"
_ITERATIONS = 200_000

# Configured account credentials (password stored as PBKDF2-HMAC-SHA256 hex digest)
_USERS: dict[str, str] = {
    "mtcvpr": "0cf0ecdc5ae857655cbc38065be9aff049e9ae63747de59ad5a31358eb8ebab8",
}


def hash_password(password: str, *, salt: bytes = _SALT) -> str:
    """Compute a PBKDF2-HMAC-SHA256 hex digest for `password`."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _ITERATIONS,
    ).hex()


class AuthManager:
    """Validates login credentials before granting access to the main menu."""

    def __init__(self, users: dict[str, str] | None = None) -> None:
        self._users: dict[str, str] = dict(_USERS if users is None else users)

    def authenticate(self, username: str, password: str) -> bool:
        """Return True if `username` and `password` match a registered account."""
        clean_user = username.strip()
        if not clean_user or not password:
            return False

        expected_hash = self._users.get(clean_user)
        if expected_hash is None:
            # Perform dummy hash to keep timing uniform
            hash_password(password)
            logger.warning("Failed login attempt for unknown user %r", clean_user)
            return False

        candidate_hash = hash_password(password)
        matched = hmac.compare_digest(candidate_hash, expected_hash)
        if matched:
            logger.info("User %r logged in successfully", clean_user)
        else:
            logger.warning("Failed login attempt (wrong password) for user %r", clean_user)
        return matched
