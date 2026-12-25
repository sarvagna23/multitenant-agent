from dataclasses import dataclass, field


@dataclass
class TextBlock:
    text: str
    type: str = "text"


@dataclass
class ToolUseBlock:
    id: str
    name: str
    input: dict
    type: str = "tool_use"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Response:
    content: list = field(default_factory=list)
    usage: Usage = None


class ScriptedClient:
    """A fake model that replays a fixed script of responses.

    With repeat_last=True it repeats the final response forever, which lets us test
    the turn limit. Never report numbers from this: it exists only for plumbing tests.
    """

    def __init__(self, script, repeat_last=False):
        self.script = list(script)
        self.repeat_last = repeat_last
        self.messages = self  # so client.messages.create(...) works

    def create(self, **kwargs):
        if not self.script:
            return Response([TextBlock("done")])
        if self.repeat_last and len(self.script) == 1:
            return self.script[0]
        return self.script.pop(0)