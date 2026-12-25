import psycopg
import pytest
from fastapi.testclient import TestClient

from tenantagent import config
from tenantagent.api import app, get_client, get_limiter
from tenantagent.auth import create_token
from tenantagent.fakes import Response, ScriptedClient, TextBlock, Usage
from tenantagent.limits import TenantLimiter


def database_is_up():
    try:
        psycopg.connect(config.DATABASE_URL, connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


def bearer(tenant_id, secret=None):
    return {"Authorization": f"Bearer {create_token(tenant_id, 'user', secret=secret)}"}


def finishing_client(tokens=0):
    """A fake model that answers immediately and reports a token count."""
    return ScriptedClient(
        [Response([TextBlock("finished")], usage=Usage(tokens, 0))], repeat_last=True
    )


@pytest.fixture
def build_api():
    def build(limiter=None, client=None):
        limiter = limiter or TenantLimiter()
        client = client or finishing_client()
        app.dependency_overrides[get_limiter] = lambda: limiter
        app.dependency_overrides[get_client] = lambda: client
        return TestClient(app)

    yield build
    app.dependency_overrides.clear()


def test_request_without_a_token_is_rejected(build_api):
    assert build_api().post("/ask", json={"question": "hi"}).status_code == 401


def test_token_signed_with_another_secret_is_rejected(build_api):
    headers = bearer("acme", secret="x" * 40)
    assert build_api().post("/ask", json={"question": "hi"}, headers=headers).status_code == 401


def test_body_that_names_a_tenant_is_rejected(build_api):
    body = {"question": "hi", "tenant_id": "globex"}
    assert build_api().post("/ask", json=body, headers=bearer("acme")).status_code == 422


def test_ask_works_with_a_valid_token(build_api):
    response = build_api().post("/ask", json={"question": "hi"}, headers=bearer("acme"))
    assert response.status_code == 200 and response.json()["answer"] == "finished"


@pytest.mark.skipif(not database_is_up(), reason="Postgres is not running")
def test_documents_endpoint_returns_only_the_callers_documents(build_api):
    bodies = build_api().get("/documents", headers=bearer("acme")).text
    assert "SECRET-ACME" in bodies and "SECRET-GLOBEX" not in bodies


def test_rate_limit_applies_per_tenant(build_api):
    api = build_api(limiter=TenantLimiter(requests_per_minute=2))
    codes = [api.post("/ask", json={"question": "hi"}, headers=bearer("acme")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert api.post("/ask", json={"question": "hi"}, headers=bearer("globex")).status_code == 200


def test_token_budget_applies_per_tenant(build_api):
    api = build_api(limiter=TenantLimiter(daily_token_budget=10), client=finishing_client(tokens=16))
    first = api.post("/ask", json={"question": "hi"}, headers=bearer("acme")).status_code
    second = api.post("/ask", json={"question": "hi"}, headers=bearer("acme")).status_code
    other = api.post("/ask", json={"question": "hi"}, headers=bearer("globex")).status_code
    assert (first, second, other) == (200, 429, 200)