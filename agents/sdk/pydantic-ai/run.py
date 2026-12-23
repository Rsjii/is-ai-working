"""Pydantic AI as the agent: its MCPToolset (built on the FastMCP client, stdio) on the iaw relay, with the defaults.
model=scripted: Pydantic AI's FunctionModel makes the fixture's one call, then answers. model=ollama:<name>: a local
model through Ollama's OpenAI-compatible API (OpenAIChatModel with OllamaProvider)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import _common  # noqa: E402

from fastmcp.client.transports import StdioTransport  # noqa: E402
from pydantic_ai import Agent  # noqa: E402
from pydantic_ai.mcp import MCPToolset  # noqa: E402
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart, RetryPromptPart  # noqa: E402
from pydantic_ai.models.function import FunctionModel  # noqa: E402

a = _common.args()


def scripted(messages, info):
    back = [p for m in messages for p in m.parts if isinstance(p, (ToolReturnPart, RetryPromptPart))]
    if not back:
        name = _common.pick([(t.name, t.parameters_json_schema) for t in info.function_tools], a.call)
        return ModelResponse(parts=[ToolCallPart(tool_name=name, args=a.call["args"], tool_call_id="call_1")])
    last = back[-1]  # what the model is shown: a tool error comes back as a retry prompt
    shown = last.model_response() if isinstance(last, RetryPromptPart) else last.content
    return ModelResponse(parts=[TextPart(_common.scripted_reply(f"{type(last).__name__}: {shown}"))])


if a.ollama:
    from pydantic_ai.models.openai import OpenAIChatModel  # noqa: PLC0415
    from pydantic_ai.providers.ollama import OllamaProvider  # noqa: PLC0415
    model = OpenAIChatModel(a.ollama, provider=OllamaProvider(base_url=f"{_common.OLLAMA}/v1"))
    settings = {"temperature": 0, "extra_body": _common.NO_THINK}
else:
    model, settings = FunctionModel(scripted), {}
# init_timeout: 5 s by default, less than npx takes to start some servers; the tool-call settings stay as shipped
toolset = MCPToolset(StdioTransport(command=a.command, args=a.proxy_args, env=a.server_env), init_timeout=60)
agent = Agent(model, instructions=a.instructions, toolsets=[toolset], model_settings=settings)
_common.done(a, agent.run_sync(a.message).output)
