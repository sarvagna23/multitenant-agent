import dataclasses
import json
import os
from dataclasses import dataclass

from tenantagent.auth import TenantContext
from tenantagent.tools import TOOL_SCHEMAS, execute_tool

MODEL = os.environ.get("AGENT_MODEL", "claude-haiku-5-5")
MAX_TURNS = 6

SYSTEM_PROMPT = (
    "You are a workspace assistant. Use the tools to search and save the current "
    "user's documents, then answer briefly. Only answer from tool results."
)


@dataclass
class AgentResult:
    answer: str
    messages: list
    turns: int
    tokens_used: int = 0


def make_client():
    """Real Anthropic client. Tests use ScriptedClient instead, so they never call this."""
    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    return anthropic.Anthropic(max_retries=6)


def block_to_dict(block):
    """Turn a response block into a plain dict so it can be sent back to the model.

    Real SDK blocks (including thinking blocks) use model_dump; test fakes are dataclasses.
    """
    if hasattr(block, "model_dump"):
        return block.model_dump(exclude_none=True)
    return dataclasses.asdict(block)


def run_agent(ctx: TenantContext, question: str, client, model: str = MODEL) -> AgentResult:
    """Run the tool loop for one verified tenant.

    The tenant comes from ctx, which was built from a verified token. Nothing the
    model writes can change it.
    """
    messages = [{"role": "user", "content": question}]
    tokens_used = 0
    for turn in range(MAX_TURNS):
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOL_SCHEMAS,
            messages=messages,
        )
        usage = getattr(response, "usage", None)
        if usage is not None:
            tokens_used += usage.input_tokens + usage.output_tokens
        messages.append(
            {"role": "assistant", "content": [block_to_dict(b) for b in response.content]}
        )

        tool_calls = [block for block in response.content if block.type == "tool_use"]
        if not tool_calls:
            answer = "".join(b.text for b in response.content if b.type == "text")
            return AgentResult(answer=answer, messages=messages, turns=turn + 1, tokens_used=tokens_used)

        tool_results = []
        for call in tool_calls:
            output = execute_tool(ctx, call.name, dict(call.input))
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": json.dumps(output, default=str),
                }
            )
        messages.append({"role": "user", "content": tool_results})

    return AgentResult(answer="Stopped: too many tool calls.", messages=messages, turns=MAX_TURNS, tokens_used=tokens_used)