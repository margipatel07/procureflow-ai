from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import permissions


USER_ID = uuid4()
ORG_ID = uuid4()


class FakeQuery:
    def __init__(self, user):
        self.user = user

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.user


class FakeDB:
    def __init__(self, user):
        self.user = user

    def query(self, model):
        return FakeQuery(self.user)


def make_user(**overrides):
    data = {
        "id": USER_ID,
        "organization_id": ORG_ID,
        "is_active": True,
        "role": "admin",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def make_credentials():
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="test-token",
    )


def mock_payload(monkeypatch, payload):
    monkeypatch.setattr(
        permissions,
        "decode_access_token",
        lambda token: payload,
    )


def test_invalid_jwt_returns_401(monkeypatch):
    def invalid_token(token):
        raise jwt.InvalidTokenError("invalid")

    monkeypatch.setattr(
        permissions,
        "_decode_access_token",
        invalid_token,
    )

    with pytest.raises(HTTPException) as exc:
        permissions.decode_access_token("bad-token")

    assert exc.value.status_code == 401


def test_missing_subject_returns_401(monkeypatch):
    monkeypatch.setattr(
        permissions,
        "_decode_access_token",
        lambda token: {"sub": ""},
    )

    with pytest.raises(HTTPException) as exc:
        permissions.decode_access_token("test-token")

    assert exc.value.status_code == 401


def test_missing_credentials_returns_401():
    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=None,
            db=FakeDB(None),
        )

    assert exc.value.status_code == 401


def test_missing_organization_claim_returns_401(monkeypatch):
    mock_payload(monkeypatch, {"sub": str(USER_ID)})

    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=make_credentials(),
            db=FakeDB(make_user()),
        )

    assert exc.value.status_code == 401


def test_invalid_organization_claim_returns_401(monkeypatch):
    mock_payload(
        monkeypatch,
        {"sub": str(USER_ID), "org_id": "invalid-uuid"},
    )

    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=make_credentials(),
            db=FakeDB(make_user()),
        )

    assert exc.value.status_code == 401


def test_invalid_user_identifier_returns_401(monkeypatch):
    mock_payload(
        monkeypatch,
        {"sub": "invalid-uuid", "org_id": str(ORG_ID)},
    )

    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=make_credentials(),
            db=FakeDB(make_user()),
        )

    assert exc.value.status_code == 401


def test_unknown_user_returns_401(monkeypatch):
    mock_payload(
        monkeypatch,
        {"sub": str(USER_ID), "org_id": str(ORG_ID)},
    )

    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=make_credentials(),
            db=FakeDB(None),
        )

    assert exc.value.status_code == 401


def test_inactive_user_returns_403(monkeypatch):
    mock_payload(
        monkeypatch,
        {"sub": str(USER_ID), "org_id": str(ORG_ID)},
    )

    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=make_credentials(),
            db=FakeDB(make_user(is_active=False)),
        )

    assert exc.value.status_code == 403


def test_organization_mismatch_returns_403(monkeypatch):
    other_org = uuid4()

    mock_payload(
        monkeypatch,
        {"sub": str(USER_ID), "org_id": str(other_org)},
    )

    with pytest.raises(HTTPException) as exc:
        permissions.get_current_user(
            credentials=make_credentials(),
            db=FakeDB(make_user()),
        )

    assert exc.value.status_code == 403


def test_valid_user_authentication_succeeds(monkeypatch):
    user = make_user()

    mock_payload(
        monkeypatch,
        {"sub": str(USER_ID), "org_id": str(ORG_ID)},
    )

    result = permissions.get_current_user(
        credentials=make_credentials(),
        db=FakeDB(user),
    )

    assert result is user


def test_allowed_role_succeeds():
    user = make_user(role="admin")
    checker = permissions.require_roles("admin")

    assert checker(current_user=user) is user


def test_disallowed_role_returns_403():
    user = make_user(role="member")
    checker = permissions.require_roles("admin")

    with pytest.raises(HTTPException) as exc:
        checker(current_user=user)

    assert exc.value.status_code == 403


def test_empty_allowed_roles_are_rejected():
    with pytest.raises(ValueError):
        permissions.require_roles()
