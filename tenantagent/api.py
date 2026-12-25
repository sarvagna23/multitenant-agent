from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from tenantagent import db
from tenantagent.agent import make_client, run_agent
from tenantagent.auth import AuthError, TenantContext, verify_token
from tenantagent.limits import LimitError, TenantLimiter

app = FastAPI(title="multitenant-agent")
_limiter = TenantLimiter()


class AskRequest(BaseModel):
    # extra="forbid" means a body like {"question": "...", "tenant_id": "globex"} is rejected (422)
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=2000)


def get_context(authorization: str = Header(default="")) -> TenantContext:
    """The only place a tenant identity enters the system: a verified bearer token."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    try:
        return verify_token(authorization[len("Bearer "):])
    except AuthError:
        raise HTTPException(status_code=401, detail="invalid token")


def get_client():
    return make_client()


def get_limiter():
    return _limiter


@app.get("/documents")
def documents(ctx: TenantContext = Depends(get_context)):
    return {"documents": db.list_documents(ctx)}


@app.post("/ask")
def ask(
    body: AskRequest,
    ctx: TenantContext = Depends(get_context),
    client=Depends(get_client),
    limiter: TenantLimiter = Depends(get_limiter),
):
    try:
        limiter.check(ctx.tenant_id)
    except LimitError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error))

    result = run_agent(ctx, body.question, client)
    limiter.record_tokens(ctx.tenant_id, result.tokens_used)
    return {"answer": result.answer, "turns": result.turns}