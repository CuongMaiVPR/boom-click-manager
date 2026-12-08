"""Unit tests for AuthManager login validation."""

from __future__ import annotations

from core.auth_manager import AuthManager, hash_password


def test_authenticate_valid_account() -> None:
    auth = AuthManager()
    assert auth.authenticate("mtcvpr", "mtcuong") is True
    assert auth.authenticate("  mtcvpr  ", "mtcuong") is True


def test_authenticate_rejects_invalid_credentials() -> None:
    auth = AuthManager()
    assert auth.authenticate("mtcvpr", "wrongpass") is False
    assert auth.authenticate("otheruser", "mtcuong") is False
    assert auth.authenticate("", "") is False
    assert auth.authenticate("mtcvpr", "") is False


def test_hash_password_is_deterministic_and_not_plaintext() -> None:
    digest = hash_password("mtcuong")
    assert digest == hash_password("mtcuong")
    assert "mtcuong" not in digest
    assert len(digest) == 64
