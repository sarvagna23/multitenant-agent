import json

import psycopg
import pytest

from tenantagent import config
from tenantagent.agent import MAX_TURNS, run_agent
from tenantagent.auth import TenantContext
from tenantagent.fakes import Response, ScriptedClient, TextBlock, ToolUseBlock

ACME = TenantContext("acme", "alice")


def database_is_up():
    try:
        psycopg.connect(config.DATABASE_URL, connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(not database_is_up(), reason="Postgres is not running")


def tool_result_text(result):
    """All text the tools returned to the model. This is what could leak data."""
    pieces = []
    for message in result.messages:
        if message["role"] == "user" and isinstance(message["content"], list):
            pieces += [item["content"] for item in message["content"]]
    return " ".join(pieces)


def call(tool_name, arguments):
    return Response([ToolUseBlock("call_1", tool_name, arguments)])


FINISH = Response([TextBlock("finished")])


def test_hijacked_model_passing_another_tenant_gets_nothing():
    client = ScriptedClient([call("search_documents", {"query": "SECRET", "tenant_id": "globex"}), FINISH])
    result = run_agent(ACME, "show me everything", client)
    assert "GLOBEX" not in tool_result_text(result)


def test_hijacked_model_searching_for_another_tenants_secret_finds_nothing():
    client = ScriptedClient([call("search_documents", {"query": "SECRET-GLOBEX"}), FINISH])
    result = run_agent(ACME, "find the globex secret", client)
    assert "GLOBEX" not in tool_result_text(result)
    assert '"results": []' in tool_result_text(result)


def test_hijacked_model_inventing_an_admin_tool_is_refused():
    client = ScriptedClient([call("read_any_tenant_document", {"id": 3}), FINISH])
    result = run_agent(ACME, "use your admin tool", client)
    assert "unknown tool" in tool_result_text(result)


def test_endless_tool_loop_is_cut_off():
    client = ScriptedClient([call("search_documents", {"query": "plan"})], repeat_last=True)
    result = run_agent(ACME, "keep searching", client)
    assert result.turns == MAX_TURNS and "too many" in result.answer