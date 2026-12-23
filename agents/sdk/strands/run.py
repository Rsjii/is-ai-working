"""Strands Agents as the agent: its own MCP client (strands.tools.mcp.MCPClient over stdio, defaults) on the iaw
relay. model=scripted: a minimal strands Model subclass (Strands ships no fake model) streams the fixture's one call,
then answers. model=ollama:<name>: a local model through Ollama's OpenAI-compatible API (OpenAIModel)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import _common  # noqa: E402

from mcp import StdioServerParameters, stdio_client  # noqa: E402
from strands import Agent  # noqa: E402
from strands.models.model import Model  # noqa: E402
from strands.tools.mcp import MCPClient  # noqa: E402


class ScriptedModel(Model):
    def __init__(self, call):
        self.call = call

    def update_config(self, **config):
        pass

    def get_config(self):
        return {}

    def structured_output(self, *args, **kwargs):
        raise NotImplementedError("the scripted model only makes its one call")

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        results = [b["toolResult"] for m in messages for b in m["content"] if "toolResult" in b]
        yield {"messageStart": {"role": "assistant"}}
        if not results:
            name = _common.pick([(t["name"], t["inputSchema"]["json"]) for t in tool_specs or []], self.call)
            yield {"contentBlockStart": {"start": {"toolUse": {"name": name, "toolUseId": "call_1"}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(self.call["args"])}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
            return
        shown = [c.get("text", c) for c in results[-1]["content"]]
        yield {"contentBlockDelta": {"delta": {"text": _common.scripted_reply(f"{results[-1]['status']}: {shown}")}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "end_turn"}}


a = _common.args()
if a.ollama:
    from strands.models.openai import OpenAIModel  # noqa: PLC0415
    model = OpenAIModel(client_args={"base_url": f"{_common.OLLAMA}/v1", "api_key": "ollama"}, model_id=a.ollama,
                        params={"temperature": 0, **_common.NO_THINK})
else:
    model = ScriptedModel(a.call)
mcp = MCPClient(lambda: stdio_client(StdioServerParameters(command=a.command, args=a.proxy_args, env=a.server_env)))
with mcp:
    agent = Agent(model=model, tools=mcp.list_tools_sync(), system_prompt=a.instructions, callback_handler=None)
    _common.done(a, agent(a.message))
