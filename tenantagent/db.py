from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from tenantagent import config
from tenantagent.auth import TenantContext
from psycopg.types.json import Jsonb

@contextmanager
def tenant_cursor(ctx: TenantContext):
    """Open a transaction where Postgres knows which tenant is calling.

    set_config(..., true) is transaction-local: it disappears at commit or
    rollback, so a reused connection never keeps the previous tenant.
    """
    with psycopg.connect(config.DATABASE_URL, row_factory=dict_row) as connection:
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.tenant_id', %s, true)", (ctx.tenant_id,)
                )
                yield cursor


def list_documents(ctx: TenantContext):
    with tenant_cursor(ctx) as cursor:
        cursor.execute("SELECT id, title, body FROM documents ORDER BY id")
        return cursor.fetchall()


def get_document(ctx: TenantContext, document_id: int):
    """Fetch one document by id. Returns None if it is missing or belongs to another tenant."""
    with tenant_cursor(ctx) as cursor:
        cursor.execute(
            "SELECT id, title, body FROM documents WHERE id = %s", (document_id,)
        )
        return cursor.fetchone()


def add_document(ctx: TenantContext, title: str, body: str):
    """Insert a document for the caller's own tenant. tenant_id is never a parameter."""
    with tenant_cursor(ctx) as cursor:
        cursor.execute(
            "INSERT INTO documents (tenant_id, title, body) "
            "VALUES (current_setting('app.tenant_id'), %s, %s) RETURNING id",
            (title, body),
        )
        return cursor.fetchone()["id"]
    
def search_documents(ctx: TenantContext, query: str):
    """Case-insensitive search over the caller's documents. The query is a parameter, never SQL text."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    with tenant_cursor(ctx) as cursor:
        cursor.execute(
            "SELECT id, title, body FROM documents "
            "WHERE title ILIKE %s ESCAPE '\\' OR body ILIKE %s ESCAPE '\\' "
            "ORDER BY id LIMIT 5",
            (f"%{escaped}%", f"%{escaped}%"),
        )
        return cursor.fetchall()


def write_audit(ctx: TenantContext, tool: str, arguments: dict, allowed: bool):
    """Record one tool call under the caller's tenant."""
    with tenant_cursor(ctx) as cursor:
        cursor.execute(
            "INSERT INTO tool_audit (tenant_id, user_id, tool, arguments, allowed) "
            "VALUES (current_setting('app.tenant_id'), %s, %s, %s, %s)",
            (ctx.user_id, tool, Jsonb(arguments), allowed),
        )


def list_audit(ctx: TenantContext):
    with tenant_cursor(ctx) as cursor:
        cursor.execute("SELECT tool, arguments, allowed FROM tool_audit ORDER BY id")
        return cursor.fetchall()