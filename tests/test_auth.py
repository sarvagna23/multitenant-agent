import pytest

from tenantagent.auth import AuthError, create_token, verify_token


def test_valid_token_round_trip():
    ctx = verify_token(create_token("acme", "alice"))
    assert ctx.tenant_id == "acme" and ctx.user_id == "alice"


def test_token_signed_with_another_secret_is_rejected():
    forged = create_token("acme", "mallory", secret="x" * 40)
    with pytest.raises(AuthError):
        verify_token(forged)


def test_expired_token_is_rejected():
    with pytest.raises(AuthError):
        verify_token(create_token("acme", "alice", ttl_seconds=-10))


def test_tampered_token_is_rejected():
    token = create_token("acme", "alice")
    with pytest.raises(AuthError):
        verify_token(token[:-3] + "abc")


def test_bad_tenant_id_is_rejected():
    with pytest.raises(AuthError):
        verify_token(create_token("acme'; DROP TABLE documents;--", "alice"))