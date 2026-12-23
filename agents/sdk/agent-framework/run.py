"""Microsoft Agent Framework as the agent: its own MCP client (MCPStdioTool, defaults) on the iaw relay.
model=scripted: a minimal chat client (BaseChatClient with the framework's FunctionInvocationLayer; the framework
ships no fake model) makes the fixture's one call, then answers. model=ollama:<name>: a local model through Ollama's
OpenAI-compatible API (OpenAIChatCompletionClient)."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import _common  # noqa: E402

from agent_framework import Agent, BaseChatClient, ChatResponse, Content, FunctionInvocationLayer, Message  # noqa: E402
from agent_framework import MCPStdioTool  # noqa: E402


class ScriptedClient(FunctionInvocationLayer, BaseChatClient):
    call = {}

    def _inner_get_response(self, *, messages, stream, options, **kwargs):
        async def answer():
            results = [c for m in messages for c in m.contents if c.type == "function_result"]
            if not results:
                tools = [(t.name, t.parameters()) for t in options.get("tools") or []]
                name = _common.pick(tools, self.call)
                content = Content.from_function_call(call_id="call_1", name=name, arguments=self.call["args"])
            else:
                last = results[-1]
                content = Content.from_text(_common.scripted_reply(last.result if last.exception is None
                                                                   else f"exception: {last.exception}"))
            return ChatResponse(messages=[Message(role="assistant", contents=[content])])
        return answer()


async def main(a):
    if a.ollama:
        from agent_framework.openai import OpenAIChatCompletionClient  # noqa: PLC0415
        client = OpenAIChatCompletionClient(model=a.ollama, base_url=f"{_common.OLLAMA}/v1", api_key="ollama")
        options = {"temperature": 0, "extra_body": _common.NO_THINK}
    else:
        client, options = ScriptedClient(), {}
        client.call = a.call
    async with MCPStdioTool(name=a.server_name, command=a.command, args=a.proxy_args, env=a.server_env) as server:
        agent = Agent(client=client, instructions=a.instructions, tools=[server], default_options=options)
        return (await agent.run(a.message)).text


a = _common.args()
_common.done(a, asyncio.run(main(a)))
