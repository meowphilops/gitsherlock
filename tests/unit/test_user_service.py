from unittest.mock import Mock

import gitsherlock.storage.services.user_service as user_service_module


def test_unknown_email_performs_dummy_password_verification(monkeypatch):
    session = Mock()
    session.scalar.return_value = None

    verification_calls = []

    def fake_verify_password(plain_password, hashed_password):
        verification_calls.append((plain_password, hashed_password))
        return False

    monkeypatch.setattr(
        user_service_module,
        "verify_password",
        fake_verify_password,
    )

    result = user_service_module.user_service.authenticate_user(
        session=session,
        email="unknown@example.com",
        password="incorrect_password_123",
    )

    assert result is None
    assert len(verification_calls) == 1

    plain_password, dummy_hash = verification_calls[0]

    assert plain_password == "incorrect_password_123"
    assert isinstance(dummy_hash, str)
    assert dummy_hash


def test_existing_user_performs_password_verification(monkeypatch):
    session = Mock()
    user = Mock()
    user.password_hash = "stored_argon2_hash"
    session.scalar.return_value = user

    verification_calls = []

    def fake_verify_password(plain_password, hashed_password):
        verification_calls.append((plain_password, hashed_password))
        return False

    monkeypatch.setattr(
        user_service_module,
        "verify_password",
        fake_verify_password,
    )

    result = user_service_module.user_service.authenticate_user(
        session=session,
        email="existing@example.com",
        password="incorrect_password_123",
    )

    assert result is None
    assert verification_calls == [("incorrect_password_123", "stored_argon2_hash")]
