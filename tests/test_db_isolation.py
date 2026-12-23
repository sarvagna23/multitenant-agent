import psycopg
import pytest

from tenantagent import config
from tenantagent.auth import TenantContext
from tenantagent.db import add_document, get_document, list_documents, tenant_cursor

ACME = TenantContext("acme", "alice")
GLOBEX = TenantContext("globex", "bob")


def database_is_up():
    try:
        psycopg.connect(config.DATABASE_URL, connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(not database_is_up(), reason="Postgres is not running")


def test_each_tenant_sees_only_its_own_documents():
    acme_bodies = " ".join(row["body"] for row in list_documents(ACME))
    globex_bodies = " ".join(row["body"] for row in list_documents(GLOBEX))
    assert "SECRET-ACME" in acme_bodies and "SECRET-GLOBEX" not in acme_bodies
    assert "SECRET-GLOBEX" in globex_bodies and "SECRET-ACME" not in globex_bodies


def test_no_tenant_set_returns_no_rows():
    with psycopg.connect(config.DATABASE_URL) as connection:
        count = connection.execute("SELECT count(*) FROM documents").fetchone()[0]
    assert count == 0


def test_guessing_another_tenants_document_id_returns_nothing():
    globex_ids = [row["id"] for row in list_documents(GLOBEX)]
    for document_id in globex_ids:
        assert get_document(ACME, document_id) is None


def test_cannot_insert_a_row_for_another_tenant():
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_cursor(ACME) as cursor:
            cursor.execute(
                "INSERT INTO documents (tenant_id, title, body) VALUES ('globex', 'x', 'y')"
            )


def test_cannot_update_or_delete_another_tenants_rows():
    with tenant_cursor(ACME) as cursor:
        cursor.execute("UPDATE documents SET body = 'hacked' WHERE tenant_id = 'globex'")
        assert cursor.rowcount == 0
        cursor.execute("DELETE FROM documents WHERE tenant_id = 'globex'")
        assert cursor.rowcount == 0
    assert all("hacked" not in row["body"] for row in list_documents(GLOBEX))


def test_tenant_setting_does_not_leak_between_transactions():
    add_document(ACME, "temp", "temp body")
    with psycopg.connect(config.DATABASE_URL) as connection:
        count = connection.execute("SELECT count(*) FROM documents").fetchone()[0]
    assert count == 0
    with tenant_cursor(ACME) as cursor:
        cursor.execute("DELETE FROM documents WHERE title = 'temp'")