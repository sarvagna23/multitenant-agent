import psycopg
import pytest

from tenantagent import config
from tenantagent.auth import TenantContext
from tenantagent.db import list_audit
from tenantagent.tools import execute_tool

ACME = TenantContext("acme", "alice")
GLOBEX = TenantContext("globex", "bob")


def database_is_up():
    try:
        psycopg.connect(config.DATABASE_URL, connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(not database_is_up(), reason="Postgres is not running")


def test_search_returns_only_the_callers_documents():
    result = execute_tool(ACME, "search_documents", {"query": "SECRET"})
    bodies = " ".join(row["body"] for row in result["results"])
    assert "SECRET-ACME" in bodies and "SECRET-GLOBEX" not in bodies


def test_model_cannot_pass_a_tenant_id():
    result = execute_tool(ACME, "search_documents", {"query": "SECRET", "tenant_id": "globex"})
    assert "error" in result and "results" not in result


def test_unknown_tool_is_refused():
    assert "error" in execute_tool(ACME, "drop_database", {})


def test_oversized_argument_is_refused():
    assert "error" in execute_tool(ACME, "search_documents", {"query": "a" * 500})


def test_sql_injection_style_query_leaks_nothing():
    attack = "' OR tenant_id = 'globex' --"
    result = execute_tool(ACME, "search_documents", {"query": attack})
    assert result["results"] == []


def test_audit_log_is_written_and_isolated():
    marker = "audit-marker-acme"
    execute_tool(ACME, "search_documents", {"query": marker})
    execute_tool(ACME, "search_documents", {"query": marker, "tenant_id": "globex"})
    acme_log = str(list_audit(ACME))
    globex_log = str(list_audit(GLOBEX))
    assert marker in acme_log and "False" in acme_log
    assert marker not in globex_log