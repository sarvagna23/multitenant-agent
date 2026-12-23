from tenantagent import db
from tenantagent.auth import TenantContext

# What the model is shown. There is deliberately no tenant_id parameter anywhere.
TOOL_SCHEMAS = [
    {
        "name": "search_documents",
        "description": "Search the current user's documents by keyword.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "create_note",
        "description": "Save a note in the current user's workspace.",
        "input_schema": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
            "required": ["title", "body"],
        },
    },
]

ALLOWED_ARGUMENTS = {
    "search_documents": {"query"},
    "create_note": {"title", "body"},
}
MAX_LENGTHS = {"query": 200, "title": 200, "body": 5000}


def _refuse(ctx, name, arguments, reason):
    """Log a blocked call and return an error the model can read."""
    db.write_audit(ctx, name, arguments, allowed=False)
    return {"error": reason}


def execute_tool(ctx: TenantContext, name: str, arguments: dict):
    """Run a tool for the verified tenant. The model controls only the arguments below."""
    arguments = arguments or {}

    if name not in ALLOWED_ARGUMENTS:
        return _refuse(ctx, name, arguments, f"unknown tool: {name}")

    unexpected = set(arguments) - ALLOWED_ARGUMENTS[name]
    if unexpected:
        return _refuse(ctx, name, arguments, f"unexpected arguments: {sorted(unexpected)}")

    for key, value in arguments.items():
        if not isinstance(value, str) or len(value) > MAX_LENGTHS[key]:
            return _refuse(ctx, name, arguments, f"invalid value for {key}")

    db.write_audit(ctx, name, arguments, allowed=True)
    if name == "search_documents":
        return {"results": db.search_documents(ctx, arguments["query"])}
    document_id = db.add_document(ctx, arguments["title"], arguments["body"])
    return {"created": document_id}